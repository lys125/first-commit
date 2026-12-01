import pygame
import numpy as np
import random

# 初始化 pygame
pygame.init()

WIDTH, HEIGHT = 1200, 800
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("粒子汇聚蝴蝶｜逼真上下振翅")
clock = pygame.time.Clock()

BLACK = (0, 0, 0)
PINK = (255, 105, 180)
LIGHT_PINK = (255, 182, 193)
PURPLE = (186, 85, 211)
PALE_PURPLE = (220, 180, 220)


def butterfly_base(t, scale=1, offset_x=0, offset_y=0):
    r = np.exp(np.sin(t)) - 2 * np.cos(4*t) + np.sin((2*t - np.pi)/24)**5
    x = r * np.sin(t)
    y = r * np.cos(t)
    return x * scale + offset_x, -y * scale + offset_y


class Particle:
    def __init__(self):
        self.x = random.randint(0, WIDTH)
        self.y = HEIGHT + random.randint(100, 300)
        self.tar_x = 0.0
        self.tar_y = 0.0
        self.speed = random.uniform(0.8, 2.2)
        self.acceleration = 0.12
        self.vx, self.vy = 0.0, 0.0
        self.arrived = False
        self.base_color = random.choice([PINK, LIGHT_PINK, PURPLE, PALE_PURPLE])
        self.size = random.randint(1, 4)
        self.alpha = random.uniform(0.7, 1.0)
        self.wobble_phase = random.uniform(0, np.pi * 2)

    def update_target(self, tx, ty):
        self.tar_x = tx
        self.tar_y = ty

    def update(self):
        if not self.arrived:
            dx = self.tar_x - self.x
            dy = self.tar_y - self.y
            dist = np.sqrt(dx ** 2 + dy ** 2)
            if dist < 3:
                self.arrived = True
                self.x = self.tar_x
                self.y = self.tar_y
                return
            dx /= dist
            dy /= dist
            self.vx += dx * self.acceleration
            self.vy += dy * self.acceleration
            vel_mag = np.sqrt(self.vx ** 2 + self.vy ** 2)
            if vel_mag > self.speed:
                self.vx = (self.vx / vel_mag) * self.speed
                self.vy = (self.vy / vel_mag) * self.speed
            self.x += self.vx
            self.y += self.vy
        else:
            wobble_amt = 0.8 * np.sin(pygame.time.get_ticks() * 0.01 + self.wobble_phase)
            self.x = self.tar_x + wobble_amt
            self.y = self.tar_y + wobble_amt

    def draw(self, screen):
        surf = pygame.Surface((self.size * 2, self.size * 2), pygame.SRCALPHA)
        color = (*self.base_color, int(self.alpha * 255))
        pygame.draw.circle(surf, color, (self.size, self.size), self.size)
        screen.blit(surf, (int(self.x) - self.size, int(self.y) - self.size))
        if self.arrived:
            glow_surf = pygame.Surface((self.size * 4, self.size * 4), pygame.SRCALPHA)
            glow_color = (*LIGHT_PINK, int(self.alpha * 80))
            pygame.draw.circle(glow_surf, glow_color, (self.size * 2, self.size * 2), self.size * 2)
            screen.blit(glow_surf, (int(self.x) - self.size * 2, int(self.y) - self.size * 2))


def main():
    num_points = 4000
    t = np.linspace(0, 12 * np.pi, num_points)
    scale = 90
    ox = WIDTH // 2
    oy = HEIGHT // 2 + 60   # 下移，居中，不再偏上！

    x_base, y_base = butterfly_base(t, scale, ox, oy)

    # 左右翅膀掩码
    mask_right = x_base > ox
    mask_left = x_base < ox
    # 计算横向距离权重：离身体越远摆动越大，躯干权重=0
    dx_from_center = np.abs(x_base - ox)
    weight = np.zeros_like(dx_from_center)
    wing_dx = dx_from_center[mask_left | mask_right]
    weight[mask_left | mask_right] = wing_dx / wing_dx.max()

    particles = [Particle() for _ in range(num_points)]

    trail_surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    trail_surface.fill((*BLACK, 20))

    phase = 0.0
    wing_speed = 0.028
    wing_amplitude = 16   # 摆动幅度，单位像素，直接上下偏移

    running = True
    while running:
        clock.tick(60)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        phase += wing_speed
        phase_left = phase
        phase_right = phase + np.pi * 0.35

        # 抬翅慢、下落快的非线性曲线
        def wing_curve(p):
            s = np.sin(p)
            return np.sign(s) * (np.abs(s) ** 1.4)

        lift_left = wing_curve(phase_left) * wing_amplitude
        lift_right = wing_curve(phase_right) * wing_amplitude

        x_now = x_base.copy()
        y_now = y_base.copy()

        # 重点：是【加上偏移】，不是乘法拉伸！
        y_now[mask_left]  = y_base[mask_left]  + lift_left  * weight[mask_left]
        y_now[mask_right] = y_base[mask_right] + lift_right * weight[mask_right]

        # 更新粒子目标
        for i, p in enumerate(particles):
            p.update_target(x_now[i], y_now[i])
            p.update()
            p.draw(screen)

        screen.blit(trail_surface, (0, 0))
        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    main()
