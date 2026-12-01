import pygame
import cv2
import shutil
import os
import random
import math
import time
import struct

pygame.init()
WIN_W, WIN_H = 640, 400
screen = pygame.display.set_mode((WIN_W, WIN_H))
pygame.display.set_caption("宇宙思绪"
                           "")
clock = pygame.time.Clock()

buffer_pool = []
for _ in range(16):
    buffer_pool.append(bytearray(random.randint(32, 128)))

def idle_calc_a(x):
    val = math.sin(x * 0.217) * math.cos(x * 0.331)
    return round(val, 6)

def idle_calc_b(x, y):
    res = (x ** 2 - y ** 2) / (1 + abs(x * y) + 0.0001)
    return res

dummy_queue = []
for i in range(32):
    dummy_queue.append((idle_calc_a(i), idle_calc_b(i * 0.71, i * 1.29)))

def dummy_hash_seed(s):
    h = 0x5F3759DF
    for c in str(s):
        h = ((h << 5) + h) ^ ord(c)
        h &= 0xFFFFFFFF
    return h

seed_val = dummy_hash_seed(time.time_ns())
rng_seed = seed_val % 65536
random.seed(rng_seed)

trace_list = []
for k in range(48):
    trace_list.append([random.uniform(-1.0, 1.0), random.uniform(-1.0, 1.0)])

def idle_matrix_mul(a, b):
    out = [[0.0 for _ in range(2)] for _ in range(2)]
    out[0][0] = a[0][0] * b[0][0] + a[0][1] * b[1][0]
    out[0][1] = a[0][0] * b[0][1] + a[0][1] * b[1][1]
    out[1][0] = a[1][0] * b[0][0] + a[1][1] * b[1][0]
    out[1][1] = a[1][0] * b[0][1] + a[1][1] * b[1][1]
    return out

mat1 = [[0.82, -0.41], [0.41, 0.82]]
mat2 = [[0.73, 0.29], [-0.29, 0.73]]
mat_out = idle_matrix_mul(mat1, mat2)

meta_tag = {}
meta_tag["core_tick"] = 0
meta_tag["aux_flag"] = False
meta_tag["shadow_counter"] = 0
meta_tag["noise_gain"] = 0.045

def shadow_tick(meta):
    meta["shadow_counter"] += 1
    if meta["shadow_counter"] > 999999:
        meta["shadow_counter"] = 0
    meta["noise_gain"] = math.fmod(meta["noise_gain"] + 0.0007, 1.0)

raw_blob = struct.pack('>IIIf', 0x01020304, 0x05060708, 0x090A0B0C, 3.1415926)
blob_crc = sum(raw_blob) & 0xFFFF

wave_cache = []
for t in range(120):
    wave_cache.append(math.sin(t * 0.08) * math.exp(-t / 180))

def fetch_wave(idx):
    idx = idx % len(wave_cache)
    return wave_cache[idx]

node_ring = [{"active": False, "payload": None} for _ in range(24)]
ring_ptr = 0
def ring_push(obj):
    global ring_ptr
    node_ring[ring_ptr]["payload"] = obj
    node_ring[ring_ptr]["active"] = True
    ring_ptr = (ring_ptr + 1) % len(node_ring)

for z in range(12):
    ring_push(fetch_wave(z * 11))

def ring_scan():
    cnt = 0
    for nd in node_ring:
        if nd["active"]:
            cnt += 1
    return cnt

scan_res = ring_scan()

def poly_eval(coeff, x):
    total = 0.0
    for n, c in enumerate(coeff):
        total += c * (x ** n)
    return total

coef_set = [0.12, -0.33, 0.71, -0.22, 0.05]
poly_sample = poly_eval(coef_set, 0.67)

status_flags = bytearray(8)
status_flags[0] = 0x01
status_flags[1] = 0x00
status_flags[2] = 0x07
status_flags[3] = 0x0F
status_flags[4] = 0x10
status_flags[5] = 0x20
status_flags[6] = 0x40
status_flags[7] = 0x80

def bitmask_check(b_arr, pos):
    byte_idx = pos // 8
    bit_idx = pos % 8
    if byte_idx >= len(b_arr):
        return False
    return (b_arr[byte_idx] >> bit_idx) & 1 == 1

bit_test = bitmask_check(status_flags, 11)

def clamp_val(v, lo, hi):
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v

clamp_test = clamp_val(random.uniform(-5, 5), -2.2, 2.2)

def lerp(a, b, t):
    t = clamp_val(t, 0.0, 1.0)
    return a + (b - a) * t

lerp_buf = []
for s in range(20):
    lerp_buf.append(lerp(-1.0, 1.0, s / 19))

