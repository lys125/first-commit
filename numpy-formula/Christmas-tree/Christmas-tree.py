# -*- coding: utf-8 -*-
"""
圣诞树 · 粒子渲染
=================
用几十万个发光粒子堆出一棵分层圣诞树：下宽上窄的三角形树体、层叠下垂的树枝、
彩色树叶与彩色树干、树顶一颗粉色爱心星，HDR + 多级 Bloom 光晕、星辰夜空。

用法:
    python 圣诞树.py                          # 打开实时窗口（鼠标拖动旋转 / 滚轮缩放）
    python 圣诞树.py --shot tree.png          # 离屏渲染一张图后退出
    python 圣诞树.py --shot a.png --time 3.4  # 指定时间点（影响闪烁与自转）
    python 圣诞树.py --frames 120 --outdir frames       # 渲染 120 帧 PNG 序列（静态树）
    python 圣诞树.py --frames 110 --form -1 --outdir f  # 序列带“粒子聚集成形”动画
    python 圣诞树.py --form 0.0               # 粒子散开状态（看“粒子聚集”前的样子）
    python 圣诞树.py --shot card.png --title "Merry Christmas|To: 你"  # 左侧贺卡文字

按键: 空格 暂停自转 / F 复位视角 / S 截图 / H HUD / ESC 退出
依赖: pip install moderngl glfw numpy pillow
"""
from __future__ import annotations

import argparse
import math
import os
import time

import numpy as np

TAU = math.pi * 2.0

# --------------------------------------------------------------- 基础数学
def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / max(1e-9, (e1 - e0)), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def perspective(fovy_deg, aspect, near, far):
    f = 1.0 / math.tan(math.radians(fovy_deg) * 0.5)
    m = np.zeros((4, 4), np.float32)
    m[0, 0] = f / aspect
    m[1, 1] = f
    m[2, 2] = (far + near) / (near - far)
    m[2, 3] = 2.0 * far * near / (near - far)
    m[3, 2] = -1.0
    return m


def look_at(eye, target, up=(0.0, 1.0, 0.0)):
    eye = np.asarray(eye, np.float64)
    target = np.asarray(target, np.float64)
    up = np.asarray(up, np.float64)
    fwd = target - eye
    fwd /= np.linalg.norm(fwd)
    side = np.cross(fwd, up)
    side /= max(1e-9, np.linalg.norm(side))
    up2 = np.cross(side, fwd)
    m = np.eye(4, dtype=np.float32)
    m[0, :3] = side
    m[1, :3] = up2
    m[2, :3] = -fwd
    m[0, 3] = -side.dot(eye)
    m[1, 3] = -up2.dot(eye)
    m[2, 3] = fwd.dot(eye)
    return m


def set_u(prog, name, value):
    try:
        u = prog[name]
    except KeyError:
        return
    try:
        if isinstance(value, (tuple, list)) and len(value) == 4:
            u.value = tuple(float(v) for v in value)
        elif isinstance(value, np.ndarray):
            u.write(value.astype("f4").tobytes())
        elif isinstance(value, (tuple, list)):
            u.value = tuple(float(v) for v in value)
        else:
            u.value = float(value)
    except Exception:
        pass


# --------------------------------------------------------------- 配色
def lerp_stops(stops, t):
    """stops: [(t, (r,g,b)), ...]  ->  (n,3)"""
    t = np.clip(t, 0.0, 1.0)
    out = np.zeros((t.size, 3), np.float32)
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        m = (t >= t0) & (t <= t1)
        k = ((t[m] - t0) / max(1e-9, (t1 - t0)))[:, None]
        out[m] = np.array(c0, np.float32) * (1 - k) + np.array(c1, np.float32) * k
    out[t < stops[0][0]] = np.array(stops[0][1], np.float32)
    out[t > stops[-1][0]] = np.array(stops[-1][1], np.float32)
    return out


# 树叶：底部深绿 -> 青绿 -> 青蓝 -> 紫 -> 品红
LEAF_STOPS = [
    (0.00, (0.14, 0.92, 0.22)),
    (0.26, (0.05, 0.92, 0.40)),
    (0.46, (0.10, 0.86, 0.74)),
    (0.66, (0.30, 0.62, 1.00)),
    (0.84, (0.74, 0.36, 1.00)),
    (1.00, (1.00, 0.42, 0.78)),
]
# 树干：琥珀 -> 金 -> 玫瑰（彩色树干）
TRUNK_STOPS = [
    (0.00, (0.95, 0.42, 0.16)),
    (0.45, (1.00, 0.74, 0.28)),
    (0.75, (1.00, 0.55, 0.55)),
    (1.00, (0.92, 0.42, 0.92)),
]
GROUND_STOPS = [
    (0.00, (0.60, 0.78, 1.00)),
    (0.55, (0.78, 0.88, 1.00)),
    (1.00, (1.00, 0.80, 0.94)),
]


