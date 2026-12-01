import pygame
import math
import random
import sys
import ctypes

# ============ 初始化 ============
pygame.init()
WIDTH, HEIGHT = 1000, 850

screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.NOFRAME)
pygame.display.set_caption("LOVE 能量桃心")

# Windows 透明背景 + 置顶
try:
    hwnd = pygame.display.get_wm_info()["window"]
    ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)
    ctypes.windll.user32.SetWindowLongW(
        hwnd, -20,
        ctypes.windll.user32.GetWindowLongW(hwnd, -20) | 0x80000
    )
    ctypes.windll.user32.SetLayeredWindowAttributes(hwnd, 0x000000, 0, 0x00000001)
except Exception:
    pass

clock = pygame.time.Clock()
BLACK = (0, 0, 0)

CENTER_X, CENTER_Y = WIDTH // 2, HEIGHT // 2 - 40
SCALE = 18
MAX_IONS = 4500

# 关键时间节点（秒）
HEART_FORM_TIME = 3.0  # 粒子汇聚成桃心完成的时间
LOVE_START_TIME = 4.0  # 桃心成型后 1 秒，光环开始起飞
LOVE_FLY_TIME = 1.2  # 单个粒子飞向目标并组成 LOVE 的时间


# ============ 心形方程 ============
def heart_inside_norm(x, y):
    a = x * x + y * y - 1
    return a * a * a - x * x * y * y * y <= 0


def boundary_radius(theta):
    dx = math.cos(theta)
    dy = math.sin(theta)
    lo, hi = 0.0, 2.0
    for _ in range(20):
        mid = (lo + hi) / 2
        if heart_inside_norm(dx * mid, dy * mid):
            lo = mid
        else:
            hi = mid
    return lo


# ============ 颜色映射 ============
def get_color(nx, ny):
    h_weight = (nx + 1) / 2
    if h_weight < 0.4:
        blend = 1.0 - h_weight / 0.4
        r = int(160 + (220 - 160) * blend)
        g = int(200 + (210 - 200) * blend)
        b = 255
    else:
        blend = (h_weight - 0.4) / 0.6
        r = int(100 - 50 * blend)
        g = int(220 - 10 * blend)
        b = 255

    v_weight = (1 - ny) / 2
    if v_weight > 0.7:
        darken = (v_weight - 0.7) / 0.3
        r = int(r * (1 - darken * 0.2))
        g = int(g * (1 - darken * 0.1))

    return (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))


# ============ 预渲染：实心粒子与十字星芒 ============
CORE_CACHE = {}


def get_solid_glow(size, color, force_solid_color=False):
    key = (size, color, force_solid_color)
    if key in CORE_CACHE: return CORE_CACHE[key]

    radius = size
    d = radius * 2
    surf = pygame.Surface((d, d), pygame.SRCALPHA)
    cx = cy = radius

    pygame.draw.circle(surf, (*color, 255), (cx, cy), size)
    if not force_solid_color:
        if size >= 2:
            pygame.draw.circle(surf, (255, 255, 255, 255), (cx, cy), size - 1)
        else:
            pygame.draw.circle(surf, (255, 255, 255, 255), (cx, cy), 1)

    CORE_CACHE[key] = surf
    return surf


