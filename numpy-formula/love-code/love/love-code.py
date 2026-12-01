import math
import random
import sys
import pygame
# --- 配置参数 ---
WIDTH, HEIGHT = 1000, 700
FPS = 60
PARTICLE_COUNT = 6000   # 粒子数量（实心爱心需要更多粒子）
FLOW_COUNT = 1200       # 底部水流粒子
TRAIL_ALPHA = 20        # 拖尾透明度# 颜色（保持原图冷色调）
BG_COLOR = (2, 2, 5)
COLOR_WHITE = (255, 255, 255)
COLOR_BLUE = (100, 200, 255)
COLOR_PINK = (255, 80, 150)

class HeartParticle:
    def __init__(self):
        self.reset()

    def reset(self):
        # 1. 实心爱心体积生成算法
        self.t = random.uniform(0, 2 * math.pi)
        hx = 16 * math.sin(self.t) ** 3
        hy = -(13 * math.cos(self.t) - 5 * math.cos(2 * self.t)
               - 2 * math.cos(3 * self.t) - math.cos(4 * self.t))
        # 核心：引入半径 r，让粒子填满整个爱心内部
        r = math.sqrt(random.uniform(0, 1))
        self.base_x = hx * r * 10
        self.base_y = hy * r * 10
        # Z轴厚度：给一个均匀的厚度，形成实心块状
        self.z = random.uniform(-1.5, 1.5)

        # 2. 粒子属性
        self.speed = random.uniform(0.03, 0.08)
        self.base_size = random.uniform(0.6, 1.5)
        self.size = self.base_size

        # 颜色分配：65% 白色，25% 蓝色，10% 粉色
        rand = random.random()
        if rand < 0.65:
            self.color = COLOR_WHITE
        elif rand < 0.9:
            self.color = COLOR_BLUE
        else:
            self.color = COLOR_PINK

        # 初始位置：从屏幕底部中心汇聚
        self.x = WIDTH / 2 + random.uniform(-100, 100)
        self.y = HEIGHT - 50 + random.uniform(-50, 50)
        self.life = 0
        self.max_life = random.randint(100, 250)
        self.alpha = 0

    def update(self, time_tick, pulse, angle_y):
        # 1. 心跳脉冲
        scale = 1.0 + pulse
        cur_x = self.base_x * scale
        cur_y = self.base_y * scale
        cur_z = self.z * scale

        # 2. 3D 旋转矩阵，绕 Y 轴
        cos_a = math.cos(angle_y)
        sin_a = math.sin(angle_y)
        # 核心：稳定的三维旋转，不做透视除法
        rotated_x = cur_x * cos_a - cur_z * sin_a
        rotated_z = cur_x * sin_a + cur_z * cos_a

        # 3. 极其温和的透视投影（限制在 0.8~1.2 倍之间）
        # 这样爱心旋转时只会轻微地近大远小，绝不会炸开
        perspective = 1.0 + (rotated_z * 0.002)

        target_x = WIDTH / 2 + rotated_x * perspective
        target_y = HEIGHT / 2 + cur_y * perspective
        target_size = self.base_size * perspective
        target_alpha = int(255 * perspective)

        # 4. 粒子飘向目标位置
        dx = target_x - self.x
        dy = target_y - self.y
        dist = math.hypot(dx, dy)
        if dist > 1:
            force = self.speed * (1 - math.exp(-dist / 70))
            self.x += dx * force
            self.y += dy * force

        self.size = target_size
        self.life += 1
        if self.life > self.max_life:
            self.reset()

        # 5. 渐隐逻辑
        if self.life > self.max_life - 50:
            self.alpha = max(0, int(target_alpha * (1 - (self.life - (self.max_life - 50)) / 50)))
        else:
            self.alpha = target_alpha

        # 强制锁死透明度区间 0~255
        self.alpha = max(0, min(255, self.alpha))