# --------------------------------------------------------------- 粒子树
class XmasTree:
    """分层锥形树体 + 彩色树干 + 雪地 + 粉色爱心星"""

    H = 2.92          # 树高
    R0 = 1.52         # 底部半径
    TIERS = 8         # 层数
    BASE_Y = -0.34    # 地面高度

    def __init__(self, seed: int = 20241225, n_leaf: int = 210000,
                 n_trunk: int = 16000, n_ground: int = 34000,
                 n_heart: int = 30000, n_dust: int = 12000,
                 n_snowfield: int = 60000, snow_r: float = 4.8):
        self.snow_r = float(snow_r)
        t0 = time.perf_counter()
        rng = np.random.default_rng(seed)
        P, C, S = [], [], []

        # ---------------- 树叶（分层锥体：每层一条外扩的裙边） ----------------
        step = self.H / self.TIERS
        counts = []
        for k in range(self.TIERS):
            y0 = k * step * 0.94
            r0 = self.R0 * max(0.0, 1.0 - y0 / self.H) ** 0.92
            counts.append(max(1.0, r0 * step))
        counts = np.array(counts, np.float64)
        counts = np.maximum(6000, (counts / counts.sum() * n_leaf)).astype(int)

        xs, ys, zs, ts, rims, angs, us = [], [], [], [], [], [], []
        for k in range(self.TIERS):
            m = int(counts[k])
            y0 = k * step * 0.94
            y1 = y0 + step * 1.26
            r0 = self.R0 * max(0.06, 1.0 - y0 / self.H) ** 0.92
            r1 = r0 * 0.50
            u = rng.random(m) ** 0.78           # 0=上沿 1=下沿，下沿更密
            q = rng.random(m) ** 0.62           # 0=中轴 1=边缘
            ang = rng.uniform(0.0, TAU, m) + k * 0.55

            rr = (r1 + (r0 - r1) * u ** 1.20) * q
            droop = 0.20 * (q ** 2.2) * (0.35 + 0.65 * u)
            yy = y0 + (y1 - y0) * u - droop + rng.normal(0.0, 0.010, m)
            xx = rr * np.cos(ang) + rng.normal(0.0, 0.008, m)
            zz = rr * np.sin(ang) + rng.normal(0.0, 0.008, m)

            xs.append(xx); ys.append(yy); zs.append(zz)
            ts.append(np.clip(yy / self.H, 0.0, 1.0))
            rims.append(q)
            angs.append(ang)
            us.append(u)

        xx = np.concatenate(xs); yy = np.concatenate(ys); zz = np.concatenate(zs)
        t = np.concatenate(ts); q = np.concatenate(rims); ang = np.concatenate(angs)
        uu = np.concatenate(us)
        n_leaf = yy.size
        self.n_leaf = int(n_leaf)

        # 树顶收拢成尖
        tip = smoothstep(0.90, 1.00, yy / self.H)
        shrink = 1.0 - 0.55 * tip
        xx *= shrink
        zz *= shrink

        # 侧向色相扰动：左右两侧层次更丰富
        t = np.clip(t + 0.055 * np.sin(2.0 * ang), 0.0, 1.0)
        col = lerp_stops(LEAF_STOPS, t)

        # 提高饱和度：往色相方向拉开，避免叠加后发白
        gray = col.mean(axis=1, keepdims=True)
        col = np.clip(gray + (col - gray) * 1.55, 0.0, 1.0)

        rim = smoothstep(0.70, 1.0, q)
        bri = (0.52 + 0.62 * rim + 0.26 * rng.random(n_leaf)) * (0.78 + 0.42 * (1.0 - t))
        # 每层裙边最外沿一圈更亮（枝尖）
        edge_k = smoothstep(0.78, 1.0, uu)
        tipw = rim * edge_k
        bri *= (0.68 + 1.60 * tipw)
        col = col * bri[:, None]

        # 金色小灯
        lamp = rng.random(n_leaf) < 0.045
        col[lamp] = (np.array([1.0, 0.78, 0.34], np.float32)
                     * (0.55 + 0.45 * rng.random(int(lamp.sum())))[:, None])
        size = (0.85 + 0.95 * rng.random(n_leaf) + 0.5 * rim + 0.55 * tipw).astype(np.float32)
        size[lamp] += 0.9

        P.append(np.stack([xx, yy, zz], 1).astype(np.float32))
        C.append(col.astype(np.float32))
        S.append(size)
        self.leaf_pos, self.leaf_col, self.leaf_size = P[0], C[0], S[0]

        # ---------------- 树干（彩色） ----------------
        ty = self.BASE_Y + rng.random(n_trunk) ** 0.85 * (0.16 - self.BASE_Y)
        th = rng.uniform(0.0, TAU, n_trunk)
        tyn = (ty - self.BASE_Y) / (0.16 - self.BASE_Y)
        tr = 0.098 * (1.0 - 0.42 * tyn) * (0.30 + 0.70 * rng.random(n_trunk) ** 0.45)
        tcol = lerp_stops(TRUNK_STOPS, tyn * 0.55)
        grain = 0.45 + 0.55 * np.abs(np.sin(ty * 26.0 + th * 3.0))
        topfade = np.clip((0.16 - ty) / 0.055, 0.0, 1.0) ** 0.6
        tb = (0.13 + 0.24 * rng.random(n_trunk)) * grain * topfade
        tcol = np.clip(tcol * 0.55 + np.array([0.55, 0.30, 0.10], np.float32) * 0.55, 0.0, 1.0)
        tcol = tcol * tb[:, None]
        P.append(np.stack([tr * np.cos(th), ty, tr * np.sin(th)], 1).astype(np.float32))
        C.append(tcol.astype(np.float32))
        S.append((0.9 + 1.1 * rng.random(n_trunk)).astype(np.float32))

        # ---------------- 雪地 + 光环 ----------------
        gr = 3.05 * np.sqrt(rng.random(n_ground))
        ga = rng.uniform(0.0, TAU, n_ground)
        gy = self.BASE_Y + rng.normal(0.0, 0.012, n_ground) + 0.10 * np.exp(-(gr / 0.9) ** 2)
        gk = np.exp(-(gr / 1.15) ** 2)
        gcol = lerp_stops(GROUND_STOPS, np.clip(gr / 3.2, 0.0, 1.0))
        gb = (0.012 + 0.26 * gk) * (0.45 + 0.75 * rng.random(n_ground))
        # 两圈亮环
        for rr, wd, gain in ((0.88, 0.030, 26.0), (1.38, 0.032, 20.0), (1.86, 0.036, 12.0)):
            ring = np.abs(gr - rr) < wd
            gb[ring] *= gain
        gcol = gcol * gb[:, None]
        P.append(np.stack([gr * np.cos(ga), gy, gr * np.sin(ga)], 1).astype(np.float32))
        C.append(gcol.astype(np.float32))
        S.append((0.75 + 1.25 * rng.random(n_ground)).astype(np.float32))


        # ---------------- 初始积雪：平面上的一层粒子雪毯 ----------------
        sf_r = self.snow_r * np.sqrt(rng.random(n_snowfield))
        sf_a = rng.uniform(0.0, TAU, n_snowfield)
        # 贴地薄层：中心因树根处积得厚一点而微微隆起，外围平铺
        sf_y = (self.BASE_Y + 0.004 + 0.018 * rng.random(n_snowfield) ** 2
                + 0.075 * np.exp(-(sf_r / 1.00) ** 2)
                + 0.010 * np.sin(sf_a * 7.0) * np.exp(-(sf_r / 1.6) ** 2))
        edge = np.clip((self.snow_r - sf_r) / (self.snow_r * 0.55), 0.0, 1.0)
        edge = edge * edge * (3.0 - 2.0 * edge)
        sf_col = lerp_stops(GROUND_STOPS, np.clip(sf_r / 4.2, 0.0, 1.0))
        sf_b = (0.070 + 0.280 * edge) * (0.45 + 0.85 * rng.random(n_snowfield))
        spark = rng.random(n_snowfield) < 0.06
        sf_b[spark] *= 3.6
        clump = rng.random(n_snowfield) < 0.03
        sf_col = sf_col * sf_b[:, None]
        P.append(np.stack([sf_r * np.cos(sf_a), sf_y, sf_r * np.sin(sf_a)], 1).astype(np.float32))
        C.append(sf_col.astype(np.float32))
        sfs = (1.70 + 2.40 * rng.random(n_snowfield)).astype(np.float32)
        sfs[spark] += 0.70
        sfs[clump] += 1.20
        S.append(sfs)

        # 独立的光环粒子：细而亮的三圈
        for rr, wd, gain, nring in ((0.70, 0.014, 1.15, 8000), (1.08, 0.016, 0.95, 7000),
                                    (1.44, 0.018, 0.70, 5000)):
            ra = rng.uniform(0.0, TAU, nring)
            rw = rr + 0.055 * np.sin(3.0 * ra + 1.1) + rng.normal(0.0, wd, nring)
            ry = self.BASE_Y + rng.normal(0.0, 0.006, nring)
            rc = lerp_stops(GROUND_STOPS, rw / 2.3) * (0.10 + 0.16 * rng.random((nring, 1))) * gain
            P.append(np.stack([rw * np.cos(ra), ry, rw * np.sin(ra)], 1).astype(np.float32))
            C.append(rc.astype(np.float32))
            S.append((0.9 + 1.3 * rng.random(nring)).astype(np.float32))

        # ---------------- 树顶粉色爱心星 ----------------
        hp, hc, hs = self._heart(rng, n_heart)
        P.append(hp)
        C.append(hc)
        S.append(hs)

        # ---------------- 空气尘埃 ----------------
        dr = 3.1 * np.sqrt(rng.random(n_dust))
        da = rng.uniform(0.0, TAU, n_dust)
        dy = self.BASE_Y + rng.random(n_dust) ** 0.75 * 4.3
        dcol = lerp_stops(LEAF_STOPS, np.clip(dy / 3.6, 0.0, 1.0)) * 0.10
        P.append(np.stack([dr * np.cos(da), dy, dr * np.sin(da)], 1).astype(np.float32))
        C.append(dcol.astype(np.float32))
        S.append((0.6 + 1.1 * rng.random(n_dust)).astype(np.float32))

        self.pos = np.concatenate(P).astype(np.float32)
        self.col = np.concatenate(C).astype(np.float32)
        self.size = np.concatenate(S).astype(np.float32)
        self.n = self.pos.shape[0]
        self.n_snowfield = int(n_snowfield)
        self.phase = rng.random(self.n).astype(np.float32)

        # 起点：整棵树按比例膨胀成更大的、带抖动的粒子云（聚集动画的起始形态）
        c0 = np.array([0.0, 1.30, 0.0], np.float32)
        scale0 = 1.75 + 0.85 * rng.random((self.n, 1))
        self.pos0 = (c0 + (self.pos - c0) * scale0
                     + rng.normal(0.0, 0.28, (self.n, 3))).astype(np.float32)

        print("[tree] %d 粒子 | 生成 %.2fs" % (self.n, time.perf_counter() - t0))

    # ---------------------------------------------------- 爱心
    def _heart(self, rng, n):
        # 经典隐式心形 (x^2+y^2-1)^3 - x^2 y^3 <= 0，拒绝采样
        pts = []
        need = n
        cx, cy, cz = 0.0, self.H + 0.34, 0.0
        scale = 0.235
        while need > 0:
            m = max(need * 3, 4000)
            u = rng.uniform(-1.35, 1.35, m)
            v = rng.uniform(-1.35, 1.15, m)
            f = (u * u + v * v - 1.0) ** 3 - u * u * v * v * v
            keep = f <= 0.0
            u, v = u[keep], v[keep]
            if u.size == 0:
                continue
            u, v = u[:need], v[:need]
            # 偏向外壳，中心更亮
            shell = rng.random(u.size) ** 0.55
            x = u * scale * (0.55 + 0.45 * shell)
            y = v * scale * (0.55 + 0.45 * shell)
            z = rng.normal(0.0, 0.052, u.size) * (0.35 + 0.65 * shell)
            pts.append(np.stack([x + cx, y + cy, z + cz], 1))
            need -= u.size
        pos = np.concatenate(pts).astype(np.float32)

        r = np.linalg.norm(pos[:, [0, 2]], axis=1)
        core = np.exp(-(r / 0.115) ** 2) * 0.75
        col = (np.array([1.00, 0.30, 0.62], np.float32)[None, :]
               * (0.85 + 0.55 * rng.random((pos.shape[0], 1))))
        col = col + core[:, None] * np.array([1.0, 0.85, 0.95], np.float32)[None, :]
        size = (1.0 + 1.5 * rng.random(pos.shape[0]) + 2.2 * core).astype(np.float32)
        return pos, col.astype(np.float32), size

    # ---------------------------------------------------- 叶面星星
    def leaf_stars(self, n, rng):
        """在树叶表面挑选发光星星的锚点：偏向外缘与较大粒子，星星贴着针叶闪。"""
        if n <= 0:
            z3 = np.zeros((0, 3), np.float32)
            z1 = np.zeros((0,), np.float32)
            return z3, z3, z3, z1, z1
        m = self.n_leaf
        lp = self.pos[:m]
        yy = lp[:, 1]
        rr = np.hypot(lp[:, 0], lp[:, 2])
        rad = self.R0 * np.maximum(0.08, 1.0 - np.clip(yy, 0.0, self.H) / self.H) ** 0.92
        shell = np.clip(rr / np.maximum(0.05, rad), 0.0, 1.0)      # 0 轴心 → 1 树冠外缘
        w = (0.10 + 0.90 * shell ** 2.5) * (0.30 + 0.70 * self.leaf_size[:m])
        w = w / w.sum()
        idx = rng.choice(m, size=n, replace=False, p=w)

        pos = lp[idx].astype(np.float32).copy()
        ax = np.maximum(np.hypot(pos[:, 0], pos[:, 2]), 1e-4)
        out = (0.012 + 0.030 * rng.random(n)).astype(np.float32)
        pos[:, 0] += pos[:, 0] / ax * out                  # 沿径向往外浮一点，别埋进针叶
        pos[:, 2] += pos[:, 2] / ax * out
        pos[:, 1] += (0.010 + 0.026 * rng.random(n)).astype(np.float32)

        pos0 = self.pos0[idx].astype(np.float32)
        hgt = np.clip(pos[:, 1] / self.H, 0.0, 1.0)
        tint = lerp_stops(LEAF_STOPS, hgt)
        col = tint * 0.22 + np.array([1.00, 0.94, 0.88], np.float32) * 0.78
        pick = rng.random(n)
        col[pick < 0.30] = np.array([1.00, 0.74, 0.26], np.float32)          # 金
        col[(pick >= 0.30) & (pick < 0.44)] = np.array([1.00, 0.46, 0.78], np.float32)  # 粉
        col[(pick >= 0.44) & (pick < 0.56)] = np.array([0.34, 0.86, 1.00], np.float32)  # 青
        col = np.clip(col * (0.72 + 0.46 * rng.random((n, 1))), 0.0, 1.8).astype(np.float32)
        size = (1.05 + 0.85 * rng.random(n)).astype(np.float32)
        hero = rng.random(n) < 0.09               # 少数"主星"更大更亮，拉出层次
        size[hero] *= 1.75
        col[hero] = np.clip(col[hero] * 1.45 + 0.18, 0.0, 2.2)
        phase = rng.random(n).astype(np.float32)
        return pos0, pos, col, size, phase

    # ---------------------------------------------------- 雪
    def snow(self, n, radius=2.9, height=4.8, rng=None):
        """雪场：每片雪从顶部落向树干底部所在的平面 y = BASE_Y，落地停留片刻后消散。"""
        if n <= 0:
            return (np.zeros((0, 3), np.float32), np.zeros((0, 2), np.float32),
                    np.zeros((0,), np.float32))
        rng = rng if rng is not None else np.random.default_rng(7)
        rr = radius * np.sqrt(rng.random(n))
        th = rng.uniform(0.0, TAU, n)
        bx = rr * np.cos(th)
        bz = rr * np.sin(th) * 0.88
        top = self.BASE_Y + height * (0.30 + 0.70 * rng.random(n))
        base = np.stack([bx, top, bz], 1).astype(np.float32)
        rnd = rng.random((n, 2)).astype(np.float32)
        size = (1.00 + 3.6 * rng.random(n) ** 2.3).astype(np.float32)
        return base, rnd, size


