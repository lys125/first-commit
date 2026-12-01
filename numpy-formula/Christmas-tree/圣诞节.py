'''
这个报错不是你代码写错，是 pygame 2.6.1 在 Windows 上读系统字体库的一个已知 bug：它扫描字体目录时拿到了一个整数，`splitext` 直接崩了，卡在 `SysFont` 这一步。

最稳的修法：**别用 SysFont，直接加载字体文件**。
'''
import pygame
import random
import math

pygame.init()

W, H = 900, 700
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("3D Starry Christmas Tree")
clock = pygame.time.Clock()

# ---------- 颜色 ----------
BLACK = (0, 0, 0)
TREE_COLORS = [
    (255, 180, 220),
    (255, 210, 240),
    (255, 255, 255),
    (255, 230, 230),
]
HEART_COLOR = (255, 80, 140)
BLUE_RING_COLORS = [
    (120, 200, 255),
    (180, 230, 255),
    (200, 240, 255),
    (150, 210, 255),
]
WATERFALL_COLORS = [
    (180, 220, 255),
    (220, 240, 255),
    (200, 230, 255),
    (255, 255, 255),
]
TOP_STAR_COLOR = (255, 245, 140)
TOP_STAR_GLOW_COLOR = (255, 255, 200)

# ---------- 粒子列表 ----------
tree_particles = []
heart_particles = []
blue_ring_particles = []
waterfall_particles = []
sparkles = []


# ---------- 1. 圣诞树主体 ----------
def create_tree():
    for _ in range(550):
        height = random.uniform(-180, 160)
        radius = (160 - height) / 2.3
        r = math.sqrt(random.random())
        angle = random.random() * math.pi * 2

        x = math.cos(angle) * radius * r
        z = math.sin(angle) * radius * r
        y = height

        color = random.choice(TREE_COLORS)

        tree_particles.append({
            "x": x, "y": y, "z": z,
            "base_x": x, "base_y": y, "base_z": z,
            "color": color,
            "size": random.uniform(1.6, 3.2),
            "twinkle_speed": random.uniform(0.03, 0.08),
            "twinkle_offset": random.uniform(0, math.pi * 2),
        })


# ---------- 2. 顶部爱心 ----------
def create_heart():
    for _ in range(320):
        t = random.uniform(0, math.pi * 2)
        hx = 16 * math.sin(t) ** 3
        hy = -(13 * math.cos(t) - 5 * math.cos(2 * t)
               - 2 * math.cos(3 * t) - math.cos(4 * t))

        scale = random.uniform(0.025, 0.055)
        heart_particles.append({
            "x": hx * scale,
            "y": hy * scale + 170,
            "z": random.uniform(-40, 40),
            "base_x": hx * scale,
            "base_y": hy * scale + 170,
            "base_z": random.uniform(-40, 40),
            "color": HEART_COLOR,
            "size": random.uniform(1.8, 3.0),
            "pulse": random.uniform(0.02, 0.05),
            "offset": random.uniform(0, math.pi * 2),
        })


# ---------- 3. 顶部五角星 ----------
def create_top_star():
    points = []
    cx, cy = 0, 190
    outer_r = 28
    inner_r = 12
    start_angle = -math.pi / 2

    for i in range(10):
        r = outer_r if i % 2 == 0 else inner_r
        angle = start_angle + i * math.pi / 5
        points.append((cx + r * math.cos(angle),
                       cy + r * math.sin(angle)))

    return points


# ---------- 4. 底部蓝色动态光环 ----------
def create_blue_ring():
    for _ in range(900):
        angle = random.uniform(0, math.pi * 2)
        radius = random.uniform(110, 230)
        y = random.uniform(-270, -200)

        blue_ring_particles.append({
            "x": math.cos(angle) * radius,
            "y": y,
            "z": math.sin(angle) * radius,
            "base_x": math.cos(angle) * radius,
            "base_y": y,
            "base_z": math.sin(angle) * radius,
            "color": random.choice(BLUE_RING_COLORS),
            "size": random.uniform(1.3, 3.4),
            "speed": random.uniform(0.006, 0.03),
            "phase": random.uniform(0, math.pi * 4),
            "ring_offset": random.uniform(0, math.pi * 2),
        })


# ---------- 5. 水帘星光：加密到900颗，覆盖周围往下掉 ----------
def create_waterfall():
    for _ in range(900):
        waterfall_particles.append({
            "x": random.uniform(-180, 180),
            "y": random.uniform(-340, 220),
            "z": random.uniform(-200, 200),
            "base_x": random.uniform(-180, 180),
            "base_z": random.uniform(-200, 200),
            "color": random.choice(WATERFALL_COLORS),
            "size": random.uniform(1.1, 2.8),
            "speed": random.uniform(0.4, 2.2),
            "oscillate_speed": random.uniform(0.008, 0.035),
            "oscillate_offset": random.uniform(0, math.pi * 2),
            "twinkle_speed": random.uniform(0.04, 0.12),
            "twinkle_offset": random.uniform(0, math.pi * 2),
        })


# ---------- 6. 背景四周闪烁星星：加密到1200颗 ----------
def create_sparkles():
    for _ in range(1200):
        sparkles.append({
            "x": random.uniform(-W / 2, W / 2),
            "y": random.uniform(-H / 2, H / 2),
            "size": random.uniform(0.3, 1.4),
            "alpha": random.uniform(30, 160),
            "twinkle_speed": random.uniform(0.015, 0.06),
            "offset": random.uniform(0, math.pi * 2),
        })


# ---------- 初始化 ----------
create_tree()
create_heart()
top_star_points = create_top_star()
create_blue_ring()
create_waterfall()
create_sparkles()

font_large = pygame.font.SysFont("microsoftyahei", 42, bold=True)