def get_solid_sparkle(size, color):
    key = ('spark', size, color)
    if key in CORE_CACHE: return CORE_CACHE[key]

    s = max(2, size * 2)
    d = s * 4
    surf = pygame.Surface((d, d), pygame.SRCALPHA)
    cx = cy = s * 2

    length = s * 2
    width = max(1, s // 4)

    pygame.draw.polygon(surf, (*color, 255), [
        (cx - length, cy), (cx, cy - width), (cx + length, cy), (cx, cy + width)
    ])
    pygame.draw.polygon(surf, (*color, 255), [
        (cx, cy - length), (cx + width, cy), (cx, cy + length), (cx - width, cy)
    ])

    pygame.draw.circle(surf, (255, 255, 255, 255), (cx, cy), max(1, s // 3))

    CORE_CACHE[key] = surf
    return surf


# ============ 桃心粒子类 ============
class HeartIon:
    __slots__ = ('x', 'y', 'tx', 'ty', 'size', 'color', 'phase', 'speed', 'is_sparkle')

    def __init__(self, target_x, target_y, nx, ny):
        self.x = random.uniform(-100, WIDTH + 100)
        self.y = random.uniform(HEIGHT, HEIGHT + 300)
        self.tx = target_x
        self.ty = target_y
        self.size = random.choices([1, 2, 3], weights=[5, 4, 1])[0]
        self.color = get_color(nx, ny)
        self.phase = random.uniform(0, math.pi * 2)
        self.speed = random.uniform(0.02, 0.08)

        sparkle_chance = 0.35 if nx < 0 else 0.10
        self.is_sparkle = random.random() < sparkle_chance

    def update(self, time):
        dx = self.tx - self.x
        dy = self.ty - self.y
        self.x += dx * self.speed
        self.y += dy * self.speed

        dist = math.hypot(dx, dy)
        if dist < 50:
            self.x += math.sin(time * 1.5 + self.phase) * 0.8
            self.y += math.cos(time * 1.2 + self.phase) * 0.8

    def draw(self, surface, time):
        if self.is_sparkle:
            surf = get_solid_sparkle(self.size, self.color)
        else:
            surf = get_solid_glow(self.size, self.color)

        w, h = surf.get_size()
        surface.blit(surf, (int(self.x - w // 2), int(self.y - h // 2)))


# ============ 几何法文字生成（加粗版） ============
def get_geometric_letter_targets():
    targets = [[], [], [], []]

    start_x = CENTER_X - 200
    base_y = CENTER_Y + 200
    letter_h = 100
    letter_w = 70
    spacing = 70
    thickness = 3
    step = 5

    def add_thick_point(list_idx, px, py):
        targets[list_idx].append((px, py))
        for r in range(1, thickness + 1):
            for angle in range(0, 360, 45):
                rad = math.radians(angle)
                ox = px + math.cos(rad) * r * 3
                oy = py + math.sin(rad) * r * 3
                targets[list_idx].append((ox, oy))

    # --- 1. L ---
    x = start_x
    for i in range(0, letter_h + 1, step):
        add_thick_point(0, x, base_y + i)
    for i in range(0, letter_w + 1, step):
        add_thick_point(0, x + i, base_y + letter_h)

    # --- 2. O ---
    x += letter_w + spacing
    cx_o = x + letter_w // 2
    cy_o = base_y + letter_h // 2
    rx = letter_w // 2
    ry = letter_h // 2
    for angle in range(0, 360, 5):
        rad = math.radians(angle)
        px = cx_o + math.cos(rad) * rx
        py = cy_o + math.sin(rad) * ry
        add_thick_point(1, px, py)

    # --- 3. V ---
    x += letter_w + spacing
    half_w = letter_w // 2
    for i in range(0, 101, 4):
        t = i / 100
        add_thick_point(2, x + t * half_w, base_y + t * letter_h)
        add_thick_point(2, x + half_w + t * half_w, base_y + letter_h - t * letter_h)

    # --- 4. E ---
    x += letter_w + spacing
    for i in range(0, letter_h + 1, step):
        add_thick_point(3, x, base_y + i)
    for i in range(0, letter_w + 1, step):
        add_thick_point(3, x + i, base_y)
    for i in range(0, letter_w - 10, step):
        add_thick_point(3, x + i, base_y + letter_h // 2)
    for i in range(0, letter_w + 1, step):
        add_thick_point(3, x + i, base_y + letter_h)

    return targets


# ============ 可变形的能量粒子类（旋转 -> 文字/游荡） ============
class EnergyIon:
    __slots__ = ('size', 'color', 'phase', 'angle', 'radius_x', 'radius_y', 'orbit_speed',
                 'target_x', 'target_y', 'is_transformed', 'start_delay', 'letter_idx',
                 'is_wanderer', 'wander_phase', 'wander_radius', 'wander_speed')

    def __init__(self, target_x, target_y, letter_idx):
        self.size = random.choices([1, 2, 3], weights=[1, 4, 4])[0]
        self.color = random.choice([
            (140, 230, 255),
            (180, 240, 255),
            (200, 245, 255),
            (120, 220, 255),
        ])
        self.phase = random.uniform(0, math.pi * 2)

        # --- 旋转光环参数 ---
        self.angle = random.uniform(0, math.pi * 2)
        self.radius_x = random.uniform(120, 220)
        self.radius_y = random.uniform(25, 45)
        self.orbit_speed = random.uniform(0.8, 2.5) * random.choice([-1, 1])

        # --- 文字目标点 ---
        self.target_x = target_x
        self.target_y = target_y
        self.letter_idx = letter_idx
        self.start_delay = letter_idx * 0.25
        self.is_transformed = False

        # --- 关键：决定是否成为游荡粒子 ---
        # 设置概率，比如 20% 的粒子不在字母上乖乖待着，而是去字母间飘动
        self.is_wanderer = random.random() < 0.2

        # 游荡轨迹参数
        self.wander_phase = random.uniform(0, math.pi * 2)
        self.wander_radius = random.uniform(20, 60)  # 漂浮范围
        self.wander_speed = random.uniform(1.0, 2.5)

    def get_orbit_pos(self, time):
        cx = CENTER_X
        cy = CENTER_Y + 280
        float_y = math.sin(time * 2 + self.phase) * 5
        x = cx + math.cos(self.angle) * self.radius_x
        y = cy + math.sin(self.angle) * self.radius_y + float_y
        return x, y

    def update(self, time):
        self.angle += self.orbit_speed * 0.05
        my_fly_time = LOVE_START_TIME + self.start_delay
        if time < my_fly_time:
            self.is_transformed = False
        else:
            self.is_transformed = True


# ============ 生成粒子 ============
print("正在生成桃心粒子云...")
heart_ions = []
for _ in range(MAX_IONS):
    theta = random.uniform(0, 2 * math.pi)
    br = boundary_radius(theta)
    if random.random() < 0.3:
        r_factor = random.uniform(0.8, 1.0)
    else:
        r_factor = random.uniform(0.2, 0.9)

    r = br * r_factor
    nx = math.cos(theta) * r + random.uniform(-0.08, 0.08)
    ny = math.sin(theta) * r + random.uniform(-0.08, 0.08)

    px = CENTER_X + nx * SCALE * 16
    py = CENTER_Y - ny * SCALE * 16

    if heart_inside_norm(nx, ny) or r_factor > 0.9:
        heart_ions.append(HeartIon(px, py, nx, ny))

print("正在解析文字目标坐标...")
letter_targets = get_geometric_letter_targets()

print("正在生成能量粒子（各自对应字母）...")
energy_ions = []
for letter_idx, targets in enumerate(letter_targets):
    for tx, ty in targets:
        # 为了形成你要求的“稍微少点”的字母，我们对生成点进行稀疏化
        # 只保留一部分粒子作为文字主体的构成
        if random.random() > 0.3:
            energy_ions.append(EnergyIon(tx, ty, letter_idx))

print(f"共生成 {len(heart_ions)} 个桃心粒子，{len(energy_ions)} 个能量粒子")

# ============ 主循环 ============
start_time = pygame.time.get_ticks()
running = True
ion_history = {i: [] for i in range(len(energy_ions))}

while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            running = False

    time = (pygame.time.get_ticks() - start_time) / 1000.0
    screen.fill(BLACK)

    # 1. 绘制桃心粒子
    heart_ions.sort(key=lambda i: i.size)
    for ion in heart_ions:
        ion.update(time)
        ion.draw(screen, time)

    # 2. 绘制能量粒子（旋转 -> 飞升 -> 组成文字或游荡）
    text_draw_list = []
    wander_draw_list = []

    for i, ion in enumerate(energy_ions):
        ion.update(time)
        orbit_x, orbit_y = ion.get_orbit_pos(time)

        if not ion.is_transformed:
            # --- 阶段1：底部旋转光环 ---
            ion_history[i].append((orbit_x, orbit_y))
            if len(ion_history[i]) > 12:
                ion_history[i].pop(0)

            n = len(ion_history[i])
            for j in range(n - 1):
                tx, ty = ion_history[i][j]
                ratio = j / (n - 1)
                t_size = max(1, int(ion.size * ratio))

                tr_surf = get_solid_glow(t_size, ion.color, force_solid_color=True)
                w, h = tr_surf.get_size()
                screen.blit(tr_surf, (int(tx - w // 2), int(ty - h // 2)))

            # 光环头部
            head_surf = get_solid_glow(ion.size + 1, ion.color, force_solid_color=True)
            w, h = head_surf.get_size()
            screen.blit(head_surf, (int(orbit_x - w // 2), int(orbit_y - h // 2)))

        else:
            # --- 阶段2：飞升 ---
            my_fly_time = LOVE_START_TIME + ion.start_delay

            if time < my_fly_time + LOVE_FLY_TIME:
                # 飞行中
                p = (time - my_fly_time) / LOVE_FLY_TIME
                p = max(0.0, min(1.0, p))
                ease = 2 * p * p if p < 0.5 else 1 - pow(-2 * p + 2, 2) / 2

                base_x = orbit_x + (ion.target_x - orbit_x) * ease
                base_y = orbit_y + (ion.target_y - orbit_y) * ease

                arc_x = math.sin(p * math.pi) * (ion.target_x - CENTER_X) * 0.3
                arc_y = math.sin(p * math.pi) * -80

                cx = base_x + arc_x
                cy = base_y + arc_y

                ion_history[i].clear()
                text_draw_list.append((cx, cy, ion, i, False))
            else:
                # 到达目标位置后
                ion_history[i].clear()

                if ion.is_wanderer:
                    # 游荡模式：在目标点附近画圆/椭圆飘动
                    wander_t = time * ion.wander_speed + ion.wander_phase
                    cx = ion.target_x + math.cos(wander_t) * ion.wander_radius
                    cy = ion.target_y + math.sin(wander_t * 1.2) * (ion.wander_radius * 0.6)  # 椭圆轨迹

                    # 限制不能飞得太远（保持在 LOVE 字母区）
                    wander_draw_list.append((cx, cy, ion, i))
                else:
                    # 固定模式
                    text_draw_list.append((ion.target_x, ion.target_y, ion, i, True))

    # 统一绘制飞行中的文字粒子
    for cx, cy, ion, i, is_static in text_draw_list:
        if not is_static:
            # 飞行拖尾
            n = len(ion_history[i])
            for j in range(n - 1):
                tx, ty = ion_history[i][j]
                alpha = int(100 * (j / max(1, n - 1)))
                if alpha > 10:
                    pygame.draw.aaline(screen, (*ion.color, alpha), (tx, ty), (cx, cy))

        head_surf = get_solid_glow(ion.size, ion.color, force_solid_color=False)
        w, h = head_surf.get_size()
        screen.blit(head_surf, (int(cx - w // 2), int(cy - h // 2)))

    # 统一绘制游荡粒子（带轻微拖尾）
    for cx, cy, ion, i in wander_draw_list:
        # 模拟拖尾：根据运动方向画极短的线
        if len(ion_history[i]) > 0:
            prev_x, prev_y = ion_history[i][-1]
            pygame.draw.aaline(screen, (*ion.color, 120), (prev_x, prev_y), (cx, cy))

        ion_history[i].append((cx, cy))
        if len(ion_history[i]) > 3:
            ion_history[i].pop(0)

        head_surf = get_solid_glow(ion.size, ion.color, force_solid_color=False)
        w, h = head_surf.get_size()
        screen.blit(head_surf, (int(cx - w // 2), int(cy - h // 2)))

    pygame.display.flip()
    clock.tick(60)

pygame.quit()
sys.exit()