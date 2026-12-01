import pygame
import math
import random
from math import sin, cos, pi, sqrt, atan2, degrees

# ================= 初始化 =================
pygame.init()

WIDTH, HEIGHT = 900, 700
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("🦋 彩色蝴蝶爱心")
clock = pygame.time.Clock()

BG_COLOR = (0, 3, 8)

# ==========【彩虹彩色调色板】==========
BUTTERFLY_COLORS = [
    (255, 60, 80),    # 红
    (255, 130, 40),   # 橙
    (255, 220, 40),   # 黄
    (60, 220, 90),    # 绿
    (20, 160, 255),   # 青蓝
    (120, 80, 255),   # 紫
    (220, 80, 220),   # 粉紫
    (255, 160, 200),  # 浅粉
    (80, 230, 230),   # 浅青
    (255, 255, 255),  # 白
]

HEART_SIZE = 20
BUTTERFLY_COUNT = 200  # ========= 修改这里，增加蝴蝶总数 =========

# ================= 爱心坐标 =================
def get_heart_points():
    points = []
    cx, cy = WIDTH // 2, HEIGHT // 2
    for t in range(0, 360, 2):
        rad = t * pi / 180
        x = 16 * (sin(rad) ** 3)
        y = 13 * cos(rad) - 5 * cos(2 * rad) - 2 * cos(3 * rad) - cos(4 * rad)
        points.append((cx + x * HEART_SIZE, cy - y * HEART_SIZE))
    return points

# =========【重点：泊松圆盘采样，爱心内均匀分布，最小距离限制，避免扎堆】=========
def get_heart_fill_points(count):
    cx, cy = WIDTH // 2, HEIGHT // 2
    min_center_dist = 70
    min_point_dist = 22  # 点与点之间最小距离，控制均匀度，数值越大越稀疏

    outline = get_heart_points()
    xs = [p[0] for p in outline]
    ys = [p[1] for p in outline]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    # 判断坐标是否在爱心内部
    def in_heart(gx, gy):
        dist_center = sqrt((gx - cx) ** 2 + (gy - cy) ** 2)
        if dist_center < min_center_dist:
            return False
        nx = (gx - cx) / HEART_SIZE
        ny = -(gy - cy) / HEART_SIZE
        return (nx ** 2 + ny ** 2 - 1) ** 3 - nx ** 2 * ny ** 3 <= 0

    # 泊松圆盘采样
    grid_cell = min_point_dist / math.sqrt(2)
    grid_w = int((max_x - min_x) / grid_cell) + 1
    grid_h = int((max_y - min_y) / grid_cell) + 1
    grid = [[None for _ in range(grid_h)] for _ in range(grid_w)]

    def grid_pos(x, y):
        gx = int((x - min_x) / grid_cell)
        gy = int((y - min_y) / grid_cell)
        return gx, gy

    samples = []
    active_list = []

    # 随机种子点
    for _ in range(200):
        sx = random.uniform(min_x, max_x)
        sy = random.uniform(min_y, max_y)
        if in_heart(sx, sy):
            samples.append((sx, sy))
            active_list.append((sx, sy))
            gx, gy = grid_pos(sx, sy)
            grid[gx][gy] = (sx, sy)
            break

    while active_list and len(samples) < count * 3:
        idx = random.randint(0, len(active_list)-1)
        px, py = active_list[idx]
        found = False
        for _ in range(30):
            ang = random.uniform(0, pi * 2)
            dist = random.uniform(min_point_dist, min_point_dist * 2)
            nx = px + cos(ang) * dist
            ny = py + sin(ang) * dist
            if not (min_x <= nx <= max_x and min_y <= ny <= max_y):
                continue
            if not in_heart(nx, ny):
                continue
            gx, gy = grid_pos(nx, ny)
            ok = True
            for dx in [-1,0,1]:
                for dy in [-1,0,1]:
                    ggx = gx + dx
                    ggy = gy + dy
                    if 0 <= ggx < grid_w and 0 <= ggy < grid_h:
                        pt = grid[ggx][ggy]
                        if pt is not None:
                            if sqrt((nx - pt[0])**2 + (ny - pt[1])**2) < min_point_dist:
                                ok = False
                                break
                if not ok:
                    break
            if ok:
                samples.append((nx, ny))
                active_list.append((nx, ny))
                grid[gx][gy] = (nx, ny)
                found = True
                break
        if not found:
            active_list.pop(idx)
    random.shuffle(samples)
    return samples[:count]