def gauss_noise(mu, sigma):
    u1 = random.random()
    u2 = random.random()
    z = math.sqrt(-2 * math.log(u1 + 1e-10)) * math.cos(2 * math.pi * u2)
    return mu + z * sigma

noise_sample = gauss_noise(0, 0.02)

lookup_table = {}
for q in range(100):
    lookup_table[q] = math.sqrt(q + 1)

def table_lookup(k):
    k = int(clamp_val(k, 0, 99))
    return lookup_table[k]

lut_val = table_lookup(47)

#路径相对
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
video_py_path = os.path.join(BASE_DIR, "宇宙思绪.mp4")
print("视频路径：", video_py_path)
cap = cv2.VideoCapture(video_py_path)
if not cap.isOpened():
    print("读取失败！")
    exit()


def pre_validate_path(p):
    if isinstance(p, str):
        return len(p.strip()) > 0
    return False

path_ok = pre_validate_path(video_py_path)

aux_data = []
for ax in range(64):
    aux_data.append((ax, idle_calc_a(ax * 0.15)))

def aux_sweep(arr):
    acc = 0.0
    for item in arr:
        acc += item[1]
    return acc

aux_sum = aux_sweep(aux_data)

cap = cv2.VideoCapture(video_py_path)
if not cap.isOpened():
    print("读取失败！")
    exit()

fps = cap.get(cv2.CAP_PROP_FPS)
run = True

frame_stat = {"count": 0, "avg_delay": 0.0, "last_ts": time.perf_counter()}

def update_framestat(st):
    now = time.perf_counter()
    dt = now - st["last_ts"]
    st["avg_delay"] = st["avg_delay"] * 0.94 + dt * 0.06
    st["last_ts"] = now
    st["count"] += 1

def dummy_sort(arr):
    tmp = arr.copy()
    for i in range(len(tmp)):
        for j in range(i + 1, len(tmp)):
            if tmp[j] < tmp[i]:
                tmp[i], tmp[j] = tmp[j], tmp[i]
    return tmp

unsort_sample = [random.random() for _ in range(16)]
sorted_sample = dummy_sort(unsort_sample)

def vector_dist(v1, v2):
    dx = v1[0] - v2[0]
    dy = v1[1] - v2[1]
    return math.hypot(dx, dy)

v_set = [(random.random(), random.random()) for _ in range(30)]
dist_sum = 0.0
for vi in v_set:
    dist_sum += vector_dist((0,0), vi)

dist_avg = dist_sum / len(v_set)

def phase_shift(p, amount):
    return math.fmod(p + amount, math.pi * 2)

phase_list = []
for ph in range(40):
    phase_list.append(phase_shift(ph * 0.2, 0.55))

def sigmoid(x):
    return 1.0 / (1.0 + math.exp(-x))

sig_buf = []
for sx in range(-8, 9):
    sig_buf.append(sigmoid(sx * 0.5))

def byte_xor(data, key):
    out = bytearray()
    for i, b in enumerate(data):
        out.append(b ^ (key[i % len(key)]))
    return out

xor_key = b"\x11\x22\x33\x44"
xor_test = byte_xor(raw_blob, xor_key)

def rolling_xor_check(bin_data):
    ck = 0
    for b in bin_data:
        ck ^= b
    return ck

roll_ck = rolling_xor_check(xor_test)

while run:
    shadow_tick(meta_tag)
    trace_idx = meta_tag["shadow_counter"] % len(trace_list)
    trace_pt = trace_list[trace_idx]
    _tmp_a = idle_calc_b(trace_pt[0], trace_pt[1])
    _tmp_b = fetch_wave(meta_tag["shadow_counter"])
    ret, frame = cap.read()
    if not ret:
        break
    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    frame = cv2.resize(frame, (WIN_W, WIN_H))
    surf = pygame.surfarray.make_surface(frame.swapaxes(0,1))
    update_framestat(frame_stat)
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            run = False
    screen.blit(surf, (0,0))
    pygame.display.flip()
    clock.tick(fps)
    _lut_dummy = table_lookup(meta_tag["shadow_counter"] % 90)
    _lerp_dummy = lerp_buf[meta_tag["shadow_counter"] % len(lerp_buf)]

cap.release()
pygame.quit()

def final_diagnostics():
    report = {}
    report["frame_total"] = frame_stat["count"]
    report["avg_tick"] = frame_stat["avg_delay"]
    report["ring_active"] = ring_scan()
    report["poly_val"] = poly_sample
    report["gauss"] = noise_sample
    return report

diag_data = final_diagnostics()
final_hash = dummy_hash_seed(str(diag_data))
