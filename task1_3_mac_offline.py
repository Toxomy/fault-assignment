# task1_3_mac_offline.py
# Офлайн-демо рероута без Mininet/OVS: работает на macOS.
# Моделируем: пинги, падение линка, задержку контроллера, установку флоу, потери.

import time
import math
import networkx as nx

# --- Топология: треугольник s1-s2-s3, h1 у s1, h2 у s3 ---
G = nx.Graph()
G.add_nodes_from(["s1","s2","s3"])
G.add_edge("s1","s2", weight=1.0)
G.add_edge("s2","s3", weight=1.0)
G.add_edge("s1","s3", weight=1.0)  # прямой короткий путь

HOST_AT = {"h1":"s1", "h2":"s3"}

# --- Параметры симуляции ---
ping_interval = 0.1          # 100 ms между пингами
sim_time = 5.0               # всего 5 секунд
fail_time = 2.0              # в 2.0 секунды "падает" линк s1-s3
controller_delay = 0.25      # 250 ms контроллер "думает"
install_time = 0.15          # 150 ms "ставим флоу"
blackout = controller_delay + install_time  # окно, когда трафик теряется

# --- Вспомогательные функции ---
def shortest_switch_path(graph, src_host, dst_host):
    s_src = HOST_AT[src_host]
    s_dst = HOST_AT[dst_host]
    return nx.shortest_path(graph, s_src, s_dst, weight="weight")

def path_str(sw_path):
    return " → ".join(sw_path)

# --- Начальный путь (до отказа) ---
path_before = shortest_switch_path(G, "h1", "h2")
print(f"[t=0.00] Начальный путь h1→h2 по свитчам: {path_str(path_before)}")

# --- Симуляция по тикам (дискретно, кратно ping_interval) ---
t = 0.0
lost = 0
sent = 0
path_after = None
reroute_started = False
reroute_done_at = None
fail_happened = False

while t <= sim_time + 1e-9:
    # На каждом шаге отправляем один "пинг"
    sent += 1

    # Событие отказа
    if (not fail_happened) and t >= fail_time - 1e-9:
        fail_happened = True
        # удаляем ребро s1-s3
        if G.has_edge("s1","s3"):
            G.remove_edge("s1","s3")
            print(f"[t={t:.2f}] Событие: линк s1–s3 DOWN")
            reroute_started = True
            reroute_done_at = t + blackout

    # Доступность канала на этом такте
    if not fail_happened:
        # до отказа — трафик проходит
        passed = True
        cur_path = path_before
    else:
        # после отказа, пока длится blackout, пакеты теряются
        if t < reroute_done_at:
            passed = False
            cur_path = None
        else:
            # blackout прошёл — используем новый кратчайший путь
            if path_after is None:
                # посчитать новый путь (через s2)
                path_after = shortest_switch_path(G, "h1", "h2")
                print(f"[t={t:.2f}] Рерут завершён. Новый путь: {path_str(path_after)}")
            passed = True
            cur_path = path_after

    if passed:
        if cur_path is path_before:
            # до отказа
            pass
        else:
            # после отказа
            pass
    else:
        lost += 1

    # двигаем время
    t = round(t + ping_interval, 10)

# Итоги
delivered = sent - lost
loss_pct = 100.0 * lost / sent
print("\n=== ИТОГИ СИМУЛЯЦИИ ===")
print(f"Отправлено пакетов: {sent}")
print(f"Доставлено пакетов: {delivered}")
print(f"Потеряно пакетов:   {lost}  ({loss_pct:.1f}%)")
print(f"Путь до отказа:      {path_str(path_before)}")
print(f"Путь после отказа:   {path_str(path_after) if path_after else '—'}")
print(f"Окно конвергенции (blackout): ~{blackout*1000:.0f} мс "
      f"(controller={controller_delay*1000:.0f}ms + install={install_time*1000:.0f}ms)")

# Подсказка: варьируй controller_delay/install_time и смотри, как растут потери.