# --------------------------------------------------------------- 着色器
VS_POINT = """
#version 330
uniform mat4 u_view;
uniform mat4 u_proj;
uniform float u_time;
uniform float u_px;
uniform float u_atten;
uniform float u_gain;
uniform float u_form;
in vec3 in_pos0;
in vec3 in_pos;
in vec3 in_color;
in float in_size;
in float in_phase;
out vec3 v_col;
void main() {
    float f = clamp((u_form - in_phase * 0.30) / 0.70, 0.0, 1.0);
    f = f * f * (3.0 - 2.0 * f);
    vec3 p = mix(in_pos0, in_pos, f);
    float sw = 0.010 * f;
    p.x += sw * sin(u_time * 0.9 + in_phase * 6.2831853);
    p.z += sw * cos(u_time * 0.8 + in_phase * 6.2831853);
    p.y += 0.008 * f * sin(u_time * 0.6 + in_phase * 12.0);

    vec4 vp = u_view * vec4(p, 1.0);
    gl_Position = u_proj * vp;
    float att = mix(1.0, 3.0 / max(0.7, -vp.z), u_atten);
    gl_PointSize = clamp(in_size * u_px * att, 1.0, 30.0);
    float tw = 0.80 + 0.28 * sin(u_time * 2.3 + in_phase * 6.2831853);
    float depth = clamp((-vp.z - 3.0) / 5.0, 0.0, 1.0);
    vec3 haze = mix(vec3(1.0), vec3(0.66, 0.70, 0.95), depth * 0.45);
    float fade = (1.0 - 0.60 * depth) * clamp(1.20 - 0.10 * max(0.0, -vp.z - 5.0), 0.45, 1.20);
    v_col = in_color * haze * (u_gain * tw * fade * (0.25 + 0.75 * f));
}
"""

