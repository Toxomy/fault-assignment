# Задание 1.1: анализ устойчивости случайного графа и влияние отказов

import random
import itertools
import networkx as nx
import matplotlib.pyplot as plt

# --- ПАРАМЕТРЫ ЭКСПЕРИМЕНТА ---
N = 10          # число узлов
p = 0.30        # вероятность ребра в G(n, p)
q = 0.10        # вероятность отказа каждого ребра при оценке надежности
TRIALS = 3000   # число Монте-Карло прогонов
MAX_FAIL = 5    # максимум одновременно отказавших узлов/ребер (для кривых)

random.seed(42)

# --- 1) Генерируем случайный граф Эрдёша—Реньи ---
G = nx.erdos_renyi_graph(N, p, seed=42)

# --- 2) Базовые метрики устойчивости ---
v_conn = nx.node_connectivity(G)   # минимальное число узлов для разреза графа
e_conn = nx.edge_connectivity(G)   # минимальное число ребер для разреза графа
is_conn = nx.is_connected(G)

print(f"Связность: {is_conn}")
print(f"Вершинная связность (node connectivity): {v_conn}")
print(f"Реберная связность (edge connectivity):  {e_conn}")
print(f"Число вершин: {G.number_of_nodes()}, ребер: {G.number_of_edges()}")

# --- Вспомогательная функция: доля достижимых пар узлов ---
def reachable_pairs_fraction(H: nx.Graph) -> float:
    nodes = list(H.nodes())
    if len(nodes) < 2:
        return 0.0
    total = 0
    ok = 0
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            total += 1
            if nx.has_path(H, nodes[i], nodes[j]):
                ok += 1
    return ok / total if total else 0.0

# --- 3) Монте-Карло оценка надежности при отказах ребер с вероятностью q ---
edges = list(G.edges())

def trial_connected_once() -> bool:
    H = nx.Graph()
    H.add_nodes_from(G.nodes())
    # каждое ребро “выживает” с вероятностью (1 - q)
    for u, v in edges:
        if random.random() > q:
            H.add_edge(u, v)
    return nx.is_connected(H)

reliability_est = sum(trial_connected_once() for _ in range(TRIALS)) / TRIALS
print(f"Оценка all-terminal reliability при q={q}: {reliability_est:.4f}")

# --- 4) Кривые “доступность vs число отказов” для узлов и для ребер ---
def avg_availability_after_k_failures(k: int, mode: str, reps: int = 200) -> float:
    """
    mode='node' — случайно удаляем k узлов
    mode='edge' — случайно удаляем k ребер
    возвращаем среднюю долю достижимых пар
    """
    acc = 0.0
    for _ in range(reps):
        H = G.copy()
        if mode == "node":
            k_eff = min(k, H.number_of_nodes())
            if k_eff > 0:
                doomed = random.sample(list(H.nodes()), k_eff)
                H.remove_nodes_from(doomed)
        else:
            k_eff = min(k, H.number_of_edges())
            if k_eff > 0:
                doomed = random.sample(list(H.edges()), k_eff)
                H.remove_edges_from(doomed)
        acc += reachable_pairs_fraction(H)
    return acc / reps

k_values = list(range(0, MAX_FAIL + 1))
node_curve = [avg_availability_after_k_failures(k, "node") for k in k_values]
edge_curve = [avg_availability_after_k_failures(k, "edge") for k in k_values]

# --- 5) Визуализация ---
# 5.1 исходный граф
pos = nx.spring_layout(G, seed=42)
plt.figure()
nx.draw_networkx(G, pos, with_labels=True, node_size=600, font_size=9)
plt.axis("off")
plt.tight_layout()
plt.savefig("task1_1_graph.png", dpi=160)
print("Сохранен рисунок: task1_1_graph.png")

# 5.2 кривые доступности
plt.figure()
plt.plot(k_values, node_curve, marker="o", label="Отказы узлов")
plt.plot(k_values, edge_curve, marker="s", label="Отказы ребер")
plt.xlabel("Число одновременных отказов (k)")
plt.ylabel("Доля достижимых пар узлов")
plt.title(f"Доступность при отказах (N={N}, p={p})")
plt.grid(True, linestyle="--", alpha=0.5)
plt.legend()
plt.tight_layout()
plt.savefig("task1_1_availability.png", dpi=160)
print("Сохранен рисунок: task1_1_availability.png")
