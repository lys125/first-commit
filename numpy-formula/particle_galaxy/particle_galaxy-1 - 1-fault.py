#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
粒子星系渲染器【稳定版｜支持复用帧，不重复渲染】
=========================================
✅ 重大改动：不再使用系统临时目录，帧保存在本地render_frames文件夹；
✅ 启动自动检测已有png序列，如果帧齐全，直接跳过粒子渲染，直接打包mp4；
✅ Windows单进程，避免进程被杀；
✅ 修改画质参数、输出视频码率，直接重新运行脚本，不会重算粒子！

运行命令：
  python particle_galaxy.py                  # 完整10秒视频，有帧就复用
  python particle_galaxy.py --quick          # 2秒快速预览
  python particle_galaxy.py --still 0.5      # 输出单张静帧

依赖：
  pip install numpy opencv-python imageio-ffmpeg
"""
import os
import sys
import math
import shutil
import argparse
import subprocess
import time
import webbrowser
import glob
from pathlib import Path

# Windows GBK控制台防止打印进度条符号崩溃
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass

try:
    import numpy as np
    import cv2
except ImportError as e:
    print("缺少依赖：" + str(e))
    print("请执行：pip install numpy opencv-python imageio-ffmpeg")
    sys.exit(1)

# ----------------------------------------------------------------------------
# ========== 全局参数 ==========
# ----------------------------------------------------------------------------
W, H = 1280, 720          # 720P
FPS = 24
DUR = 10.0
NFRAMES = int(round(FPS * DUR))
SUBFRAMES = 2
SEED = 7
R0 = 1.0
OMEGA0 = 1.02
OMEGA_EXP = 1.12
GAIN = 19.0
EXPOSURE_MULT = 2.2
cv2.setNumThreads(1)

FRAME_FOLDER = "./render_frames"   # ✅固定本地文件夹，不会消失！
os.makedirs(FRAME_FOLDER, exist_ok=True)

# ----------------------------------------------------------------------------
# 工具数学函数
# ----------------------------------------------------------------------------
def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)

def lerp(a, b, t):
    return a + (b - a) * t

def gauss(rng, n, sigma=1.0):
    return rng.normal(0.0, sigma, n).astype(np.float32)

# ----------------------------------------------------------------------------
# 构建粒子系统
# ----------------------------------------------------------------------------
def build_particles(seed=SEED):
    rng = np.random.default_rng(seed)
    parts = []
    def add(r, th, z, bright, col, ecc, drift, spin_boost=0.0):
        r = np.asarray(r, np.float32).reshape(-1)
        n = r.size
        def vec(x):
            a = np.asarray(x, np.float32)
            return np.full(n, float(a), np.float32) if a.ndim == 0 else a.reshape(-1)
        parts.append(dict(
            r=r,
            th=vec(th),
            z=vec(z),
            B=vec(bright),
            C=np.asarray(col, np.float32).reshape(n, 3),
            ecc=vec(ecc),
            drift=vec(drift),
            boost=vec(spin_boost),
            rot=(rng.random(n) * 2 * np.pi).astype(np.float32),
        ))
    def colorize(rr):
        t = np.clip((rr - 0.25) / 2.0, 0, 1)[:, None]
        c_in = np.array([0.72, 0.86, 1.00], np.float32)
        c_mid = np.array([0.30, 0.58, 1.00], np.float32)
        c_out = np.array([0.13, 0.36, 1.00], np.float32)
        c1 = c_in + (c_mid - c_in) * np.clip(t / 0.35, 0, 1)
        c2 = c_mid + (c_out - c_mid) * np.clip((t - 0.35) / 0.65, 0, 1)
        c = np.where(t < 0.35, c1, c2)
        return (c * (0.85 + 0.3 * rng.random((len(rr), 1)))).astype(np.float32)

    n = 35_000
    r = R0 * (1.0 + gauss(rng, n, 0.042))
    th = rng.random(n) * 2 * np.pi
    z = gauss(rng, n, 0.0160 * R0)
    b = (0.20 + 3.1 * rng.random(n) ** 3.6)
    add(r, th, z, b, colorize(r), 0.022 + 0.085 * rng.random(n), 0.02)

    for arm in range(2):
        n = 42_000
        u = rng.random(n) ** 0.9
        r = R0 * (0.50 + 1.18 * u)
        pitch = 0.56
        th = arm * np.pi + np.log(np.maximum(r, 0.05) / 0.50) / pitch
        th = th + gauss(rng, n, 0.10) + rng.random(n) * 0.36
        z = gauss(rng, n, 0.016 * R0)
        b = 0.22 + 2.6 * rng.random(n) ** 3.4
        add(r, th, z, b, colorize(r), 0.05 + 0.16 * rng.random(n), 0.10)

    n = 35_000
    r = R0 * (1.05 + 1.15 * rng.random(n) ** 1.4)
    th = rng.random(n) * 2 * np.pi
    z = gauss(rng, n, 0.020 * R0)
    b = 0.10 + 2.6 * rng.random(n) ** 3.2
    add(r, th, z, b, colorize(r), 0.08 + 0.24 * rng.random(n), 0.55)

    n = 23_000
    r = R0 * (0.34 + 2.2 * rng.random(n) ** 0.8)
    th = rng.random(n) * 2 * np.pi
    z = gauss(rng, n, 0.012 * R0)
    b = 0.0022 + 0.0075 * rng.random(n) ** 2.0
    add(r, th, z, b, colorize(r), 0.05 + 0.20 * rng.random(n), 0.20)

    n = 6_000
    r = R0 * (0.128 + gauss(rng, n, 0.0022))
    th = rng.random(n) * 2 * np.pi
    z = gauss(rng, n, 0.0022 * R0)
    b = 0.22 + 0.45 * rng.random(n) ** 1.6
    col = np.tile(np.array([0.85, 0.93, 1.00], np.float32), (n, 1))
    add(r, th, z, b, col, 0.0, 0.0)

    n = 8_000
    zc = rng.random(n) * 2 - 1
    phi = rng.random(n) * 2 * np.pi
    rs = 7.5 * R0
    r = rs * np.sqrt(np.maximum(1 - zc * zc, 0.0))
    b = 0.55 + 3.2 * rng.random(n) ** 3.5
    col = np.tile(np.array([0.72, 0.85, 1.00], np.float32), (n, 1))
    col = col * (0.55 + 0.6 * rng.random((n, 1))).astype(np.float32)
    add(r, phi, zc * rs, b, col, 0.0, 0.0)

    P = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    inner = np.clip((P["r"] - 0.16) / 0.42, 0.06, 1.0) ** 0.75
    P["B"] = (P["B"] * inner).astype(np.float32)
    w = np.clip(P["B"] / 3.2, 0.0, 1.0)[:, None] ** 1.3
    P["C"] = (P["C"] * (1.0 - w) + np.array([0.86, 0.94, 1.0], np.float32) * w).astype(np.float32)
    P["om"] = (OMEGA0 * (np.maximum(P["r"], 0.08) / R0) ** -OMEGA_EXP).astype(np.float32)
    P["om"][P["r"] > 5.0 * R0] = 0.0
    return P

# ----------------------------------------------------------------------------
# 相机
# ----------------------------------------------------------------------------
def camera_at(u):
    if u < 0.42:
        a = u / 0.42
        e = 1.0 - (1.0 - a) ** 2.0
        R = lerp(1.95, 1.12, e)
        h = lerp(0.300, 0.196, e)
        vfov = lerp(50.0, 42.0, e)
        az = 0.85 * e
        roll = 0.05 * math.sin(a * 2.4)
        tR = 0.55
        tang = 0.95
        th = 0.145
    elif u < 0.74:
        a = (u - 0.42) / 0.32
        s_ = smoothstep(a)
        R = lerp(1.10, 2.08, s_)
        h = lerp(0.196, 1.46, s_ ** 1.15)
        vfov = lerp(42.0, 62.0, s_)
        az = 0.85 + 0.95 * s_
        roll = 0.09 * math.sin(a * 3.0) * (1.0 - s_ * 0.6)
        k = smoothstep(min(1.0, a / 0.55))
        tR = 0.55 * (1.0 - k)
        tang = 0.95 * (1.0 - k)
        th = 0.145 * (1.0 - k)
    else:
        a = (u - 0.74) / 0.26
        s_ = smoothstep(a)
        R = lerp(2.08, 2.38, s_)
        h = lerp(1.46, 1.66, s_)
        vfov = 62.0
        az = 1.80 + 0.22 * s_
        roll = 0.02 * math.sin(a * 2.0)
        tR, tang, th = 0.0, 0.0, 0.0
    jx = 0.0016 * R0 * (math.sin(u * 61.0) * 0.6 + math.sin(u * 23.0) * 0.4)
    jy = 0.0016 * R0 * (math.sin(u * 47.0 + 1.7) * 0.6 + math.sin(u * 17.0) * 0.4)
    return dict(R=R, h=h + jy, az=az + jx * 3.0, roll=roll, vfov=vfov,
                tR=tR, tang=tang, th=th + jy)

def camera_basis(cam):
    C = np.array([cam["R"] * math.cos(cam["az"]),
                  cam["R"] * math.sin(cam["az"]),
                  cam["h"]], np.float64)
    target = np.array([cam["tR"] * math.cos(cam["az"] + cam["tang"]),
                       cam["tR"] * math.sin(cam["az"] + cam["tang"]),
                       cam["th"]], np.float64)
    fwd = target - C
    fwd /= np.linalg.norm(fwd) + 1e-9
    up0 = np.array([0.0, 0.0, 1.0], np.float64)
    right = np.cross(fwd, up0)
    nr = np.linalg.norm(right)
    right = right / nr if nr > 1e-6 else np.array([1.0, 0, 0])
    up = np.cross(right, fwd)
    r = cam["roll"]
    if abs(r) > 1e-6:
        ur = up * math.cos(r) + right * math.sin(r)
        rr = right * math.cos(r) - up * math.sin(r)
        up, right = ur, rr
    return C, right, up, fwd

# ----------------------------------------------------------------------------
# 渲染帧
# ----------------------------------------------------------------------------
def splat(acc, xs, ys, energy, col):
    x0f = np.floor(xs)
    y0f = np.floor(ys)
    fx = xs - x0f
    fy = ys - y0f
    x0 = x0f.astype(np.int32)
    y0 = y0f.astype(np.int32)
    for dx in (0, 1):
        xi = x0 + dx
        wx = fx if dx else (1.0 - fx)
        for dy in (0, 1):
            yi = y0 + dy
            wy = fy if dy else (1.0 - fy)
            w = wx * wy * energy
            m = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H) & (w > 1e-9)
            if not m.any():
                continue
            idx = (yi[m] * W + xi[m]).astype(np.int64)
            wv = w[m].astype(np.float32)
            for c in range(3):
                acc[c] += np.bincount(idx, weights=wv * col[m, c],
                                      minlength=H * W)[:W * H].reshape(-1)
    return acc

def tr_smooth(x):
    return float(smoothstep(np.array([x]))[0])

def render_frame_data(P, u, exposure):
    cam = camera_at(u)
    C, right, up, fwd = camera_basis(cam)
    f = (H * 0.5) / math.tan(math.radians(cam["vfov"]) * 0.5)
    cx, cy = W * 0.5, H * 0.5
    acc = np.zeros((3, H * W), np.float32)
    gather = smoothstep(np.clip((u - 0.30) / 0.70, 0, 1))
    settle = smoothstep(np.clip((u - 0.80) / 0.20, 0, 1))
    for k in range(SUBFRAMES):
        u0 = u + (k / SUBFRAMES) * exposure
        u1 = u + ((k + 1) / SUBFRAMES) * exposure
        t0, t1 = u0 * DUR, u1 * DUR
        def positions(t):
            tt = t / DUR
            shr = 1.0 - P["drift"] * 0.14 * tr_smooth(tt)
            rr = P["r"] * shr
            th = P["th"] + P["om"] * t * (1.0 + 0.22 * P["boost"] * tr_smooth(tt))
            q = 1.0 - P["ecc"]
            ex = rr * np.cos(th)
            ey = rr * np.sin(th) * q
            rt = P["rot"] + 0.22 * t * (0.4 + P["ecc"] * 4.0)
            cr = np.cos(rt)
            sr = np.sin(rt)
            x = ex * cr - ey * sr
            y = ex * sr + ey * cr
            z = P["z"] * (1.0 - 0.35 * settle)
            return x, y, z
        x0, y0, z0 = positions(t0)
        x1, y1, z1 = positions(t1)
        def project(x, y, z):
            px = x - C[0]
            py = y - C[1]
            pz = z - C[2]
            zc = px * fwd[0] + py * fwd[1] + pz * fwd[2]
            xc = px * right[0] + py * right[1] + pz * right[2]
            yc = px * up[0] + py * up[1] + pz * up[2]
            return xc, yc, zc
        xc0, yc0, zc0 = project(x0, y0, z0)
        xc1, yc1, zc1 = project(x1, y1, z1)
        zmin = 0.012 * R0
        m = (zc0 > zmin) & (zc1 > zmin)
        if not m.any():
            continue
        xc0, yc0, zc0 = xc0[m], yc0[m], zc0[m]
        xc1, yc1, zc1 = xc1[m], yc1[m], zc1[m]
        B = P["B"][m]
        col = P["C"][m]
        sx0 = cx + f * xc0 / zc0
        sy0 = cy - f * yc0 / zc0
        sx1 = cx + f * xc1 / zc1
        sy1 = cy - f * yc1 / zc1
        pad = 40.0
        keep = ((np.maximum(sx0, sx1) > -pad) & (np.minimum(sx0, sx1) < W + pad) &
                (np.maximum(sy0, sy1) > -pad) & (np.minimum(sy0, sy1) < H + pad))
        if not keep.any():
            continue
        sx0, sy0, sx1, sy1 = sx0[keep], sy0[keep], sx1[keep], sy1[keep]
        B, col = B[keep], col[keep]
        seglen = np.hypot(sx1 - sx0, sy1 - sy0)
        nseg = np.clip(np.ceil(seglen / 1.15), 1, 26).astype(np.int32)
        total = int(nseg.sum())
        rep = np.repeat(np.arange(len(nseg)), nseg)
        starts = np.concatenate(([0], np.cumsum(nseg)[:-1]))
        local = np.arange(total) - np.repeat(starts, nseg) + 0.5
        frac = local / np.repeat(nseg, nseg)
        xs = sx0[rep] + (sx1[rep] - sx0[rep]) * frac
        ys = sy0[rep] + (sy1[rep] - sy0[rep]) * frac
        zc_mid = 0.5 * (zc0[keep][rep] + zc1[keep][rep])
        prox = np.clip((1.15 / np.maximum(zc_mid, 0.04)) ** 0.90, 0.55, 6.0)
        e = (B[rep] / np.repeat(nseg, nseg)) * (GAIN * exposure * DUR) * prox
        cc = col[rep]
        splat(acc, xs, ys, e, cc)
    hdr = acc.reshape(3, H, W).transpose(1, 2, 0).copy()
    soft = cv2.GaussianBlur(hdr, (0, 0), 1.15)
    hdr = hdr * 0.80 + soft * 0.32
    zc = float(np.dot(-C, fwd))
    kx = float(np.dot(-C, right))
    ky = float(np.dot(-C, up))
    ccx = cx + f * kx / max(zc, 1e-6)
    ccy = cy - f * ky / max(zc, 1e-6)
    core_r = f * 0.17 / max(zc, 1e-6)
    return hdr, (ccx, ccy), core_r, cam, settle

# ----------------------------------------------------------------------------
# HDR后处理
# ----------------------------------------------------------------------------
_ACES_A, _ACES_B = 2.51, 0.03
_ACES_C, _ACES_D = 2.43, 0.59
_ACES_E = 0.14

def aces(x):
    return np.clip((x * (_ACES_A * x + _ACES_B)) /
                   (x * (_ACES_C * x + _ACES_D) + _ACES_E), 0.0, 1.0)

def bloom(hdr, thresh=0.55, strength=0.85, levels=6):
    bright = np.maximum(hdr - thresh, 0.0)
    pyr = []
    cur = bright
    for i in range(levels):
        cur = cv2.resize(cur, (max(2, cur.shape[1] // 2), max(2, cur.shape[0] // 2)),
                         interpolation=cv2.INTER_AREA)
        sig = 1.6 + i * 0.7
        cur = cv2.GaussianBlur(cur, (0, 0), sig, sigmaY=sig)
        pyr.append(cur)
    out = np.zeros_like(pyr[-1])
    for i in range(len(pyr) - 1, -1, -1):
        if out.shape[:2] != pyr[i].shape[:2]:
            out = cv2.resize(out, (pyr[i].shape[1], pyr[i].shape[0]),
                             interpolation=cv2.INTER_LINEAR)
        out = out * 0.55 + pyr[i]
    out = cv2.resize(out, (hdr.shape[1], hdr.shape[0]), interpolation=cv2.INTER_LINEAR)
    return hdr + out * strength

def anamorphic(hdr, strength=0.30):
    small = cv2.resize(hdr, (W // 2, H // 2), interpolation=cv2.INTER_AREA)
    bright = np.clip(small - 1.1, 0.0, 6.0)
    bright = bright * bright / (bright + 1.0)
    streak = bright
    for _ in range(3):
        streak = cv2.GaussianBlur(streak, (0, 0), sigmaX=9.0, sigmaY=0.9)
    streak = cv2.GaussianBlur(streak, (0, 0), sigmaX=3.0, sigmaY=1.0)
    streak = cv2.resize(streak, (W, H), interpolation=cv2.INTER_LINEAR)
    tint = np.array([0.55, 0.78, 1.25], np.float32)
    return hdr + streak * tint * strength

def lens(hdr, cxy, core_r, k=0.42):
    cx, cy = cxy
    r0 = max(core_r * 1.5, 4.0)
    stride = 1
    yy, xx = np.mgrid[0:H:stride, 0:W:stride].astype(np.float32)
    vx = xx - cx
    vy = yy - cy
    r = np.sqrt(vx * vx + vy * vy) + 1e-6
    s = 1.0 - k * np.exp(-(r / r0) ** 2) * (r0 / (r + 0.6 * r0))
    mx = cx + vx * s
    my = cy + vy * s
    return cv2.remap(hdr, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

def radial_blur(img, cxy, steps=7, scale=0.035, gain=0.22):
    cx, cy = cxy
    acc = img.copy()
    for i in range(1, steps + 1):
        s = 1.0 + scale * i
        M = np.array([[s, 0, cx * (1 - s)], [0, s, cy * (1 - s)]], np.float32)
        acc += cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)
    return img * (1.0 - gain) + (acc / (steps + 1)) * gain

def god_rays(hdr, cxy, strength=0.55, n=26, decay=0.945):
    lum = hdr.max(axis=2)
    m = np.clip(lum - 1.2, 0.0, None) ** 1.4
    m = cv2.resize(m, (W // 3, H // 3), interpolation=cv2.INTER_AREA)
    cx, cy = cxy[0] / 3.0, cxy[1] / 3.0
    hh, ww = m.shape
    acc = np.zeros_like(m)
    wsum = 0.0
    cur = m
    for i in range(n):
        w = decay ** i
        acc += cur * w
        wsum += w
        sc = 1.0 - 0.016
        M = np.array([[sc, 0, cx * (1 - sc)], [0, sc, cy * (1 - sc)]], np.float32)
        cur = cv2.warpAffine(cur, M, (ww, hh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)
    rays = (acc / max(wsum, 1e-6))
    rays = cv2.resize(rays, (W, H), interpolation=cv2.INTER_LINEAR)
    tint = np.array([0.55, 0.78, 1.15], np.float32)
    return hdr + rays[..., None] * tint * strength

def grade(img):
    shadow = np.array([0.78, 0.90, 1.16], np.float32)
    high = np.array([0.97, 0.985, 1.04], np.float32)
    lum = img.mean(axis=2, keepdims=True)
    w = np.clip(lum * 1.15, 0, 1)
    tint = shadow * (1 - w) + high * w
    img = img * tint
    img = img ** 1.28
    return img

def vignette(img, power=1.9, amount=0.55):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx - W / 2) / (W / 2)
    ny = (yy - H / 2) / (H / 2)
    r = np.sqrt(nx * nx + ny * ny) / math.sqrt(2.0)
    v = 1.0 - amount * (r ** power)
    return img * v[..., None]

def chroma(img, amount=0.0016):
    cx, cy = W / 2, H / 2
    out = np.empty_like(img)
    out[..., 1] = img[..., 1]
    for c, s in ((0, 1.0 + amount), (2, 1.0 - amount)):
        M = np.array([[s, 0, cx * (1 - s)], [0, s, cy * (1 - s)]], np.float32)
        out[..., c] = cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)
    return out

def postprocess(hdr, cxy, core_r, u, settle, frame_idx):
    hdr = lens(hdr, cxy, core_r, k=0.40)
    hdr = bloom(hdr, thresh=1.25 - 0.25 * settle, strength=0.85 + 0.30 * settle)
    hdr = anamorphic(hdr, strength=0.30 + 0.14 * settle)
    hdr = radial_blur(hdr, cxy, steps=8, scale=0.026, gain=0.30)
    hdr = god_rays(hdr, cxy, strength=0.30 + 0.22 * settle)
    img = aces(hdr * (1.05 + 0.25 * settle))
    img = grade(img)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt((xx - cxy[0]) ** 2 + (yy - cxy[1]) ** 2)
    core_mask = 1.0 - 0.88 * np.exp(-(d / max(core_r * 1.22, 3.0)) ** 2)
    img = img * core_mask[..., None]
    img = vignette(img, power=1.85, amount=0.52)
    img = chroma(img, 0.0018)
    rng = np.random.default_rng(1000 + frame_idx)
    grain = rng.normal(0, 0.0055, (H, W, 1)).astype(np.float32)
    img = img + grain
    img = np.clip(img, 0, 1)
    img = np.power(img, 1 / 1.05)
    return (img * 255.0 + 0.5).astype(np.uint8)

# ----------------------------------------------------------------------------
# 视频编码工具
# ----------------------------------------------------------------------------
def find_ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    return shutil.which("ffmpeg")

def encode_video(ff, frame_dir, mp4_path, fps):
    for enc in ("libx264", "libopenh264", "mpeg4"):
        cmd = [ff, "-y", "-loglevel", "error",
               "-framerate", str(fps),
               "-i", os.path.join(frame_dir, "f%04d.png"),
               "-c:v", enc, "-preset", "slow" if enc == "libx264" else "medium",
               "-crf", "15" if enc == "libx264" else "4",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4_path]
        cmd = [c for c in cmd if c != ""]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(mp4_path):
            return True
        print(f"  [{enc}] 编码失败，尝试下一个… {r.stderr.strip()[:160]}")
    return False

PLAYER_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>galaxy</title>
<style>
  html,body{margin:0;height:100%;background:#04070e;overflow:hidden}
  body{display:flex;align-items:center;justify-content:center}
  video{width:100%;height:100%;object-fit:contain;display:block;background:#04070e;cursor:pointer;outline:none}
</style>
</head>
<body>
<video id="v" src="__SRC__" __POSTER__ autoplay muted loop playsinline preload="auto"></video>
<script>
(function(){var v=document.getElementById('v');function toggle(){v.paused?v.play():v.pause()}v.addEventListener('click',toggle);window.addEventListener('keydown',e=>{if(e.code==='Space'){e.preventDefault();toggle()}if(e.key==='f'||e.key==='F'){document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen()}})})();
</script>
</body>
</html>
"""

