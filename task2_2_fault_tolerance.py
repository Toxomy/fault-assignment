# Задание 2.2: Recovery Blocks и N-Version Programming
# Сравнение со "стандартным" (baseline) выполнением при инжекции ошибок.

import time
import random
import statistics
import csv
from dataclasses import dataclass
import numpy as np

# ----------------------
# Параметры эксперимента
# ----------------------
RANDOM_SEED = 7
TRIALS = 2000              # количество тестов
FAULT_P = 0.05             # вероятность "скрытой" ошибки в основной версии
NEAR_ZERO_P = 0.08         # как часто выбираем b, близкое к нулю (провоцирует ошибки)
TOL = 1e-9                 # допуск для сравнения версий в N-version
BOUNDS = 1e9               # пределы для acceptance-теста (защита от бесконечностей)

random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

# ---------------------------------
# "Истинная" функция и тестовые данные
# ---------------------------------
def oracle_div(a: float, b: float) -> float:
    """Идеальный эталон для оценки корректности."""
    if b == 0:
        raise ZeroDivisionError
    return a / b

def generate_case():
    """Генерируем пару (a, b) с редкими близкими к нулю знаменателями."""
    a = random.uniform(-1000, 1000)
    if random.random() < NEAR_ZERO_P:
        # Значение b очень маленькое (провоцируем ошибки)
        b = random.uniform(-1e-8, 1e-8)
        # гарантируем не-ноль (иначе oracle бросит исключение всегда)
        if b == 0:
            b = 1e-12
    else:
        b = random.uniform(-1000, 1000)
        if abs(b) < 1e-12:
            b = 1e-12
    return a, b

# ----------------------
# "Основная" реализация
# ----------------------
def faulty_div(a: float, b: float) -> float:
    """
    Основная версия с дефектами:
    - с вероятностью FAULT_P происходит логическая ошибка (деление на 0);
    - дополнительно небольшое смещение результата (имитация численной ошибки).
    """
    # инжекция "фатального" бага
    if random.random() < FAULT_P:
        _ = 1 / 0  # ZeroDivisionError

    if b == 0:
        raise ZeroDivisionError
    r = a / b

    # небольшая систематическая ошибка (например, неучтённое округление)
    r += r * random.uniform(-1e-12, 1e-12)
    return r

# ----------------------
# Альтернативная версия
# ----------------------
def safe_div(a: float, b: float) -> float:
    """Осторожная реализация с проверками."""
    if b == 0:
        raise ZeroDivisionError("division by zero")
    return float(a) * (1.0 / float(b))

# ----------------------
# Acceptance-тест
# ----------------------
def acceptance_test(value: float) -> bool:
    """Простой приёмочный тест: число конечно и в разумных пределах."""
    try:
        return np.isfinite(value) and abs(value) < BOUNDS
    except Exception:
        return False

# ----------------------
# Recovery Blocks
# ----------------------
def recovery_blocks(a: float, b: float) -> tuple[bool, float]:
    """
    Алгоритм:
      1) выполнить primary (faulty_div); если упало или тест не прошёл -> шаг 2
      2) выполнить alternate (safe_div); если ок -> успех, иначе провал
    Возвращает (успех?, затраченное_время_нс)
    """
    t0 = time.perf_counter_ns()
    # primary
    try:
        r1 = faulty_div(a, b)
        if acceptance_test(r1):
            return True, time.perf_counter_ns() - t0
    except Exception:
        pass

    # alternate
    try:
        r2 = safe_div(a, b)
        if acceptance_test(r2):
            return True, time.perf_counter_ns() - t0
    except Exception:
        return False, time.perf_counter_ns() - t0

    return False, time.perf_counter_ns() - t0

# ----------------------
# N-Version Programming
# ----------------------
def version1(a: float, b: float) -> float:
    return a / b if b != 0 else float("inf")

def version2(a: float, b: float) -> float:
    if b == 0:
        raise ZeroDivisionError
    return float(a) * (1.0 / float(b))