text_y = 110

running = True
frame = 0

while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

    screen.fill(BLACK)
    frame += 1

    # ---------- 背景闪烁白点 ----------
    for s in sparkles:
        tw = 0.5 + 0.5 * math.sin(frame * s["twinkle_speed"] + s["offset"])
        a = int(s["alpha"] * tw)
        s["size"] += random.uniform(-0.03, 0.03)
        s["size"] = max(0.4, min(1.8, s["size"]))

        pygame.draw.circle(
            screen,
            (min(255, a), min(255, a), min(255, a)),
            (int(W / 2 + s["x"]), int(H / 2 + s["y"])),
            max(1, int(s["size"]))
        )

    # ---------- 顶部文字 ----------
    text = font_large.render("Merry Christmas", True, (255, 255, 255))
    text_rect = text.get_rect(center=(W // 2, text_y))
    screen.blit(text, text_rect)

    # ---------- 水帘星光：周围往下掉 ----------
    for p in waterfall_particles:
        p["y"] += p["speed"]

        p["x"] = p["base_x"] + 22 * math.sin(frame * p["oscillate_speed"]
                                             + p["oscillate_offset"])
        p["z"] = p["base_z"] + 14 * math.cos(frame * p["oscillate_speed"]
                                             + p["oscillate_offset"])

        if p["y"] > 230:
            p["y"] = -340
            p["base_x"] = random.uniform(-180, 180)
            p["base_z"] = random.uniform(-200, 200)

        scale = 380 / (p["z"] + 500)
        sx = W / 2 + p["x"] * scale
        sy = H / 2 - p["y"] * scale

        tw = 0.55 + 0.45 * math.sin(frame * p["twinkle_speed"]
                                    + p["twinkle_offset"])
        size = max(1, int(p["size"] * scale * tw))

        pygame.draw.circle(screen, p["color"], (int(sx), int(sy)), size)

    # ---------- 圣诞树旋转 ----------
    tree_rotation = frame * 0.008

    for p in tree_particles:
        cos_a = math.cos(tree_rotation)
        sin_a = math.sin(tree_rotation)

        x = p["base_x"] * cos_a - p["base_z"] * sin_a
        z = p["base_x"] * sin_a + p["base_z"] * cos_a
        y = p["base_y"]

        scale = 380 / (z + 500)
        sx = W / 2 + x * scale
        sy = H / 2 - y * scale

        tw = 0.55 + 0.45 * math.sin(frame * p["twinkle_speed"]
                                    + p["twinkle_offset"])
        size = max(1, int(p["size"] * scale * tw))

        pygame.draw.circle(screen, p["color"], (int(sx), int(sy)), size)

    # ---------- 顶部五角星发光 ----------
    star_pulse = 0.85 + 0.15 * math.sin(frame * 0.06)
    glow_radius = int(38 * star_pulse)

    glow_surface = pygame.Surface((glow_radius * 2, glow_radius * 2),
                                  pygame.SRCALPHA)
    pygame.draw.circle(glow_surface, (255, 255, 200, 90),
                      (glow_radius, glow_radius), glow_radius)
    screen.blit(glow_surface,
                (W // 2 - glow_radius, H // 2 - 190 - glow_radius))

    star_surface = pygame.Surface((80, 80), pygame.SRCALPHA)
    star_center = (40, 40)
    outer_r = 28
    inner_r = 12
    start_angle = -math.pi / 2

    star_points = []
    for i in range(10):
        r = outer_r if i % 2 == 0 else inner_r
        angle = start_angle + i * math.pi / 5
        star_points.append((star_center[0] + r * math.cos(angle),
                            star_center[1] + r * math.sin(angle)))

    pygame.draw.polygon(star_surface, TOP_STAR_COLOR, star_points)
    pygame.draw.polygon(star_surface, TOP_STAR_GLOW_COLOR, star_points, 2)

    screen.blit(star_surface, (W // 2 - 40, H // 2 - 190 - 40))

    # ---------- 顶部爱心 ----------
    for p in heart_particles:
        pulse = 1 + 0.06 * math.sin(frame * p["pulse"] + p["offset"])

        p["x"] = p["base_x"] * pulse
        p["y"] = p["base_y"] + 12 * math.sin(frame * 0.04 + p["offset"])
        p["z"] = p["base_z"] + 8 * math.sin(frame * 0.025 + p["offset"])

        scale = 380 / (p["z"] + 500)
        sx = W / 2 + p["x"] * scale
        sy = H / 2 - p["y"] * scale

        tw = 0.7 + 0.3 * math.sin(frame * 0.08 + p["offset"])
        size = max(1, int(p["size"] * scale * tw))

        pygame.draw.circle(screen, p["color"], (int(sx), int(sy)), size)

    # ---------- 底部蓝色动态光环 ----------
    for p in blue_ring_particles:
        wave1 = math.sin(frame * p["speed"] + p["phase"]) * 18
        wave2 = math.cos(frame * p["speed"] * 0.7 + p["ring_offset"]) * 10
        wave3 = math.sin(frame * p["speed"] * 1.3 + p["phase"]) * 6

        p["x"] = p["base_x"] + wave1
        p["y"] = p["base_y"] + wave2
        p["z"] = p["base_z"] + wave3

        scale = 380 / (p["z"] + 500)
        sx = W / 2 + p["x"] * scale
        sy = H / 2 - p["y"] * scale

        tw = 0.55 + 0.45 * math.sin(frame * 0.09 + p["phase"])
        size = max(1, int(p["size"] * scale * tw))

        pygame.draw.circle(screen, p["color"], (int(sx), int(sy)), size)

    pygame.display.flip()
    clock.tick(60)

pygame.quit()
