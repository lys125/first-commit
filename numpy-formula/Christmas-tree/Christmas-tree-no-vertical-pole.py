# -*- coding: utf-8 -*-
"""
3D 粒子圣诞树 · 实时窗口版
=========================================================
粒子雪地 + 缓缓飘落的雪花 + 蓝色分层圆锥圣诞树（无树干）
+ 螺旋飘带 + 小星星点缀 + 树顶一颗带辉光的大星星（当太阳用）

时间轴：
  0.0 ~ 2.2s   只有雪地和飘落的雪
  2.2 ~ 12.4s  组成树的粒子与飘带从雪地里升起，从下到上汇集，
               汇聚过程中整体绕树中轴缓慢旋转
  12.1s        树顶大星星亮起（闪光），之后一直照耀
  12.4s 之后   树持续缓慢自转、星光闪烁、雪一直飘

操作：
  空格 暂停   R 重播   F 复位视角   S 截图   H 隐藏信息   ESC 退出
  鼠标左键拖动转视角，滚轮拉近推远

参数（命令行）：
  --time 6        从第几秒开始
  --width 900 --height 900      窗口大小
  --shot a.png --time 14        离屏渲染一张图
  --stills DIR --times 1,6,14   离屏渲染多张
  --gain 0.55 --expo 1.05 --thresh 0.70 --sat 1.30 --pt 3.2
  --snow 0.85     雪花亮度        --bench 200 测速   --seconds 8 自测后自动关闭
"""
import argparse
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    import glfw
except Exception:
    glfw = None
try:
    import moderngl
except Exception:
    moderngl = None

HERE = os.path.dirname(os.path.abspath(__file__))
TAU = 2.0 * math.pi
SEED = 20241225

# ============================== 参数 ==============================
W, H = 1000, 1000          # 只用来定视场比例
SC = 300.0                 # z=0 处每世界单位的像素数
CAM = 5.55                 # 相机距离

GROUND_Y = -1.42           # 雪地平面高度
TREE_H = 2.55              # 树高
R_BASE = 0.86              # 树底半径
TIERS = 7                  # 层数（分层感）
Y_BASE = GROUND_Y + 0.06   # 树底离地一点点（不要树干）
STAR_Y = Y_BASE + TREE_H + 0.19
TARGET_Y = 0.14            # 相机看向的高度

N_TREE = 26000             # 树叶粒子
N_RIBBON = 3400            # 飘带粒子
N_DOT = 560                # 小星星：撒在树身上的数量
N_RIB_STAR = 420           # 小星星：沿光带（螺旋飘带）额外挂一圈的数量
N_BALL = 110               # 树上的彩色发光球（大小不一）
N_GROUND = 34000           # 雪地粒子
N_SNOW = 4600              # 飘落雪花

T_ASM0 = 2.20              # 开始汇集
T_ASM1 = 12.40             # 汇集完成
DUR = 1.70                 # 单个粒子飞行时长
T_STAR = 12.10             # 顶星亮起
T_END = 18.00              # 进度条满
SWIRL = 0.55 * TAU         # 汇聚时绕轴的额外旋转量
YAW_RATE = 0.135           # 整体自转角速度 rad/s

SNOW_BASE = GROUND_Y
SNOW_SPAN = 5.20

BASE_FOVY = 2.0 * math.atan((H * 0.5 / SC) / CAM)
FONT_CN = "C:/Windows/Fonts/msyhbd.ttc"
FONT_EN = "C:/Windows/Fonts/arialbd.ttf"

G = {}