class FlowParticle:
    """底部水流粒子：在爱心下方像水一样卷曲汇聚"""

    def __init__(self):
        self.reset()

    def reset(self):
        self.side = random.choice([-1, 1])
        self.x = WIDTH / 2 + self.side * random.uniform(300, 600)
        self.y = HEIGHT - random.uniform(0, 150)
        self.target_x = WIDTH / 2 + random.uniform(-80, 80)
        self.target_y = HEIGHT - 20 + random.uniform(-30, 30)
        self.speed = random.uniform(0.02, 0.05)
        self.size = random.uniform(1, 2)
        self.color = random.choice([COLOR_BLUE, COLOR_WHITE])
        self.life = 0
        self.max_life = random.randint(150, 350)
        self.alpha = random.randint(50, 150)

    def update(self, time_tick):
        dx = self.target_x - self.x
        dy = self.target_y - self.y
        dist = math.hypot(dx, dy)
        if dist > 1:
            wave_x = math.sin(time_tick * 0.05 + self.y * 0.05) * 3
            wave_y = math.cos(time_tick * 0.05 + self.x * 0.05) * 3
            force = self.speed * (1 - math.exp(-dist / 100))
            self.x += dx * force + wave_x
            self.y += dy * force + wave_y

        self.life += 1
        if self.life > self.max_life:
            self.reset()

        if self.life > self.max_life - 50:
            self.alpha = max(0, int(self.alpha * (1 - (self.life - (self.max_life - 50)) / 50)))

        # 强制锁死透明度区间 0~255
        self.alpha = max(0, min(255, self.alpha))

class HeartEffect:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("Solid 3D Rotating Heart")
        self.clock = pygame.time.Clock()

        self.trail_surface = pygame.Surface((WIDTH, HEIGHT))
        self.trail_surface.fill(BG_COLOR)
        self.trail_surface.set_alpha(TRAIL_ALPHA)

        self.heart_particles = [HeartParticle() for _ in range(PARTICLE_COUNT)]
        self.flow_particles = [FlowParticle() for _ in range(FLOW_COUNT)]

        self.time_tick = 0
        self.angle_y = 0

    def draw_glow(self, x, y, color, size, alpha):
        if alpha <= 0 or size <= 0:
            return

        r, g, b = color
        alpha = max(0, min(255, int(alpha)))
        radius = max(1, int(size))

        # 粒子本体
        surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        pygame.draw.circle(surf, (r, g, b, alpha), (radius, radius), radius)
        self.screen.blit(surf, (int(x) - radius, int(y) - radius))

        # 外层光晕
        halo_alpha = max(0, min(255, alpha // 25))
        for i in range(2, 4):
            hr = int(size * i * 1.5)
            if hr > 0:
                halo_surf = pygame.Surface((hr * 2, hr * 2), pygame.SRCALPHA)
                pygame.draw.circle(halo_surf, (r, g, b, halo_alpha), (hr, hr), hr)
                self.screen.blit(halo_surf, (int(x) - hr, int(y) - hr))

    def run(self, max_frames=None):
        frames = 0
        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False

            if not running:
                break

            self.time_tick += 1
            # 旋转速度：匀速，让爱心在三维空间里转起来
            self.angle_y += 0.01
            # 心跳脉冲
            pulse = math.sin(self.time_tick * 0.05) * 0.02 + math.sin(self.time_tick * 0.1) * 0.015

            self.screen.blit(self.trail_surface, (0, 0))

            # 绘制底部水流
            for p in self.flow_particles:
                p.update(self.time_tick)
                self.draw_glow(p.x, p.y, p.color, p.size, p.alpha)

            # 绘制爱心
            for p in self.heart_particles:
                p.update(self.time_tick, pulse, self.angle_y)
                self.draw_glow(p.x, p.y, p.color, p.size, p.alpha)

            pygame.display.flip()
            self.clock.tick(FPS)

            frames += 1
            if max_frames is not None and frames >= max_frames:
                break

        pygame.quit()

if __name__ == "__main__":
    app = HeartEffect()
    app.run()
    sys.exit(0)