# ================= 蝴蝶贴图（逼真版宽翅蝴蝶） =================
def create_butterfly_surface(base_color, size=80):
    """
    彩色蝴蝶
    """
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    cx, cy = size // 2, size // 2

    # ---- 颜色工具 ----
    def lighten(c, amt):
        return (min(255, c[0] + amt), min(255, c[1] + amt), min(255, c[2] + amt))

    def darken(c, amt):
        return (max(0, c[0] - amt), max(0, c[1] - amt), max(0, c[2] - amt))

    edge_dark = darken(base_color, 80)
    base = base_color
    mid_color = lighten(base_color, 45)
    bright = lighten(base_color, 90)
    highlight = lighten(base_color, 140)

    # ============ 前翅轮廓 ============
    def front_wing_outline(side):
        pts = []
        n = 24
        # 上段：前缘
        for i in range(n):
            t = i / (n - 1)
            x = side * (0.08 + 0.92 * (t ** 0.9)) * size * 0.48
            y = -size * 0.06 - size * 0.30 * (t ** 0.7)
            pts.append((cx + x, cy + y))
        # 下段：外缘
        m = 20
        for i in range(m):
            t = i / (m - 1)
            x = side * (0.08 + 0.92 * ((1 - t) ** 0.9)) * size * 0.48
            y = -size * 0.36 + sin(t * pi * 0.9) * size * 0.22 + t * size * 0.10
            pts.append((cx + x, cy + y))
        return pts

    # ============ 后翅轮廓（带波浪） ============
    def back_wing_outline(side):
        pts = []
        n = 26
        for i in range(n):
            t = i / (n - 1)
            angle = math.radians(180 * t - 100)
            wave = 1 + 0.08 * sin(t * pi * 4)
            wing_r = size * 0.34 * wave
            x = side * (size * 0.10 + abs(cos(angle)) * wing_r)
            y = size * 0.04 + sin(angle) * wing_r * 0.85
            pts.append((cx + x, cy + y))
        return pts

    # ============ 绘制单个翅膀 ============
    def draw_wing(pts, is_front, side):
        # 1. 翅缘深色
        pygame.draw.polygon(surf, edge_dark, pts)
        # 2. 主色
        inner = [(cx + (px - cx) * 0.90, cy + (py - cy) * 0.90) for px, py in pts]
        pygame.draw.polygon(surf, base, inner)
        # 3. 中层亮色
        mid = [(cx + (px - cx) * 0.65, cy + (py - cy) * 0.65) for px, py in pts]
        pygame.draw.polygon(surf, mid_color, mid)
        # 4. 内层高光
        hl = [(cx + (px - cx) * 0.35, cy + (py - cy) * 0.35) for px, py in pts]
        pygame.draw.polygon(surf, bright, hl)
        # 5. 最内层
        inner_hl = [(cx + (px - cx) * 0.15, cy + (py - cy) * 0.15) for px, py in pts]
        pygame.draw.polygon(surf, highlight, inner_hl)
        # 6. 翅脉（放射状）
        n_vein = 7 if is_front else 5
        for k in range(n_vein):
            ratio = 0.18 + 0.80 * k / max(1, n_vein - 1)
            if is_front:
                vx = cx + side * ratio * size * 0.46
                vy = cy - size * 0.30 + ratio * size * 0.18
            else:
                vx = cx + side * ratio * size * 0.32
                vy = cy + size * 0.08 + ratio * size * 0.22
            pygame.draw.aaline(surf, (5, 25, 60), (cx, cy), (vx, vy))
        # 7. 翅膀边缘白斑（双层：白点 + 深蓝圈）
        if is_front:
            spots = [(0.55, -0.28), (0.72, -0.32), (0.88, -0.30), (0.95, -0.22)]
        else:
            spots = [(0.55, 0.16), (0.72, 0.22), (0.85, 0.26)]
        for ratio, offset in spots:
            sx = cx + side * ratio * size * 0.46
            sy = cy + offset * size
            pygame.draw.circle(surf, edge_dark, (int(sx), int(sy)), 3)
            pygame.draw.circle(surf, (255, 255, 255), (int(sx), int(sy)), 2)
        # 8. 翅缘鳞片反光点
        for _ in range(4):
            if is_front:
                rx = cx + side * random.uniform(0.20, 0.40) * size
                ry = cy + random.uniform(-0.34, -0.10) * size
            else:
                rx = cx + side * random.uniform(0.18, 0.32) * size
                ry = cy + random.uniform(0.06, 0.24) * size
            pygame.draw.circle(surf, (255, 255, 255), (int(rx), int(ry)), 1)

    # ============ 绘制四个翅膀 ============
    for side in (-1, 1):
        back_pts = back_wing_outline(side)
        draw_wing(back_pts, is_front=False, side=side)
        front_pts = front_wing_outline(side)
        draw_wing(front_pts, is_front=True, side=side)

    # ============ 身体（分节 + 高光） ============
    for i in range(7):
        ratio = i / 6
        seg_y = cy - int(size * 0.18) + ratio * int(size * 0.42)
        seg_r = max(1, int(3.0 - ratio * 1.4))
        seg_color = (20, 55, 100) if i % 2 == 0 else (10, 35, 70)
        pygame.draw.circle(surf, seg_color, (cx, seg_y), seg_r)
    pygame.draw.circle(surf, (35, 80, 130), (cx, cy - int(size * 0.10)), 6)
    pygame.draw.circle(surf, (60, 120, 180), (cx - 1, cy - int(size * 0.11)), 3)
    pygame.draw.circle(surf, (150, 220, 255), (cx - 1, cy - int(size * 0.11)), 1)
    head_y = cy - int(size * 0.24)
    pygame.draw.circle(surf, (10, 35, 70), (cx, head_y), 5)
    pygame.draw.circle(surf, (0, 0, 0), (cx - 3, head_y - 1), 2)
    pygame.draw.circle(surf, (0, 0, 0), (cx + 3, head_y - 1), 2)
    pygame.draw.circle(surf, (120, 220, 255), (cx - 3, head_y - 2), 1)
    pygame.draw.circle(surf, (120, 220, 255), (cx + 3, head_y - 2), 1)

    # ============ 弯曲触角 ============
    for side in (-1, 1):
        prev = (cx, head_y - 3)
        for i in range(10):
            t = i / 9
            ax = cx + side * (t * 10 + sin(t * pi) * 5)
            ay = head_y - 3 - t * 14 - sin(t * pi) * 4
            cur = (ax, ay)
            pygame.draw.aaline(surf, (200,220,255), prev, cur)
            prev = cur
        pygame.draw.circle(surf, (255, 255, 255), (int(prev[0]), int(prev[1])), 2)
        pygame.draw.circle(surf, (200,220,255), (int(prev[0]), int(prev[1])), 1)
    return surf