def write_player(out_dir, mp4):
    src = os.path.basename(mp4)
    poster = ""
    html = PLAYER_HTML.replace("__SRC__", src).replace("__POSTER__", poster)
    path = os.path.join(out_dir, "player.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path

def open_in_browser(path, quiet=False):
    try:
        uri = Path(path).resolve().as_uri()
    except Exception as e:
        print(" 生成地址失败：%s" % e)
        return False
    try:
        ok = webbrowser.open(uri)
    except Exception:
        ok = False
    if ok and not quiet:
        print(" 已在浏览器中打开：%s" % uri)
    return ok

# ----------------------------------------------------------------------------
# 主入口
# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="星系渲染【可复用帧｜不重复渲染粒子】")
    ap.add_argument("--still", type=float, default=None, help="单帧 0~1")
    ap.add_argument("--quick", action="store_true", help="2秒预览")
    ap.add_argument("--frames", type=int, default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--open-mp4", action="store_true")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.path.abspath(args.out or here)
    os.makedirs(out_dir, exist_ok=True)

    if args.still is not None:
        P = build_particles(SEED)
        u = float(np.clip(args.still, 0, 1))
        exposure = EXPOSURE_MULT / (FPS * SUBFRAMES) / DUR
        t0 = time.time()
        hdr, cxy, core_r, cam, settle = render_frame_data(P, u, exposure)
        img = postprocess(hdr, cxy, core_r, u, settle, 0)
        path = os.path.join(out_dir, "still_%.2f.png" % u)
        cv2.imwrite(path, cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
        print("[still] 已保存 %s  (%.2fs)" % (path, time.time() - t0))
        if not args.no_open:
            open_in_browser(path)
        return

    total_frames = args.frames or (48 if args.quick else NFRAMES)
    print("=" * 60)
    print(f"星系渲染｜{W}×{H}｜fps={FPS}｜总帧{total_frames}｜帧目录：{FRAME_FOLDER}")
    print("=" * 60)

    # ✅检测已有帧
    existing = sorted(glob.glob(os.path.join(FRAME_FOLDER, "f*.png")))
    have_count = len(existing)
    print(f"检测到已有帧文件：{have_count} / {total_frames}")
    need_render = True
    if have_count >= total_frames:
        print("✅全部帧已存在，跳过粒子渲染，直接编码视频！")
        need_render = False

    if need_render:
        P = build_particles(SEED)
        t_start = time.time()
        for idx in range(total_frames):
            out_png = os.path.join(FRAME_FOLDER, f"f{idx:04d}.png")
            if os.path.exists(out_png):
                continue  # 跳过已经渲染好的帧，简单断点续渲染
            u = idx / max(total_frames - 1, 1)
            exposure = EXPOSURE_MULT / (FPS * SUBFRAMES) / DUR
            hdr, cxy, core_r, cam, settle = render_frame_data(P, u, exposure)
            img = postprocess(hdr, cxy, core_r, u, settle, idx)
            cv2.imwrite(out_png, cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
            done = idx + 1
            el = time.time() - t_start
            eta = el / done * (total_frames - done)
            bar_len = 26
            filled = int(bar_len * done / total_frames)
            bar = "█" * filled + "·" * (bar_len - filled)
            print(f"  [{bar}] {int(100*done/total_frames):3d}%% 已用 {el:3.0f}s 剩余 {eta:3.0f}s", flush=True)

    print("\n开始编码mp4视频...")
    ff = find_ffmpeg()
    if not ff:
        print("❌找不到ffmpeg，请执行 pip install imageio‑ffmpeg；png帧保留在：", FRAME_FOLDER)
        return

    mp4_name = "galaxy_preview.mp4" if args.quick else "galaxy.mp4"
    mp4_full = os.path.join(out_dir, mp4_name)
    ok = encode_video(ff, FRAME_FOLDER, mp4_full, FPS)
    if not ok:
        print("❌视频编码失败，png序列保留在", FRAME_FOLDER)
        return
    size_mb = os.path.getsize(mp4_full) / 1024 / 1024
    print(f"✅完成！输出 {mp4_full} 大小 {size_mb:.1f} MB")
    html_path = write_player(out_dir, mp4_name)
    if not args.no_open:
        if args.open_mp4:
            open_in_browser(mp4_full)
        else:
            open_in_browser(html_path)

if __name__ == "__main__":
    main()
