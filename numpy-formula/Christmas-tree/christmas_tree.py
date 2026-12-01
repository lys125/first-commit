# -*- coding: utf-8 -*-
"""
圣诞树 · 旋转点云动效（与 index.html 同源的 Python 版）
=========================================================
构图、配色、投影与动画节奏，全部对齐 index.html：

    6500 片树叶 + 300 树干 + 520 装饰球 + 4400 丝带点 + 雪花
    → 绕 Y 轴匀速旋转（13 秒一圈，可调）
    → 透视投影 depth = 2 / (2.5 - z)
    → 按深度分 14 层（与网页一致），层内无序、层间画家算法
    → 半透明叠加（等价于网页的 globalAlpha），重叠处逐层加深

这一版的视觉基调是「雾面背景 + 饱和树体」：
    · 背景保持低饱和的雾面：径向渐晕、深度雾、深底加色泛光 / 浅底柔焦
    · 树体是四层色（底部深、中层主色、上部亮、少量高光点），
      叠色时才有体积，不会被泛光冲成一片发白
    · 深度明暗：远处向背景色靠拢、近处提亮，树从一个平面剪影变成有厚度的体积
    · 树后一层极淡的背光（深底加色 / 浅底加冷影），把树从背景里托出来
    · 灯珠带一层淡色光斑，树尖一颗柔光核，轮廓再补一道宽而淡的边光
    · 泛光只对粒子加色（先减掉背景），暗部不会被整片抬灰
    · 雪在进入/离开画面时淡入淡出，落下的同时有极慢的横向飘移
    · 换风格时配色与背景在 0.75 秒内插值过渡，不是硬切

绘制管线：
    有 Pillow 时，先画到 2 倍分辨率的位图，再盒式降采样（每像素 4 次采样，
    等价于抗锯齿），最后做泛光；没有 Pillow 时退回纯标准库的像素光栅
    （无抗锯齿、无泛光，其余逻辑相同）。

运行：
    python christmas_tree.py                # 全屏沉浸
    python christmas_tree.py --window       # 窗口预览
    python christmas_tree.py --style 6      # 指定风格 1-6 启动

操作：
    1-6   切换配色风格        空格   暂停 / 继续
    ← →   调整转速（4~26 秒/圈）      F11   切换全屏
    ESC   退出
"""
from __future__ import annotations

import math
import os
import random
import sys
import time
import tkinter as tk
import tkinter.font as tkfont

# Pillow 只用来做"高分辨率离屏渲染 + 降采样 + 泛光"，没有也能跑（退回纯标准库光栅）
try:
    if os.environ.get("CHRISTMAS_NO_PIL"):
        raise ImportError
    from PIL import Image, ImageChops, ImageDraw
    HAS_PIL = True
except Exception:                                    # noqa: BLE001
    Image = ImageDraw = ImageChops = None
    HAS_PIL = False

TAU = math.tau
SEED = 2025              # 对应 MATLAB 的 rng(2025)
FRAME_MS = 16            # 目标帧间隔（尽量接近网页的 60fps，实际受绘制耗时限制）
ASPECT = 0.8             # 树舞台宽高比 600:750
BASE_H = 750.0           # 点大小换算基准高度
RADIUS_K = 0.72          # scatter 面积 -> 屏幕半径（与网页同一个系数）
Z_BUCKETS = 14           # 深度分层数，与 index.html 的 Z_BUCKETS 一致

# 深度雾：远处的点更淡。区间与网页的 FOG_FAR / FOG_NEAR 一致
FOG_FAR = 0.66
FOG_NEAR = 1.00

# 深度明暗：雾负责"透明度"，明暗负责"颜色"。远处向背景色靠拢，近处微微提亮，
# 树才有体积，而不是一张平面剪影（与网页的 SHADE_FAR_MIX / SHADE_NEAR_LIFT 一致）
SHADE_FAR_MIX = 0.34
SHADE_NEAR_LIFT = 0.14

# 树体背光：树后一层极淡的椭圆光（深底加色 / 浅底加冷影），与网页 AURA_ALPHA 一致
AURA_ALPHA = 0.08
BG_LIGHT_LUM = 0.62

# 密度：比最初的点云版稀疏约两成，单点更"透气"，叠色也不容易糊成实心
N_LEAF = 6500
N_TRUNK = 300            # 树干外壳颗粒（沿用原有随机序列，点位不动）
N_TRUNK_CORE = 900       # 树干内芯补点：只有外壳时树干几乎看不见
TRUNK_R = 0.135          # 树干基准半径（原 0.12，略加粗）
N_DECOR = 520
N_RIB = 4400

TURN_SEC = 13.0          # 转一圈的秒数（原来 8 秒显得急）

# 雪场：预生成一批点，按窗口面积决定实际用多少颗（密度与网页一致）
SNOW_POOL = 1600
SNOW_AREA_PER_FLAKE = 2200
SNOW_MIN = 140

SUPERSAMPLE = 2          # 离屏渲染倍数（2 倍 = 每像素 4 次采样）
SS_PIXEL_BUDGET = 9.0e6  # 离屏位图总像素上限，超过就退回 1 倍，避免大屏掉帧

BLOOM_FACTOR = 4         # 泛光：整帧缩到 1/4 再放大回来（与网页一致，光晕更紧）
BLOOM_MAX_PIXELS = 1.45e6  # 泛光只在面积不超过这个值时启用（再大 resize 太贵）
BLOOM_LUT_MAX = 0.36     # 泛光强度上限（乘以风格的 glow 系数）

FADE_SEC = 0.75          # 换风格时颜色渐变时长
FADE_BG_STEPS = 5        # 背景渐变每几帧重算一次（重算一次约 5ms）

# 角色槽位固定为 4 + 1 + 1 + 4 = 10 个。
# 不同风格的树色/装饰色数量不一样，固定槽位后「第 i 个槽位」含义恒定，
# 换风格时才能按槽位做颜色插值，不会把旧的金色装饰插成新的丝带。
N_TREE_ROLES = 4
N_DECOR_ROLES = 4
ROLE_TRUNK = 4
ROLE_RIBBON = 5
ROLE_DECOR = 6           # 6 .. 6+N_DECOR_ROLES-1
ROLE_SNOW = 10
ROLE_COUNT = 11

# 各角色的额外透明度系数。
# 丝带是一条密集的螺旋线，一个像素上会叠到 5~8 个点；网页那边整条路径只合成
# 一次，而这里每个点单独叠加，不压低就会累加到全不透明、亮成一根白管。
ROLE_ALPHA = {ROLE_RIBBON: 0.25, ROLE_TRUNK: 0.85}