# 预生成蝴蝶贴图
BUTTERFLY_SURFACES = []
for color in BUTTERFLY_COLORS:
    for s in (54, 64, 74, 84):
        BUTTERFLY_SURFACES.append((create_butterfly_surface(color, s), s))

# ================= 蝴蝶类 =================
class Butterfly:
    def __init__(self, target_x, target_y):
        edge = random.randint(0, 3)
        if edge == 0:
            self.x, self.y = random.randint(0, WIDTH), -60
        elif edge == 1:
            self.x, self.y = random.randint(0, WIDTH), HEIGHT + 60
        elif edge == 2:
            self.x, self.y = -60, random.randint(0, HEIGHT)
        else:
            self.x, self.y = WIDTH + 60, random.randint(0, HEIGHT)
        self.target_x = target_x
        self.target_y = target_y
        self.surface, self.base_size = random.choice(BUTTERFLY_SURFACES)
        self.size = random.uniform(0.6, 1.15)
        self.angle = 0
        self.target_angle = 0
        self.speed = random.uniform(2.2, 4.4)
        self.arrived = False
        self.wing_phase = random.uniform(0, 2 * pi)
        self.wing_speed = random.uniform(0.24, 0.46)
        self.bob_phase = random.uniform(0, 2 * pi)
        self.bob_speed = random.uniform(0.08, 0.16)
        self.bob_amplitude = random.uniform(1.5, 4.2)
        self.trail = []
        self.drift_angle = random.uniform(0, 2 * pi)
        self.drift_speed = random.uniform(0.02, 0.06)

    def update(self):
        dx = self.target_x - self.x
        dy = self.target_y - self.y
        dist = sqrt(dx * dx + dy * dy)
        if dist > 3:
            self.x += dx / dist * self.speed
            self.y += dy / dist * self.speed
            self.arrived = False
            self.target_angle = -degrees(atan2(dy, dx)) - 90
        else:
            self.arrived = True
            self.drift_angle += self.drift_speed
            self.x += cos(self.drift_angle) * 0.55
            self.y += sin(self.drift_angle) * 0.55
            self.target_angle += random.uniform(-0.5, 0.5)
        angle_diff = (self.target_angle - self.angle + 180) % 360 - 180
        self.angle += angle_diff * 0.08
        self.wing_phase += self.wing_speed
        self.bob_phase += self.bob_speed
        self.trail.append((self.x, self.y))
        if len(self.trail) > 10:
            self.trail.pop(0)

    def draw(self, surface):
        for i, (tx, ty) in enumerate(self.trail):
            ratio = i / len(self.trail)
            a = int(120 * ratio)
            r = max(1, int(3 * ratio))
            ts = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.circle(ts, (125, 249, 255, a), (r, r), r)
            surface.blit(ts, (tx - r, ty - r))
        flap = abs(sin(self.wing_phase))
        scale_x = 0.4 + 0.6 * flap
        scale_y = 1.0
        w = max(1, int(self.base_size * self.size * scale_x))
        h = max(1, int(self.base_size * self.size * scale_y))
        scaled = pygame.transform.smoothscale(self.surface, (w, h))
        rotated = pygame.transform.rotate(scaled, self.angle)
        bob_y = sin(self.bob_phase) * self.bob_amplitude
        rect = rotated.get_rect(center=(int(self.x), int(self.y + bob_y)))
        shadow = pygame.transform.smoothscale(self.surface, (w, h))
        shadow = pygame.transform.rotate(shadow, self.angle)
        shadow.fill((0, 0, 0, 80), special_flags=pygame.BLEND_RGBA_MULT)
        surface.blit(shadow, (rect.x + 2, rect.y + 3))
        surface.blit(rotated, rect)