FS_POINT = """
#version 330
in vec3 v_col;
out vec4 f_color;
void main() {
    vec2 q = gl_PointCoord * 2.0 - 1.0;
    float r2 = dot(q, q);
    if (r2 > 1.0) discard;
    float a = exp(-r2 * 7.0) + 0.30 * exp(-r2 * 1.6);
    f_color = vec4(v_col * a, 1.0);
}
"""

VS_SPARK = """
#version 330
uniform mat4 u_view;
uniform mat4 u_proj;
uniform float u_time;
uniform float u_px;
uniform float u_form;
uniform float u_gain;
in vec3 in_pos0;
in vec3 in_pos;
in vec3 in_color;
in float in_size;
in float in_phase;
out vec3 v_col;
void main() {
    float f = clamp((u_form - in_phase * 0.30) / 0.70, 0.0, 1.0);
    f = f * f * (3.0 - 2.0 * f);
    vec3 p = mix(in_pos0, in_pos, f);
    p.x += 0.010 * f * sin(u_time * 0.9 + in_phase * 6.2831853);
    p.z += 0.010 * f * cos(u_time * 0.8 + in_phase * 6.2831853);
    p.y += 0.008 * f * sin(u_time * 0.6 + in_phase * 12.0);

    vec4 vp = u_view * vec4(p, 1.0);
    gl_Position = u_proj * vp;

    // 每颗星自己的呼吸节奏（相位随机），亮的时候整个十字一起亮
    float pulse = pow(0.5 + 0.5 * sin(u_time * (1.45 + 2.10 * in_phase) + in_phase * 37.0), 5.0);
    float tw = 0.28 + 1.55 * pulse;
    float att = 20.0 / max(2.0, -vp.z);
    gl_PointSize = clamp(in_size * u_px * att * (0.72 + 0.55 * pulse), 1.5, 30.0);
    v_col = in_color * u_gain * tw * (0.15 + 0.85 * f);
}
"""

FS_SPARK = """
#version 330
in vec3 v_col;
out vec4 f_color;
void main() {
    vec2 q = gl_PointCoord * 2.0 - 1.0;
    float r2 = dot(q, q);
    if (r2 > 1.0) discard;
    float ax = abs(q.x), ay = abs(q.y);
    // 细长四芒
    float sx = exp(-ax * ax * 90.0) * exp(-ay * ay * 1.6);
    float sy = exp(-ay * ay * 90.0) * exp(-ax * ax * 1.6);
    // 45 度短芒（更细）
    float u1 = (q.x + q.y) * 0.7071, v1 = (q.x - q.y) * 0.7071;
    float d1 = exp(-u1 * u1 * 190.0) * exp(-v1 * v1 * 3.4);
    float d2 = exp(-v1 * v1 * 190.0) * exp(-u1 * u1 * 3.4);
    float core = 0.80 * exp(-r2 * 30.0) + 0.22 * exp(-r2 * 5.0);
    float a = (sx + sy) * 0.62 + (d1 + d2) * 0.13 + core;
    f_color = vec4(v_col * a, 1.0);
}
"""

VS_SNOW = """
#version 330
uniform mat4 u_view;
uniform mat4 u_proj;
uniform float u_time;
uniform float u_px;
uniform float u_gain;
uniform float u_ground;
in vec3 in_base;
in vec2 in_rand;
in float in_size;
out vec3 v_col;
void main() {
    // 每片雪自己的下落速度与落地停留时长
    float speed = mix(0.42, 1.05, in_rand.x);
    float top = in_base.y;
    float fall = max(0.30, (top - u_ground) / speed);
    float land = 1.80 + 2.60 * in_rand.y;
    float cycle = fall + land;
    float tt = mod(u_time + in_rand.x * 43.7 + in_rand.y * 19.3, cycle);
    float f = clamp(tt / fall, 0.0, 1.0);

    // 下落轨迹：横向摆动只和下落进度有关，落到地面后完全静止
    float sw = 0.26 * (0.25 + 0.75 * f);
    float ang = in_rand.x * 6.2831853 + in_rand.y * 7.0 + f * 4.8;
    vec3 p;
    p.x = in_base.x + cos(ang) * sw;
    p.z = in_base.z + sin(ang * 1.29 + in_rand.y * 6.2831853) * sw;
    p.y = mix(top, u_ground + 0.010 + 0.075 * in_rand.y * in_rand.y, f);

    // 落地后一段时间内淡出，再从顶部重新落下
    float live = tt - fall;
    float a = 1.0 - smoothstep(land * 0.70, land, live);
    float landed = step(0.9999, f);
    float tw = 0.82 + 0.30 * sin(u_time * 3.1 + in_rand.x * 31.0);

    vec4 vp = u_view * vec4(p, 1.0);
    gl_Position = u_proj * vp;
    float att = 2.5 / max(1.0, -vp.z);
    gl_PointSize = clamp(in_size * u_px * att * (1.0 + 0.25 * landed), 1.0, 14.0);

    float depth = clamp((-vp.z - 3.0) / 5.0, 0.0, 1.0);
    vec3 haze = mix(vec3(1.0), vec3(0.62, 0.68, 0.94), depth * 0.50);
    float fade = (1.0 - 0.55 * depth) * clamp(1.15 - 0.09 * max(0.0, -vp.z - 5.0), 0.45, 1.15);
    vec3 col = mix(vec3(0.94, 0.97, 1.00), vec3(0.70, 0.83, 1.00), in_rand.y);
    v_col = col * haze * (u_gain * 0.85 * tw * a * fade * (1.0 + 0.40 * landed));
}
"""

FS_SNOW = """
#version 330
in vec3 v_col;
out vec4 f_color;
void main() {
    vec2 q = gl_PointCoord * 2.0 - 1.0;
    float r2 = dot(q, q);
    if (r2 > 1.0) discard;
    float a = exp(-r2 * 5.0) + 0.34 * exp(-r2 * 1.4);
    f_color = vec4(v_col * a, 1.0);
}
"""

VS_FULL = """
#version 330
in vec2 in_pos;
out vec2 v_uv;
void main() {
    v_uv = in_pos * 0.5 + 0.5;
    gl_Position = vec4(in_pos, 0.0, 1.0);
}
"""

FS_BG = """
#version 330
uniform vec2 u_res;
uniform float u_time;
in vec2 v_uv;
out vec4 f_color;

float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

void main() {
    vec2 p = (v_uv - 0.5) * vec2(u_res.x / u_res.y, 1.0);
    float d = length(p);
    vec3 c = mix(vec3(0.0028, 0.0038, 0.0115), vec3(0.0002, 0.0003, 0.0018), smoothstep(0.05, 1.0, d));

    // 冷色星云
    vec2 n1 = p - vec2(-0.30, 0.26);
    c += vec3(0.10, 0.06, 0.34) * exp(-dot(n1, n1) * 6.0) * 0.12;
    vec2 n2 = p - vec2(0.34, 0.10);
    c += vec3(0.02, 0.10, 0.30) * exp(-dot(n2, n2) * 9.0) * 0.10;
    // 树后暖粉光晕
    vec2 n3 = p - vec2(0.0, 0.34);
    c += vec3(0.34, 0.10, 0.26) * exp(-dot(n3, n3) * 26.0) * 0.16;
    // 地平线雪光
    float h = smoothstep(-0.16, -0.34, p.y);
    c += vec3(0.02, 0.04, 0.10) * h * 0.20;
    f_color = vec4(c, 1.0);
}
"""

