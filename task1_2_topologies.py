# Задание 1.2: сравнение Star / Ring / Mesh(k≈3) по метрикам устойчивости
# и простой симуляции единичного отказа.

import random
import itertools
import statistics
import networkx as nx

random.seed(42)

# ---- ПАРАМЕТРЫ ЭКСПЕРИМЕНТА ----
N = 8                 # число узлов в каждой топологии
TRIALS = 500          # сколько раз пробовать "один отказ" (узел и ребро отдельно)
SAMPLE_PAIRS = 20     # сколько пар брать для оценки "path diversity" (если пар много)

# ---- Конструкторы топологий ----
def star_topology(n: int) -> nx.Graph:
    G = nx.Graph()
    G.add_nodes_from(range(n))
    for i in range(1, n):
        G.add_edge(0, i)  # 0 — центр
    return G

def ring_topology(n: int) -> nx.Graph:
    return nx.cycle_graph(n)

def mesh_k_regular(n: int, k: int) -> nx.Graph:
    """
    Пытаемся построить k-регулярный граф.
    Если не получается из-за ограничений (n*k должно быть чётным и т.п.),
    делаем fallback: добавляем рёбра по кругу до нужной степени.
    """
    try:
        G = nx.random_regular_graph(k, n, seed=42)
        return G
    except Exception:
        G = nx.Graph()
        G.add_nodes_from(range(n))
        # Начинаем с кольца
        for i in range(n):
            G.add_edge(i, (i + 1) % n)
        # Добираем степень "почти k": подключаем соседей на расстоянии 2, 3... пока не дойдём
        target_deg = min(k, n - 1)
        step = 2
        while True:
            changed = False
            for i in range(n):
                j = (i + step) % n
                if i != j and not G.has_edge(i, j) and G.degree[i] < target_deg and G.degree[j] < target_deg:
                    G.add_edge(i, j)
                    changed = True
            if not changed or all(G.degree[x] >= target_deg for x in G.nodes()):
                break
            step += 1
            if step >= n:
                break
        return G

# ---- Метрики устойчивости ----
def node_edge_connectivity(G: nx.Graph):
    """
    Вершинная связность (node connectivity) и
    Реберная связность (edge connectivity).
    """
    v = nx.node_connectivity(G)
    e = nx.edge_connectivity(G)
    return v, e

def path_diversity(G: nx.Graph, sample_pairs: int = SAMPLE_PAIRS) -> float:
    """
    Среднее число реберно-разделённых путей между случайными парами узлов
    (приближение: используем edge_connectivity(s, t)).
    """
    pairs = list(itertools.combinations(G.nodes(), 2))
    if not pairs:
        return 0.0
    random.shuffle(pairs)
    pairs = pairs[: min(sample_pairs, len(pairs))]
    vals = []
    for s, t in pairs:
        try:
            vals.append(nx.edge_connectivity(G, s, t))
        except Exception:
            vals.append(0)
    return statistics.mean(vals) if vals else 0.0

def avg_shortest_path_length_if_connected(G: nx.Graph) -> float:
    """
    Средняя длина кратчайшего пути, если граф связен; иначе NaN.
    """
    if nx.is_connected(G):
        return nx.average_shortest_path_length(G)
    return float("nan")

# ---- Симуляция единичного отказа ----
def simulate_single_edge_failure(G: nx.Graph, trials: int = TRIALS) -> float:
    """
    Доля случаев (в %), когда после удаления одного случайного ребра граф остаётся связным.
    """
    if G.number_of_edges() == 0:
        return 0.0
    ok = 0
    edges = list(G.edges())
    for _ in range(trials):
        u, v = random.choice(edges)
        H = G.copy()
        H.remove_edge(u, v)
        ok += int(nx.is_connected(H))
    return 100.0 * ok / trials

def simulate_single_node_failure(G: nx.Graph, trials: int = TRIALS) -> float:
    """
    Доля случаев (в %), когда после удаления одного случайного узла граф остаётся связным.
    """
    if G.number_of_nodes() <= 1:
        return 0.0
    ok = 0
    nodes = list(G.nodes())
    for _ in range(trials):
        x = random.choice(nodes)
        H = G.copy()
        H.remove_node(x)
        ok += int(nx.is_connected(H))
    return 100.0 * ok / trials

# ---- Сводка по топологии ----
def summarize_topology(name: str, G: nx.Graph) -> dict:
    v, e = node_edge_connectivity(G)
    pd = path_diversity(G)
    aspl = avg_shortest_path_length_if_connected(G)
    post_edge = simulate_single_edge_failure(G)
    post_node = simulate_single_node_failure(G)
    return {
        "Topology": name,
        "Nodes": G.number_of_nodes(),
        "Edges": G.number_of_edges(),
        "NodeConnectivity": v,
        "EdgeConnectivity": e,
        "AvgEdgeDisjointPaths": round(pd, 3),
        "ASPL_if_connected": round(aspl, 3) if aspl == aspl else "NaN",  # NaN check
        "StayConnected_after_1_edge_fail_%": round(post_edge, 1),
        "StayConnected_after_1_node_fail_%": round(post_node, 1),
        "StayConnected_avg_%": round((post_edge + post_node) / 2.0, 1),
    }

def main():
    star = summarize_topology("Star", star_topology(N))
    ring = summarize_topology("Ring", ring_topology(N))
    mesh = summarize_topology("Mesh(k≈3)", mesh_k_regular(N, k=3))

    rows = [star, ring, mesh]

    # Печать таблицы в консоль
    headers = list(rows[0].keys())
    colw = {h: max(len(h), max(len(str(r[h])) for r in rows)) for h in headers}
    print("\n=== Задание 1.2 — сравнительная таблица ===")
    print(" | ".join(h.ljust(colw[h]) for h in headers))
    print("-+-".join("-" * colw[h] for h in headers))
    for r in rows:
        print(" | ".join(str(r[h]).ljust(colw[h]) for h in headers))

    # Сохраняем CSV
    import csv
    with open("task1_2_results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=headers)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print("\nСохранено: task1_2_results.csv")

    # (Необязательно) быстрый бар-чарт “средняя связность после отказа”
    try:
        import matplotlib.pyplot as plt
        labels = [r["Topology"] for r in rows]
        vals = [r["StayConnected_avg_%"] for r in rows]
        plt.figure()
        plt.bar(labels, vals)
        plt.title("Доля связных случаев после единичного отказа (узел/ребро), %")
        plt.ylabel("% связных")
        plt.tight_layout()
        plt.savefig("task1_2_bar.png", dpi=160)
        print("Сохранено: task1_2_bar.png")
    except Exception as ex:
        print("График не построен (matplotlib не установлен?):", ex)

if __name__ == "__main__":
    main()