# ================= 蓝色光环粒子 =================
class RingParticle:
    def __init__(self, cx, cy, angle):
        self.cx = cx
        self.cy = cy
        self.angle = angle
        self.radius = random.uniform(110, 170)
        self.speed = random.uniform(0.004, 0.010)
        self.size = random.uniform(1.5, 3)
        self.alpha = random.randint(120, 220)
        self.color = random.choice([
            (125, 249, 255),
            (60, 210, 255),
            (180, 250, 255),
            (255, 255, 255),
        ])

    def update(self):
        self.angle += self.speed
        self.radius += 0.02

    def draw(self, surface):
        x = self.cx + cos(self.angle) * self.radius
        y = self.cy + sin(self.angle) * self.radius * 0.78
        r = max(1, int(self.size))
        ps = pygame.Surface((r * 4, r * 4), pygame.SRCALPHA)
        pygame.draw.circle(ps, (*self.color, self.alpha), (r * 2, r * 2), r * 2)
        pygame.draw.circle(ps, (*self.color, 255), (r * 2, r * 2), r)
        surface.blit(ps, (int(x - r * 2), int(y - r * 2)))

# ================= 飘散粒子 =================
class FloatingParticle:
    def __init__(self):
        self.x = random.randint(0, WIDTH)
        self.y = random.randint(0, HEIGHT)
        self.vx = random.uniform(-0.3, 0.3)
        self.vy = random.uniform(-0.5, -0.1)
        self.size = random.uniform(1, 2.5)
        self.phase = random.uniform(0, 2 * pi)
        self.speed = random.uniform(0.03, 0.08)
        self.color = random.choice([
            (125, 249, 255),
            (60, 210, 255),
            (180, 250, 255),
            (255, 255, 255),
        ])

    def update(self):
        self.x += self.vx
        self.y += self.vy
        self.phase += self.speed
        if self.y < -10 or self.x < -10 or self.x > WIDTH + 10:
            self.x = random.randint(0, WIDTH)
            self.y = HEIGHT + 10
            self.vy = random.uniform(-0.5, -0.1)

    def draw(self, surface):
        b = abs(sin(self.phase))
        r = max(1, int(self.size * b))
        ps = pygame.Surface((r * 4, r * 4), pygame.SRCALPHA)
        pygame.draw.circle(ps, (*self.color, int(80 * b)), (r * 2, r * 2), r * 2)
        pygame.draw.circle(ps, (*self.color, int(255 * b)), (r * 2, r * 2), r)
        surface.blit(ps, (int(self.x - r * 2), int(self.y - r * 2)))