# --------------------------------------------------------------------------
# 风格配置（与 index.html 的 STYLES 一致）
#   背景（bg / edge / snow / glow）保持雾面基调；
#   树体是"从深到亮的四层色"：tree[0] 底部深、tree[1] 中层主色、
#   tree[2] 上部亮色、tree[3] 少量高光点。分层叠色才有体积，不会被泛光冲白。
#     bg    —— 画面中心色          edge —— 边缘色（略暗，形成柔和暗角）
#     alpha —— 粒子基础不透明度    glow —— 泛光强度系数
# --------------------------------------------------------------------------
STYLES = [
    dict(
        name="经典深红", bg="#241c21", edge="#191318", alpha=0.58, glow=1.00,
        tree=("#2a6f4f", "#3c8f64", "#54b07b", "#b2ecbb"),
        trunk="#65462d",
        decor=("#f7cd7d", "#e4715f", "#f6e7cf", "#d99a5b"),
        star="#ffd98d", text="#efe0d2", snow="#f8f3ee",
        ribbon="#e8cf9e", ribbon_width=1.15,
    ),
    dict(
        name="冰雪奇缘", bg="#eff2f6", edge="#e3e9f0", alpha=0.80, glow=0.42,
        tree=("#2b6f88", "#3b88a4", "#4d9bb6", "#b3e4f2"),
        trunk="#638091",
        decor=("#3f93b4", "#f0cfa2", "#63b2cf", "#fdfeff"),
        star="#f4cd8e", text="#6d7f8d", snow="#bdd7e8",
        ribbon="#5f9fb9", ribbon_width=1.15,
    ),
    dict(
        name="复古森林", bg="#26241f", edge="#1a1915", alpha=0.58, glow=0.55,
        tree=("#3d5c33", "#517740", "#6c9451", "#c3d98d"),
        trunk="#6b5334",
        decor=("#e8bd78", "#f3e0af", "#d6a465"),
        star="#f2d68d", text="#dad0bc", snow="#f6f1e9",
        ribbon=None,                       # 该风格无丝带
        ribbon_width=1.0,
    ),
    dict(
        name="多彩霓虹", bg="#1e1f27", edge="#14151b", alpha=0.60, glow=0.85,
        tree=("#1f6f5c", "#2a8d72", "#43b18d", "#b6f7dc"),
        trunk="#6b4f43",
        decor=("#ff8f9e", "#79e6b2", "#82b4ff", "#ffd57a"),
        star="#ffe7ad", text="#e2cab3", snow="#f3f3f9",
        ribbon="#d7dbe6", ribbon_width=1.0,
    ),
    dict(
        name="极简黑白", bg="#202024", edge="#161619", alpha=0.60, glow=0.85,
        tree=("#585862", "#72727c", "#92929c", "#eeedf2"),
        trunk="#70707a",
        decor=("#f4f2ee", "#d9d6d1", "#bfbcc1", "#e8e5e0"),
        star="#fdfbf5", text="#e7e3dd", snow="#d9d9dd",
        ribbon="#d8d8de", ribbon_width=0.9,
    ),
    dict(
        name="粉色浪漫", bg="#271d23", edge="#1b1418", alpha=0.60, glow=0.58,
        tree=("#743f53", "#96516b", "#b4708c", "#f2bcd0"),
        trunk="#74564b",
        decor=("#ffe9e1", "#f2c39c", "#ec9db7", "#f9dbe4"),
        star="#ffe4c3", text="#e9d0d7", snow="#fbf3f5",
        ribbon="#f3dfe6", ribbon_width=0.9,
    ),
]

# 圆的逐行半宽表：SPAN[半径] = 每一行要填的像素数的一半（纯标准库光栅用）
SPAN = {}
for _r in range(1, 9):
    SPAN[_r] = tuple(int(math.sqrt(max(0.0, _r * _r - _dy * _dy)) + 0.5)
                     for _dy in range(-_r, _r + 1))


# --------------------------------------------------------------------------
# 颜色小工具
# --------------------------------------------------------------------------
def hex2rgb(text):
    """'#6b8576' -> (107.0, 133.0, 118.0)，与网页的 hexToRgb 等价。"""
    t = text.lstrip("#")
    if len(t) == 3:
        t = "".join(ch * 2 for ch in t)
    return (int(t[0:2], 16) + 0.0, int(t[2:4], 16) + 0.0, int(t[4:6], 16) + 0.0)


def hx(c):
    """(r,g,b) -> '#rrggbb'"""
    r = 0 if c[0] < 0 else (255 if c[0] > 255 else int(c[0]))
    g = 0 if c[1] < 0 else (255 if c[1] > 255 else int(c[1]))
    b = 0 if c[2] < 0 else (255 if c[2] > 255 else int(c[2]))
    return "#%02x%02x%02x" % (r, g, b)


def clamp8(v):
    return 0 if v < 0 else (255 if v > 255 else int(v + 0.5))


def lerp3(a, b, t):
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)


def lighten(c, k):
    """朝白色靠 k（0~1）。背景中心那团"雾光"就是这么来的。"""
    return (c[0] + (255.0 - c[0]) * k,
            c[1] + (255.0 - c[1]) * k,
            c[2] + (255.0 - c[2]) * k)


def smoothstep(t):
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return t * t * (3.0 - 2.0 * t)


def over(fg, bg, alpha):
    """半透明叠加：把前景色按 alpha 压到背景色上（等价于 globalAlpha 合成）。"""
    return (bg[0] + (fg[0] - bg[0]) * alpha,
            bg[1] + (fg[1] - bg[1]) * alpha,
            bg[2] + (fg[2] - bg[2]) * alpha)


def shade_depth(c, bg, t):
    """深度明暗：t=0 最远层，t=1 最近层。

    远层按比例混入背景色（空气透视），近层再往白色提一点；
    雾负责透明度、这里负责颜色，两者合起来才有体积。
    """
    k = SHADE_FAR_MIX * (1.0 - t)
    r = c[0] + (bg[0] - c[0]) * k
    g = c[1] + (bg[1] - c[1]) * k
    b = c[2] + (bg[2] - c[2]) * k
    if t <= 0.55:
        return (r, g, b)
    u = (t - 0.55) / 0.45 * SHADE_NEAR_LIFT
    return (r + (255.0 - r) * u, g + (255.0 - g) * u, b + (255.0 - b) * u)


def pad_to(seq, n):
    """补足到 n 个（用最后一个重复），保证每个风格的槽位数一致。"""
    out = list(seq)
    while len(out) < n:
        out.append(out[-1])
    return out


def role_colors(cfg):
    """角色编号 -> 原始 RGB（还没压 alpha）。长度固定为 ROLE_COUNT。"""
    pal = [None] * ROLE_COUNT
    tree = pad_to(cfg["tree"], N_TREE_ROLES)
    for i, c in enumerate(tree):
        pal[i] = hex2rgb(c)
    pal[ROLE_TRUNK] = hex2rgb(cfg["trunk"])
    pal[ROLE_RIBBON] = hex2rgb(cfg["ribbon"] or cfg["trunk"])
    decor = pad_to(cfg["decor"], N_DECOR_ROLES)
    for i, c in enumerate(decor):
        pal[ROLE_DECOR + i] = hex2rgb(c)
    pal[ROLE_SNOW] = hex2rgb(cfg["snow"])
    return pal


