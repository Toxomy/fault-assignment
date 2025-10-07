# Задание 2.1: Марковская модель надёжности
# 3 состояния: 0=WORKING, 1=ERROR, 2=RECOVERING
# Считаем стационарное распределение и имитационно оцениваем MTTF.

import numpy as np
import matplotlib.pyplot as plt

# --- 1) Матрица переходов P ---
# Строки — "откуда", столбцы — "куда". Каждая строка суммируется к 1.
# Можно менять числа под свою систему (но оставь строковые суммы=1).
P = np.array([
    [0.90, 0.10, 0.00],   # из WORKING: 90% остаться WORKING, 10% уйти в ERROR
    [0.00, 0.50, 0.50],   # из ERROR: 50% остаться ERROR, 50% в RECOVERING
    [0.80, 0.00, 0.20],   # из RECOVERING: 80% вернуться в WORKING, 20% остаться RECOVERING
], dtype=float)

states = ["Working", "Error", "Recovering"]

# --- 2) Стационарное распределение π: решаем πP=π, sum(π)=1 ---
# Способ 1: Собственный вектор для собственного значения 1 у P^T
vals, vecs = np.linalg.eig(P.T)
idx = np.argmin(np.abs(vals - 1.0))
pi = np.real(vecs[:, idx])
pi = pi / np.sum(pi)  # нормировка
print("Stationary distribution π (Working, Error, Recovering):")
for s, p in zip(states, pi):
    print(f"  {s:10s}: {p:.4f}")

# --- 3) Имитация MTTF (Mean Time To Failure) ---
# Определение: стартуем из WORKING и считаем число тактов до первого попадания в ERROR.
def simulate_mttf(P, trials=5000, seed=42):
    rng = np.random.default_rng(seed)
    n_states = P.shape[0]
    times = []

    for _ in range(trials):
        state = 0  # старт в WORKING
        t = 0
        while True:
            # следующий шаг по распределению из текущей строки
            probs = P[state]
            state = rng.choice(n_states, p=probs)
            t += 1
            if state == 1:  # ERROR — фиксируем время отказа
                times.append(t)
                break
    return float(np.mean(times)), float(np.std(times))

mttf_mean, mttf_std = simulate_mttf(P, trials=5000)
print(f"\nMTTF (в тактах): mean={mttf_mean:.2f}, std={mttf_std:.2f}")

# --- 4) Визуализация π ---
plt.figure()
plt.bar(states, pi)
plt.title("Stationary Distribution π")
plt.ylabel("Probability")
plt.tight_layout()
plt.savefig("task2_1_stationary.png", dpi=160)
print("\nСохранён график: task2_1_stationary.png")

# --- 5) (необяз.) Аппрокс. среднее время восстановления из ERROR ---
# Вспомогательная оценка: сколько тактов средне требуется, чтобы уйти из ERROR и вернуться в WORKING.
# Это НЕ строгий аналитический вывод, а имитационная оценка времени восстановления T_repair.
def simulate_repair_time(P, trials=5000, seed=123):
    rng = np.random.default_rng(seed)
    times = []
    for _ in range(trials):
        state = 1  # старт из ERROR
        t = 0
        while True:
            probs = P[state]
            state = rng.choice(3, p=probs)
            t += 1
            if state == 0:  # вернулись в WORKING
                times.append(t)
                break
    return float(np.mean(times)), float(np.std(times))

repair_mean, repair_std = simulate_repair_time(P)
print(f"Время восстановления из ERROR (такты): mean={repair_mean:.2f}, std={repair_std:.2f}")