FS_BRIGHT = """
#version 330
uniform sampler2D u_src;
uniform float u_thresh;
in vec2 v_uv;
out vec4 f_color;
void main() {
    vec3 c = texture(u_src, v_uv).rgb;
    float l = max(max(c.r, c.g), c.b);
    float k = max(0.0, l - u_thresh) / max(0.0001, l);
    f_color = vec4(c * k, 1.0);
}
"""

FS_BLUR = """
#version 330
uniform sampler2D u_src;
uniform vec2 u_dir;
in vec2 v_uv;
out vec4 f_color;
void main() {
    vec3 c = texture(u_src, v_uv).rgb * 0.227027;
    c += (texture(u_src, v_uv + u_dir * 1.384615).rgb + texture(u_src, v_uv - u_dir * 1.384615).rgb) * 0.316216;
    c += (texture(u_src, v_uv + u_dir * 3.230769).rgb + texture(u_src, v_uv - u_dir * 3.230769).rgb) * 0.070270;
    f_color = vec4(c, 1.0);
}
"""

FS_COMPOSITE = """
#version 330
uniform sampler2D u_scene;
uniform sampler2D u_b1;
uniform sampler2D u_b2;
uniform sampler2D u_b3;
uniform sampler2D u_b4;
uniform vec2 u_res;
uniform float u_expo;
in vec2 v_uv;
out vec4 f_color;

vec3 aces(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void main() {
    vec2 uv = v_uv;
    vec2 dv = uv - 0.5;
    float r2 = dot(dv, dv);
    vec2 off = dv * (r2 * 0.0035);

    vec3 c;
    c.r = texture(u_scene, uv + off).r;
    c.g = texture(u_scene, uv).g;
    c.b = texture(u_scene, uv - off).b;

    vec3 bl = texture(u_b1, uv).rgb * 0.80
            + texture(u_b2, uv).rgb * 0.56
            + texture(u_b3, uv).rgb * 0.34
            + texture(u_b4, uv).rgb * 0.30;

    c = aces((c + bl) * u_expo);
    c *= 1.0 - 0.40 * smoothstep(0.20, 0.80, r2 * 1.6);
    c = pow(c, vec3(0.4545));

    float n = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
    c += (n - 0.5) / 255.0;
    f_color = vec4(c, 1.0);
}
"""

VS_QUAD = """
#version 330
in vec2 in_pos;
in vec2 in_uv;
out vec2 v_uv;
void main() {
    v_uv = in_uv;
    gl_Position = vec4(in_pos, 0.0, 1.0);
}
"""

FS_QUAD = """
#version 330
uniform sampler2D u_tex;
uniform float u_alpha;
in vec2 v_uv;
out vec4 f_color;
void main() {
    vec4 c = texture(u_tex, v_uv);
    f_color = vec4(c.rgb, c.a * u_alpha);
}
"""