def _ease(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def _grad(x, stops, cols):
    out = np.empty((len(x), 3), np.float32)
    st = np.asarray(stops, np.float32)
    cl = np.asarray(cols, np.float32)
    for k in range(3):
        out[:, k] = np.interp(x, st, cl[:, k])
    return out


# ============================== 点云 ==============================
def build_main():
    """树叶（分层圆锥，带下垂裙边）+ 螺旋飘带，共用一套飞行参数"""
    rng = np.random.default_rng(SEED)
    nt, nr = N_TREE, N_RIBBON
    th = TREE_H / TIERS

    # ---------- 树叶：三角包络 + 每层锯齿台阶 ----------
    u = 1.0 - np.sqrt(rng.random(nt))          # 按面积取样：底部密、顶部稀
    y_t = Y_BASE + u * TREE_H
    tier_i = np.floor(u * TIERS)
    tier_f = u * TIERS - tier_i                # 层内进度 0..1
    env = R_BASE * (1.0 - u * 0.97)
    r_t = env * (1.0 + 0.21 * (1.0 - tier_f))  # 每层底部更宽 → 分层明显

    v = rng.random(nt)
    skirt = rng.random(nt) < 0.48
    u_edge = np.clip(tier_i / TIERS, 0.0, 1.0)
    y_edge = Y_BASE + u_edge * TREE_H
    env_e = R_BASE * (1.0 - u_edge * 0.97) * 1.21
    y_t = np.where(skirt, y_edge - v * (TREE_H / TIERS) * 0.52, y_t)
    r_t = np.where(skirt, env_e * (0.93 + 0.07 * rng.random(nt)) * (1.0 - 0.12 * v), r_t)
    r_t = r_t + (rng.random(nt) - 0.5) * 0.045
    inner = rng.random(nt) < 0.18
    r_t[inner] *= rng.uniform(0.45, 0.88, int(inner.sum()))
    a_t = rng.random(nt) * TAU
    y_t = y_t + rng.normal(0.0, 0.012, nt)

    hn = np.clip((y_t - Y_BASE) / TREE_H, 0.0, 1.0)
    col = _grad(hn, [0.0, 0.40, 0.75, 1.0],
                [[0.100, 0.380, 0.98], [0.200, 0.580, 1.10],
                 [0.340, 0.740, 1.16], [0.540, 0.870, 1.18]])
    col *= rng.uniform(0.78, 1.28, (nt, 1))
    hot = rng.random(nt) < 0.04
    col[hot] = np.array([0.88, 0.97, 1.00], np.float32)
    # 顶星照着树：越高越亮
    light = 0.52 + 0.40 * np.exp(-((STAR_Y - y_t) / 1.25) ** 2)
    col *= light[:, None]
    col[skirt] *= 1.22

    size_t = rng.uniform(0.90, 1.55, nt)
    aux_t = rng.random(nt)

    # ---------- 螺旋飘带 ----------
    s = rng.random(nr)
    off = rng.integers(0, 2, nr) * math.pi
    ang = off + s * 2.45 * TAU
    rad = R_BASE * (1.0 - s * 0.90) * 1.24 + rng.normal(0.0, 0.021, nr)
    yy = Y_BASE + s * TREE_H * 0.965 + 0.03 + rng.normal(0.0, 0.013, nr)
    ang = ang + rng.normal(0.0, 0.075, nr)
    seg = np.floor(s * 26.0).astype(np.int32) % 2
    col_r = np.where(seg[:, None] == 0,
                     np.array([[0.92, 0.98, 1.00]], np.float32),
                     np.array([[0.52, 0.84, 1.00]], np.float32))
    col_r = col_r * rng.uniform(0.88, 1.12, (nr, 1))
    col_r *= (0.72 + 0.42 * np.exp(-((STAR_Y - yy) / 1.25) ** 2))[:, None] * 2.30
    size_r = rng.uniform(1.05, 1.65, nr)
    aux_r = rng.random(nr)

    # ---------- 合并 ----------
    y_t = np.concatenate([y_t, yy])
    r_t = np.concatenate([r_t, rad])
    a_t = np.concatenate([a_t, ang])
    col = np.concatenate([col, col_r]).astype(np.float32)
    size = np.concatenate([size_t, size_r]).astype(np.float32)
    aux = np.concatenate([aux_t, aux_r]).astype(np.float32)

    n = nt + nr
    u = np.clip((y_t - Y_BASE) / TREE_H, 0.0, 1.0)
    t0 = T_ASM0 + u * (T_ASM1 - T_ASM0 - DUR) + rng.uniform(-0.10, 0.10, n)

    r_s = rng.uniform(0.55, 2.45, n)
    a_s = rng.random(n) * TAU

    G["main"] = {
        "r_t": r_t.astype(np.float32), "y_t": y_t.astype(np.float32),
        "a_t": a_t.astype(np.float32), "r_s": r_s.astype(np.float32),
        "a_s": a_s.astype(np.float32), "t0": t0.astype(np.float32),
        "col": col, "size": size, "aux": aux, "n": n,
    }


def _dot_batch(rng, y, r, a, boost, five_p, hot_seed=0.0):
    """给定位置，生成一组小星星的 (col, size, aux, t0, r_s, a_s)"""
    n = y.size
    pale = np.array([0.84, 0.95, 1.00], np.float32)     # 近白的浅蓝
    ice = np.array([0.58, 0.87, 1.00], np.float32)      # 浅蓝
    deep = np.array([0.32, 0.68, 1.00], np.float32)     # 略深的蓝，做层次
    col = np.empty((n, 3), np.float32)
    col[:] = ice
    pick = rng.random(n)
    col[pick < 0.26] = pale
    col[(pick >= 0.26) & (pick < 0.34)] = deep
    col *= rng.uniform(1.02, 1.62, (n, 1)) * boost
    # 越靠树顶被大星星照得越亮
    col *= (0.66 + 0.52 * np.exp(-((STAR_Y - y) / 1.18) ** 2))[:, None]

    five = rng.random(n) < five_p
    size = np.where(five, rng.uniform(3.0, 5.4, n), rng.uniform(2.1, 4.0, n))
    u = np.clip((y - Y_BASE) / TREE_H, 0.0, 1.0)
    t0 = T_ASM0 + u * (T_ASM1 - T_ASM0 - DUR) + 0.25
    # aux：<1 = 十字星芒，>=1 = 五角星；小数部分是各自的闪烁相位/频率种子
    ph = rng.random(n)
    aux = np.where(five, 1.0 + ph * 0.98, ph * 0.98)
    return col, size, aux, t0, rng.uniform(0.55, 2.45, n), rng.random(n) * TAU


def build_dots():
    """小星星点缀：树枝上 / 树外空气里 / 沿光带（螺旋飘带）密集一圈"""
    rng = np.random.default_rng(SEED + 5)

    # ---------- 1) 撒在树身上的 ----------
    n = N_DOT
    hn = np.power(rng.random(n), 1.15)
    y1 = Y_BASE + hn * TREE_H * 0.98
    env = R_BASE * (1.0 - hn * 0.92)
    far = rng.random(n) < 0.22                      # 22% 飘在树外的空气里
    r_env = np.where(far, rng.uniform(1.06, 1.26, n), rng.uniform(0.93, 1.05, n))
    r1 = env * r_env
    a1 = rng.random(n) * TAU
    b1 = _dot_batch(rng, y1, r1, a1, 1.00, 0.26)

    # ---------- 2) 沿光带（螺旋飘带）挂的一圈，跟飘带同一套参数 ----------
    m = N_RIB_STAR
    sr = rng.random(m)
    offr = rng.integers(0, 2, m) * math.pi
    angr = offr + sr * 2.45 * TAU + rng.normal(0.0, 0.055, m)
    radr = R_BASE * (1.0 - sr * 0.90) * 1.24 + rng.normal(0.0, 0.030, m)
    y2 = Y_BASE + sr * TREE_H * 0.965 + 0.03 + rng.normal(0.0, 0.016, m)
    b2 = _dot_batch(rng, y2, radr, angr, 1.10, 0.34)   # 光带上的更亮、五角星更多

    y = np.concatenate([y1, y2])
    r = np.concatenate([r1, radr])
    a = np.concatenate([a1, angr])
    col = np.concatenate([b1[0], b2[0]])
    size = np.concatenate([b1[1], b2[1]])
    aux = np.concatenate([b1[2], b2[2]])
    t0 = np.concatenate([b1[3], b2[3]])
    r_s = np.concatenate([b1[4], b2[4]])
    a_s = np.concatenate([b1[5], b2[5]])
    n_all = y.size

    G["dots"] = {
        "r_t": r.astype(np.float32), "y_t": y.astype(np.float32),
        "a_t": a.astype(np.float32), "r_s": r_s.astype(np.float32),
        "a_s": a_s.astype(np.float32),
        "t0": t0.astype(np.float32), "col": col.astype(np.float32),
        "size": size.astype(np.float32), "aux": aux.astype(np.float32),
        "n": n_all,
    }


def build_ground():
    rng = np.random.default_rng(SEED + 3)
    n = N_GROUND
    rr = 11.0 * np.power(rng.random(n), 0.72)
    aa = rng.random(n) * TAU
    buf = np.zeros((n, 8), np.float32)
    buf[:, 0] = rr * np.cos(aa)
    buf[:, 1] = GROUND_Y + rng.normal(0.0, 0.006, n)
    buf[:, 2] = rr * np.sin(aa)
    fall = 0.55 + 0.45 * np.exp(-rr / 4.5)
    glow = np.exp(-rr * rr / 2.20)
    b = rng.uniform(0.24, 0.52, n) * fall * (1.0 + 0.90 * glow)
    col = np.array([0.72, 0.88, 1.00], np.float32) * b[:, None]
    col *= rng.uniform(0.90, 1.10, (n, 1))
    buf[:, 3:6] = col
    buf[:, 6] = rng.uniform(0.95, 2.05, n)
    buf[:, 7] = rng.random(n)
    G["ground"] = buf


def build_snow():
    rng = np.random.default_rng(SEED + 9)
    n = N_SNOW
    buf = np.zeros((n, 9), np.float32)
    buf[:, 0] = rng.uniform(-3.4, 3.4, n)
    buf[:, 1] = rng.uniform(0.0, SNOW_SPAN, n)
    buf[:, 2] = rng.uniform(-2.6, 3.6, n)
    col = np.array([0.80, 0.92, 1.00], np.float32) * rng.uniform(0.45, 0.95, n)[:, None]
    buf[:, 3:6] = col
    buf[:, 6] = rng.uniform(0.40, 1.25, n)
    buf[:, 7] = rng.random(n)
    buf[:, 8] = rng.uniform(0.20, 0.55, n)
    G["snow"] = buf


def build_balls():
    """树上的彩色发光球：大小不一，挂在树枝外缘与光带上，立体感靠着色器做球面明暗"""
    rng = np.random.default_rng(SEED + 12)
    n = N_BALL
    hn = np.power(rng.random(n), 1.20)
    y = Y_BASE + hn * TREE_H * 0.90 + 0.02
    env = R_BASE * (1.0 - hn * 0.92)
    on_rib = rng.random(n) < 0.32
    r_rib = R_BASE * (1.0 - hn * 0.90) * 1.20 + rng.normal(0.0, 0.025, n)
    r_branch = env * rng.uniform(0.97, 1.18, n)
    r = np.where(on_rib, r_rib, r_branch)
    a = rng.random(n) * TAU

    pal = np.array([[1.00, 0.28, 0.60],     # 玫红
                    [0.66, 0.36, 1.00],     # 紫罗兰
                    [1.00, 0.56, 0.18],     # 橙
                    [1.00, 0.82, 0.28],     # 金
                    [0.20, 0.80, 1.00],     # 冰蓝
                    [0.22, 1.00, 0.78],     # 青绿
                    [1.00, 0.46, 0.30]],    # 珊瑚橙
                   np.float32)
    col = pal[rng.integers(0, pal.shape[0], n)].copy()
    col *= rng.uniform(0.80, 1.30, (n, 1))

    size = rng.uniform(5.0, 14.0, n)
    big = rng.random(n) < 0.12
    size = np.where(big, rng.uniform(14.0, 22.0, n), size)

    u = np.clip((y - Y_BASE) / TREE_H, 0.0, 1.0)
    t0 = T_ASM0 + u * (T_ASM1 - T_ASM0 - DUR) + 0.55
    G["balls"] = {
        "r_t": r.astype(np.float32), "y_t": y.astype(np.float32),
        "a_t": a.astype(np.float32),
        "r_s": rng.uniform(0.55, 2.45, n).astype(np.float32),
        "a_s": (rng.random(n) * TAU).astype(np.float32),
        "t0": t0.astype(np.float32), "col": col.astype(np.float32),
        "size": size.astype(np.float32),
        "aux": rng.random(n).astype(np.float32), "n": n,
    }


def build_all():
    build_main()
    build_dots()
    build_balls()
    build_ground()
    build_snow()


# ============================== 每帧动画 ==============================
def _animate(d, t):
    n = d["n"]
    e = np.clip((t - d["t0"]) / DUR, 0.0, 1.0)
    ee = 1.0 - np.power(1.0 - e, 2.2)
    yaw = YAW_RATE * max(0.0, t - T_ASM0)
    ang = d["a_s"] + (d["a_t"] - d["a_s"]) * ee + SWIRL * (1.0 - ee) + yaw
    r = d["r_s"] + (d["r_t"] - d["r_s"]) * ee
    y = SNOW_BASE + 0.03 + (d["y_t"] - SNOW_BASE - 0.03) * ee

    pos = np.empty((n, 3), np.float32)
    pos[:, 0] = np.cos(ang) * r
    pos[:, 1] = y
    pos[:, 2] = np.sin(ang) * r

    vis = np.power(np.clip(e / 0.30, 0.0, 1.0), 0.75)
    tw = 0.88 + 0.20 * np.sin(t * 2.0 + d["aux"] * TAU)
    return pos, (vis * tw).astype(np.float32)


def fill_buffer(d, t, buf):
    pos, k = _animate(d, t)
    buf[:, 0:3] = pos
    np.multiply(d["col"], k[:, None], out=buf[:, 3:6])
    buf[:, 6] = d["size"]
    buf[:, 7] = d["aux"]


# ============================== 着色器 ==============================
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
uniform float u_max;
in vec3 in_pos;
in vec3 in_col;
in float in_size;
in float in_aux;
out vec3 v_col;
void main(){
    vec4 vp = u_view * vec4(in_pos, 1.0);
    gl_Position = u_proj * vp;
    float dist = max(0.35, -vp.z);
    float tw = 0.86 + 0.28 * sin(u_time * 2.0 + in_aux * 6.2831853);
    gl_PointSize = clamp(in_size * u_px * (3.6 / dist), 1.0, u_max);
    v_col = in_col * (u_gain * tw);
}
"""

VS_SNOW = """#version 330
uniform mat4 u_view;
uniform mat4 u_proj;
uniform float u_px;
uniform float u_gain;
uniform float u_time;
uniform float u_base;
uniform float u_span;
in vec3 in_pos;
in vec3 in_col;
in float in_size;
in float in_aux;
in float in_speed;
out vec3 v_col;
void main(){
    float h = mod(in_pos.y - u_time * in_speed, u_span);
    float y = u_base + h;
    float x = in_pos.x + 0.17 * sin(u_time * 0.50 + in_aux * 6.2831853);
    float z = in_pos.z + 0.11 * cos(u_time * 0.37 + in_aux * 4.7123889);
    vec4 vp = u_view * vec4(x, y, z, 1.0);
    gl_Position = u_proj * vp;
    float dist = max(0.35, -vp.z);
    float edge = smoothstep(u_span, u_span - 0.90, h) * smoothstep(0.0, 0.30, h);
    float tw = 0.62 + 0.38 * sin(u_time * 1.6 + in_aux * 12.5663706);
    gl_PointSize = clamp(in_size * u_px * (3.6 / dist), 1.0, 14.0);
    v_col = in_col * (u_gain * edge * tw);
}
"""

VS_STAR = """#version 330
uniform mat4 u_view;
uniform mat4 u_proj;
uniform float u_px;
uniform float u_gain;
uniform float u_time;
uniform float u_max;
in vec3 in_pos;
in vec3 in_col;
in float in_size;
in float in_aux;
out vec3 v_col;
out float v_kind;
void main(){
    vec4 vp = u_view * vec4(in_pos, 1.0);
    gl_Position = u_proj * vp;
    float dist = max(0.35, -vp.z);
    float kind = step(1.0, in_aux);           // 0 = 十字星芒, 1 = 五角星
    float ph = fract(in_aux);
    float spd = 1.1 + 2.6 * fract(ph * 7.31);  // 每颗星自己的闪烁频率
    float pulse = 0.5 + 0.5 * sin(u_time * spd + ph * 6.2831853);
    float tw = 0.42 + 0.58 * pulse * pulse;    // 会“亮—暗”地眨眼
    gl_PointSize = clamp(in_size * u_px * (3.6 / dist), 2.0, u_max) * (0.82 + 0.30 * tw);
    v_col = in_col * (u_gain * tw);
    v_kind = kind;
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

FS_STAR = """#version 330
in vec3 v_col;
in float v_kind;
out vec4 f_color;
void main(){
    vec2 q = gl_PointCoord * 2.0 - 1.0;
    float r2 = dot(q, q);
    if (r2 > 1.0) discard;
    float d = sqrt(r2);
    float a;
    if (v_kind > 0.5) {
        // 五角星：五个尖角 + 中心亮核 + 柔光晕（光晕让 bloom 把它点亮）
        float ang = atan(q.y, q.x) + 1.5707963;
        float lobe = 0.5 + 0.5 * cos(5.0 * ang);
        float edge = 0.36 + 0.58 * pow(lobe, 1.30);
        float fill = smoothstep(edge, edge * 0.58, d);
        a = fill * 1.15 + 0.85 * exp(-r2 * 6.0) + 0.30 * exp(-r2 * 1.9);
        a *= 1.0 - smoothstep(0.78, 1.0, d);
    } else {
        // 十字星芒
        float core = exp(-r2 * 10.0);
        float ax = exp(-abs(q.y) * 26.0) * exp(-abs(q.x) * 2.0);
        float ay = exp(-abs(q.x) * 26.0) * exp(-abs(q.y) * 2.0);
        a = core * 1.20 + 1.00 * (ax + ay) + 0.28 * exp(-r2 * 1.9);
        a *= 1.0 - smoothstep(0.70, 1.0, d);
    }
    f_color = vec4(v_col * a, 1.0);
}
"""

VS_BALL = """#version 330
uniform mat4 u_view;
uniform mat4 u_proj;
uniform float u_px;
uniform float u_gain;
uniform float u_time;
uniform float u_max;
in vec3 in_pos;
in vec3 in_col;
in float in_size;
in float in_aux;
out vec3 v_col;
out float v_aux;
void main(){
    vec4 vp = u_view * vec4(in_pos, 1.0);
    gl_Position = u_proj * vp;
    float dist = max(0.35, -vp.z);
    float tw = 0.84 + 0.20 * sin(u_time * 1.45 + in_aux * 6.2831853);
    gl_PointSize = clamp(in_size * u_px * (3.6 / dist), 2.0, u_max);
    float dz = clamp((dist - 5.55) / 1.75, -1.0, 1.0);
    v_col = in_col * (u_gain * tw * (0.76 - 0.26 * dz));   // 越靠后越暗，强化体积
    v_aux = in_aux;
}
"""

FS_BALL = """#version 330
in vec3 v_col;
in float v_aux;
out vec4 f_color;
void main(){
    vec2 q = gl_PointCoord * 2.0 - 1.0;
    q.y = -q.y;
    float r2 = dot(q, q);
    if (r2 > 1.0) discard;
    float nz = sqrt(max(0.0, 1.0 - r2));
    vec3 n = vec3(q, nz);

    // 主光 + 高光（固定视线方向的光，球读起来才有立体感）
    vec3 L = normalize(vec3(-0.42, 0.62, 0.66));
    float diff = max(dot(n, L), 0.0);
    vec3 H = normalize(L + vec3(0.0, 0.0, 1.0));
    float spec = pow(max(dot(n, H), 0.0), 26.0);

    float rim = smoothstep(0.52, 1.0, r2);          // 边缘透光（玻璃感）
    vec3 col = v_col * (0.30 + 0.90 * diff) + v_col * rim * 0.95
             + vec3(1.0, 0.98, 1.0) * spec * 0.85;

    float a = smoothstep(1.0, 0.90, sqrt(r2));      // 硬边，球才不会糊成光斑
    float halo = exp(-r2 * 1.5) * 0.16;             // 外圈柔光，交给 bloom
    f_color = vec4(col * a + v_col * halo, 1.0);
}
"""

FS_HEART = """#version 330
in vec3 v_col;
out vec4 f_color;
void main(){
    // gl_PointCoord 的 y 向下，翻上来让爱心正立
    vec2 q = gl_PointCoord * 2.0 - 1.0;
    q.y = -q.y;                 // gl_PointCoord 的 t 轴向下，翻上来让爱心正立
    // 经典心形隐式曲线 (x^2 + y^2 - 1)^3 - x^2 y^3 = 0
    vec2 h = vec2(q.x * 1.4199, q.y * 1.3928 + 0.1218);
    float g0 = h.x * h.x + h.y * h.y - 1.0;
    float f = g0 * g0 * g0 - h.x * h.x * h.y * h.y * h.y;
    // 不用 dFdx 求距离：直接按 f 的量级给固定软边（sprite 尺寸固定，稳定可靠）
    float body = smoothstep(0.10, -0.02, f);     // 实心填充 + 抗锯齿
    float rim = exp(-abs(f) * 46.0);             // 边缘亮线
    float halo = exp(-max(f, 0.0) * 7.0) * 0.20; // 外发光
    float a = body * 0.52 + rim * 1.22 + halo * 0.34;
    vec3 col = mix(v_col, vec3(1.00, 0.60, 0.76), rim * 0.38);   // 边缘带一点暖粉
    a *= 1.0 - smoothstep(0.94, 1.0, length(q));
    f_color = vec4(col * a, 1.0);
}
"""

FS_BG = """#version 330
uniform vec2 u_res;
uniform float u_time;
uniform vec3 u_halo;
uniform vec3 u_star;
uniform float u_horizon;
in vec2 v_uv;
out vec4 f_color;

float hash21(vec2 p){
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

void main(){
    vec2 uv = v_uv;
    vec2 p = (uv - 0.5) * vec2(u_res.x / u_res.y, 1.0);
    float d = length(p);
    float asp = u_res.x / u_res.y;

    vec3 c = mix(vec3(0.0100, 0.0170, 0.0400), vec3(0.0014, 0.0026, 0.0072),
                 smoothstep(-0.45, 0.80, uv.y - 0.5));

    float hz = exp(-pow((uv.y - u_horizon) / 0.075, 2.0));
    c += vec3(0.30, 0.44, 0.80) * (0.050 * hz);

    float g = clamp((u_horizon - uv.y) / 0.95, 0.0, 1.0);
    float near = 0.45 + 0.55 * exp(-d * 1.3);
    c += vec3(0.10, 0.15, 0.28) * (0.34 * g * near);
    c += vec3(0.30, 0.40, 0.62) * (0.075 * g * g * near);

    vec2 gp = uv * vec2(asp, 1.0) * 120.0;
    vec2 id = floor(gp);
    vec2 f = fract(gp) - 0.5;
    float h = hash21(id);
    float tw = 0.55 + 0.45 * sin(u_time * (1.0 + h * 7.0) + h * 40.0);
    c += vec3(0.74, 0.84, 1.00) * exp(-dot(f, f) * 54.0) * 0.20 * tw
         * smoothstep(0.980, 0.996, h);

    vec2 sp = (uv - u_star.xy) * vec2(asp, 1.0);
    float rs = dot(sp, sp);
    c += vec3(0.62, 0.86, 1.00) * u_star.z
         * (0.055 * exp(-rs * 900.0) + 0.016 * exp(-rs * 30.0) + 0.004 * exp(-rs * 2.6));

    float rayAng = atan(sp.y, sp.x);
    float ray = 0.55 + 0.45 * sin(rayAng * 9.0 + 1.7) * sin(rayAng * 5.0 - 0.6);
    c += vec3(0.55, 0.72, 1.00) * u_star.z * (0.012 * ray * exp(-length(sp) * 1.9));

    c += vec3(0.14, 0.36, 1.00) * (0.022 * u_halo.x * exp(-dot(p, p) * 3.0));
    c += vec3(0.55, 0.72, 1.00) * (0.030 * u_halo.z * g);

    c *= 1.0 - 0.58 * smoothstep(0.34, 1.00, d);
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
    vec2 off = dv * r2 * 0.0030;

    vec3 scene;
    scene.r = texture(u_scene, v_uv + off).r;
    scene.g = texture(u_scene, v_uv).g;
    scene.b = texture(u_scene, v_uv - off).b;

    vec3 bl = texture(u_b1, v_uv).rgb * 0.85
            + texture(u_b2, v_uv).rgb * 0.62
            + texture(u_b3, v_uv).rgb * 0.40
            + texture(u_b4, v_uv).rgb * 0.34;

    vec3 c = aces((scene + bl) * u_expo);
    c = mix(vec3(dot(c, vec3(0.299, 0.587, 0.114))), c, u_sat);
    c = mix(c, vec3(0.92, 0.97, 1.0), clamp(u_flash, 0.0, 1.0) * 0.40);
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


def _perspective(fovy, aspect, near=0.1, far=200.0):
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


def _project(view, proj, p):
    v = view.astype(np.float64) @ np.array([p[0], p[1], p[2], 1.0])
    c = proj.astype(np.float64) @ v
    if abs(c[3]) < 1e-6:
        return None
    return (c[0] / c[3], c[1] / c[3])


def stage_label(t):
    if t < T_ASM0:
        return "雪夜 · 只有雪地和落雪"
    if t < T_ASM0 + 1.0:
        return "粒子从雪地里升起 · 绕树中轴汇集"
    if t < T_ASM1:
        p = int(100.0 * (t - T_ASM0) / (T_ASM1 - T_ASM0))
        return "从下往上汇集 %d%%" % max(0, min(100, p))
    if t < T_STAR + 1.0:
        return "树顶大星星亮起"
    return "圣诞树 · 星光洒在雪地上"


# ============================== 主程序 ==============================
class TreeApp:
    def __init__(self, args):
        self.glfw = glfw
        self.mgl = moderngl
        self.args = args
        self.W = max(360, int(args.width))
        self.H = max(360, int(args.height))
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
        self.fw = 0
        self.fh = 0
        self.levels = []

        t0 = time.perf_counter()
        print("[..] 构建点云: 树 %d + 飘带 %d + 星点缀 %d + 彩球 %d + 雪地 %d + 落雪 %d"
              % (N_TREE, N_RIBBON, N_DOT + N_RIB_STAR, N_BALL, N_GROUND, N_SNOW))
        build_all()
        print("[OK] 点云就绪  (%.2fs)" % (time.perf_counter() - t0))

        if glfw is None or moderngl is None:
            raise RuntimeError("需要 moderngl 和 glfw: pip install moderngl glfw")
        if not glfw.init():
            raise RuntimeError("glfw 初始化失败")
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        glfw.window_hint(glfw.OPENGL_FORWARD_COMPAT, glfw.TRUE)
        glfw.window_hint(glfw.SAMPLES, 0)
        if (args.shot or args.stills) and not args.visible:
            glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        self.win = glfw.create_window(self.W, self.H, "3D 粒子圣诞树 - 实时预览", None, None)
        if not self.win:
            glfw.terminate()
            raise RuntimeError("无法创建窗口: 需要 OpenGL 3.3")
        glfw.make_context_current(self.win)
        glfw.swap_interval(1)
        print("[OK] OpenGL 上下文已创建")
        self.ctx = moderngl.create_context()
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
            v1 = self.ctx.buffer(verts.tobytes())
            v2 = self.ctx.buffer(uvs.tobytes())
            return self.ctx.vertex_array(prog, [(v1, "2f", "in_vert"), (v2, "2f", "in_uv")])
        verts = np.array([-1, -1, 3, -1, -1, 3], np.float32)
        return self.ctx.vertex_array(prog, [(self.ctx.buffer(verts.tobytes()), "2f", "in_vert")])

    def _setup_scene(self):
        ctx = self.ctx
        self.prog_point = ctx.program(vertex_shader=VS_POINT, fragment_shader=FS_POINT)
        self.prog_star = ctx.program(vertex_shader=VS_STAR, fragment_shader=FS_STAR)
        self.prog_heart = ctx.program(vertex_shader=VS_POINT, fragment_shader=FS_HEART)
        self.prog_ball = ctx.program(vertex_shader=VS_BALL, fragment_shader=FS_BALL)
        self.prog_snow = ctx.program(vertex_shader=VS_SNOW, fragment_shader=FS_POINT)
        self.prog_bg = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_BG)
        self.vao_bg = self._quad_vao(self.prog_bg)

        n = G["main"]["n"]
        self.n_main = n
        self.buf_main = np.zeros((n, 8), np.float32)
        self.vbo_main = ctx.buffer(self.buf_main.tobytes())
        self.vao_main = ctx.vertex_array(
            self.prog_point,
            [(self.vbo_main, "3f 3f 1f 1f", "in_pos", "in_col", "in_size", "in_aux")])

        nd = G["dots"]["n"]
        self.buf_dots = np.zeros((nd, 8), np.float32)
        self.vbo_dots = ctx.buffer(self.buf_dots.tobytes())
        self.vao_dots = ctx.vertex_array(
            self.prog_star,
            [(self.vbo_dots, "3f 3f 1f 1f", "in_pos", "in_col", "in_size", "in_aux")])

        nb = G["balls"]["n"]
        self.buf_balls = np.zeros((nb, 8), np.float32)
        self.vbo_balls = ctx.buffer(self.buf_balls.tobytes())
        self.vao_balls = ctx.vertex_array(
            self.prog_ball,
            [(self.vbo_balls, "3f 3f 1f 1f", "in_pos", "in_col", "in_size", "in_aux")])

        self.vbo_ground = ctx.buffer(G["ground"].tobytes())
        self.vao_ground = ctx.vertex_array(
            self.prog_point,
            [(self.vbo_ground, "3f 3f 1f 1f", "in_pos", "in_col", "in_size", "in_aux")])

        self.vbo_snow = ctx.buffer(G["snow"].tobytes())
        self.vao_snow = ctx.vertex_array(
            self.prog_snow,
            [(self.vbo_snow, "3f 3f 1f 1f 1f",
              "in_pos", "in_col", "in_size", "in_aux", "in_speed")])

        # 树顶星：光晕 + 星芒核心，各一个点
        self.star_halo = np.zeros((1, 8), np.float32)
        self.star_core = np.zeros((1, 8), np.float32)
        self.vbo_sh = ctx.buffer(self.star_halo.tobytes())
        self.vao_sh = ctx.vertex_array(
            self.prog_point, [(self.vbo_sh, "3f 3f 1f 1f", "in_pos", "in_col", "in_size", "in_aux")])
        self.vbo_sc = ctx.buffer(self.star_core.tobytes())
        self.vao_sc = ctx.vertex_array(
            self.prog_star, [(self.vbo_sc, "3f 3f 1f 1f", "in_pos", "in_col", "in_size", "in_aux")])

        # 树顶的爱心（代替原来的四角星核心）
        self.heart = np.zeros((1, 8), np.float32)
        self.vbo_heart = ctx.buffer(self.heart.tobytes())
        self.vao_heart = ctx.vertex_array(
            self.prog_heart, [(self.vbo_heart, "3f 3f 1f 1f", "in_pos", "in_col", "in_size", "in_aux")])

        self.tex_scene = None
        self.fbo_scene = None
        self._resize()

    def _setup_post(self):
        ctx = self.ctx
        self.prog_bright = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_BRIGHT)
        self.prog_copy = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_COPY)
        self.prog_blur = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_BLUR)
        self.prog_comp = ctx.program(vertex_shader=VS_QUAD, fragment_shader=FS_COMPOSITE)
        self.vao_bright = self._quad_vao(self.prog_bright)
        self.vao_copy = self._quad_vao(self.prog_copy)
        self.vao_blur = self._quad_vao(self.prog_blur)
        self.vao_comp = self._quad_vao(self.prog_comp)

    def _setup_hud(self):
        ctx = self.ctx
        self.prog_hud = ctx.program(vertex_shader=VS_HUD, fragment_shader=FS_HUD)
        self.vao_hud = self._quad_vao(self.prog_hud, uv=True)
        self.hud_tex = ctx.texture((760, 88), 4)
        self.hud_tex.filter = (self.mgl.LINEAR, self.mgl.LINEAR)
        self.hud_tex.repeat_x = False
        self.hud_tex.repeat_y = False
        self.hud_tex.write(np.zeros((88, 760, 4), np.uint8).tobytes())
        self.hud_img = Image.new("RGBA", (760, 88), (0, 0, 0, 0))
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
        for _ in range(4):
            lw, lh = max(lw // 2, 8), max(lh // 2, 8)
            tex, fbo = [], []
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
        self.az = float(np.clip(self.az - (x - self.mx) * 0.006, -1.3, 1.3))
        self.el = float(np.clip(self.el + (y - self.my) * 0.005, -0.55, 0.75))
        self.mx, self.my = x, y

    def _on_scroll(self, win, dx, dy):
        self.dist = float(np.clip(self.dist * (0.90 ** dy), 2.2, 10.0))

    # ---------- 每帧 ----------
    def _camera(self):
        az = self.az + 0.10 * math.sin(0.31 * self.t) + 0.035 * math.sin(0.77 * self.t + 1.1)
        el = self.el + 0.030 * math.sin(0.26 * self.t + 0.6) + 0.09
        d = self.dist
        eye = (d * math.sin(az) * math.cos(el),
               TARGET_Y + d * math.sin(el),
               d * math.cos(az) * math.cos(el))
        view = _look_at(eye, (0.0, TARGET_Y, 0.0), (0.0, 1.0, 0.0))
        aspect = self.fw / max(self.fh, 1)
        fovy = BASE_FOVY
        if aspect < 1.0:
            fovy = 2.0 * math.atan(math.tan(BASE_FOVY * 0.5) / aspect)
        proj = _perspective(fovy, aspect)
        return view, proj

    def _upload(self):
        t = self.t
        fill_buffer(G["main"], t, self.buf_main)
        self.vbo_main.write(self.buf_main)
        fill_buffer(G["dots"], t, self.buf_dots)
        fill_buffer(G["balls"], t, self.buf_balls)
        self.vbo_balls.write(self.buf_balls.tobytes())
        self.vbo_dots.write(self.buf_dots)

    def _star_params(self):
        """返回 (顶星亮度 0..1, 闪光强度 0..1)"""
        s = max(0.0, min(1.0, (self.t - T_STAR) / 1.10))
        s = s * s * (3.0 - 2.0 * s)
        puls = 0.88 + 0.12 * math.sin(self.t * 1.7)
        flash = 0.13 * math.exp(-((self.t - T_STAR - 0.30) / 0.22) ** 2)
        return s * puls, flash

    def _draw(self, dt):
        mgl = self.mgl
        ctx = self.ctx
        fw, fh = self.fw, self.fh
        view, proj = self._camera()

        star_i, flash = self._star_params()
        halo = (1.0, 1.0, 1.0)

        # 顶星屏幕位置（给背景辉光用）
        sp = _project(view, proj, (0.0, STAR_Y, 0.0))
        if sp is None:
            sp = (0.0, 0.2)
        star_uv = (sp[0] * 0.5 + 0.5, sp[1] * 0.5 + 0.5)
        hp = _project(view, proj, (0.0, GROUND_Y, -400.0))
        horizon_v = (hp[1] * 0.5 + 0.5) if hp else 0.40

        # 1) 背景
        self.fbo_scene.use()
        ctx.viewport = (0, 0, fw, fh)
        ctx.disable(mgl.BLEND)
        self.fbo_scene.clear(0.0, 0.0, 0.0, 0.0)
        self.prog_bg["u_res"].value = (float(fw), float(fh))
        self.prog_bg["u_time"].value = float(self.t)
        self.prog_bg["u_halo"].value = halo
        self.prog_bg["u_star"].value = (float(star_uv[0]), float(star_uv[1]), float(star_i))
        self.prog_bg["u_horizon"].value = float(horizon_v)
        self.vao_bg.render(mgl.TRIANGLES, vertices=3)

        ctx.enable(mgl.BLEND)
        ctx.blend_func = (mgl.ONE, mgl.ONE)
        px = float(self.args.pt) * (fh / 1000.0)

        # 2) 雪地
        p = self.prog_point
        p["u_view"].write(_mat_bytes(view))
        p["u_proj"].write(_mat_bytes(proj))
        p["u_px"].value = px * 0.92
        p["u_gain"].value = float(self.args.gain)
        p["u_time"].value = float(self.t)
        p["u_max"].value = 26.0
        self.vao_ground.render(mgl.POINTS, vertices=N_GROUND)

        # 3) 落雪
        s = self.prog_snow
        s["u_view"].write(_mat_bytes(view))
        s["u_proj"].write(_mat_bytes(proj))
        s["u_px"].value = px * 0.95
        s["u_gain"].value = float(self.args.snow)
        s["u_time"].value = float(self.t)
        s["u_base"].value = float(SNOW_BASE)
        s["u_span"].value = float(SNOW_SPAN)
        self.vao_snow.render(mgl.POINTS, vertices=N_SNOW)

        # 4) 树 + 飘带
        p["u_gain"].value = float(self.args.gain) * 1.20
        self.vao_main.render(mgl.POINTS, vertices=self.n_main)

        # 5) 小星星点缀
        st = self.prog_star
        st["u_view"].write(_mat_bytes(view))
        st["u_proj"].write(_mat_bytes(proj))
        st["u_px"].value = px * 1.15
        st["u_gain"].value = float(self.args.gain) * 1.80
        st["u_time"].value = float(self.t)
        st["u_max"].value = 90.0
        self.vao_dots.render(mgl.POINTS, vertices=G["dots"]["n"])

        # 5.5) 彩色发光球
        bl = self.prog_ball
        bl["u_view"].write(_mat_bytes(view))
        bl["u_proj"].write(_mat_bytes(proj))
        bl["u_px"].value = px * 1.05
        bl["u_gain"].value = float(self.args.gain) * 1.18
        bl["u_time"].value = float(self.t)
        bl["u_max"].value = 200.0
        self.vao_balls.render(mgl.POINTS, vertices=G["balls"]["n"])

        # 6) 树顶大星星
        if star_i > 0.001:
            self.star_halo[0, 0:3] = (0.0, STAR_Y, 0.0)
            self.star_halo[0, 3:6] = np.array([0.52, 0.76, 1.00], np.float32) * (0.008 * star_i)
            self.star_halo[0, 6] = 22.0
            self.star_halo[0, 7] = 0.0
            self.vbo_sh.write(self.star_halo.tobytes())
            p["u_px"].value = px
            p["u_gain"].value = 1.0
            p["u_max"].value = 700.0
            self.vao_sh.render(mgl.POINTS, vertices=1)

            self.heart[0, 0:3] = (0.0, STAR_Y, 0.0)
            self.heart[0, 3:6] = np.array([0.44, 0.74, 1.00], np.float32) * (0.98 * star_i)
            self.heart[0, 6] = 42.0
            self.heart[0, 7] = 0.0
            self.vbo_heart.write(self.heart.tobytes())
            hh = self.prog_heart
            hh["u_view"].write(_mat_bytes(view))
            hh["u_proj"].write(_mat_bytes(proj))
            hh["u_px"].value = px
            hh["u_gain"].value = 1.0
            hh["u_time"].value = float(self.t)
            hh["u_max"].value = 260.0
            self.vao_heart.render(mgl.POINTS, vertices=1)

        ctx.disable(mgl.BLEND)

        # 7) 辉光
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

        # 8) 合成
        ctx.screen.use()
        ctx.viewport = (0, 0, fw, fh)
        self.tex_scene.use(0)
        for k in range(4):
            lv[k]["tex"][0].use(k + 1)
        c = self.prog_comp
        c["u_scene"].value = 0
        c["u_b1"].value = 1
        c["u_b2"].value = 2
        c["u_b3"].value = 3
        c["u_b4"].value = 4
        c["u_res"].value = (float(fw), float(fh))
        c["u_expo"].value = float(self.args.expo)
        c["u_sat"].value = float(self.args.sat)
        c["u_flash"].value = float(flash)
        c["u_time"].value = float(self.t)
        self.vao_comp.render(mgl.TRIANGLES, vertices=3)

        if self.hud_on:
            self._draw_hud(fw, fh, dt)

    # ---------- HUD ----------
    def _hud_rebuild(self):
        w, h = 760, 88
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.text((12, 4), "%.1fs   %s" % (max(0.0, self.t), stage_label(self.t)),
               font=self.font_l, fill=(226, 240, 255, 255))
        d.text((13, 31), "粒子 %d + 彩球 %d + 雪地 %d + 落雪 %d     %.0f fps%s"
               % (N_TREE + N_RIBBON + N_DOT + N_RIB_STAR, N_BALL, N_GROUND, N_SNOW, self.fps,
                  "   已暂停" if self.paused else ""),
               font=self.font_m, fill=(150, 196, 255, 255))
        d.text((13, 51), "空格 暂停    R 重播    F 复位    S 截图    H 隐藏    ESC 退出",
               font=self.font_s, fill=(176, 190, 214, 220))
        x0, x1, y = 12, w - 12, 76
        d.rectangle([x0, y, x1, y + 4], fill=(24, 36, 62, 230))
        pr = min(max(self.t / T_END, 0.0), 1.0)
        d.rectangle([x0, y, x0 + (x1 - x0) * pr, y + 4], fill=(110, 190, 255, 255))
        self.hud_img = img
        self.hud_tex.write(np.asarray(img)[::-1].copy().tobytes())

    def _draw_hud(self, fw, fh, dt):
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
        arr = np.frombuffer(data, np.uint8).reshape(self.fh, self.fw, 3)[::-1]
        return arr

    def snapshot(self):
        arr = self._read_screen()
        path = os.path.join(HERE, "shot_%05.1fs.png" % max(0.0, self.t))
        Image.fromarray(arr).save(path)
        print("[OK] 截图: %s" % path)
        return path

    def render_still(self, t, path):
        self.t = float(t)
        self.hud_stamp = -1.0
        self._upload()
        self._draw(0.016)
        arr = self._read_screen()
        Image.fromarray(arr).save(path)

    # ---------- 主循环 ----------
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
            if not self.paused:
                self.t += dt
            self._upload()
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

    def bench(self, n):
        glfw = self.glfw
        glfw.swap_interval(0)
        self.ctx.finish()
        t0 = time.perf_counter()
        for i in range(n):
            glfw.poll_events()
            self.t = 6.0 + i * 0.0166
            self._upload()
            self._draw(0.0166)
            glfw.swap_buffers(self.win)
        self.ctx.finish()
        dt = time.perf_counter() - t0
        print("[OK] %d 帧 / %.2f s = %.1f fps" % (n, dt, n / max(dt, 1e-6)))


def main():
    ap = argparse.ArgumentParser(description="3D 粒子圣诞树（实时窗口预览）")
    ap.add_argument("--time", type=float, default=0.0)
    ap.add_argument("--width", type=int, default=1000)
    ap.add_argument("--height", type=int, default=1000)
    ap.add_argument("--shot", default=None)
    ap.add_argument("--stills", default=None)
    ap.add_argument("--times", default="0.5,6,10,14")
    ap.add_argument("--gain", type=float, default=0.52, help="树/雪地亮度")
    ap.add_argument("--snow", type=float, default=1.00, help="雪花亮度")
    ap.add_argument("--expo", type=float, default=1.10, help="曝光")
    ap.add_argument("--thresh", type=float, default=0.72, help="辉光阈值")
    ap.add_argument("--sat", type=float, default=1.28, help="饱和度")
    ap.add_argument("--pt", type=float, default=3.8, help="粒子点径")
    ap.add_argument("--hud", type=int, default=1)
    ap.add_argument("--bench", type=int, default=0)
    ap.add_argument("--visible", type=int, default=0)
    ap.add_argument("--seconds", type=float, default=0.0)
    args = ap.parse_args()

    print("=" * 60)
    print(" 3D 粒子圣诞树（实时窗口预览）")
    print(" 空格 暂停   R 重播   F 复位   S 截图   H 信息   ESC 退出")
    print(" 鼠标左键拖动转视角，滚轮拉近推远")
    print("=" * 60)

    try:
        app = TreeApp(args)
    except Exception:
        print("[XX] 启动失败，检查：")
        print("     1. 显卡驱动需要 OpenGL 3.3 以上")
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