# ================= 星光 =================
class Star:
    def __init__(self):
        self.x = random.randint(0, WIDTH)
        self.y = random.randint(0, HEIGHT)
        self.size = random.uniform(0.5, 2)
        self.phase = random.uniform(0, 2 * pi)
        self.speed = random.uniform(0.02, 0.06)

    def update(self):
        self.phase += self.speed

    def draw(self, surface):
        b = abs(sin(self.phase))
        r = max(1, int(self.size * b))
        pygame.draw.circle(surface, (255, 255, 255), (int(self.x), int(self.y)), r)

# ================= 光晕 =================
def draw_glow(surface, cx, cy, radius, color, alpha):
    glow = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    for r in range(radius, 0, -4):
        a = int(alpha * (1 - r / radius) ** 1.5)
        pygame.draw.circle(glow, (*color, a), (radius, radius), r)
    surface.blit(glow, (cx - radius, cy - radius))

# ================= 主程序 =================
def main():
    heart_outline = get_heart_points()
    # 轮廓均匀采样，按间隔取点，不是随机选
    outline_sample = heart_outline[::3]
    heart_fill = get_heart_fill_points(BUTTERFLY_COUNT)
    targets = []
    # 均匀分配：35%轮廓蝴蝶，65%内部蝴蝶
    outline_num = int(BUTTERFLY_COUNT * 0.35)
    fill_num = BUTTERFLY_COUNT - outline_num
    # 从均匀轮廓点取目标
    for i in range(outline_num):
        targets.append(outline_sample[i % len(outline_sample)])
    # 内部泊松均匀点位
    targets.extend(heart_fill[:fill_num])
    # 打乱整体顺序，避免先全部轮廓再内部
    random.shuffle(targets)
    butterflies = [Butterfly(tx, ty) for tx, ty in targets]
    stars = [Star() for _ in range(120)]
    particles = [FloatingParticle() for _ in range(40)]
    cx, cy = WIDTH // 2, HEIGHT // 2
    ring_particles = [RingParticle(cx, cy, random.uniform(0, 2 * pi)) for _ in range(60)]
    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
        screen.fill(BG_COLOR)
        for star in stars:
            star.update()
            star.draw(screen)
        draw_glow(screen, cx, cy, 360, (10, 30, 70), 90)
        draw_glow(screen, cx, cy, 260, (30, 144, 255), 130)
        draw_glow(screen, cx, cy, 160, (90, 230, 255), 170)
        draw_glow(screen, cx, cy, 70, (200, 250, 255), 200)
        draw_glow(screen, cx, cy, 30, (255, 255, 255), 220)
        for p in ring_particles:
            p.update()
            p.draw(screen)
        for p in particles:
            p.update()
            p.draw(screen)
        for bf in butterflies:
            bf.update()
            bf.draw(screen)
        pygame.display.flip()
        clock.tick(60)
    pygame.quit()

if __name__ == "__main__":
    main()
