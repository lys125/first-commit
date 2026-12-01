import math
import random
import pygame

# 全局参数
WIDTH, HEIGHT = 1000, 560  # 放大窗口尺寸（原800x450 → 1000x560）
BLACK = (0, 0, 0)

# 粒子数量（保持优化后数值）
TREE_POINTS = 15000
GROUND_POINTS = 1500
STAR_POINTS = 500
HEART_POINTS = 300
SNOW2D_POINTS = 5

# 相机参数
CAM_DIST = 13
CAM_HEIGHT = 6.0
PITCH = -0.25
TREE_HEIGHT = 12.0

# 预缓存计算
PITCH_COS = math.cos(PITCH)
PITCH_SIN = math.sin(PITCH)
SCALE_FACTOR = HEIGHT * 0.63

# 生成圣诞树粒子
def gen_tree_points():
    pts = []
    loops = 9
    spiral_n = int(TREE_POINTS * 0.7)
    rng = random.Random()

    for _ in range(spiral_n):
        u = rng.random()
        h = u ** 1.6
        y = TREE_HEIGHT * h + 0.2

        base_r = (1 - h) ** 1.1 * 3.2
        branch_wave = max(0.0, math.sin((h * 5.8 + 0.15) * math.tau))
        branch_factor = 1.0 + 0.65 * branch_wave
        base_r *= branch_factor

        t = u * loops * math.tau
        angle = t + rng.uniform(-0.22, 0.22)
        r = base_r * rng.uniform(0.85, 1.08)

        x = math.cos(angle) * r
        z = math.sin(angle) * r

        mid_boost = 1.0 - abs(h - 0.55) * 1.5
        mid_boost = max(0.15, mid_boost)
        base_g = 155 + int(90 * mid_boost)
        base_b = 185 + int(70 * mid_boost)
        color = (
            255,
            min(255, base_g + rng.randint(-15, 20)),
            min(255, base_b + rng.randint(-15, 35)),
        )
        if rng.random() < 0.08:
            color = (255, 255 - rng.randint(0, 35), 230 + rng.randint(0, 25))

        pts.append([x, y, z, color])

    fill_n = TREE_POINTS - spiral_n
    for _ in range(fill_n):
        h = rng.random() ** 1.9
        y = TREE_HEIGHT * h + 0.2 + rng.uniform(-0.08, 0.08)

        base_r = (1 - h) ** 1.1 * 4.3
        branch_wave = max(0.0, math.sin((h * 5.8 + 0.15) * math.tau))
        branch_factor = 1.0 + 0.65 * branch_wave
        base_r *= branch_factor

        r = base_r * math.sqrt(rng.random())
        angle = rng.random() * math.tau

        x = math.cos(angle) * r + rng.uniform(-0.08, 0.08)
        z = math.sin(angle) * r + rng.uniform(-0.08, 0.08)

        g = rng.randint(165, 225)
        b = rng.randint(190, 250)
        color = (255, g, b)
        pts.append([x, y, z, color])

    return pts

# 生成地面粒子
def gen_ground_points():
    pts = []
    rings = [4.6, 6.0, 7.4, 8.8, 10.2, 11.4]
    rng = random.Random()
    for _ in range(GROUND_POINTS):
        ring = rng.choice(rings)
        r = rng.gauss(ring, 0.3)
        theta = rng.random() * math.tau
        x = math.cos(theta) * r
        z = math.sin(theta) * r
        y = -0.25

        c = rng.randint(235, 255) if rng.random() < 0.15 else rng.randint(190, 235)
        color = (c, c, 255)
        pts.append([x, y, z, color])
    return pts

# 生成星星粒子
def gen_star_points():
    pts = []
    rng = random.Random()
    for _ in range(STAR_POINTS):
        x = rng.uniform(-18.0, 18.0)
        z = rng.uniform(-18.0, 18.0)
        y = rng.uniform(3.0, 18.0)
        base = rng.randint(215, 255)
        color = (base, base, 255)
        pts.append([x, y, z, color])
    return pts

# 生成爱心粒子
def gen_heart_points():
    pts = []
    scale = 0.9
    top_y = TREE_HEIGHT + 0.05
    rng = random.Random()

    while len(pts) < HEART_POINTS:
        x = rng.uniform(-1.3, 1.3)
        y = rng.uniform(-1.4, 1.4)

        f = (x * x + y * y - 1.0) ** 3 - x * x * (y ** 3)
        if f <= 0.0:
            wx = x * scale * 0.8
            wy = top_y + (y + 1.0) * scale * 0.5
            wz = rng.uniform(-0.18, 0.18)

            dist = math.hypot(x, y)
            factor = max(0.35, 1.15 - 0.5 * dist)
            r = 255
            g = int(130 * factor + 80)
            b = int(190 * factor + 70)
            color = (r, max(120, min(255, g)), max(120, min(255, b)))
            pts.append([wx, wy, wz, color])

    return pts