# --------------------------------------------------------------- 主程序
class App:
    def __init__(self, args):
        import glfw
        import moderngl

        self.glfw = glfw
        self.moderngl = moderngl
        self.args = args
        self.time = float(args.time)
        self.form = float(args.form)
        self.az = float(args.az)
        self.el = float(args.el)
        self.dist = float(args.dist)
        self.fov = float(args.fov)
        self.gain = float(args.gain)
        self.thresh = float(args.thresh)
        self.expo = float(args.expo)
        self.target_z = float(args.look_z)
        self.auto_spin = True
        self.show_hud = not args.no_hud
        self.intro = float(args.birth)

        t0 = time.perf_counter()
        self.tree = XmasTree(seed=args.seed, n_snowfield=args.snowfield,
                             snow_r=args.snow_r,
                             n_leaf=args.leaves, n_trunk=args.trunk,
                             n_ground=args.ground, n_heart=args.heart,
                             n_dust=args.dust)
        print("[init] 粒子就绪 %.2fs" % (time.perf_counter() - t0))

        if not glfw.init():
            raise SystemExit("GLFW 初始化失败")
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        glfw.window_hint(glfw.SAMPLES, 0)
        if getattr(args, "hidden", False) or args.shot or args.frames:
            glfw.window_hint(glfw.VISIBLE, glfw.FALSE)

        self.win = glfw.create_window(int(args.width), int(args.height),
                                      "圣诞树 · 粒子渲染", None, None)
        if not self.win:
            glfw.terminate()
            raise SystemExit("无法创建 OpenGL 3.3 窗口（请更新显卡驱动）")
        glfw.make_context_current(self.win)
        glfw.swap_interval(0 if getattr(args, "bench", 0) else 1)
        glfw.set_key_callback(self.win, self._on_key)
        glfw.set_mouse_button_callback(self.win, self._on_mouse)
        glfw.set_cursor_pos_callback(self.win, self._on_cursor)
        glfw.set_scroll_callback(self.win, self._on_scroll)

        self.ctx = moderngl.create_context()
        try:
            self.ctx.enable(moderngl.PROGRAM_POINT_SIZE)
        except Exception:
            pass
        print("[init] GL:", self.ctx.info.get("GL_RENDERER"), "|", self.ctx.info.get("GL_VERSION"))

        fb = glfw.get_framebuffer_size(self.win)
        self.fb_size = (max(1, fb[0]), max(1, fb[1]))
        self._setup_gl()
        self._setup_post(self.fb_size)
        self.hud_tex = self.ctx.texture((760, 150), 4)
        self.hud_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.hud_img = None
        self.fps = 0.0
        self._fps_t = time.perf_counter()
        self._fps_n = 0

    # ---------------------------------------------------------- GL
    def _setup_gl(self):
        ctx = self.ctx
        mgl = self.moderngl

        self.prog_pt = ctx.program(vertex_shader=VS_POINT, fragment_shader=FS_POINT)
        self.prog_bg = ctx.program(vertex_shader=VS_FULL, fragment_shader=FS_BG)
        self.prog_bright = ctx.program(vertex_shader=VS_FULL, fragment_shader=FS_BRIGHT)
        self.prog_blur = ctx.program(vertex_shader=VS_FULL, fragment_shader=FS_BLUR)
        self.prog_comp = ctx.program(vertex_shader=VS_FULL, fragment_shader=FS_COMPOSITE)
        self.prog_quad = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_QUAD)

        tree = self.tree
        buf = np.zeros((tree.n, 11), np.float32)
        buf[:, 0:3] = tree.pos0
        buf[:, 3:6] = tree.pos
        buf[:, 6:9] = tree.col
        buf[:, 9] = tree.size
        buf[:, 10] = tree.phase
        self.vbo = ctx.buffer(buf.tobytes())
        self.pvao = ctx.vertex_array(self.prog_pt, [(
            self.vbo, "3f 3f 3f 1f 1f",
            "in_pos0", "in_pos", "in_color", "in_size", "in_phase")])

        # 叶面发光星星（锚点取自叶面，跟随聚集成形）
        self.prog_spark = ctx.program(vertex_shader=VS_SPARK, fragment_shader=FS_SPARK)
        srng = np.random.default_rng(int(getattr(self.args, "seed", 20241225)) + 77)
        s_pos0, s_pos, s_col, s_size, s_phase = tree.leaf_stars(
            int(getattr(self.args, "stars", 0)), srng)
        self.spark_n = int(s_size.shape[0])
        if self.spark_n:
            kb = np.zeros((self.spark_n, 11), np.float32)
            kb[:, 0:3] = s_pos0
            kb[:, 3:6] = s_pos
            kb[:, 6:9] = s_col
            kb[:, 9] = s_size
            kb[:, 10] = s_phase
            self.spark_vbo = ctx.buffer(kb.tobytes())
            self.spark_vao = ctx.vertex_array(self.prog_spark, [(
                self.spark_vbo, "3f 3f 3f 1f 1f",
                "in_pos0", "in_pos", "in_color", "in_size", "in_phase")])

        # 雪（GPU 里算下落，CPU 不参与）
        self.prog_snow = ctx.program(vertex_shader=VS_SNOW, fragment_shader=FS_SNOW)
        sbase, srand, ssize = tree.snow(int(getattr(self.args, "snow", 0)),
                                        float(getattr(self.args, "snow_r", 4.8)),
                                        float(getattr(self.args, "snow_h", 5.4)))
        self.snow_n = int(ssize.shape[0])
        if self.snow_n:
            sbuf = np.zeros((self.snow_n, 6), np.float32)
            sbuf[:, 0:3] = sbase
            sbuf[:, 3:5] = srand
            sbuf[:, 5] = ssize
            self.snow_vbo = ctx.buffer(sbuf.tobytes())
            self.snow_vao = ctx.vertex_array(self.prog_snow, [(
                self.snow_vbo, "3f 2f 1f", "in_base", "in_rand", "in_size")])

        quad = np.array([-1, -1, 1, -1, -1, 1, 1, 1], np.float32)
        self.quad_vbo = ctx.buffer(quad.tobytes())
        self.fs_bg = ctx.vertex_array(self.prog_bg, [(self.quad_vbo, "2f", "in_pos")])
        self.fs_bright = ctx.vertex_array(self.prog_bright, [(self.quad_vbo, "2f", "in_pos")])
        self.fs_blur = ctx.vertex_array(self.prog_blur, [(self.quad_vbo, "2f", "in_pos")])
        self.fs_comp = ctx.vertex_array(self.prog_comp, [(self.quad_vbo, "2f", "in_pos")])
        self.quad_buf = ctx.buffer(reserve=16 * 4, dynamic=True)
        self.hud_vao = ctx.vertex_array(self.prog_quad, [(
            self.quad_buf, "2f 2f", "in_pos", "in_uv")])

        # 星空
        rng = np.random.default_rng(9)
        ns = 5200
        th = rng.uniform(0.0, TAU, ns)
        el = np.arcsin(rng.uniform(-1.0, 1.0, ns))
        rad = rng.uniform(9.0, 20.0, ns)
        spos = np.stack([rad * np.cos(el) * np.cos(th),
                         rad * np.cos(el) * np.sin(th) * 0.85 + 1.4,
                         rad * np.sin(el)], 1).astype(np.float32)
        sb = rng.random(ns) ** 2.6
        scol = np.stack([0.72 + 0.28 * rng.random(ns),
                         0.80 + 0.20 * rng.random(ns),
                         1.00 - 0.08 * rng.random(ns)], 1)
        scol = (scol * (0.30 + 2.2 * sb)[:, None]).astype(np.float32)
        ssz = (0.9 + 2.2 * rng.random(ns)).astype(np.float32)
        sph = rng.random(ns).astype(np.float32)
        sbuf = np.zeros((ns, 11), np.float32)
        sbuf[:, 0:3] = spos
        sbuf[:, 3:6] = spos
        sbuf[:, 6:9] = scol
        sbuf[:, 9] = ssz
        sbuf[:, 10] = sph
        self.star_vbo = ctx.buffer(sbuf.tobytes())
        self.star_vao = ctx.vertex_array(self.prog_pt, [(
            self.star_vbo, "3f 3f 3f 1f 1f",
            "in_pos0", "in_pos", "in_color", "in_size", "in_phase")])
        self.star_n = ns

        set_u(self.prog_bright, "u_src", 0)
        set_u(self.prog_blur, "u_src", 0)
        set_u(self.prog_comp, "u_scene", 0)
        set_u(self.prog_comp, "u_b1", 1)
        set_u(self.prog_comp, "u_b2", 2)
        set_u(self.prog_comp, "u_b3", 3)
        set_u(self.prog_comp, "u_b4", 4)
        set_u(self.prog_quad, "u_tex", 0)

    def _new_fbo(self, w, h):
        ctx = self.ctx
        tex = ctx.texture((max(2, w), max(2, h)), 4, dtype="f2")
        tex.filter = (self.moderngl.LINEAR, self.moderngl.LINEAR)
        tex.repeat_x = False
        tex.repeat_y = False
        return tex, ctx.framebuffer(color_attachments=[tex])

    def _setup_post(self, size):
        w, h = size
        self.post_ok = False
        self.bloom = []
        self.scene_tex, self.scene_fbo = self._new_fbo(w, h)
        levels = []
        for div in (2, 4, 8, 16):
            lw, lh = max(2, w // div), max(2, h // div)
            a = self._new_fbo(lw, lh)
            b = self._new_fbo(lw, lh)
            levels.append((lw, lh, a, b))
        self.bloom = levels
        self.post_ok = True

    # ---------------------------------------------------------- 输入
    def _on_key(self, win, key, scancode, action, mods):
        if action != self.glfw.PRESS:
            return
        g = self.glfw
        if key in (g.KEY_ESCAPE, g.KEY_Q):
            g.set_window_should_close(win, True)
        elif key == g.KEY_SPACE:
            self.auto_spin = not self.auto_spin
        elif key == g.KEY_F:
            a = self.args
            self.az, self.el, self.dist = a.az, a.el, a.dist
        elif key == g.KEY_H:
            self.show_hud = not self.show_hud
        elif key == g.KEY_S:
            self._screenshot()

    def _on_mouse(self, win, button, action, mods):
        if button == self.glfw.MOUSE_BUTTON_LEFT:
            self._drag = (action == self.glfw.PRESS, self.glfw.get_cursor_pos(win))

    def _on_cursor(self, win, x, y):
        drag = getattr(self, "_drag", None)
        if not drag or not drag[0]:
            return
        lx, ly = drag[1]
        self.az -= (x - lx) * 0.006
        self.el = float(np.clip(self.el + (y - ly) * 0.004, -0.55, 1.10))
        self._drag = (True, (x, y))

    def _on_scroll(self, win, dx, dy):
        self.dist = float(np.clip(self.dist * (1.0 - dy * 0.08), 2.4, 12.0))

    def _screenshot(self):
        try:
            from PIL import Image
            w, h = self.fb_size
            data = self.ctx.screen.read(components=3, alignment=1)
            img = Image.frombytes("RGB", (w, h), data).transpose(Image.FLIP_TOP_BOTTOM)
            name = "xmas_%s.png" % time.strftime("%H%M%S")
            img.save(name)
            print("已保存", name)
        except Exception as exc:
            print("截图失败:", exc)

    # ---------------------------------------------------------- 相机
    def _camera(self, aspect):
        ce = math.cos(self.el)
        eye = np.array([self.dist * ce * math.sin(self.az),
                        self.target_z + self.dist * math.sin(self.el),
                        self.dist * ce * math.cos(self.az)], np.float64)
        view = look_at(eye, (0.0, self.target_z, 0.0))
        proj = perspective(self.fov, aspect, 0.05, 80.0)
        for name, mat in (("u_view", view), ("u_proj", proj)):
            try:
                self.prog_pt[name].write(
                    np.ascontiguousarray(mat.T, dtype="f4").tobytes())
            except Exception as exc:
                print("[warn] uniform", name, exc)
        for prog in (getattr(self, "prog_snow", None),
                     getattr(self, "prog_spark", None)):
            if prog is None:
                continue
            for name, mat in (("u_view", view), ("u_proj", proj)):
                try:
                    prog[name].write(
                        np.ascontiguousarray(mat.T, dtype="f4").tobytes())
                except Exception:
                    pass

    # ---------------------------------------------------------- 渲染
    def _draw_fs(self, vao, size):
        self.ctx.viewport = (0, 0, int(size[0]), int(size[1]))
        vao.render(self.moderngl.TRIANGLE_STRIP, vertices=4)

    def _render(self, out=None):
        ctx = self.ctx
        mgl = self.moderngl
        w, h = self.fb_size
        if out is None:
            out = ctx.screen

        target = self.scene_fbo if self.post_ok else out
        target.use()
        ctx.viewport = (0, 0, w, h)
        target.clear(0.0, 0.0, 0.0, 1.0)
        ctx.disable(mgl.DEPTH_TEST)

        ctx.disable(mgl.BLEND)
        set_u(self.prog_bg, "u_res", (float(w), float(h)))
        set_u(self.prog_bg, "u_time", self.time)
        self._draw_fs(self.fs_bg, (w, h))

        self._camera(w / float(h))
        set_u(self.prog_pt, "u_time", self.time)
        set_u(self.prog_pt, "u_px", max(0.6, h / 720.0))
        set_u(self.prog_pt, "u_form", self.form)

        ctx.enable(mgl.BLEND)
        ctx.blend_func = (mgl.ONE, mgl.ONE)

        set_u(self.prog_pt, "u_atten", 0.0)
        set_u(self.prog_pt, "u_gain", self.gain * 1.15)
        self.star_vao.render(mgl.POINTS, vertices=self.star_n)

        set_u(self.prog_pt, "u_atten", 1.0)
        set_u(self.prog_pt, "u_gain", self.gain)
        self.pvao.render(mgl.POINTS, vertices=self.tree.n)

        if getattr(self, "spark_n", 0):
            set_u(self.prog_spark, "u_time", self.time)
            set_u(self.prog_spark, "u_px", max(0.6, h / 720.0))
            set_u(self.prog_spark, "u_form", self.form)
            set_u(self.prog_spark, "u_gain", self.gain * 1.05)
            self.spark_vao.render(mgl.POINTS, vertices=self.spark_n)

        if self.snow_n:
            set_u(self.prog_snow, "u_time", self.time)
            set_u(self.prog_snow, "u_px", max(0.6, h / 720.0))
            set_u(self.prog_snow, "u_gain", self.gain)
            set_u(self.prog_snow, "u_ground", float(self.tree.BASE_Y))
            self.snow_vao.render(mgl.POINTS, vertices=self.snow_n)

        if self.post_ok:
            self._bloom(w, h)
            out.use()
            ctx.viewport = (0, 0, w, h)
            ctx.disable(mgl.BLEND)
            self.scene_tex.use(0)
            self.bloom[0][2][0].use(1)
            self.bloom[1][2][0].use(2)
            self.bloom[2][2][0].use(3)
            self.bloom[3][2][0].use(4)
            set_u(self.prog_comp, "u_res", (float(w), float(h)))
            set_u(self.prog_comp, "u_expo", self.expo)
            self._draw_fs(self.fs_comp, (w, h))

        self._draw_hud(out, w, h)

    def _bloom(self, w, h):
        ctx = self.ctx
        mgl = self.moderngl
        ctx.disable(mgl.BLEND)

        lw, lh, (ta, fa), (tb, fb) = self.bloom[0]
        fa.use()
        ctx.viewport = (0, 0, lw, lh)
        ctx.clear(0.0, 0.0, 0.0, 1.0)
        self.scene_tex.use(0)
        set_u(self.prog_bright, "u_thresh", self.thresh)
        self._draw_fs(self.fs_bright, (lw, lh))

        fb.use()
        ctx.viewport = (0, 0, lw, lh)
        ta.use(0)
        set_u(self.prog_blur, "u_dir", (1.0 / lw, 0.0))
        self._draw_fs(self.fs_blur, (lw, lh))

        fa.use()
        ctx.viewport = (0, 0, lw, lh)
        tb.use(0)
        set_u(self.prog_blur, "u_dir", (0.0, 1.0 / lh))
        self._draw_fs(self.fs_blur, (lw, lh))

        for i in range(1, len(self.bloom)):
            pw, ph, (pta, pfa), _ = self.bloom[i - 1]
            lw, lh, (ta, fa), (tb, fb) = self.bloom[i]
            fa.use()
            ctx.viewport = (0, 0, lw, lh)
            ctx.clear(0.0, 0.0, 0.0, 1.0)
            pta.use(0)
            set_u(self.prog_bright, "u_thresh", 0.0)
            self._draw_fs(self.fs_bright, (lw, lh))

            fb.use()
            ctx.viewport = (0, 0, lw, lh)
            ta.use(0)
            set_u(self.prog_blur, "u_dir", (1.0 / lw, 0.0))
            self._draw_fs(self.fs_blur, (lw, lh))

            fa.use()
            ctx.viewport = (0, 0, lw, lh)
            tb.use(0)
            set_u(self.prog_blur, "u_dir", (0.0, 1.0 / lh))
            self._draw_fs(self.fs_blur, (lw, lh))

    # ---------------------------------------------------------- HUD
    def _draw_hud(self, out, w, h):
        ctx = self.ctx
        mgl = self.moderngl
        out.use()
        ctx.viewport = (0, 0, w, h)
        ctx.enable(mgl.BLEND)
        ctx.blend_func = (mgl.SRC_ALPHA, mgl.ONE_MINUS_SRC_ALPHA)
        if getattr(self, "title_img", None) is not None:
            self._quad(0, 0, w, h, self.title_tex, 1.0)
        want_hud = (self.show_hud and not self.args.no_hud
                    and (not self.shot_mode or getattr(self.args, "hud", False)))
        if want_hud and self.hud_img is not None:
            self._quad(24, h - 174, 760, 150, self.hud_tex, 1.0)
        ctx.disable(mgl.BLEND)

    def _quad(self, x, y, w, h, tex, alpha):
        ctx = self.ctx
        W, H = self.fb_size
        x0 = x / W * 2.0 - 1.0
        x1 = (x + w) / W * 2.0 - 1.0
        y0 = 1.0 - (y + h) / H * 2.0
        y1 = 1.0 - y / H * 2.0
        verts = np.array([[x0, y0, 0, 0], [x1, y0, 1, 0],
                          [x0, y1, 0, 1], [x1, y1, 1, 1]], np.float32)
        self.quad_buf.write(verts.tobytes())
        tex.use(0)
        set_u(self.prog_quad, "u_alpha", alpha)
        self.quad_vao = getattr(self, "quad_vao", None)
        if self.quad_vao is None:
            self.quad_vao = self.hud_vao
        self.quad_vao.render(self.moderngl.TRIANGLE_STRIP, vertices=4)

    def _refresh_hud(self, now):
        if not self.show_hud or self.args.no_hud:
            return
        try:
            from PIL import Image, ImageDraw, ImageFont
        except Exception:
            return
        if self.hud_img is not None and now - getattr(self, "_hud_t", 0.0) < 0.5:
            return
        self._hud_t = now
        W, H = 760, 150
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)

        def font(sz, bold=False):
            name = "msyhbd.ttc" if bold else "msyh.ttc"
            for p in (os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", name),
                      name):
                try:
                    return ImageFont.truetype(p, sz)
                except Exception:
                    continue
            return ImageFont.load_default()

        d.rounded_rectangle([0, 0, W - 1, H - 1], 16, fill=(8, 10, 22, 210))
        d.text((22, 16), "圣诞树 · 粒子", font=font(22, True), fill=(255, 236, 246, 255))
        d.text((22, 54), "%d 粒子    %.0f fps" % (self.tree.n, self.fps),
               font=font(15), fill=(196, 214, 255, 230))
        d.text((22, 80), "层 %d  树高 %.1f  落雪 %d  积雪 %d  叶星 %d"
               % (self.tree.TIERS, self.tree.H, self.snow_n,
                  getattr(self.tree, "n_snowfield", 0),
                  getattr(self, "spark_n", 0)),
               font=font(15), fill=(196, 214, 255, 200))
        d.text((22, 110), "空格 暂停自转  ·  F 复位  ·  S 截图  ·  鼠标拖动旋转 / 滚轮缩放",
               font=font(13), fill=(150, 168, 210, 190))
        self.hud_tex.write(np.asarray(img)[::-1].tobytes())
        self.hud_img = img

    # ---------------------------------------------------------- 卡片文字
    def _refresh_title(self, force=False):
        """把 --title 的文字画成整屏 RGBA 图层并上传成纹理（窗口与截图都生效）。"""
        text = getattr(self.args, "title", "") or ""
        W, H = self.fb_size
        key = (text, W, H)
        if not force and key == getattr(self, "_title_key", None):
            return
        self._title_key = key
        self.title_img = None
        if not text:
            return
        try:
            from PIL import Image, ImageDraw, ImageFont, ImageFilter
        except Exception:
            return
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        size = max(26, int(H * 0.056))
        cache = {}

        def pick(sz, cjk):
            k = (sz, cjk)
            if k in cache:
                return cache[k]
            names = (["msyh.ttc", "msyhbd.ttc"] if cjk
                     else ["Rage Italic.ttf", "georgia.ttf", "segoeuib.ttf"])
            f = None
            for name in names:
                try:
                    f = ImageFont.truetype(name, sz)
                    break
                except Exception:
                    continue
            if f is None:
                f = ImageFont.load_default()
            cache[k] = f
            return f

        lines = [ln for ln in text.split("|") if ln]
        x0, y0 = int(W * 0.072), int(H * 0.30)
        step = int(size * 1.55)
        for i, ln in enumerate(lines):
            cjk = any(ord(ch) > 0x2000 for ch in ln)
            sz = int(size * (0.80 if cjk else 1.0))
            d.text((x0, y0 + i * step), ln, font=pick(sz, cjk),
                   fill=(255, 250, 253, 238))
        glow = layer.filter(ImageFilter.GaussianBlur(size * 0.26))
        img = Image.alpha_composite(glow, layer)
        tex = getattr(self, "title_tex", None)
        if tex is None or tex.size != (W, H):
            tex = self.ctx.texture((W, H), 4)
            tex.filter = (self.moderngl.LINEAR, self.moderngl.LINEAR)
            self.title_tex = tex
        # OpenGL 纹理第一行对应屏幕底部，这里翻转一次
        tex.write(np.asarray(img)[::-1].tobytes())
        self.title_img = img

    # ---------------------------------------------------------- 单帧
    def render_shot(self, path, t=None):
        from PIL import Image
        if t is not None:
            self.time = float(t)
        self._refresh_hud(time.perf_counter())
        self._refresh_title()
        w, h = self.fb_size
        tex = self.ctx.texture((w, h), 4)
        fbo = self.ctx.framebuffer(color_attachments=[tex])
        self._render(fbo)
        data = fbo.read(components=3, alignment=1)
        img = Image.frombytes("RGB", (w, h), data).transpose(Image.FLIP_TOP_BOTTOM)
        img.save(path)
        print("[shot] saved", path, img.size)

    def render_frames(self, outdir, count, fps, start=0.0):
        os.makedirs(outdir, exist_ok=True)
        anim_form = self.form < 0.0
        if anim_form:
            start = 0.0
        for i in range(count):
            t = start + i / float(fps)
            self.time = t
            if anim_form:
                g = min(1.0, max(0.0, (t - 0.10) / 1.70))
                self.form = g * g * (3.0 - 2.0 * g)
            if self.auto_spin:
                self.az = float(self.args.az) + (t - start) * 0.10
            self.render_shot(os.path.join(outdir, "frame_%04d.png" % i), t)
        print("[frames] %d 帧 ->" % count, outdir)

    # ---------------------------------------------------------- 主循环
    def run(self):
        glfw = self.glfw
        last = time.perf_counter()
        bench = int(getattr(self.args, "bench", 0) or 0)
        frames = 0
        t_start = last
        while not glfw.window_should_close(self.win):
            now = time.perf_counter()
            dt = min(0.05, max(1e-4, now - last))
            last = now
            self.time += dt
            if self.auto_spin:
                self.az += dt * 0.10
            # 粒子聚集：--birth 秒内从 0 过渡到 1
            if self.intro > 0.0:
                self.form = min(1.0, self.form + dt / self.intro)

            glfw.poll_events()
            fb = glfw.get_framebuffer_size(self.win)
            fb = (max(1, fb[0]), max(1, fb[1]))
            if fb != self.fb_size:
                self.fb_size = fb
                self._setup_post(fb)
                self._refresh_title()

            self._refresh_hud(now)
            self._render()
            glfw.swap_buffers(self.win)

            frames += 1
            self._fps_n += 1
            if now - self._fps_t > 1.0:
                self.fps = self._fps_n / (now - self._fps_t)
                self._fps_t = now
                self._fps_n = 0
            if bench and frames >= bench:
                el = time.perf_counter() - t_start
                print("[bench] %d frames in %.2fs = %.1f fps" % (frames, el, frames / max(1e-6, el)))
                break
        glfw.terminate()


