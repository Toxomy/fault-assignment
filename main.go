// go.mod:
// module example.com/muploader
// go 1.21
// require github.com/minio/minio-go/v7 v7.0.95

package main

import (
	"context"
	"crypto/rand"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strconv"

	minio "github.com/minio/minio-go/v7"
	"github.com/minio/minio-go/v7/pkg/credentials"
)

type PartInfo struct {
	Number int    `json:"number"`
	ETag   string `json:"etag"`
	Size   int64  `json:"size"`
}
type Checkpoint struct {
	UploadID string           `json:"uploadId"`
	Parts    map[int]PartInfo `json:"parts"`
}

func loadCkpt(path string) (*Checkpoint, error) {
	f, err := os.Open(path)
	if os.IsNotExist(err) {
		return &Checkpoint{Parts: map[int]PartInfo{}}, nil
	}
	if err != nil {
		return nil, err
	}
	defer f.Close()
	var ckpt Checkpoint
	if err := json.NewDecoder(f).Decode(&ckpt); err != nil {
		return nil, err
	}
	if ckpt.Parts == nil {
		ckpt.Parts = map[int]PartInfo{}
	}
	return &ckpt, nil
}

func saveCkpt(path string, ckpt *Checkpoint) error {
	tmp := path + ".tmp"
	f, err := os.Create(tmp)
	if err != nil {
		return err
	}
	if err := json.NewEncoder(f).Encode(ckpt); err != nil {
		_ = f.Close()
		return err
	}
	_ = f.Close()
	return os.Rename(tmp, path)
}

// ---- helper: если файла нет — создаём ~70MB «шум» ----
func ensureSampleFile(path string) (string, error) {
	if _, err := os.Stat(path); err == nil {
		return path, nil
	}
	fmt.Println("Local file not found, creating sample payload:", path)
	const sampleSize = int64(70 * 1024 * 1024) // 70MB
	f, err := os.Create(path)
	if err != nil {
		return "", err
	}
	defer f.Close()
	buf := make([]byte, 1024*1024) // 1MB буфер
	var written int64
	for written < sampleSize {
		if _, err := rand.Read(buf); err != nil {
			return "", err
		}
		n, err := f.Write(buf)
		if err != nil {
			return "", err
		}
		written += int64(n)
	}
	return path, nil
}

func ensureBucket(ctx context.Context, client *minio.Client, bucket string) error {
	exists, err := client.BucketExists(ctx, bucket)
	if err != nil {
		return err
	}
	if !exists {
		fmt.Println("Bucket not found, creating:", bucket)
		if err := client.MakeBucket(ctx, bucket, minio.MakeBucketOptions{Region: ""}); err != nil {
			return err
		}
	}
	return nil
}

func main() {
	// ——— Сконфигурируй при необходимости ———
	endpoint := "play.min.io"
	accessKey := "Q3AM3UQ867SPQQA43P2F"
	secretKey := "zuf+tfteSlswRu7BJ86wekitnifILbZam1KYY3TG"
	useSSL := true

	bucket := "my-bucket-demo" // будет создан, если нет
	object := "big.iso"        // имя объекта в бакете
	localPath := "sample.bin"  // локальный файл; создадим, если нет

	const partSize = int64(64 * 1024 * 1024) // 64MB (>=5MB)
	ckptPath := filepath.Join(".", object+".upload.json")

	ctx := context.Background()

	// Высокоуровневый клиент (нужен для проверки/создания бакета)
	client, err := minio.New(endpoint, &minio.Options{
		Creds:  credentials.NewStaticV4(accessKey, secretKey, ""),
		Secure: useSSL,
	})
	if err != nil {
		panic(err)
	}
	// Низкоуровневое API для ручного multipart
	core, err := minio.NewCore(endpoint, &minio.Options{
		Creds:  credentials.NewStaticV4(accessKey, secretKey, ""),
		Secure: useSSL,
	})
	if err != nil {
		panic(err)
	}

	// 1) Файл: создадим, если отсутствует
	path, err := ensureSampleFile(localPath)
	if err != nil {
		panic(err)
	}
	src, err := os.Open(path)
	if err != nil {
		panic(err)
	}
	defer src.Close()

	// 2) Бакет: создать, если нет
	if err := ensureBucket(ctx, client, bucket); err != nil {
		panic(err)
	}

	stat, _ := src.Stat()
	size := stat.Size()
	totalParts := int((size + partSize - 1) / partSize)

	// 3) Чекпоинт
	ckpt, err := loadCkpt(ckptPath)
	if err != nil {
		panic(err)
	}

	// 4) Инициация/возобновление multipart
	if ckpt.UploadID == "" {
		uploadID, err := core.NewMultipartUpload(ctx, bucket, object, minio.PutObjectOptions{})
		if err != nil {
			panic(err)
		}
		ckpt.UploadID = uploadID
		if err := saveCkpt(ckptPath, ckpt); err != nil {
			panic(err)
		}
		fmt.Println("Initiated multipart upload:", ckpt.UploadID)
	} else {
		fmt.Println("Resuming multipart upload:", ckpt.UploadID)
	}

	// 5) Догружаем недостающие части
	var completed []minio.CompletePart
	for part := 1; part <= totalParts; part++ {
		if p, ok := ckpt.Parts[part]; ok && p.ETag != "" {
			completed = append(completed, minio.CompletePart{PartNumber: part, ETag: p.ETag})
			continue
		}

		offset := int64(part-1) * partSize
		curSize := min(partSize, size-offset)

		if _, err := src.Seek(offset, io.SeekStart); err != nil {
			panic(err)
		}
		lr := io.LimitReader(src, curSize)

		// ВАЖНО: у Core.PutObjectPart opts — это PutObjectPartOptions
		objPart, err := core.PutObjectPart(ctx, bucket, object, ckpt.UploadID, part, lr, curSize, minio.PutObjectPartOptions{})
		if err != nil {
			_ = saveCkpt(ckptPath, ckpt) // сохраняем прогресс и выходим — можно перезапустить
			panic(err)
		}

		etag := trimQuotes(objPart.ETag)
		if ckpt.Parts == nil {
			ckpt.Parts = map[int]PartInfo{}
		}
		ckpt.Parts[part] = PartInfo{Number: part, ETag: etag, Size: curSize}
		if err := saveCkpt(ckptPath, ckpt); err != nil {
			panic(err)
		}

		completed = append(completed, minio.CompletePart{PartNumber: part, ETag: etag})
		fmt.Printf("Uploaded part %d/%d (%s bytes)\n", part, totalParts, strconv.FormatInt(curSize, 10))
	}

	// 6) Завершение
	_, err = core.CompleteMultipartUpload(ctx, bucket, object, ckpt.UploadID, completed, minio.PutObjectOptions{})
	if err != nil {
		panic(err)
	}
	_ = os.Remove(ckptPath)
	fmt.Println("Upload completed OK →", bucket, "/", object)
}

// ——— утилиты ———
func min(a, b int64) int64 {
	if a < b {
		return a
	}
	return b
}

func trimQuotes(s string) string {
	if len(s) >= 2 && s[0] == '"' && s[len(s)-1] == '"' {
		return s[1 : len(s)-1]
	}
	return s
}
