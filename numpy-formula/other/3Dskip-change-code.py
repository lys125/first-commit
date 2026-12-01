# -*- coding: utf-8 -*-
"""
3D 粉色粒子爱心 · 表白动画（实时窗口预览版）
================================================
纯粹用 Python 在窗口里实时跑：numpy 算粒子轨迹 + moderngl(OpenGL 3.3) 画 26000 个加色粒子，
60fps 播完整条表白时间轴，不渲染视频、不等进度条。

直接按 F5（或命令行 python 本文件名）即可打开窗口。

操作:
    空格          暂停 / 继续
    R             从头重播
    F             复位视角
    S             截图（保存到脚本目录 shot_*.png）
    H             显示 / 隐藏左下角信息
    鼠标左键拖动   转视角
    滚轮          拉近 / 推远
    ESC 或 Q      退出

常用命令行参数:
    --time 49.7     从第 49.7 秒开始（结束彩色爱心）
    --shot a.png    离屏渲染一张静帧，配合 --time 用
    --stills DIR    一次导出多张静帧: --times 1,9,18,27.6,34,47,50,56.5,63
    --width 1200 --height 1000
    --gain 0.50 --expo 1.05 --thresh 0.75 --sat 1.35 --pt 3.4 --amb 0.50   画面调参
    --hud 0         不显示左下角信息

依赖: pip install numpy moderngl glfw pillow
"""
import argparse
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    import cv2          # 只用到距离变换（给文字做厚度剖面），没装也能跑
except Exception:
    cv2 = None

HERE = os.path.dirname(os.path.abspath(__file__))


def _first_file(cands):
    for p in cands:
        if p and os.path.isfile(p):
            return p
    return cands[-1]


_FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
FONT_CN = _first_file([os.path.join(_FONT_DIR, n) for n in
                       ("msyhbd.ttc", "msyh.ttc", "simhei.ttf", "Deng.ttf")])
FONT_EN = _first_file([os.path.join(_FONT_DIR, n) for n in
                       ("arialbd.ttf", "ariblk.ttf", "segoeuib.ttf")] + [FONT_CN])

# ============================== 全局配置 ==============================
HERE = os.path.dirname(os.path.abspath(__file__))

W, H = 1000, 1000        # 离线版的设计尺寸，实时版只作为比例参考
FPS = 60
N = 26000                # 粒子总数（GPU 实时渲染，可以比离线版多得多）
SEED = 20240214
END_T = 76.0


LOVE_TXT = "I LOVE YOU"
SHUI_TXT = "水炒冰"
FOREVER_TXT = "forever"      # 原话写作 "foreveor"，这里按 "forever" 生成，改这一行即可

SC = 300.0               # z=0 处每世界单位对应的像素
CAM = 3.6                # 相机距离（世界单位）
HEART_S = 1.02           # 主爱心缩放
CODA_S = 0.700           # 结尾彩色爱心缩放
CODA_Y = 0.76            # 结尾彩色爱心高度
TEXT_W = 2.42            # 主文字世界宽度
CODA_TEXT_W = 1.86       # 结尾小字世界宽度
CODA_TEXT_Y = -0.94
N_TEXT = 7800            # 结尾从爱心里分出去写字的粒子数
N_AMB = 4200             # 飘落环境粒子数
HEART_GAIN = 1.62        # 爱心阶段的整体提亮系数（文字阶段不跟着变亮）
AMB_SPAN = 4.60          # 飘落粒子循环的高度范围（世界单位）

BLOOM = 1.45             # 辉光强度
SAT = 1.32               # 色调映射后的饱和度补偿
EXPO = 0.26              # 单颗粒子的曝光基准

# 时间轴
PHASES = [
    # kind      t0      t1     target
    ("idle",    0.00,  2.20,  None),
    ("gather",  2.20,  8.20,  "heart"),
    ("hold",    8.20, 12.10,  "heart"),
    ("burst",  12.10, 12.60,  None),
    ("gather", 12.60, 18.30,  "love"),
    ("hold",   18.30, 19.70,  "love"),
    ("burst",  19.70, 20.20,  None),
    ("gather", 20.20, 25.95,  "heart"),
    ("hold",   25.95, 27.51,  "heart"),
    ("burst",  27.51, 28.01,  None),
    ("gather", 28.01, 33.50,  "shui"),
    ("hold",   33.50, 34.80,  "shui"),
    ("burst",  34.80, 35.30,  None),
    ("gather", 35.30, 41.00,  "heart"),
    ("hold",   41.00, 42.00,  "heart"),
    ("gather", 42.00, 47.90,  "forever"),
    ("hold",   47.90, 49.20,  "forever"),
    ("burst",  49.20, 49.70,  None),
    ("gather", 49.70, 55.90,  "heartcoda"),
]
CODA_T0 = 55.90

# 心跳窗口: (起始, 周期, 次数, 幅度)
BEATS = [(8.20, 0.78, 5, 0.150), (25.95, 0.78, 2, 0.150), (41.00, 1.00, 1, 0.155)]
CODA_BEAT = (55.90, 2.60, 0.078)

# 结尾文字时间轴
T_PEEL = (56.70, 60.40)      # 从左到右聚集成第一句
T_SWAP1 = (61.80, 65.20)     # 第一句 -> 第二句
T_SWAP2 = (66.60, 70.00)     # 第二句 -> 第三句

# 配色模式时间轴
MODES = [(0.00, "pink"), (12.10, "love"), (19.70, "pink"), (27.51, "ice"),
         (34.80, "pink"), (42.00, "gold"), (49.20, "rainbow")]

# ============================== 资源 ==============================
G = {}


def heart_f(p):
    """Taubin 心形隐式函数，p: (n,3) 的 (x,y,z)，内部 f<0。"""
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    return (x * x + 2.25 * y * y + z * z - 1.0) ** 3 - x * x * z ** 3 - 0.1125 * y * y * z ** 3