# --------------------------------------------------------------------------
# 几何数据（与 index.html 的 buildGeometry 逐行对应）
# --------------------------------------------------------------------------
def build_geometry(cfg, seed=SEED):
    """生成静态点云 + 雪花。颜色存成角色编号，便于按风格换色。"""
    rng = random.Random(seed)
    xs, ys, zs, sizes, roles = [], [], [], [], []

    # 树叶：h 越高半径越小；layer 让树身出现 7 层"枝层"的收放节奏。
    # 颜色按高度分三层（底深、中主、上亮），再抽 5% 的点当反光高光，
    # 同一片树冠里就有明暗节奏，不再是随机平涂。
    for _ in range(N_LEAF):
        h = rng.random()
        layer = (h * 7.0) % 1.0
        r = (1.0 - h) * 0.65 * (0.4 + 0.6 * (1.0 - layer) ** 0.7)
        theta = rng.random() * TAU
        rr = rng.random()                     # 同一个随机数既分高光、又给分层加抖动
        tone = h + (rr - 0.5) * 0.32
        if rr < 0.05:
            role = 3
        elif tone < 0.34:
            role = 0
        elif tone < 0.68:
            role = 1
        else:
            role = 2
        size = rng.random() * 6.6 + 5.0       # 5.0 ~ 11.6：比原来略大，轮廓更结实
        xs.append(r * math.cos(theta))
        ys.append(h - 0.5)
        zs.append(r * math.sin(theta))
        sizes.append(size)
        roles.append(role)

    # 树干外壳
    for _ in range(N_TRUNK):
        h = rng.random() * 0.26 - 0.72
        theta = rng.random() * TAU
        # 柱身：极轻微的起伏（由角度推导，不额外消耗随机数），边缘才不会糊成一团毛
        tr = TRUNK_R * (0.95 + 0.10 * (0.5 + 0.5 * math.sin(theta * 5.0 + 1.7)))
        xs.append(tr * math.cos(theta))
        ys.append(h)
        zs.append(tr * math.sin(theta))
        sizes.append(4.2)
        roles.append(ROLE_TRUNK)

    # 树干内芯：原先只有一层"壳"，300 个点摊在近 100px 高的柱面上，投影下来
    # 只剩几粒棕色，树干等于看不见。这里按面积再铺一层实心内芯，柱身才有厚度。
    # 用独立随机源 —— 主序列一个数都没多消耗，树冠、装饰球、丝带的点位完全不变。
    rng_t = random.Random(seed + 3)
    for _ in range(N_TRUNK_CORE):
        h = rng_t.random() * 0.26 - 0.72
        theta = rng_t.random() * TAU
        tr = TRUNK_R * (0.95 + 0.10 * (0.5 + 0.5 * math.sin(theta * 5.0 + 1.7)))
        rf = math.sqrt(rng_t.random()) * 0.94      # 开方后按面积均匀，内芯不挤在轴心
        xs.append(tr * rf * math.cos(theta))
        ys.append(h)
        zs.append(tr * rf * math.sin(theta))
        sizes.append(rng_t.random() * 3.0 + 4.6)
        roles.append(ROLE_TRUNK)

    # 装饰球（挂在树身表面，比树叶略靠外）
    for _ in range(N_DECOR):
        h = rng.random() * 0.95
        layer = (h * 7.0) % 1.0
        r = (1.0 - h) * 0.68 * (0.4 + 0.6 * (1.0 - layer) ** 0.7)
        theta = rng.random() * TAU
        role = ROLE_DECOR + rng.randrange(N_DECOR_ROLES)
        size = rng.random() * 9.0 + 7.0       # 原来 10~25 太大，压到 7~16
        xs.append(r * math.cos(theta))
        ys.append(h - 0.5)
        zs.append(r * math.sin(theta))
        sizes.append(size)
        roles.append(role)

    # 丝带：绕树 5 圈的螺旋线，半径比树叶略大一点，才会"贴"在表面
    if cfg["ribbon"]:
        for k in range(N_RIB):
            h = 0.95 * (k / (N_RIB - 1))
            r = (1.0 - h) * 0.65 * 1.05
            theta = 10.0 * math.pi * h
            xs.append(r * math.cos(theta))
            ys.append(h - 0.5)
            zs.append(r * math.sin(theta))
            sizes.append(cfg["ribbon_width"] * 2.0)
            roles.append(ROLE_RIBBON)

    points = {"x": xs, "y": ys, "z": zs, "size": sizes, "role": roles}

    # 雪花：全部用归一化坐标（u/v ∈ [0,1]），渲染时乘窗口尺寸，天然铺满整屏。
    # 单独一支随机数：这样切换"无丝带"风格时雪的位置不会整套跳变。
    rng_s = random.Random(seed + 7)
    s_u, s_v, s_z, s_spd, s_size, s_dep, s_ph = [], [], [], [], [], [], []
    for _ in range(SNOW_POOL):
        s_u.append(rng_s.random())
        s_v.append(rng_s.random())
        z = rng_s.random() * 2.0 - 1.0
        s_z.append(z)
        # 每秒下落多少个窗口高度（放慢）
        s_spd.append((rng_s.random() * 0.016 + 0.010) * 4.2)
        s_size.append(rng_s.random() * 4.2 + 1.6)
        s_dep.append(2.0 / (2.5 - z))
        s_ph.append(rng_s.random() * TAU)
    snow = {"u": s_u, "v": s_v, "z": s_z, "speed": s_spd,
            "size": s_size, "depth": s_dep, "phase": s_ph}
    return points, snow


def color_of(cfg, role, bg):
    """角色编号 -> 已按 alpha 压到背景上的颜色（预览脚本等外部调用保留）。"""
    pal = role_colors(cfg)
    base = pal[role] if 0 <= role < len(pal) and pal[role] else (255.0, 255.0, 255.0)
    return over(base, bg, cfg["alpha"])


def star_shape(scale=1.0):
    """10 个顶点（5 外角 + 5 内角）围成的五角星，坐标相对星心。"""
    pts = []
    for k in range(10):
        ang = math.pi / 2.0 + k * math.pi / 5.0
        rr = (0.05 if k % 2 == 0 else 0.02) * scale
        pts.append((rr * math.cos(ang), rr * math.sin(ang)))
    return pts


STAR_SHAPE = star_shape()