def n_version(a: float, b: float, tol: float = TOL) -> tuple[bool, float]:
    """
    Две независимые версии. "Голосование":
      - обе должны пройти без исключений и приёмочный тест;
      - результаты должны совпасть в пределах tol.
    Возвращает (успех?, время_нс)
    """
    t0 = time.perf_counter_ns()
    try:
        r1 = version1(a, b)
        r2 = version2(a, b)
        ok = (acceptance_test(r1) and acceptance_test(r2) and abs(r1 - r2) <= tol)
        return ok, time.perf_counter_ns() - t0
    except Exception:
        return False, time.perf_counter_ns() - t0

# ----------------------
# Базовая стратегия
# ----------------------
def baseline(a: float, b: float) -> tuple[bool, float]:
    """Просто вызываем faulty_div и проверяем приёмочным тестом."""
    t0 = time.perf_counter_ns()
    try:
        r = faulty_div(a, b)
        ok = acceptance_test(r)
        return ok, time.perf_counter_ns() - t0
    except Exception:
        return False, time.perf_counter_ns() - t0

# ----------------------
# Замеряем
# ----------------------
@dataclass
class Stats:
    success: int = 0
    times_ns: list = None

    def __post_init__(self):
        if self.times_ns is None:
            self.times_ns = []

    def add(self, ok: bool, t_ns: int):
        self.success += int(ok)
        self.times_ns.append(t_ns)

    def summary(self, total: int) -> tuple[float, float]:
        sr = 100.0 * self.success / total
        rt_ms = statistics.mean(self.times_ns) / 1e6 if self.times_ns else float("nan")
        return sr, rt_ms

def run():
    base = Stats()
    rb = Stats()
    nv = Stats()

    # Дополнительно — измерим истинную корректность относительно oracle
    correct = {"baseline": 0, "recovery": 0, "nversion": 0}

    for _ in range(TRIALS):
        a, b = generate_case()

        # baseline
        ok_b, t_b = baseline(a, b)
        base.add(ok_b, t_b)

        # recovery blocks
        ok_r, t_r = recovery_blocks(a, b)
        rb.add(ok_r, t_r)

        # n-version
        ok_n, t_n = n_version(a, b)
        nv.add(ok_n, t_n)

        # оценка истинной корректности (там, где oracle определён)
        try:
            ref = oracle_div(a, b)
            # baseline
            try:
                r = faulty_div(a, b)
                correct["baseline"] += int(abs(r - ref) <= 1e-9)
            except Exception:
                pass
            # recovery
            try:
                r = safe_div(a, b)  # если дошли до альтернативы — она точная
                correct["recovery"] += int(abs(r - ref) <= 1e-9)
            except Exception:
                pass
            # n-version
            try:
                r1 = version1(a, b)
                r2 = version2(a, b)
                if abs(r1 - r2) <= 1e-9:
                    correct["nversion"] += 1
            except Exception:
                pass
        except ZeroDivisionError:
            # oracle не определён (b=0), пропускаем корректность
            pass

    # Итого
    rows = []
    for name, stat in [("baseline", base), ("recovery", rb), ("nversion", nv)]:
        sr, rt = stat.summary(TRIALS)
        rows.append([name, TRIALS, f"{sr:.2f}", f"{rt:.4f}", correct[name]])

    # Печать
    headers = ["Strategy", "Tests", "SuccessRate(%)", "AvgTime(ms)", "OracleCorrect"]
    colw = [max(len(h), max(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    print("\n=== Задание 2.2 — результаты ===")
    print(" | ".join(h.ljust(colw[i]) for i, h in enumerate(headers)))
    print("-+-".join("-" * colw[i] for i in range(len(headers))))
    for r in rows:
        print(" | ".join(str(r[i]).ljust(colw[i]) for i in range(len(headers))))

    # CSV
    with open("task2_2_results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)
    print("\nСохранено: task2_2_results.csv")

if __name__ == "__main__":
    run()