# --------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="圣诞树 · 粒子渲染")
    ap.add_argument("--shot", metavar="PNG", help="离屏渲染一张后退出")
    ap.add_argument("--frames", type=int, default=0, help="渲染 PNG 序列的帧数")
    ap.add_argument("--outdir", default="frames", help="序列输出目录")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=800)
    ap.add_argument("--seed", type=int, default=20241225)
    ap.add_argument("--time", type=float, default=6.0)
    ap.add_argument("--stars", type=int, default=2600,
                    help="树叶上的发光星星数量（0 关闭）")
    ap.add_argument("--form", type=float, default=1.0, help="粒子聚集程度 0~1")
    ap.add_argument("--birth", type=float, default=0.0, help="开场粒子聚集秒数（0=直接成形）")
    ap.add_argument("--az", type=float, default=0.30)
    ap.add_argument("--el", type=float, default=0.26)
    ap.add_argument("--dist", type=float, default=7.0)
    ap.add_argument("--fov", type=float, default=36.0)
    ap.add_argument("--look-z", type=float, default=1.46)
    ap.add_argument("--gain", type=float, default=0.66)
    ap.add_argument("--thresh", type=float, default=0.62)
    ap.add_argument("--expo", type=float, default=1.00)
    ap.add_argument("--leaves", type=int, default=300000)
    ap.add_argument("--trunk", type=int, default=22000)
    ap.add_argument("--ground", type=int, default=26000)
    ap.add_argument("--heart", type=int, default=30000)
    ap.add_argument("--dust", type=int, default=12000)
    ap.add_argument("--snow", type=int, default=26000, help="落雪粒子数（0=关闭）")
    ap.add_argument("--snow-r", type=float, default=4.8, help="雪场半径（积雪/落雪共同范围）")
    ap.add_argument("--snowfield", type=int, default=160000, help="地面初始积雪粒子数")
    ap.add_argument("--snow-h", type=float, default=5.4, help="雪场高度（相对地面）")
    ap.add_argument("--title", default="Merry Christmas|To 所有看到的人天天开心",
                    help="画面左侧叠加文字，用 | 换行；传空串 --title "" 可关闭")
    ap.add_argument("--hud", action="store_true", help="截图/序列里也画 HUD 面板")
    ap.add_argument("--no-hud", action="store_true")
    ap.add_argument("--bench", type=int, default=0)
    args = ap.parse_args()

    app = App(args)
    app.shot_mode = bool(args.shot or args.frames)
    try:
        if args.frames:
            app.render_frames(args.outdir, args.frames, args.fps, start=args.time)
        elif args.shot:
            app.render_shot(args.shot, t=args.time)
        else:
            app.run()
    finally:
        app.glfw.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