def heart_cloud(n, rng):
    """沿随机射线二分求心形曲面根 -> 真实 3D 心形点云（x=宽, y=厚, z=高）。"""
    d = rng.normal(size=(n, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    lo = np.zeros(n)
    hi = np.full(n, 2.0)
    for _ in range(46):
        mid = 0.5 * (lo + hi)
        f = heart_f(d * mid[:, None])
        inside = f < 0.0
        lo = np.where(inside, mid, lo)
        hi = np.where(inside, hi, mid)
    r = 0.5 * (lo + hi)

    shell = rng.random(n) < 0.72
    u = rng.random(n)
    rr = np.where(shell, r * (0.935 + 0.065 * u), r * np.power(u, 0.58))
    p = d * rr[:, None]

    # 换成上方向 = z，深度 = y
    out = np.empty((n, 3), np.float32)
    out[:, 0] = p[:, 0]
    out[:, 1] = p[:, 2]
    out[:, 2] = p[:, 1]

    # 顶部中央加深 V 形凹口，让心形更标准
    gz = np.clip((out[:, 2] - 0.22) / 0.45, 0.0, 1.0)
    gz = gz * gz * (3.0 - 2.0 * gz)
    out[:, 2] -= (0.34 * np.exp(-(out[:, 0] / 0.30) ** 2) * gz)

    yc = 0.5 * (np.percentile(out[:, 1], 0.5) + np.percentile(out[:, 1], 99.5))
    out[:, 1] -= yc
    ext = max(np.percentile(np.abs(out[:, 0]), 99.7), np.percentile(np.abs(out[:, 1]), 99.7))
    out /= ext
    return out


def render_text_mask(text, font_path, font_size, tracking_ratio):
    font = ImageFont.truetype(font_path, font_size)
    tracking = font_size * tracking_ratio
    asc, desc = font.getmetrics()
    widths = [font.getlength(ch) for ch in text]
    total = float(sum(widths) + tracking * max(0, len(text) - 1))
    w_img = int(math.ceil(total)) + font_size * 2
    h_img = int(asc + desc) + font_size * 2
    img = Image.new("L", (w_img, h_img), 0)
    draw = ImageDraw.Draw(img)
    x = float(font_size)
    y = float(font_size + asc)
    for ch, wd in zip(text, widths):
        draw.text((x, y), ch, font=font, fill=255, anchor="ls")
        x += wd + tracking
    return np.asarray(img)


def text_cloud(text, font_path, n, width_world, ycenter, rng,
               tracking=0.10, thickness=0.085, font_size=300):
    """把文字变成带厚度的 3D 点云（厚度由距离变换决定，边缘圆角）。"""
    mask = render_text_mask(text, font_path, font_size, tracking)
    ys, xs = np.nonzero(mask > 110)
    x0, x1 = xs.min(), xs.max()
    y0, y1 = ys.min(), ys.max()
    wpx = float(max(x1 - x0, 1))
    dt = cv2.distanceTransform((mask > 110).astype(np.uint8), cv2.DIST_L2, 5)

    take = rng.choice(len(xs), size=n, replace=(len(xs) < n))
    px = xs[take].astype(np.float32) + rng.uniform(-0.5, 0.5, n).astype(np.float32)
    py = ys[take].astype(np.float32) + rng.uniform(-0.5, 0.5, n).astype(np.float32)

    nx = (px - (x0 + x1) * 0.5) / wpx
    ny = ((y0 + y1) * 0.5 - py) / wpx
    X = nx * width_world
    Y = ny * width_world

    dvals = dt[np.clip(py.astype(np.int32), 0, dt.shape[0] - 1),
               np.clip(px.astype(np.int32), 0, dt.shape[1] - 1)]
    prof = np.sqrt(np.clip(dvals / max(1.0, 0.30 * font_size), 0.0, 1.0))
    sign = np.where(rng.random(n) < 0.5, -1.0, 1.0)
    Z = (sign * prof * thickness * rng.uniform(0.55, 1.0, n)).astype(np.float32)

    p = np.empty((n, 3), np.float32)
    p[:, 0] = X
    p[:, 1] = Y + ycenter
    p[:, 2] = Z
    return p


def scattered_base(n, rng):
    d = rng.normal(size=(n, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    r = 0.55 + 1.05 * np.power(rng.random(n), 0.7)
    d[:, 2] *= 0.75
    p = d * r[:, None]
    return p.astype(np.float32)

# ============================== 资源构建 ==============================
def build_assets():
    rng = np.random.default_rng(SEED)
    G["heart"] = heart_cloud(N, rng)
    G["scat"] = scattered_base(N, rng)

    G["love"] = text_cloud(LOVE_TXT, FONT_EN, N, TEXT_W, 0.0, rng, tracking=0.13)
    G["shui"] = text_cloud(SHUI_TXT, FONT_CN, N, TEXT_W, 0.0, rng, tracking=0.10,
                           thickness=0.10)
    G["forever"] = text_cloud(FOREVER_TXT, FONT_EN, N, TEXT_W, 0.0, rng, tracking=0.08)

    rng2 = np.random.default_rng(SEED + 7)
    G["love_c"] = text_cloud(LOVE_TXT, FONT_EN, N_TEXT, CODA_TEXT_W, CODA_TEXT_Y,
                             rng2, tracking=0.13, thickness=0.055)
    G["shui_c"] = text_cloud(SHUI_TXT, FONT_CN, N_TEXT, CODA_TEXT_W, CODA_TEXT_Y,
                             rng2, tracking=0.10, thickness=0.060)
    G["forever_c"] = text_cloud(FOREVER_TXT, FONT_EN, N_TEXT, CODA_TEXT_W, CODA_TEXT_Y,
                                rng2, tracking=0.08, thickness=0.055)

    r3 = np.random.default_rng(SEED + 21)
    G["p_bright"] = r3.uniform(0.55, 1.35, N).astype(np.float32)
    hot = r3.random(N) < 0.05
    G["p_bright"][hot] *= 1.7
    G["p_sigma"] = r3.uniform(0.72, 1.28, N).astype(np.float32)
    G["p_delay"] = r3.random(N).astype(np.float32)
    G["p_sign"] = np.where(r3.random(N) < 0.5, -1.0, 1.0).astype(np.float32)
    G["p_rnd"] = r3.random((N, 3)).astype(np.float32)
    G["p_mag"] = r3.uniform(0.55, 1.6, N).astype(np.float32)

    r4 = np.random.default_rng(SEED + 33)
    tidx = r4.choice(N, N_TEXT, replace=False)
    tidx.sort()
    G["tidx"] = tidx
    mask = np.ones(N, bool)
    mask[tidx] = False
    G["hidx"] = np.nonzero(mask)[0]

    gc = np.ones(N, np.float32)
    gc[G["hidx"]] = HEART_GAIN
    G["gain_coda"] = gc

    build_ambient()


# ============================== 渲染数据 ==============================
def build_ambient():
    """飘落的彩色环境粒子：位置/颜色/速度全部烘进静态缓冲，落体动画在顶点着色器里算。"""
    rng = np.random.default_rng(SEED + 91)
    n = N_AMB
    pos = np.empty((n, 3), np.float32)
    pos[:, 0] = rng.uniform(-2.30, 2.30, n)          # 横向上铺得比画面更宽
    pos[:, 1] = rng.uniform(0.0, AMB_SPAN, n)        # 起始高度（顶端会 wrap 到顶端）
    pos[:, 2] = rng.uniform(-1.55, 1.55, n)          # 纵深，制造前后层次

    h = rng.random(n).astype(np.float32)
    sat = rng.uniform(0.42, 0.86, n).astype(np.float32)
    val = rng.uniform(0.60, 1.00, n).astype(np.float32)
    col = hsv_to_rgb(h, sat, val)
    col *= rng.uniform(0.85, 1.15, (n, 1)).astype(np.float32)

    size = rng.uniform(0.55, 1.75, n).astype(np.float32)
    aux = rng.random(n).astype(np.float32)                       # 摆动/闪烁相位
    speed = rng.uniform(0.09, 0.36, n).astype(np.float32)        # 下落速度 世界单位/秒

    G["amb"] = np.concatenate([pos, col, size[:, None], aux[:, None],
                               speed[:, None]], axis=1).astype(np.float32)


def phase_gain(t):
    """爱心阶段整体提亮；文字阶段保持原样；结尾段按粒子归属逐颗判断。"""
    if t >= CODA_T0:
        return G["gain_coda"]
    i = phase_index(t)
    tgt = G["phases"][i]["target"]
    if tgt and str(tgt).startswith("heart"):
        return HEART_GAIN
    return 1.0


def particle_buffer(t, buf):
    """求 t 时刻每个粒子的 (位置, 颜色, 点径, 闪烁相位)，写进预分配的 buf。"""
    pos, wgt, halo_w, flash, info = frame_state(t)
    col = frame_colors(pos, t, info)
    buf[:, 0:3] = pos
    np.multiply(col, (wgt * G["p_bright"] * phase_gain(t))[:, None], out=buf[:, 3:6])
    np.copyto(buf[:, 6], G["p_sigma"])
    np.copyto(buf[:, 7], G["p_rnd"][:, 1])
    return halo_w, flash, info

# ============================== 数学小工具 ==============================
def ease_inout(x):
    return np.where(x < 0.5, 4.0 * x * x * x, 1.0 - np.power(-2.0 * x + 2.0, 3) * 0.5)


def smoothstep(x):
    return x * x * (3.0 - 2.0 * x)


def rot_y(p, ang):
    c, s = math.cos(ang), math.sin(ang)
    o = np.empty_like(p)
    o[:, 0] = p[:, 0] * c + p[:, 2] * s
    o[:, 1] = p[:, 1]
    o[:, 2] = -p[:, 0] * s + p[:, 2] * c
    return o


def hsv_to_rgb(h, s, v):
    i = np.floor(h * 6.0).astype(np.int32) % 6
    f = h * 6.0 - np.floor(h * 6.0)
    p = v * (1.0 - s)
    q = v * (1.0 - f * s)
    t = v * (1.0 - (1.0 - f) * s)
    r = np.select([i == 0, i == 1, i == 2, i == 3, i == 4, i == 5], [v, q, p, p, t, v])
    g = np.select([i == 0, i == 1, i == 2, i == 3, i == 4, i == 5], [t, v, v, q, p, p])
    b = np.select([i == 0, i == 1, i == 2, i == 3, i == 4, i == 5], [p, p, t, v, v, q])
    return np.stack([r, g, b], axis=1).astype(np.float32)


def grad(nx, stops, colors):
    nx = np.clip(nx, 0.0, 1.0)
    out = np.empty((len(nx), 3), np.float32)
    for k in range(3):
        out[:, k] = np.interp(nx, stops, colors[:, k])
    return out


# ============================== 心跳 ==============================
def pulse_at(t):
    for (t0, per, cnt, amp) in BEATS:
        if t0 <= t < t0 + cnt * per:
            p = ((t - t0) / per) % 1.0
            g = math.exp(-((p - 0.10) / 0.075) ** 2) + 0.55 * math.exp(-((p - 0.36) / 0.08) ** 2)
            return 1.0 + amp * g
    return 1.0


def coda_pulse(t):
    if t < CODA_BEAT[0]:
        return 1.0
    per, amp = CODA_BEAT[1], CODA_BEAT[2]
    p = ((t - CODA_BEAT[0]) / per) % 1.0
    g = math.exp(-((p - 0.12) / 0.10) ** 2) + 0.5 * math.exp(-((p - 0.42) / 0.11) ** 2)
    return 1.0 + amp * g


# ============================== 目标点云 ==============================
def heart_target(t, coda=False):
    if not coda:
        sc = HEART_S * pulse_at(t)
        ang = 0.40 * math.sin(0.55 * t) + 0.09 * math.sin(1.27 * t + 0.8)
        p = rot_y(G["heart"], ang)
        p *= sc
        return p
    sc = CODA_S * coda_pulse(t)
    # 只做左右摆动（±约 30°），转满一圈会变成侧面的"蛋"，失去心形轮廓
    tau = t - 49.70
    ang = 0.46 * math.sin(0.235 * tau) + 0.08 * math.sin(0.90 * tau + 1.2)
    p = rot_y(G["heart"], ang)
    p *= sc
    p[:, 1] += CODA_Y
    return p


def text_target(key, t):
    base = G[key]
    s = 1.0 + 0.012 * math.sin(1.55 * t + 0.6)
    yc = CODA_TEXT_Y if key.endswith("_c") else 0.0
    p = base.copy()
    p[:, 0] *= s
    p[:, 1] = (p[:, 1] - yc) * s + yc
    p[:, 2] += 0.012 * np.sin(1.9 * t + p[:, 0] * 1.7)
    return p


def scattered_at(t):
    p = rot_y(G["scat"], 0.085 * t + 0.25)
    p[:, 1] += 0.045 * np.sin(1.1 * p[:, 0] * 2.0 + 0.9 * t)
    return p


TARGET_CENTER = {"heart": (0.0, 0.0, 0.0), "heartcoda": (0.0, CODA_Y, 0.0),
                 "love": (0.0, 0.0, 0.0), "shui": (0.0, 0.0, 0.0),
                 "forever": (0.0, 0.0, 0.0)}


def target_at(key, t):
    if key == "heart":
        return heart_target(t, False)
    if key == "heartcoda":
        return heart_target(t, True)
    return text_target(key, t)


# ============================== 时间轴求值 ==============================
def phase_index(t):
    lo, hi = 0, len(G["phases"]) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if G["phases"][mid]["t0"] <= t:
            lo = mid
        else:
            hi = mid - 1
    return lo


def prep_phases():
    rng = np.random.default_rng(SEED + 5)
    ph = []
    for (kind, t0, t1, tgt) in PHASES:
        ph.append({"kind": kind, "t0": t0, "t1": t1, "target": tgt,
                   "dir": rng.normal(size=(N, 3)).astype(np.float32)})
    for p in ph:
        if p["dir"] is not None:
            nrm = np.linalg.norm(p["dir"], axis=1, keepdims=True) + 1e-6
            p["dir"] /= nrm
    # 预计算每段起点位置
    G["phases"] = ph
    for i in range(1, len(ph)):
        ph[i]["P0"] = eval_pos(ph[i]["t0"] + 1e-9, idx_hint=i - 1)


def eval_pos(t, idx_hint=None):
    ph = G["phases"]
    if t < ph[0]["t1"]:
        return scattered_at(t)
    i = phase_index(t) if idx_hint is None else idx_hint
    p = ph[i]
    kind, t0, t1 = p["kind"], p["t0"], p["t1"]
    u = float(np.clip((t - t0) / max(t1 - t0, 1e-6), 0.0, 1.0))

    if kind == "hold":
        return target_at(p["target"], t)

    if kind == "gather":
        P0 = p["P0"]
        T = target_at(p["target"], t)
        c = TARGET_CENTER[p["target"]]
        center = np.array(c, np.float32)
        st = 0.0
        if p["target"] in ("love", "shui", "forever"):
            st = 0.10
        up = np.clip((np.float32(u) - st * G["p_delay"]) / (1.0 - st), 0.0, 1.0)
        up = np.broadcast_to(up, (N,)).astype(np.float32)
        # 先快后慢：轮廓更早显现，末尾再精细收拢，"缓慢聚集"的观感更清晰
        e = (1.0 - np.power(1.0 - up, 2.1)).astype(np.float32)
        # 残差按 (1-e)^1.7 衰减：远处的粒子更快脱离"散云"，图形更早可辨认
        wgt_e = np.power(1.0 - e, 1.7).astype(np.float32)
        pos = P0 * wgt_e[:, None] + T * (1.0 - wgt_e)[:, None]

        swirl = 0.55 if p["target"].startswith("heart") else 0.34
        s = np.sin(np.pi * e)
        rel = pos - center
        rad = np.sqrt(rel[:, 0] ** 2 + rel[:, 2] ** 2) + 1e-6
        tang = np.stack([-rel[:, 2] / rad, np.zeros_like(rad), rel[:, 0] / rad], axis=1)
        pos += tang * (swirl * s * G["p_mag"])[:, None]
        pos[:, 2] += 0.34 * s * (G["p_rnd"][:, 0] - 0.5) * 2.0
        pos[:, 1] += 0.10 * s * (G["p_rnd"][:, 1] - 0.5) * 2.0
        return pos

    if kind == "burst":
        P0 = p["P0"]
        T = scattered_at(t)
        e = np.full(N, 1.0 - (1.0 - u) ** 2.6, np.float32)
        pos = P0 * (1.0 - e)[:, None] + T * e[:, None]
        c = np.array([0.0, 0.0, 0.0], np.float32)
        d = P0 - c
        dn = np.linalg.norm(d, axis=1, keepdims=True) + 1e-6
        imp = (0.55 * np.sin(np.pi * u) * (0.4 + G["p_mag"]))
        pos += (d / dn) * imp[:, None]
        return pos.astype(np.float32)

    return scattered_at(t)


# ============================== 配色 ==============================
def pal_pink(pos, t):
    x, y, z = pos[:, 0], pos[:, 1], pos[:, 2]
    rn = np.sqrt((x / 1.02) ** 2 + (y / 1.02) ** 2 + (z / 0.72) ** 2)
    rn = np.clip(rn, 0.0, 1.35)
    stops = np.array([0.00, 0.42, 0.72, 1.00, 1.35])
    cols = np.array([[0.62, 0.02, 0.16], [1.00, 0.05, 0.26], [1.00, 0.15, 0.38],
                     [1.00, 0.36, 0.58], [1.00, 0.66, 0.82]])
    c = grad(rn / 1.35, stops / 1.35, cols)
    c *= (0.90 + 0.22 * G["p_rnd"][:, 2])[:, None]
    sp = G["p_bright"] > 1.9
    c[sp] = np.array([1.0, 0.90, 0.95], np.float32)
    return c


def pal_rainbow(pos, t):
    x, y, z = pos[:, 0], pos[:, 1], pos[:, 2]
    # 平滑的三维色相场（不用方位角，避免左右两侧互补色叠加出一白缝）
    h = 0.30 + 0.42 * x + 0.24 * z + 0.08 * y + 0.045 * t
    h = np.mod(h, 1.0)
    s = 0.78 + 0.20 * G["p_rnd"][:, 2]
    v = 0.92 + 0.08 * G["p_rnd"][:, 0]
    c = hsv_to_rgb(h.astype(np.float32), s.astype(np.float32), v.astype(np.float32))
    c *= (0.88 + 0.24 * G["p_rnd"][:, 1])[:, None]
    return c


def pal_love(pos, t):
    nx = pos[:, 0] / TEXT_W + 0.5
    stops = np.array([0.00, 0.45, 1.00])
    cols = np.array([[1.00, 0.12, 0.40], [1.00, 0.34, 0.62], [1.00, 0.72, 0.86]])
    c = grad(nx, stops, cols)
    c *= (0.92 + 0.18 * np.sin(pos[:, 1] * 5.5 + t * 1.4))[:, None]
    sp = G["p_bright"] > 1.9
    c[sp] = np.array([1.0, 0.88, 0.93], np.float32)
    return c


def pal_ice(pos, t):
    nx = pos[:, 0] / TEXT_W + 0.5
    stops = np.array([0.00, 0.5, 1.00])
    cols = np.array([[0.10, 0.50, 1.00], [0.24, 0.78, 1.00], [0.46, 0.90, 1.00]])
    c = grad(nx, stops, cols)
    c *= (0.92 + 0.16 * np.sin(pos[:, 1] * 6.0 + t * 1.7))[:, None]
    sp = G["p_bright"] > 1.9
    c[sp] = np.array([0.72, 0.96, 1.0], np.float32)
    return c


def pal_gold(pos, t):
    nx = pos[:, 0] / TEXT_W + 0.5
    stops = np.array([0.00, 0.45, 1.00])
    cols = np.array([[1.00, 0.62, 0.22], [1.00, 0.40, 0.52], [1.00, 0.66, 0.80]])
    c = grad(nx, stops, cols)
    c *= (0.92 + 0.18 * np.sin(pos[:, 1] * 5.0 + t * 1.3))[:, None]
    sp = G["p_bright"] > 1.9
    c[sp] = np.array([1.0, 0.93, 0.84], np.float32)
    return c


def pal_ice_c(pos, t):
    nx = (pos[:, 0] - CODA_TEXT_W * 0.5) / CODA_TEXT_W + 0.5
    stops = np.array([0.00, 0.5, 1.00])
    cols = np.array([[0.10, 0.50, 1.00], [0.26, 0.80, 1.00], [0.46, 0.92, 1.00]])
    c = grad(nx, stops, cols)
    c *= (0.92 + 0.16 * np.sin(pos[:, 1] * 8.0 + t * 1.9))[:, None]
    return c


def pal_love_c(pos, t):
    nx = (pos[:, 0] - CODA_TEXT_W * 0.5) / CODA_TEXT_W + 0.5
    stops = np.array([0.00, 0.45, 1.00])
    cols = np.array([[1.00, 0.14, 0.44], [1.00, 0.36, 0.66], [1.00, 0.74, 0.88]])
    c = grad(nx, stops, cols)
    c *= (0.92 + 0.16 * np.sin(pos[:, 1] * 8.0 + t * 1.6))[:, None]
    return c


def pal_gold_c(pos, t):
    nx = (pos[:, 0] - CODA_TEXT_W * 0.5) / CODA_TEXT_W + 0.5
    stops = np.array([0.00, 0.45, 1.00])
    cols = np.array([[1.00, 0.56, 0.22], [1.00, 0.36, 0.54], [1.00, 0.70, 0.82]])
    c = grad(nx, stops, cols)
    c *= (0.92 + 0.18 * np.sin(pos[:, 1] * 7.0 + t * 1.5))[:, None]
    return c


PALETTES = {"pink": pal_pink, "rainbow": pal_rainbow, "love": pal_love,
            "ice": pal_ice, "gold": pal_gold}


def mode_at(t):
    idx = 0
    for i, (tt, m) in enumerate(MODES):
        if t >= tt:
            idx = i
    mode = MODES[idx][1]
    prev = MODES[idx - 1][1] if idx > 0 else mode
    a = 1.0 if idx == 0 else float(smoothstep(np.clip((t - MODES[idx][0]) / 0.75, 0, 1)))
    return prev, mode, a


HALO_W = {"pink": (0.95, 0.0, 0.0), "love": (0.70, 0.05, 0.0), "ice": (0.12, 0.85, 0.0),
          "gold": (0.80, 0.12, 0.0), "rainbow": (0.15, 0.0, 0.85)}


def halo_at(t, pulse):
    prev, mode, a = mode_at(t)
    w1 = np.array(HALO_W[prev], np.float32) * (1.0 - a)
    w2 = np.array(HALO_W[mode], np.float32) * a
    w = w1 + w2
    boost = 0.82 + 1.1 * max(0.0, pulse - 1.0) * 6.0
    return w * boost

# ============================== 场景求解 ==============================
def frame_state(t):
    """返回 (pos, wgt, halo_w, flash, coda_info)"""
    if t >= CODA_T0:
        return coda_state(t)

    pos = eval_pos(t)
    pulse = pulse_at(t)
    wgt = np.full(N, 1.20, np.float32)
    _ph = G["phases"][phase_index(t)] if t >= G["phases"][0]["t1"] else None
    if _ph is not None and not str(_ph["target"]).startswith("heart"):
        wgt *= 0.90
    if t < 1.3:
        wgt *= float(smoothstep(np.clip(t / 1.3, 0, 1)))
    # 聚集完成时轻微提亮
    wgt *= (1.0 + 0.16 * max(0.0, pulse - 1.0) * 5.0)
    flash = 0.0
    for (kind, t0, t1, _tg) in PHASES:
        if kind == "burst" and t0 <= t < t0 + 0.30:
            flash = max(flash, float(np.exp(-((t - t0) / 0.075) ** 2)) * 0.85)
    return pos, wgt, halo_at(t, pulse), flash, None


def coda_state(t):
    hp = heart_target(t, True)
    pulse = coda_pulse(t)
    pos = hp.copy()
    wgt = np.ones(N, np.float32)
    wgt *= (1.0 + 0.20 * max(0.0, pulse - 1.0) * 5.0)
    wgt[G["tidx"]] *= 1.45
    halo_w = halo_at(t, pulse)
    info = {"wave": np.zeros(N_TEXT, np.float32), "src": "heart", "mode": "rainbow"}

    if t < T_PEEL[0]:
        return pos, wgt, halo_w, 0.0, info

    tidx = G["tidx"]
    love_c = text_target("love_c", t)
    shui_c = text_target("shui_c", t)
    fore_c = text_target("forever_c", t)

    nx = ((love_c[:, 0] + shui_c[:, 0] + fore_c[:, 0]) / 3.0) / CODA_TEXT_W + 0.5
    thr = 0.10 + 0.76 * np.clip(nx, 0, 1) + 0.07 * G["p_delay"][tidx]
    arc = G["p_rnd"][tidx]

    if t < T_PEEL[1]:
        u = (t - T_PEEL[0]) / (T_PEEL[1] - T_PEEL[0])
        w = smoothstep(np.clip((u - thr) / 0.18, 0.0, 1.0)).astype(np.float32)
        src = hp[tidx]
        pos[tidx] = src * (1.0 - w)[:, None] + love_c * w[:, None]
        pos[tidx, 0] += 0.30 * np.sin(np.pi * w) * (arc[:, 0] - 0.5) * 2.0
        pos[tidx, 1] += 0.22 * np.sin(np.pi * w) * (arc[:, 1] - 0.5) * 2.0
        pos[tidx, 2] += 0.32 * np.sin(np.pi * w) * arc[:, 2]
        info["wave"] = w
        info["mode"] = "love"
        return pos, wgt, halo_w, 0.0, info

    def swap(t, t0, t1, a_txt, b_txt, mode_new):
        u = (t - t0) / (t1 - t0)
        w = smoothstep(np.clip((u - thr) / 0.16, 0.0, 1.0)).astype(np.float32)
        out = a_txt * (1.0 - w)[:, None] + b_txt * w[:, None]
        s = np.sin(np.pi * w)
        out[:, 0] += 0.26 * s * (arc[:, 0] - 0.5) * 2.0
        out[:, 1] += 0.30 * s * (0.25 + arc[:, 1] * 0.9)
        out[:, 2] += 0.34 * s * arc[:, 2]
        return out, w

    if t < T_SWAP1[0]:
        pos[tidx] = love_c
        info["mode"] = "love"
        return pos, wgt, halo_w, 0.0, info

    if t < T_SWAP1[1]:
        out, w = swap(t, T_SWAP1[0], T_SWAP1[1], love_c, shui_c, "shui")
        pos[tidx] = out
        info["wave"] = w
        info["from"] = "love"
        info["to"] = "shui"
        return pos, wgt, halo_w, 0.0, info

    if t < T_SWAP2[0]:
        pos[tidx] = shui_c
        info["mode"] = "shui"
        return pos, wgt, halo_w, 0.0, info

    if t < T_SWAP2[1]:
        out, w = swap(t, T_SWAP2[0], T_SWAP2[1], shui_c, fore_c, "forever")
        pos[tidx] = out
        info["wave"] = w
        info["from"] = "shui"
        info["to"] = "forever"
        return pos, wgt, halo_w, 0.0, info

    pos[tidx] = fore_c
    info["mode"] = "forever"
    return pos, wgt, halo_w, 0.0, info


def frame_colors(pos, t, coda_info):
    if coda_info is None:
        prev, mode, a = mode_at(t)
        c = PALETTES[mode](pos, t)
        if a < 0.999:
            c2 = PALETTES[prev](pos, t)
            c = c2 * (1.0 - a) + c * a
        return c

    c = pal_rainbow(pos, t)
    tidx = G["tidx"]
    info = coda_info
    if "from" in info:
        a = PALETTES_TEXT[info["from"]](pos[tidx], t)
        b = PALETTES_TEXT[info["to"]](pos[tidx], t)
        w = info["wave"][:, None]
        bl = np.clip((w - 0.35) / 0.3, 0.0, 1.0)
        c[tidx] = a * (1.0 - bl) + b * bl
    elif info.get("mode") in PALETTES_TEXT:
        c[tidx] = PALETTES_TEXT[info["mode"]](pos[tidx], t)
    return c


PALETTES_TEXT = {"love": pal_love_c, "shui": pal_ice_c, "forever": pal_gold_c}

# ============================== GPU 着色器 ==============================
VS_QUAD = """#version 330
in vec2 in_vert;
out vec2 v_uv;
void main(){
    v_uv = in_vert * 0.5 + 0.5;
    gl_Position = vec4(in_vert, 0.0, 1.0);
}
"""

VS_POINT = """#version 330
uniform mat4 u_view;
uniform mat4 u_proj;
uniform float u_px;
uniform float u_gain;
uniform float u_time;
in vec3 in_pos;
in vec3 in_col;
in float in_size;
in float in_aux;
out vec3 v_col;
void main(){
    vec4 vp = u_view * vec4(in_pos, 1.0);
    gl_Position = u_proj * vp;
    float dist = max(0.35, -vp.z);
    float tw = 0.88 + 0.30 * sin(u_time * 2.1 + in_aux * 6.2831853);
    gl_PointSize = clamp(in_size * u_px * (3.6 / dist), 1.0, 28.0);
    v_col = in_col * (u_gain * tw);
}
"""

VS_AMB = """#version 330
uniform mat4 u_view;
uniform mat4 u_proj;
uniform float u_px;
uniform float u_gain;
uniform float u_time;
uniform float u_span;
in vec3 in_pos;
in vec3 in_col;
in float in_size;
in float in_aux;
in float in_speed;
out vec3 v_col;
void main(){
    float y = mod(in_pos.y - u_time * in_speed, u_span) - u_span * 0.5;
    float x = in_pos.x + 0.22 * sin(u_time * 0.55 + in_aux * 6.2831853);
    float z = in_pos.z + 0.11 * cos(u_time * 0.41 + in_aux * 4.7123889);
    vec4 vp = u_view * vec4(x, y, z, 1.0);
    gl_Position = u_proj * vp;
    float dist = max(0.35, -vp.z);
    float edge = smoothstep(u_span * 0.5, u_span * 0.5 - 0.60, abs(y));
    float tw = 0.58 + 0.42 * sin(u_time * 1.7 + in_aux * 12.5663706);
    gl_PointSize = clamp(in_size * u_px * (3.6 / dist), 1.0, 16.0);
    v_col = in_col * (u_gain * edge * tw);
}
"""

FS_POINT = """#version 330
in vec3 v_col;
out vec4 f_color;
void main(){
    vec2 q = gl_PointCoord * 2.0 - 1.0;
    float r2 = dot(q, q);
    if (r2 > 1.0) discard;
    float a = exp(-r2 * 7.0) + 0.30 * exp(-r2 * 1.6);
    f_color = vec4(v_col * a, 1.0);
}
"""

FS_BG = """#version 330
uniform vec2 u_res;
uniform float u_time;
uniform vec3 u_halo;
in vec2 v_uv;
out vec4 f_color;

float hash21(vec2 p){
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

void main(){
    vec2 p = (v_uv - 0.5) * vec2(u_res.x / u_res.y, 1.0);
    float d = length(p);

    vec3 c = mix(vec3(0.0085, 0.0016, 0.0075), vec3(0.0010, 0.0003, 0.0022),
                 smoothstep(0.10, 1.05, d));

    float g1 = exp(-dot(p, p) * 7.0);
    c += vec3(0.95, 0.10, 0.38) * (0.0125 * g1 + 0.022 * u_halo.r * g1);

    vec2 q = p - vec2(-0.36, 0.28);
    c += vec3(0.30, 0.08, 0.62) * 0.011 * exp(-dot(q, q) * 9.0);

    vec2 r = p - vec2(0.32, -0.36);
    c += vec3(0.10, 0.35, 0.78) * (0.007 + 0.026 * u_halo.b) * exp(-dot(r, r) * 8.0);

    vec2 s = p - vec2(0.40, 0.30);
    c += vec3(1.00, 0.55, 0.18) * 0.010 * u_halo.g * exp(-dot(s, s) * 9.0);

    vec2 gp = v_uv * vec2(u_res.x / u_res.y, 1.0) * 110.0;
    vec2 id = floor(gp);
    vec2 f = fract(gp) - 0.5;
    float h = hash21(id);
    float tw = 0.55 + 0.45 * sin(u_time * (1.0 + h * 7.0) + h * 40.0);
    c += vec3(0.72, 0.80, 1.00) * exp(-dot(f, f) * 52.0) * 0.30 * tw
         * smoothstep(0.982, 0.996, h);

    c *= 1.0 - 0.55 * smoothstep(0.30, 0.98, d);
    f_color = vec4(c, 1.0);
}
"""

FS_BRIGHT = """#version 330
uniform sampler2D u_src;
uniform float u_thresh;
in vec2 v_uv;
out vec4 f_color;
void main(){
    vec3 c = texture(u_src, v_uv).rgb;
    float l = max(max(c.r, c.g), c.b);
    c *= max(0.0, l - u_thresh) / max(l, 1e-4);
    f_color = vec4(c, 1.0);
}
"""

FS_COPY = """#version 330
uniform sampler2D u_src;
in vec2 v_uv;
out vec4 f_color;
void main(){
    f_color = vec4(texture(u_src, v_uv).rgb, 1.0);
}
"""

FS_BLUR = """#version 330
uniform sampler2D u_src;
uniform vec2 u_dir;
in vec2 v_uv;
out vec4 f_color;
void main(){
    vec3 c = texture(u_src, v_uv).rgb * 0.2270270;
    c += (texture(u_src, v_uv + u_dir * 1.3846).rgb
        + texture(u_src, v_uv - u_dir * 1.3846).rgb) * 0.3162162;
    c += (texture(u_src, v_uv + u_dir * 3.2308).rgb
        + texture(u_src, v_uv - u_dir * 3.2308).rgb) * 0.0702702;
    f_color = vec4(c, 1.0);
}
"""

FS_COMPOSITE = """#version 330
uniform sampler2D u_scene;
uniform sampler2D u_b1;
uniform sampler2D u_b2;
uniform sampler2D u_b3;
uniform sampler2D u_b4;
uniform vec2 u_res;
uniform float u_expo;
uniform float u_sat;
uniform float u_flash;
uniform float u_time;
in vec2 v_uv;
out vec4 f_color;

vec3 aces(vec3 x){
    return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}
float hash21(vec2 p){
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

void main(){
    vec2 dv = v_uv - 0.5;
    float r2 = dot(dv, dv);
    vec2 off = dv * r2 * 0.0035;

    vec3 scene;
    scene.r = texture(u_scene, v_uv + off).r;
    scene.g = texture(u_scene, v_uv).g;
    scene.b = texture(u_scene, v_uv - off).b;

    vec3 bl = texture(u_b1, v_uv).rgb * 0.80
            + texture(u_b2, v_uv).rgb * 0.56
            + texture(u_b3, v_uv).rgb * 0.34
            + texture(u_b4, v_uv).rgb * 0.30;

    vec3 c = aces((scene + bl) * u_expo);
    c = mix(vec3(dot(c, vec3(0.299, 0.587, 0.114))), c, u_sat);
    c = mix(c, vec3(1.0, 0.93, 0.97), clamp(u_flash, 0.0, 1.0) * 0.42);
    c *= 1.0 - 0.34 * smoothstep(0.30, 0.95, r2 * 1.8);
    c = pow(max(c, 0.0), vec3(1.0 / 2.2));
    c += vec3(hash21(v_uv * u_res + u_time) - 0.5) * 0.006;
    f_color = vec4(c, 1.0);
}
"""

VS_HUD = """#version 330
in vec2 in_vert;
in vec2 in_uv;
uniform vec2 u_scale;
uniform vec2 u_offset;
out vec2 v_uv;
void main(){
    v_uv = in_uv;
    gl_Position = vec4(in_vert * u_scale + u_offset, 0.0, 1.0);
}
"""

FS_HUD = """#version 330
uniform sampler2D u_tex;
uniform float u_alpha;
in vec2 v_uv;
out vec4 f_color;
void main(){
    vec4 c = texture(u_tex, v_uv);
    f_color = vec4(c.rgb, c.a * u_alpha);
}
"""


# ============================== 相机矩阵 ==============================
def _look_at(eye, target, up):
    eye = np.array(eye, np.float64)
    target = np.array(target, np.float64)
    up = np.array(up, np.float64)
    f = target - eye
    f /= np.linalg.norm(f)
    s = np.cross(f, up)
    s /= np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.eye(4, dtype=np.float64)
    m[0, :3] = s
    m[1, :3] = u
    m[2, :3] = -f
    m[0, 3] = -s.dot(eye)
    m[1, 3] = -u.dot(eye)
    m[2, 3] = f.dot(eye)
    return m.astype(np.float32)


def _perspective(fovy, aspect, near=0.1, far=120.0):
    t = 1.0 / math.tan(fovy * 0.5)
    m = np.zeros((4, 4), np.float32)
    m[0, 0] = t / max(aspect, 1e-4)
    m[1, 1] = t
    m[2, 2] = (far + near) / (near - far)
    m[2, 3] = 2.0 * far * near / (near - far)
    m[3, 2] = -1.0
    return m


def _mat_bytes(m):
    return np.ascontiguousarray(m.T).astype(np.float32).tobytes()


BASE_FOVY = 2.0 * math.atan((H * 0.5 / SC) / CAM)


def phase_label(t):
    if t >= CODA_T0:
        if t < T_PEEL[0]:
            return "彩色爱心 · 心跳中"
        if t < T_PEEL[1]:
            return "粒子从左到右写出 I LOVE YOU"
        if t < T_SWAP1[0]:
            return "I LOVE YOU"
        if t < T_SWAP1[1]:
            return "I LOVE YOU 从右消失 → 水炒冰"
        if t < T_SWAP2[0]:
            return "水炒冰"
        if t < T_SWAP2[1]:
            return "水炒冰 从右消失 → forever"
        return "forever · 彩色爱心持续跳动"
    for (kind, t0, t1, tgt) in PHASES:
        if t0 <= t < t1:
            if kind == "idle":
                return "粒子随机散落"
            if kind == "burst":
                return "瞬间炸散"
            if kind == "gather":
                return "缓慢聚集 → " + {"heart": "3D 爱心", "love": "I LOVE YOU",
                                        "shui": "水炒冰", "forever": "forever",
                                        "heartcoda": "彩色爱心"}.get(tgt, tgt)
            if kind == "hold":
                if tgt and tgt.startswith("heart"):
                    return "爱心成形 · 跳动"
                return {"love": "I LOVE YOU", "shui": "水炒冰",
                        "forever": "forever"}.get(tgt, str(tgt))
    return "结束"


# ============================== 实时窗口 ==============================
class HeartApp:
    def __init__(self, args):
        import glfw
        import moderngl
        self.glfw = glfw
        self.mgl = moderngl
        self.args = args
        self.W = max(320, int(args.width))
        self.H = max(320, int(args.height))
        self.t = float(args.time)
        self.paused = False
        self.hud_on = bool(args.hud)
        self.az = 0.0
        self.el = 0.0
        self.dist = float(CAM)
        self.drag = False
        self.mx = 0.0
        self.my = 0.0
        self.fps = 0.0
        self.hud_stamp = -1.0
        self.hud_frames = 0

        t0 = time.perf_counter()
        print("[..] 构建点云: 爱心 / 文字 / 散云   N = %d" % N)
        build_assets()
        prep_phases()
        print("[OK] 点云与时间轴就绪  (%.2fs)" % (time.perf_counter() - t0))

        if not glfw.init():
            raise RuntimeError("glfw 初始化失败")
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        glfw.window_hint(glfw.OPENGL_FORWARD_COMPAT, glfw.TRUE)
        glfw.window_hint(glfw.SAMPLES, 0)
        if (args.shot or args.stills) and not args.visible:
            glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        self.win = glfw.create_window(self.W, self.H, "3D 粉色粒子爱心 - 表白动画 (实时版)", None, None)
        if not self.win:
            glfw.terminate()
            raise RuntimeError("无法创建窗口: 需要 OpenGL 3.3 支持")
        glfw.make_context_current(self.win)
        glfw.swap_interval(1)
        print("[OK] OpenGL 上下文已创建")
        self.ctx = moderngl.create_context()
        self.gl = self.ctx
        self.ctx.enable(self.mgl.PROGRAM_POINT_SIZE)

        self._setup_scene()
        self._setup_post()
        self._setup_hud()
        self._install_events()

    # ---------- 初始化 ----------
    def _quad_vao(self, prog, uv=False):
        if uv:
            verts = np.array([-1, -1, 1, -1, -1, 1, 1, 1], np.float32)
            uvs = np.array([0, 0, 1, 0, 0, 1, 1, 1], np.float32)
            vbo_v = self.ctx.buffer(verts.tobytes())
            vbo_t = self.ctx.buffer(uvs.tobytes())
            return self.ctx.vertex_array(prog, [(vbo_v, "2f", "in_vert"), (vbo_t, "2f", "in_uv")])
        verts = np.array([-1, -1, 3, -1, -1, 3], np.float32)
        return self.ctx.vertex_array(prog, [(self.ctx.buffer(verts.tobytes()), "2f", "in_vert")])

    def _setup_scene(self):
        self.prog_point = self.ctx.program(vertex_shader=VS_POINT, fragment_shader=FS_POINT)
        self.prog_bg = self.ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_BG)
        self.vao_bg = self._quad_vao(self.prog_bg)

        self.pbuf = np.zeros((N, 8), np.float32)
        self.vbo = self.ctx.buffer(reserve=self.pbuf.nbytes, dynamic=True)
        self.vao_point = self.ctx.vertex_array(
            self.prog_point,
            [(self.vbo, "3f 3f 1f 1f", "in_pos", "in_col", "in_size", "in_aux")])

        self.prog_amb = self.ctx.program(vertex_shader=VS_AMB, fragment_shader=FS_POINT)
        self.amb_data = G["amb"]
        self.vbo_amb = self.ctx.buffer(self.amb_data.tobytes())
        self.vao_amb = self.ctx.vertex_array(
            self.prog_amb,
            [(self.vbo_amb, "3f 3f 1f 1f 1f",
              "in_pos", "in_col", "in_size", "in_aux", "in_speed")])

        self.tex_scene = None
        self.fbo_scene = None
        self.levels = []
        self.fw = 0
        self.fh = 0
        self._resize()

    def _setup_post(self):
        self.prog_bright = self.ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_BRIGHT)
        self.prog_copy = self.ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_COPY)
        self.prog_blur = self.ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_BLUR)
        self.prog_comp = self.ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_COMPOSITE)
        self.vao_bright = self._quad_vao(self.prog_bright)
        self.vao_copy = self._quad_vao(self.prog_copy)
        self.vao_blur = self._quad_vao(self.prog_blur)
        self.vao_comp = self._quad_vao(self.prog_comp)

    def _setup_hud(self):
        self.prog_hud = self.ctx.program(vertex_shader=VS_HUD, fragment_shader=FS_HUD)
        self.vao_hud = self._quad_vao(self.prog_hud, uv=True)
        self.hud_tex = self.ctx.texture((760, 88), 4)
        self.hud_tex.filter = (self.mgl.LINEAR, self.mgl.LINEAR)
        self.hud_tex.repeat_x = False
        self.hud_tex.repeat_y = False
        blank = np.zeros((88, 760, 4), np.uint8)
        self.hud_tex.write(blank.tobytes())
        try:
            self.font_l = ImageFont.truetype(FONT_CN, 19)
            self.font_m = ImageFont.truetype(FONT_CN, 14)
            self.font_s = ImageFont.truetype(FONT_CN, 12)
        except Exception:
            self.font_l = self.font_m = self.font_s = ImageFont.load_default()

    def _install_events(self):
        glfw = self.glfw
        glfw.set_key_callback(self.win, self._on_key)
        glfw.set_mouse_button_callback(self.win, self._on_button)
        glfw.set_cursor_pos_callback(self.win, self._on_move)
        glfw.set_scroll_callback(self.win, self._on_scroll)
        glfw.set_framebuffer_size_callback(self.win, self._on_fb)

    # ---------- 尺寸 ----------
    def _on_fb(self, win, w, h):
        if w > 0 and h > 0:
            self._resize()

    def _resize(self):
        w, h = self.glfw.get_framebuffer_size(self.win)
        if w < 8 or h < 8:
            w, h = self.W, self.H
        if w == self.fw and h == self.fh:
            return
        self.fw, self.fh = w, h
        if self.tex_scene is not None:
            self.tex_scene.release()
            self.fbo_scene.release()
        self.tex_scene = self.ctx.texture((w, h), 4, dtype="f2")
        self.tex_scene.filter = (self.mgl.LINEAR, self.mgl.LINEAR)
        self.fbo_scene = self.ctx.framebuffer(color_attachments=[self.tex_scene])

        for lv in self.levels:
            for t in lv["tex"]:
                t.release()
            for f in lv["fbo"]:
                f.release()
        self.levels = []
        lw, lh = w, h
        for i in range(4):
            lw, lh = max(lw // 2, 8), max(lh // 2, 8)
            tex = []
            fbo = []
            for _ in range(2):
                t = self.ctx.texture((lw, lh), 4, dtype="f2")
                t.filter = (self.mgl.LINEAR, self.mgl.LINEAR)
                t.repeat_x = False
                t.repeat_y = False
                tex.append(t)
                fbo.append(self.ctx.framebuffer(color_attachments=[t]))
            self.levels.append({"size": (lw, lh), "tex": tex, "fbo": fbo})

    # ---------- 事件 ----------
    def _on_key(self, win, key, scancode, action, mods):
        glfw = self.glfw
        if action != glfw.PRESS:
            return
        if key in (glfw.KEY_ESCAPE, glfw.KEY_Q):
            glfw.set_window_should_close(win, True)
        elif key == glfw.KEY_SPACE:
            self.paused = not self.paused
        elif key == glfw.KEY_R:
            self.t = 0.0
            self.paused = False
        elif key == glfw.KEY_F:
            self.az = self.el = 0.0
            self.dist = float(CAM)
        elif key == glfw.KEY_H:
            self.hud_on = not self.hud_on
        elif key == glfw.KEY_S:
            self.snapshot()

    def _on_button(self, win, button, action, mods):
        glfw = self.glfw
        if button != glfw.MOUSE_BUTTON_LEFT:
            return
        if action == glfw.PRESS:
            self.drag = True
            self.mx, self.my = glfw.get_cursor_pos(win)
        elif action == glfw.RELEASE:
            self.drag = False

    def _on_move(self, win, x, y):
        if not self.drag:
            return
        dx = x - self.mx
        dy = y - self.my
        self.mx, self.my = x, y
        self.az = float(np.clip(self.az - dx * 0.006, -1.2, 1.2))
        self.el = float(np.clip(self.el + dy * 0.005, -0.75, 0.75))

    def _on_scroll(self, win, dx, dy):
        self.dist = float(np.clip(self.dist * (0.90 ** dy), 1.7, 9.0))

    # ---------- 每帧 ----------
    def _camera(self):
        az = self.az + 0.155 * math.sin(0.45 * self.t) + 0.05 * math.sin(0.93 * self.t + 1.1)
        el = self.el + 0.055 * math.sin(0.33 * self.t + 0.6)
        d = self.dist
        eye = (d * math.sin(az) * math.cos(el),
               d * math.sin(el),
               d * math.cos(az) * math.cos(el))
        view = _look_at(eye, (0.0, 0.0, 0.0), (0.0, 1.0, 0.0))
        aspect = self.fw / max(self.fh, 1)
        fovy = BASE_FOVY
        if aspect < 1.0:
            fovy = 2.0 * math.atan(math.tan(BASE_FOVY * 0.5) / aspect)
        proj = _perspective(fovy, aspect)
        return view, proj

    def _upload(self):
        halo_w, flash, info = particle_buffer(self.t, self.pbuf)
        self.vbo.write(self.pbuf)
        return halo_w, flash

    def _draw(self, dt):
        mgl = self.mgl
        ctx = self.ctx
        fw, fh = self.fw, self.fh
        halo_w, flash = self.pbuf_halo

        view, proj = self._camera()

        # 1) 背景
        self.fbo_scene.use()
        ctx.viewport = (0, 0, fw, fh)
        ctx.disable(mgl.BLEND)
        self.fbo_scene.clear(0.0, 0.0, 0.0, 0.0)
        self.prog_bg["u_res"].value = (float(fw), float(fh))
        self.prog_bg["u_time"].value = float(self.t)
        self.prog_bg["u_halo"].value = (float(halo_w[0]), float(halo_w[1]), float(halo_w[2]))
        self.vao_bg.render(mgl.TRIANGLES, vertices=3)

        # 2) 飘落的彩色环境粒子（加色）
        ctx.enable(mgl.BLEND)
        ctx.blend_func = (mgl.ONE, mgl.ONE)
        self.prog_amb["u_view"].write(_mat_bytes(view))
        self.prog_amb["u_proj"].write(_mat_bytes(proj))
        self.prog_amb["u_px"].value = float(self.args.pt) * 0.80 * (fh / 1000.0)
        self.prog_amb["u_gain"].value = float(self.args.amb)
        self.prog_amb["u_time"].value = float(self.t)
        self.prog_amb["u_span"].value = float(AMB_SPAN)
        self.vao_amb.render(mgl.POINTS, vertices=N_AMB)

        # 3) 主粒子（加色相加）
        self.prog_point["u_view"].write(_mat_bytes(view))
        self.prog_point["u_proj"].write(_mat_bytes(proj))
        self.prog_point["u_px"].value = float(self.args.pt) * (fh / 1000.0)
        self.prog_point["u_gain"].value = float(self.args.gain)
        self.prog_point["u_time"].value = float(self.t)
        self.vao_point.render(mgl.POINTS, vertices=N)
        ctx.disable(mgl.BLEND)

        # 3) 辉光
        lv = self.levels
        lw, lh = lv[0]["size"]
        lv[0]["fbo"][0].use()
        ctx.viewport = (0, 0, lw, lh)
        self.tex_scene.use(0)
        self.prog_bright["u_src"].value = 0
        self.prog_bright["u_thresh"].value = float(self.args.thresh)
        self.vao_bright.render(mgl.TRIANGLES, vertices=3)

        for i in range(4):
            cur = lv[i]
            cs = cur["size"]
            if i > 0:
                cur["fbo"][0].use()
                ctx.viewport = (0, 0, cs[0], cs[1])
                lv[i - 1]["tex"][0].use(0)
                self.prog_copy["u_src"].value = 0
                self.vao_copy.render(mgl.TRIANGLES, vertices=3)
            for axis in (0, 1):
                cur["fbo"][1 - axis].use()
                ctx.viewport = (0, 0, cs[0], cs[1])
                cur["tex"][axis].use(0)
                self.prog_blur["u_src"].value = 0
                if axis == 0:
                    self.prog_blur["u_dir"].value = (1.0 / cs[0], 0.0)
                else:
                    self.prog_blur["u_dir"].value = (0.0, 1.0 / cs[1])
                self.vao_blur.render(mgl.TRIANGLES, vertices=3)

        # 4) 合成到屏幕
        ctx.screen.use()
        ctx.viewport = (0, 0, fw, fh)
        self.tex_scene.use(0)
        for k in range(4):
            lv[k]["tex"][0].use(k + 1)
        self.prog_comp["u_scene"].value = 0
        self.prog_comp["u_b1"].value = 1
        self.prog_comp["u_b2"].value = 2
        self.prog_comp["u_b3"].value = 3
        self.prog_comp["u_b4"].value = 4
        self.prog_comp["u_res"].value = (float(fw), float(fh))
        self.prog_comp["u_expo"].value = float(self.args.expo)
        self.prog_comp["u_sat"].value = float(self.args.sat)
        self.prog_comp["u_flash"].value = float(flash)
        self.prog_comp["u_time"].value = float(self.t)
        self.vao_comp.render(mgl.TRIANGLES, vertices=3)

        # 5) HUD
        if self.hud_on:
            self._draw_hud(fw, fh, dt)

    # ---------- HUD ----------
    def _hud_rebuild(self):
        w, h = 760, 88
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        line1 = "%.1fs   %s" % (max(0.0, self.t), phase_label(self.t))
        line2 = "粒子 %d     %.0f fps%s" % (N, self.fps, "   已暂停" if self.paused else "")
        line3 = "空格 暂停    R 重播    F 复位    S 截图    H 隐藏    ESC 退出"
        d.text((12, 4), line1, font=self.font_l, fill=(255, 236, 246, 255))
        d.text((13, 31), line2, font=self.font_m, fill=(255, 176, 214, 255))
        d.text((13, 51), line3, font=self.font_s, fill=(196, 188, 206, 220))
        x0, x1, y = 12, w - 12, 76
        d.rectangle([x0, y, x1, y + 4], fill=(58, 20, 40, 230))
        p = min(max(self.t / END_T, 0.0), 1.0)
        d.rectangle([x0, y, x0 + (x1 - x0) * p, y + 4], fill=(255, 110, 170, 255))
        self.hud_img = img
        self.hud_tex.write(np.asarray(img)[::-1].copy().tobytes())

    def _draw_hud(self, fw, fh, dt):
        self.hud_frames += 1
        now = time.perf_counter()
        if now - self.hud_stamp > 0.12:
            self.hud_stamp = now
            self._hud_rebuild()
        self.ctx.enable(self.mgl.BLEND)
        self.ctx.blend_func = (self.mgl.SRC_ALPHA, self.mgl.ONE_MINUS_SRC_ALPHA)
        self.ctx.viewport = (0, 0, fw, fh)
        scale = min(1.0, (fw * 0.94) / self.hud_img.width)
        cw = 2.0 * self.hud_img.width * scale / fw
        ch = 2.0 * self.hud_img.height * scale / fh
        self.prog_hud["u_scale"].value = (cw * 0.5, ch * 0.5)
        self.prog_hud["u_offset"].value = (-1.0 + cw * 0.5, -1.0 + ch * 0.5)
        self.hud_tex.use(0)
        self.prog_hud["u_tex"].value = 0
        self.prog_hud["u_alpha"].value = 1.0
        self.vao_hud.render(self.mgl.TRIANGLE_STRIP, vertices=4)
        self.ctx.disable(self.mgl.BLEND)

    # ---------- 抓图 ----------
    def _read_screen(self):
        data = self.ctx.screen.read(components=3, alignment=1)
        w, h = self.fw, self.fh
        arr = np.frombuffer(data, np.uint8).reshape(h, w, 3)[::-1]
        return arr

    def snapshot(self):
        arr = self._read_screen()
        path = os.path.join(HERE, "shot_%05.1fs.png" % max(0.0, self.t))
        Image.fromarray(arr).save(path)
        print("[OK] 截图: %s" % path)
        return path

    # ---------- 主循环 ----------
    def _advance(self, dt):
        if not self.paused:
            self.t += dt

    def run(self, auto_close=0.0):
        glfw = self.glfw
        last = time.perf_counter()
        t_start = last
        ema = 60.0
        while not glfw.window_should_close(self.win):
            if auto_close > 0.0 and time.perf_counter() - t_start > auto_close:
                break
            glfw.poll_events()
            now = time.perf_counter()
            dt = min(max(now - last, 0.0), 0.08)
            last = now
            if dt > 1e-4:
                ema = ema * 0.92 + (1.0 / dt) * 0.08
            self.fps = ema

            self._advance(dt)
            self.pbuf_halo = self._upload()
            self._draw(dt)

            glfw.swap_buffers(self.win)
        if auto_close > 0.0:
            print("[OK] 自动关闭   平均 %.1f fps   当前时间 %.1fs" % (self.fps, self.t))
        self.close()

    def close(self):
        try:
            self.glfw.terminate()
        except Exception:
            pass

    # ---------- 测速 ----------
    def bench(self, n):
        glfw = self.glfw
        glfw.swap_interval(0)
        self.t = 6.0
        self.ctx.finish()
        t0 = time.perf_counter()
        for i in range(n):
            glfw.poll_events()
            self.t = 4.0 + i * 0.0166
            self.pbuf_halo = self._upload()
            self._draw(0.0166)
            glfw.swap_buffers(self.win)
        self.ctx.finish()
        dt = time.perf_counter() - t0
        print("[OK] %d 帧 / %.2f s = %.1f fps  (含轨迹计算+上传+后处理)" % (n, dt, n / max(dt, 1e-6)))

    # ---------- 离屏出图 ----------
    def render_still(self, t, path):
        self.t = float(t)
        self.hud_stamp = -1.0
        self._advance(0.0)
        self.pbuf_halo = self._upload()
        self._draw(0.016)
        arr = self._read_screen()
        Image.fromarray(arr).save(path)
        return path

# ============================== 入口 ==============================
def main():
    ap = argparse.ArgumentParser(
        description="3D 粉色粒子爱心 - 表白动画（实时窗口预览版）")
    ap.add_argument("--time", type=float, default=0.0, help="从第几秒开始")
    ap.add_argument("--width", type=int, default=1200)
    ap.add_argument("--height", type=int, default=1000)
    ap.add_argument("--shot", default=None, help="离屏渲染一张图到该路径")
    ap.add_argument("--stills", default=None, help="离屏渲染多张图到该目录")
    ap.add_argument("--times", default="1,9,18,27.6,34,47,50,56.5,63")
    ap.add_argument("--gain", type=float, default=0.50, help="粒子亮度")
    ap.add_argument("--expo", type=float, default=1.05, help="曝光")
    ap.add_argument("--thresh", type=float, default=0.75, help="辉光阈值")
    ap.add_argument("--sat", type=float, default=1.35, help="饱和度")
    ap.add_argument("--pt", type=float, default=3.4, help="粒子点径")
    ap.add_argument("--amb", type=float, default=0.50, help="飘落环境粒子的亮度")
    ap.add_argument("--hud", type=int, default=1, help="1 显示左下角信息，0 关闭")
    ap.add_argument("--bench", type=int, default=0, help="跑 N 帧测速后退出")
    ap.add_argument("--visible", type=int, default=0, help="1 = 即使出图/测速也真开窗口")
    ap.add_argument("--seconds", type=float, default=0.0, help="自动播放 N 秒后关闭（自测用）")
    args = ap.parse_args()

    print("=" * 60)
    print(" 3D 粉色粒子爱心 · 表白动画（实时窗口预览）")
    print(" 空格 暂停   R 重播   F 复位视角   S 截图   H 信息   ESC 退出")
    print(" 鼠标左键拖动转视角，滚轮拉近推远")
    print("=" * 60)

    try:
        app = HeartApp(args)
    except Exception:
        print("[XX] 启动失败，下面是要点：")
        print("     1. 需要 OpenGL 3.3 以上的显卡驱动")
        print("     2. 依赖: pip install numpy moderngl glfw pillow")
        raise

    if args.bench > 0:
        app.bench(args.bench)
        app.close()
        return 0

    if args.stills or args.shot:
        try:
            times = [float(x) for x in args.times.split(",") if x.strip()]
        except ValueError:
            times = [0.0]
        if args.stills:
            os.makedirs(args.stills, exist_ok=True)
            for t in times:
                path = os.path.join(args.stills, "still_%05.2f.png" % t)
                app.render_still(t, path)
                print("[OK] %s" % path)
        else:
            app.render_still(times[0], args.shot)
            print("[OK] %s" % args.shot)
        app.close()
        return 0

    try:
        app.run(auto_close=args.seconds)
    except KeyboardInterrupt:
        app.close()
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    sys.exit(main())