# --------------------------------------------------------------------------
# 场景
# --------------------------------------------------------------------------
class Scene:
    """一屏圣诞树 + 动画循环。"""

    def __init__(self, root: tk.Tk, style_index=0):
        self.root = root
        self.style_index = style_index % len(STYLES)
        cfg0 = STYLES[self.style_index]
        self.has_ribbon = bool(cfg0["ribbon"])
        self.cfg = cfg0
        self.base_alpha = cfg0["alpha"]

        self.canvas = tk.Canvas(root, bg=cfg0["bg"], highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        try:
            self.canvas.configure(cursor="none")
        except tk.TclError:
            pass

        # 视口 / 舞台
        self.W = self.H = 0
        self.ox = self.oy = 0.0           # 树舞台左上角（窗口坐标）
        self.sw = self.sh = 0.0
        self.pad_y = 0.0                  # 底部给提示文字留的高度
        self.x_scale = self.y_scale = 1.0
        self.k = 1.0                      # 舞台相对 750px 高的缩放
        self.snow_count = 0

        # 时间轴：旋转角与雪花下落都从同一个累计时间推导，暂停时一起停
        self.rot = 0.0
        self.time = 0.0
        self.turn = TURN_SEC
        self.paused = False
        self.running = True
        self.frame = 0

        # 渲染表面
        self.backend = "pil" if HAS_PIL else "buffer"
        self.ss = 1
        self.img = self.draw = None
        self.buf = None
        self.buf_fill = b""
        self.bw = self.bh = 0
        self.ppm_head = b""
        self.mask = None
        self.bg_img = None
        self.bg_flat = None
        self.aura_mask = None
        self.rim = []
        self.star_mask = None
        self.glow_base = None
        self.bloom_light = False
        self.bloom_on = False
        self.bloom_lut = None

        # 配色状态
        self.role_rgb = role_colors(cfg0)     # 当前显示色（插值过程中会变）
        self.role_from = None
        self.role_to = None
        self.fade_t = 1.0
        self.bg_inner = hex2rgb(cfg0["bg"])
        self.bg_outer = hex2rgb(cfg0["edge"])
        self.bg_from = None
        self.bg_to = None
        self.bg_u8 = (0, 0, 0)
        self.pal = None                       # [bucket][role] -> RGBA 元组
        self.pal_bytes = None                 # 兜底光栅用的预混色
        self.snow_pal = []                    # 9 档透明度的雪色（RGBA）
        self.snow_bytes = []                  # 同上，但已预混到背景（兜底用）
        self.snow_pal_levels = 9
        self.fog = [FOG_FAR + (FOG_NEAR - FOG_FAR) * (b / (Z_BUCKETS - 1.0))
                    for b in range(Z_BUCKETS)]

        self.pts = []                         # (x, y, z, q, role)
        self.snow = []                        # (u, v0, z, speed, q, phase)
        self.buckets = [[] for _ in range(Z_BUCKETS)]

        self.photo = tk.PhotoImage(width=1, height=1)
        self.photo_item = None
        self.star_item = None
        self.star_halo = None
        self.text_item = None
        self.hint_item = None
        self.hint_base = (124, 146, 176)
        self.hint_born = time.perf_counter()

        self.last = time.perf_counter()

        self._bind_keys()
        self.root.after(60, self.rebuild)
        self.job = self.root.after(FRAME_MS, self.tick)

    # ------------------------------------------------------------------
    # 生命周期 / 交互
    # ------------------------------------------------------------------
    def _bind_keys(self):
        r = self.root
        r.bind("<Escape>", self.quit)
        r.bind("<F11>", self.toggle_fullscreen)
        r.bind("<space>", self.toggle_pause)
        r.bind("<Left>", lambda e: self.set_turn(self.turn + 1.0))
        r.bind("<Right>", lambda e: self.set_turn(self.turn - 1.0))
        for i in range(len(STYLES)):
            r.bind(str(i + 1), lambda e, i=i: self.set_style(i))

    def toggle_fullscreen(self, _evt=None):
        try:
            cur = bool(self.root.attributes("-fullscreen"))
            self.root.attributes("-fullscreen", not cur)
        except tk.TclError:
            pass
        self.root.after(260, self.rebuild)

    def toggle_pause(self, _evt=None):
        self.paused = not self.paused
        self.last = time.perf_counter()   # 避免恢复时跳一大步

    def set_turn(self, seconds):
        self.turn = max(4.0, min(26.0, seconds))

    def set_style(self, index):
        if index == self.style_index:
            return
        cfg = STYLES[index]
        # 记住"现在屏幕上是什么色"，从这里开始往新配色过渡
        old_role = [tuple(c) if c is not None else None for c in self.role_rgb]
        old_bg = (self.bg_inner, self.bg_outer)

        self.style_index = index
        ribbon_changed = bool(cfg["ribbon"]) != self.has_ribbon

        if ribbon_changed:
            # 点数变了，几何必须重建；配色仍然从旧色开始插值
            self.has_ribbon = bool(cfg["ribbon"])
            self.role_rgb = [tuple(c) if c is not None else None for c in old_role]
            self.rebuild()
        else:
            self.canvas.configure(bg=cfg["bg"])
            self._apply_style(cfg)

        self.role_from = old_role
        self.role_to = [tuple(c) if c is not None else None for c in role_colors(cfg)]
        self.bg_from = old_bg
        self.bg_to = (hex2rgb(cfg["bg"]), hex2rgb(cfg["edge"]))
        self.fade_t = 0.0

    def quit(self, _evt=None):
        self.running = False
        try:
            if getattr(self, "job", None):
                self.root.after_cancel(self.job)
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # 场景搭建
    # ------------------------------------------------------------------
    def rebuild(self, attempt=0):
        if not self.running:
            return
        self.root.update_idletasks()
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if (w < 320 or h < 240) and attempt < 15:
            # 窗口还没成型，稍后重试，避免按错误分辨率排版
            self.root.after(120, lambda: self.rebuild(attempt + 1))
            return
        if w < 320 or h < 240:
            w, h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()

        cfg = STYLES[self.style_index]
        self.canvas.delete("all")
        self.canvas.configure(bg=cfg["bg"])
        self.W, self.H = w, h

        # 树舞台：4:5 等比放进窗口（不拉伸），底部留出提示文字的高度
        pad_y = min(96.0, max(48.0, h * 0.10))
        sh = min(h - pad_y, w / ASPECT)
        sw = sh * ASPECT
        self.pad_y = pad_y
        self.sw, self.sh = sw, sh
        self.ox = (w - sw) * 0.5
        self.oy = (h - pad_y - sh) * 0.5
        self.x_scale = sw / 1.6              # XLim [-0.8, 0.8]
        self.y_scale = sh / 1.7              # YLim [-0.8, 0.9]
        self.k = sh / BASE_H

        self._setup_surface(cfg)
        self._build_aura()                    # 依赖 _setup_surface 里定的 ss
        self._build_rim()
        self._build_star_glow()
        self._build_points(cfg)
        self._apply_style(cfg)
        self._apply_bg(self.bg_inner, self.bg_outer)
        self._build_overlay(cfg)

    def _build_aura(self):
        """树后的椭圆背光遮罩（8 位灰度，1 = 中心）。

        只跟舞台尺寸有关，所以每次 rebuild 算一次；颜色在 _apply_bg 里按风格叠。
        先在 1/8 尺寸上算再放大，边缘天然平滑，也省时间。
        """
        if not HAS_PIL:
            self.aura_mask = None
            return
        ww, hh = self.W * self.ss, self.H * self.ss
        sc = 8
        w2, h2 = max(2, ww // sc), max(2, hh // sc)
        cx = w2 * 0.5
        cy = (self.oy + self.sh * 0.55) / max(1.0, self.H) * h2
        rx = max(1.0, self.sh * 0.48 * 0.56 / max(1.0, self.W) * w2)
        ry = max(1.0, self.sh * 0.48 / max(1.0, self.H) * h2)
        data = bytearray(w2 * h2)
        i = 0
        for y in range(h2):
            dy = (y - cy) / ry
            for x in range(w2):
                d = math.hypot((x - cx) / rx, dy)
                data[i] = 0 if d >= 1.0 else int((1.0 - d) * 255.0)
                i += 1
        small = Image.frombytes("L", (w2, h2), bytes(data))
        mask = small.resize((ww, hh), Image.BILINEAR)
        # 这么淡又这么大的一片渐变，8 位上一定会出同心色带；叠一层看不出来的
        # 细噪点把台阶打散（噪声幅度远小于 1 个色阶，肉眼只当成空气的颗粒感）
        noise = Image.effect_noise((ww, hh), 9)
        self.aura_mask = ImageChops.add(mask, noise, scale=1.0, offset=-128)

    def _build_star_glow(self):
        """树尖柔光的蒙版。

        用一圈圈同心椭圆叠加会看到明显的台阶环，所以直接生成一张
        径向渐变的蒙版，画的时候按星星色 paste 上去，边缘干净。
        """
        if not HAS_PIL:
            self.star_mask = None
            return
        radius = max(6, int(0.10 * self.sh * self.ss))
        n = 64
        c = (n - 1) * 0.5
        data = bytearray(n * n)
        i = 0
        for y in range(n):
            dy = (y - c) / c
            for x in range(n):
                d = math.hypot((x - c) / c, dy)
                v = 0.0 if d >= 1.0 else (1.0 - d) ** 1.6
                data[i] = int(v * 255 * 0.30)
                i += 1
        m = Image.frombytes("L", (n, n), bytes(data))
        self.star_mask = m.resize((radius * 2, radius * 2), Image.BILINEAR)
        self.star_box = (int((self.ox + 0.8 * self.x_scale) * self.ss) - radius,
                         int((self.oy + (0.9 - 0.41) * self.y_scale) * self.ss) - radius)

    def _build_rim(self):
        """树形轮廓折线（全分辨率像素坐标）。

        用与点云同一条半径公式取最外沿，从左下沿左侧上到树尖、再从右侧下来。
        轮廓由几何本身决定，不随旋转抖动；上端细、下端略宽，像一层边光。
        """
        ss = self.ss
        xs_, ys_ = self.x_scale * ss, self.y_scale * ss
        ox, oy = self.ox * ss, self.oy * ss
        n = 30
        left, right = [], []
        for k in range(n + 1):
            h = 0.955 * (1.0 - k / n)                  # k=0 树尖，k=n 树底
            layer = (h * 7.0) % 1.0
            r = (1.0 - h) * 0.65 * (0.4 + 0.6 * (1.0 - layer) ** 0.7)
            half = r * 0.8                             # 轮廓处深度因子 d≈0.8
            y = oy + (0.9 - (h - 0.5) * 0.8) * ys_
            left.append((ox + (0.8 - half) * xs_, y))
            right.append((ox + (0.8 + half) * xs_, y))
        self.rim = list(reversed(left)) + right
        self.rim_n = n

    def _setup_surface(self, cfg):
        """准备离屏表面：优先 2 倍分辨率的 Pillow 位图，否则纯标准库 RGB 缓冲。"""
        bg = hex2rgb(cfg["bg"])
        self.bg_u8 = (clamp8(bg[0]), clamp8(bg[1]), clamp8(bg[2]))
        area = float(self.W * self.H)

        if self.backend == "pil":
            ss = SUPERSAMPLE if area * SUPERSAMPLE * SUPERSAMPLE <= SS_PIXEL_BUDGET else 1
        else:
            ss = 1
        self.ss = ss

        if self.backend == "pil":
            self.img = Image.new("RGB", (self.W * ss, self.H * ss), self.bg_u8)
            # 用 RGBA 画笔，才能像网页那样"叠出"层次
            self.draw = ImageDraw.Draw(self.img, "RGBA")
            self.mask = self._build_mask()
            self.bloom_on = area <= BLOOM_MAX_PIXELS
        else:
            self.bw, self.bh = self.W, self.H
            fill = bytes(self.bg_u8) * (self.bw * self.bh)
            self.buf = bytearray(fill)
            self.buf_fill = fill
            self.mask = None
            self.bg_img = None
            self.bloom_on = False

        self.ppm_head = b"P6\n%d %d\n255\n" % (self.W, self.H)
        self.photo_item = self.canvas.create_image(0, 0, image=self.photo, anchor="nw")

    def _build_mask(self):
        """径向渐晕遮罩（灰度，0 = 中心，255 = 边缘）。

        只跟尺寸有关、与配色无关，所以每次 rebuild 只算一次；
        换风格时改的是作用在遮罩上的调色 LUT。
        先按 1/8 生成再放大，既快又天然平滑。
        """
        ww, hh = self.W * self.ss, self.H * self.ss
        sc = 8
        w2, h2 = max(2, ww // sc), max(2, hh // sc)
        cx, cy = w2 * 0.5, h2 * 0.44
        rad = math.hypot(w2, h2) * 0.62
        data = bytearray(w2 * h2)
        i = 0
        for y in range(h2):
            dy = y - cy
            for x in range(w2):
                d = math.hypot(x - cx, dy) / rad
                data[i] = 255 if d >= 1.0 else int(d * 255.0)
                i += 1
        small = Image.frombytes("L", (w2, h2), bytes(data))
        return small.resize((ww, hh), Image.BILINEAR)

    def _ramp_lut(self, stops, channel):
        """把遮罩值 0..255 映射成某个通道的颜色，4 个停靠点线性插值。"""
        lut = []
        for v in range(256):
            t = v / 255.0
            if t <= 0.34:
                a, b, u = stops[0][channel], stops[1][channel], t / 0.34
            elif t <= 0.72:
                a, b, u = stops[1][channel], stops[2][channel], (t - 0.34) / 0.38
            else:
                a, b, u = stops[2][channel], stops[3][channel], (t - 0.72) / 0.28
            lut.append(clamp8(a + (b - a) * u))
        return lut              # 遮罩是 "L" 模式，256 项即可

    def _apply_bg(self, inner, outer):
        """按当前中心色/边缘色重算背景渐变图。约 5ms，只在换色时调用。"""
        self.bg_inner, self.bg_outer = inner, outer
        self.bg_u8 = (clamp8(inner[0]), clamp8(inner[1]), clamp8(inner[2]))
        if self.mask is None:
            return
        haze = lighten(inner, 0.10)
        mid = lerp3(inner, outer, 0.55)
        stops = (haze, inner, mid, outer)
        self.bg_img = Image.merge("RGB", (
            self.mask.point(self._ramp_lut(stops, 0)),
            self.mask.point(self._ramp_lut(stops, 1)),
            self.mask.point(self._ramp_lut(stops, 2)),
        ))
        lum = 0.299 * inner[0] + 0.587 * inner[1] + 0.114 * inner[2]
        self.bloom_light = lum > 128.0

        # 树体背光：深底叠一层同色系柔光，浅底叠一层冷影。
        # 直接烘进背景图里，每帧零成本；颜色跟随换风格时的插值一起走。
        if self.aura_mask is not None:
            if self.bloom_light:
                tint = (clamp8(inner[0] * 0.82), clamp8(inner[1] * 0.87),
                        clamp8(inner[2] * 0.93))
                amax = 0.24
            else:
                c = lighten(self.role_rgb[2], 0.10)
                tint = (clamp8(c[0]), clamp8(c[1]), clamp8(c[2]))
                amax = AURA_ALPHA
            self.bg_img.paste(tint, (0, 0), self.aura_mask.point(lambda v: int(v * amax)))

        # 最终尺寸的背景副本：浅底做"压暗泛光"时要拿它当基准
        self.bg_flat = (self.bg_img.resize((self.W, self.H), Image.BILINEAR)
                        if self.ss > 1 else self.bg_img)
        # 泛光尺寸下的背景：深底做加色泛光时先把它减掉，
        # 只让"粒子"发光，不让整块背景跟着一起被提亮（否则树会被雾罩住）
        sw2 = max(2, self.W // BLOOM_FACTOR)
        sh2 = max(2, self.H // BLOOM_FACTOR)
        self.glow_base = self.bg_flat.resize((sw2, sh2), Image.BILINEAR)

    def _build_points(self, cfg):
        pts_data, snow_data = build_geometry(cfg)
        k = self.k

        # 每个点：位置 + 屏幕半径系数（随深度用 sqrt(d) 缩放时再乘）+ 角色
        self.pts = [
            (pts_data["x"][i], pts_data["y"][i], pts_data["z"][i],
             RADIUS_K * k * math.sqrt(pts_data["size"][i]),
             pts_data["role"][i])
            for i in range(len(pts_data["x"]))
        ]

        self.snow = [
            (snow_data["u"][i], snow_data["v"][i], snow_data["z"][i],
             snow_data["speed"][i],
             RADIUS_K * k * math.sqrt(snow_data["size"][i] * snow_data["depth"][i]),
             snow_data["phase"][i])
            for i in range(SNOW_POOL)
        ]

        # 雪的数量跟着窗口面积走，密度和网页一致（每 2200 px² 一颗）
        want = int(round(self.W * self.H / float(SNOW_AREA_PER_FLAKE)))
        self.snow_count = max(SNOW_MIN, min(SNOW_POOL, want))

        self.bloom_lut = [clamp8(v * BLOOM_LUT_MAX * cfg["glow"])
                          for v in range(256)] * 3

    def _apply_style(self, cfg):
        """应用配色：粒子调色表 + 标题颜色（背景由 _apply_bg 单独负责）。"""
        self.cfg = cfg
        self.base_alpha = cfg["alpha"]
        # 浅底用柔焦（向模糊副本混合）而不是加色：混合只会降低局部对比，
        # 不会把画面推向纯白，也不会像"压暗"那样让粒子边缘更硬
        self.bloom_mix = min(0.42, 0.16 + 0.12 * cfg["glow"])
        self._bake_pal()
        self._update_overlay_colors(cfg)

    def _bake_pal(self):
        """把「当前配色 × 深度雾 × 深度明暗 × 基础透明度」烘成查表，绘制时零计算。"""
        a = self.base_alpha
        breath_phase = self.time * 0.8
        pal, halo = [], []
        for b in range(Z_BUCKETS):
            fog = self.fog[b]
            t = b / (Z_BUCKETS - 1.0)
            # 装饰球按深度层做一次极慢的呼吸（同层同相），幅度只有 ±6%
            breath = 0.94 + 0.06 * math.sin(breath_phase + b * 0.7)
            row, hrow = [], []
            for role in range(ROLE_COUNT):
                c = self.role_rgb[role]
                if c is None:
                    row.append((0, 0, 0, 0))
                    hrow.append((0, 0, 0, 0))
                    continue
                al = a * fog * ROLE_ALPHA.get(role, 1.0)
                if ROLE_DECOR <= role < ROLE_DECOR + N_DECOR_ROLES:
                    al *= breath
                # 同一层里再按前后调明暗：远层融进背景，近层提亮，树才有体积
                cc = shade_depth(c, self.bg_u8, t)
                row.append((clamp8(cc[0]), clamp8(cc[1]), clamp8(cc[2]), clamp8(al * 255.0)))
                # 装饰灯珠的光斑色：同一颗色提亮后、压到 30% 不透明度，先铺再压珠体
                hc = lighten(cc, 0.45)
                hrow.append((clamp8(hc[0]), clamp8(hc[1]), clamp8(hc[2]),
                             clamp8(al * 0.30 * 255.0)))
            pal.append(row)
            halo.append(hrow)
        self.pal = pal
        self.pal_halo = halo

        # 兜底光栅：预混到背景色上的实色（无 alpha），同样按深度分层
        premix = []
        for b in range(Z_BUCKETS):
            t = b / (Z_BUCKETS - 1.0)
            row = [b"\0\0\0"] * ROLE_COUNT
            for role in range(ROLE_COUNT):
                c = self.role_rgb[role]
                if c is None:
                    continue
                cc = shade_depth(c, self.bg_u8, t)
                f = over(cc, self.bg_u8, a)
                row[role] = bytes((clamp8(f[0]), clamp8(f[1]), clamp8(f[2])))
            premix.append(row)
        self.pal_bytes = premix

        # 雪的 9 档透明度：出入画面时逐点挑一档，避免每点新建元组
        snow_c = hex2rgb(self.cfg["snow"])
        rgba, prem = [], []
        for i in range(self.snow_pal_levels):
            t = i / (self.snow_pal_levels - 1.0)
            al = a * t * 0.80
            rgba.append((clamp8(snow_c[0]), clamp8(snow_c[1]), clamp8(snow_c[2]),
                         clamp8(al * 255.0)))
            f = over(snow_c, self.bg_u8, al)
            prem.append(bytes((clamp8(f[0]), clamp8(f[1]), clamp8(f[2]))))
        self.snow_pal = rgba
        self.snow_bytes = prem

    def _build_overlay(self, cfg):
        """星星 / 标题 / 提示：少量图元，直接叠在图像之上（和网页一样始终在最前）。"""
        c = self.canvas
        ox, oy = self.ox, self.oy
        xs_, ys_ = self.x_scale, self.y_scale
        k = self.k

        # 树顶星（不做透视，与网页 fill() 画在数据坐标里一致）
        star_cy = 0.41
        def star_coords(scale):
            coords = []
            for dx, dy in star_shape(scale):
                coords += [ox + (dx + 0.8) * xs_, oy + (0.9 - (star_cy + dy)) * ys_]
            return coords

        # 星星本体用 Tk 图元（没有 alpha，画不出渐变光晕）；柔光核在
        # _paint_pil 里用一张径向渐变蒙版画进图里，会被泛光一起放大
        self.star_halo = None
        self.star_item = c.create_polygon(star_coords(1.12), fill=cfg["star"], outline="")

        # 标题：位置与字号都跟网页的 47 * k 一致
        fs = max(14, int(47.0 * k))
        family = self._pick_font("French Script MT", "Segoe Script",
                                 "Brush Script MT", "Georgia")
        self.text_item = c.create_text(
            ox + 0.8 * xs_, oy + (0.9 - 0.65) * ys_,
            text="Merry Christmas", fill=cfg["text"],
            font=(family, -fs), anchor="center")

        # 底部提示：颜色由背景和文字色混合而来，深浅底都能读
        hfs = max(10, int(13.0 * k))
        hfamily = self._pick_font("Microsoft YaHei UI", "TkDefaultFont")
        hint_y = oy + self.sh + self.pad_y * 0.55
        self.hint_item = c.create_text(
            ox + 0.8 * xs_, hint_y,
            text="风格 %d · %s      1-6 切换      空格 暂停      ← → 转速      F11 全屏      ESC 退出"
                 % (self.style_index + 1, cfg["name"]),
            fill=hx(self.hint_base),
            font=(hfamily, -hfs), anchor="center")
        self.hint_born = time.perf_counter()
        self._update_overlay_colors(cfg)

    def _update_overlay_colors(self, cfg):
        """星星 / 标题 / 提示随风格换色（这几项没有过渡，粒子与背景负责"渐变"）。"""
        if self.star_item is None:
            return
        try:
            # 提示色 = 文字色压到背景上，浅底深灰、深底浅灰
            self.hint_base = over(hex2rgb(cfg["text"]), self.bg_u8, 0.55)
            self.canvas.itemconfigure(self.star_item, fill=cfg["star"])
            self.canvas.itemconfigure(
                self.hint_item,
                text="风格 %d · %s      1-6 切换      空格 暂停      ← → 转速      F11 全屏      ESC 退出"
                     % (self.style_index + 1, cfg["name"]))
            self.canvas.itemconfigure(self.text_item, fill=cfg["text"])
            self.canvas.itemconfigure(self.hint_item, fill=hx(self.hint_base))
        except tk.TclError:
            pass

    def _pick_font(self, *candidates):
        """取本机装了的第一个字体；都没有就用 Tk 默认字体。"""
        try:
            installed = set(f.lower() for f in tkfont.families(self.root))
        except Exception:
            return candidates[-1]
        for name in candidates:
            if name.lower() in installed:
                return name
        return candidates[-1]

    # ------------------------------------------------------------------
    # 动画
    # ------------------------------------------------------------------
    def tick(self):
        if not self.running:
            return
        t_start = time.perf_counter()
        try:
            self.animate()
            if self.frame % 4 == 0:
                self._fade_hint()
        except tk.TclError:
            pass                              # 图元失效时跳过这一帧
        except Exception as exc:              # noqa: BLE001
            # 单帧异常不至于把动画彻底卡死：报一次，连续失败才停
            self.err = getattr(self, "err", 0) + 1
            if self.err == 1:
                print("渲染异常：%r" % (exc,))
            if self.err > 60:
                return
        self.frame += 1
        if self.frame % 20 == 0:
            self._check_size()

        elapsed = (time.perf_counter() - t_start) * 1000.0
        delay = FRAME_MS - elapsed
        try:
            self.job = self.root.after(max(1, int(delay)), self.tick)
        except tk.TclError:
            pass

    def _check_size(self):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w > 320 and h > 240 and (abs(w - self.W) > 3 or abs(h - self.H) > 3):
            self.rebuild()

    def _advance_fade(self, dt):
        """换风格的颜色过渡：配色每帧插值，背景每 FADE_BG_STEPS 帧重算一次。"""
        if self.fade_t >= 1.0:
            return
        self.fade_t = min(1.0, self.fade_t + dt / FADE_SEC)
        e = smoothstep(self.fade_t)
        if self.role_from and self.role_to:
            for i in range(min(len(self.role_from), len(self.role_to))):
                a = self.role_from[i]
                b = self.role_to[i]
                if a is None or b is None:
                    continue
                self.role_rgb[i] = lerp3(a, b, e)
        self._bake_pal()
        if self.backend == "pil" and (self.frame % FADE_BG_STEPS == 0 or self.fade_t >= 1.0):
            inner = lerp3(self.bg_from[0], self.bg_to[0], e)
            outer = lerp3(self.bg_from[1], self.bg_to[1], e)
            self._apply_bg(inner, outer)
            self._update_overlay_colors(self.cfg)

    def animate(self):
        now = time.perf_counter()
        dt = now - self.last
        self.last = now
        if dt > 0.10:                         # 卡顿后不要一次跳太远
            dt = 0.10
        if not self.paused:
            self.rot = (self.rot + TAU * dt / self.turn) % TAU
            self.time += dt                   # 雪花与旋转共用同一条时间轴
        if not self.pts:
            return

        if self.fade_t < 1.0:
            self._advance_fade(dt)
        elif self.frame % 5 == 0:
            self._bake_pal()                  # 装饰球的呼吸按 200ms 一档推进

        ca = math.cos(self.rot)
        sa = math.sin(self.rot)
        ss = self.ss
        xs_ = self.x_scale * ss
        ys_ = self.y_scale * ss
        ox = self.ox * ss
        oy = self.oy * ss
        vw = self.W * ss
        vh = self.H * ss
        sqrt = math.sqrt
        bk = Z_BUCKETS / 2.3
        buckets = self.buckets
        for b in buckets:
            b.clear()

        # 1) 旋转 + 透视投影，同时按深度分桶（桶内无序，桶间即前后关系）
        #    这里保留浮点坐标与浮点半径，交给抗锯齿渲染，避免取整造成的抖动
        for x, y, z, q, role in self.pts:
            xr = x * ca - z * sa
            zr = z * ca + x * sa
            d = 2.0 / (2.5 - zr)
            sx = (xr * d + 0.8) * xs_ + ox
            sy = (0.9 - y * d) * ys_ + oy
            b = int((zr + 1.15) * bk)
            if b < 0:
                b = 0
            elif b >= Z_BUCKETS:
                b = Z_BUCKETS - 1
            buckets[b].append((sx, sy, q * sqrt(d) * ss, role))

        # 2) 雪花：铺满整个窗口，上下两端淡入淡出，落下的同时极慢地横向飘移
        snow_back, snow_front = [], []
        t = self.time
        edge = 0.12
        levels = self.snow_pal_levels - 1
        for i in range(self.snow_count):
            u, v0, z, spd, q, ph = self.snow[i]
            v = v0 + t * spd
            v -= int(v)                        # 取小数部分，等价于 mod 1
            if v < edge:
                f = v / edge
            elif v > 1.0 - edge:
                f = (1.0 - v) / edge
            else:
                f = 1.0
            lvl = int(f * f * (3.0 - 2.0 * f) * levels + 0.5)
            if lvl <= 0:
                continue
            drift = math.sin(t * 0.32 + ph) * 0.006 + 0.006
            px = (u + drift) * vw
            py = v * vh
            item = (px, py, q * ss, lvl)
            if z >= 0:
                snow_front.append(item)
            else:
                snow_back.append(item)

        # 3) 由远及近绘制 + 上传这一帧
        if self.backend == "pil":
            data = self._paint_pil(snow_back, snow_front)
        else:
            data = self._paint_buffer(snow_back, snow_front)
        self.photo = tk.PhotoImage(data=self.ppm_head + data, format="ppm")
        self.canvas.itemconfigure(self.photo_item, image=self.photo)

    def _paint_pil(self, snow_back, snow_front):
        """2 倍分辨率绘制 → 盒式降采样 → 泛光。

        所有粒子都用 RGBA 画笔，与网页的 globalAlpha 合成一致：
        重叠处会逐层加深，树冠才是"密的更实、疏的透光"的层次感，而不是一片平涂。
        """
        ss = self.ss
        img = self.img
        if self.bg_img is not None:
            img.paste(self.bg_img, (0, 0))
        else:
            img.paste(self.bg_u8, (0, 0, self.W * ss, self.H * ss))
        da = self.draw
        pal = self.pal
        snow_pal = self.snow_pal

        for px, py, r, lvl in snow_back:
            da.ellipse((px - r, py - r, px + r, py + r), fill=snow_pal[lvl])

        halo = self.pal_halo
        deco_end = ROLE_DECOR + N_DECOR_ROLES
        for b in range(Z_BUCKETS):
            row = pal[b]
            pts_b = self.buckets[b]

            # 装饰灯珠先铺一层 2.2 倍的淡色光斑（同一层里先铺、再压珠体），
            # 灯珠会"亮起来"，但不会因为加大点径而糊成硬块
            hrow = halo[b]
            for sx, sy, r, role in pts_b:
                if ROLE_DECOR <= role < deco_end:
                    rr = r if r > 0.45 else 0.45
                    rr *= 2.2
                    da.ellipse((sx - rr, sy - rr, sx + rr, sy + rr), fill=hrow[role])

            for sx, sy, r, role in pts_b:
                da.ellipse((sx - r, sy - r, sx + r, sy + r), fill=row[role])

        # 树形轮廓：一道宽而淡的边光，贴着外沿但不成一根线（浅底不描，改靠冷影）
        if self.rim and not self.bloom_light:
            c = lighten(self.role_rgb[2], 0.20)
            da.line(self.rim, fill=(clamp8(c[0]), clamp8(c[1]), clamp8(c[2]), 26),
                    width=max(4, int(14 * self.k * ss)), joint="curve")

        # 树尖的柔光核：让视线沿树身收到顶端（Tk 图元没有 alpha，只能画进图里）
        if self.star_mask is not None:
            sc = lighten(hex2rgb(self.cfg["star"]), 0.06)
            img.paste((clamp8(sc[0]), clamp8(sc[1]), clamp8(sc[2])),
                      self.star_box, self.star_mask)

        for px, py, r, lvl in snow_front:
            da.ellipse((px - r, py - r, px + r, py + r), fill=snow_pal[lvl])

        out = img.reduce(ss) if ss > 1 else img

        # 泛光：缩到 1/5 再放大，本身就是低频模糊；加色叠加只提亮不压暗，
        # 所以是"粒子在发光"，不是"整体发灰"。
        if self.bloom_on and self.bloom_lut is not None:
            sw2 = max(2, self.W // BLOOM_FACTOR)
            sh2 = max(2, self.H // BLOOM_FACTOR)
            if self.bloom_light:
                # 浅底：加色会把整幅画冲成一片白，压暗又会让粒子边缘更硬，
                # 所以用柔焦——向"模糊副本"混合，只降局部对比，像隔着毛玻璃看
                blur = out.resize((sw2, sh2), Image.BILINEAR)
                blur = blur.resize((self.W, self.H), Image.BILINEAR)
                out = Image.blend(out, blur, self.bloom_mix)
            else:
                # 深底：缩到 1/5 再放大本身就是低频模糊；先减掉背景，
                # 加色的就只有粒子本身，暗部不会被整片抬灰
                small = out.resize((sw2, sh2), Image.BILINEAR)
                if self.glow_base is not None:
                    small = ImageChops.subtract(small, self.glow_base)
                glow = small.point(self.bloom_lut).resize((self.W, self.H), Image.BILINEAR)
                out = ImageChops.add(out, glow)

        return out.tobytes()

    def _paint_buffer(self, snow_back, snow_front):
        """纯标准库兜底：整数光栅（无抗锯齿、无泛光，但仍是全量一万多个点）。"""
        buf = self.buf
        buf[:] = self.buf_fill
        bw, bh = self.bw, self.bh
        span = SPAN
        pal = self.pal_bytes
        snow_cols = self.snow_bytes

        def disc(fx, fy, fr, col):
            r = int(fr + 0.5)
            if r < 1:
                r = 1
            elif r > 8:
                r = 8
            sx = int(fx + 0.5)
            sy = int(fy + 0.5)
            if sx - r < 0 or sx + r >= bw or sy - r < 0 or sy + r >= bh:
                return                     # 出界的点整颗跳过，避免跨行串色
            row = (sy - r) * bw + sx
            for half in span[r]:
                o = (row - half) * 3
                n = half + half + 1
                buf[o:o + n * 3] = col * n
                row += bw

        # 后层雪 → 14 个深度层（每层一张调色表）→ 前层雪
        for fx, fy, fr, lvl in snow_back:
            disc(fx, fy, fr, snow_cols[lvl])
        for b, entry in enumerate(self.buckets):
            row = pal[b]
            for fx, fy, fr, key in entry:
                disc(fx, fy, fr, row[key])
        for fx, fy, fr, lvl in snow_front:
            disc(fx, fy, fr, snow_cols[lvl])
        return bytes(buf)

    def _fade_hint(self):
        """提示文字 6 秒后淡出（渲染缓冲是静态的，这里用 Tk 的颜色插值）。"""
        if self.hint_item is None:
            return
        t = time.perf_counter() - self.hint_born
        if t <= 6.0:
            return
        bg = self.bg_u8
        k = min(1.0, (t - 6.0) / 1.5)
        self.canvas.itemconfigure(
            self.hint_item, fill=hx(over(self.hint_base, bg, 1.0 - k)))


# --------------------------------------------------------------------------
def enable_hidpi():
    """Windows 高分屏下按物理像素绘制，避免画面发虚（失败也不影响运行）。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def main():
    enable_hidpi()
    argv = sys.argv[1:]
    windowed = "--window" in argv or "-w" in argv
    style = 0
    if "--style" in argv:
        try:
            style = int(argv[argv.index("--style") + 1]) - 1
        except (IndexError, ValueError):
            style = 0

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print("无法创建窗口（%s）。请确认系统已安装 tkinter。" % exc)
        return

    root.title("Merry Christmas · 圣诞快乐")
    root.configure(bg=STYLES[style % len(STYLES)]["bg"])
    if windowed:
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        hh = int(sh * 0.82)
        root.geometry("%dx%d+%d+%d" % (int(hh * ASPECT), hh,
                                       int((sw - hh * ASPECT) / 2), int(sh * 0.09)))
    else:
        root.attributes("-fullscreen", True)
    root.update_idletasks()

    scene = Scene(root, style)
    root.protocol("WM_DELETE_WINDOW", scene.quit)
    root.mainloop()


if __name__ == "__main__":
    main()