# 初始化2D雪花
def init_snow2d():
    flakes = []
    rng = random.Random()
    for _ in range(SNOW2D_POINTS):
        x = rng.uniform(0, WIDTH)
        y = rng.uniform(-80, -10)
        radius = rng.uniform(8.0, 12.0)
        speed = rng.uniform(30.0, 45.0)
        travel = HEIGHT + 80 - y
        life = travel / speed
        flakes.append([x, y, radius, speed, life, life])
    return flakes

# 重置雪花
def respawn_flake(f, rng):
    f[0] = rng.uniform(0, WIDTH)
    f[1] = rng.uniform(-80, -10)
    f[2] = rng.uniform(8.0, 12.0)
    f[3] = rng.uniform(30.0, 45.0)
    travel = HEIGHT + 80 - f[1]
    f[4] = travel / f[3]
    f[5] = f[4]

# 更新雪花位置
def update_snow2d(flakes, dt):
    rng = random.Random()
    for f in flakes:
        f[1] += f[3] * dt
        f[4] -= dt
        if f[4] <= 0 or f[1] > HEIGHT + 50:
            respawn_flake(f, rng)

# 绘制雪花
def draw_snow2d(surface, flakes):
    surface.fill((0, 0, 0, 0))
    for x, y, r, v, life, max_life in flakes:
        if max_life <= 0:
            continue

        phase = life / max_life
        alpha = 255 if phase > 0.3 else int(255 * (phase / 0.3))
        alpha = max(0, min(255, alpha))
        cx, cy = int(x), int(y)

        r1 = int(r * 1.2)
        r2 = int(r * 0.7)
        a1 = alpha // 8
        a2 = alpha

        if a1 > 0:
            pygame.draw.circle(surface, (255, 255, 255, a1), (cx, cy), r1)
        pygame.draw.circle(surface, (255, 255, 255, a2), (cx, cy), r2)

# 3D投影计算
def project_point(x, y, z, angle):
    cos_a = math.cos(angle)
    sin_a = math.sin(angle)

    xz = x * cos_a - z * sin_a
    zz = x * sin_a + z * cos_a

    yp = y * PITCH_COS - zz * PITCH_SIN
    zp = y * PITCH_SIN + zz * PITCH_COS

    zp += CAM_DIST
    yp -= CAM_HEIGHT

    if zp <= 0.1:
        return None

    f = SCALE_FACTOR / zp
    sx = int(WIDTH / 2 + xz * f)
    sy = int(HEIGHT / 2 - yp * f)
    depth = zp
    return sx, sy, depth

# 主程序
def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.HWSURFACE | pygame.DOUBLEBUF)
    pygame.display.set_caption("送给你")
    clock = pygame.time.Clock()

    try:
        font = pygame.font.Font("C:/Windows/Fonts/simhei.ttf", 45)
  # 改用黑体确保中文显示
    except:
        font = pygame.font.SysFont("Arial", 45, bold=False)

    # 预生成粒子
    tree = gen_tree_points()
    ground = gen_ground_points()
    stars = gen_star_points()
    heart = gen_heart_points()
    snow2d = init_snow2d()
    snow_surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

    # 渲染中文文字
    text1 = font.render("送给你", True, (255, 255, 255))
    text2 = font.render("圣诞快乐", True, (255, 255, 255))
    text1_rect = text1.get_rect(topleft=(40, HEIGHT // 3))
    text2_rect = text2.get_rect(topleft=(40, HEIGHT // 3 + text1_rect.height + 10))

    angle = 0.0
    running = True
    target_fps = 60

    while running:
        dt = clock.tick(target_fps) / 1000.0

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        screen.fill(BLACK)
        update_snow2d(snow2d, dt)

        # 投影所有粒子
        draw_list = []
        all_points = tree + ground + stars + heart
        for point in all_points:
            x, y, z, color = point
            proj = project_point(x, y, z, angle)
            if proj:
                sx, sy, depth = proj
                size = max(1, int(3.0 - depth * 0.1))
                draw_list.append((depth, sx, sy, size, color))

        # 深度排序
        draw_list.sort(key=lambda v: v[0], reverse=True)

        # 绘制粒子
        for _, sx, sy, size, color in draw_list:
            if 0 <= sx < WIDTH and 0 <= sy < HEIGHT:
                pygame.draw.circle(screen, color, (sx, sy), size)

        # 绘制文字
        screen.blit(text1, text1_rect)
        screen.blit(text2, text2_rect)

        # 绘制雪花
        draw_snow2d(snow_surface, snow2d)
        screen.blit(snow_surface, (0, 0))

        pygame.display.flip()
        angle += 0.00675

    pygame.quit()

if __name__ == "__main__":
    main()