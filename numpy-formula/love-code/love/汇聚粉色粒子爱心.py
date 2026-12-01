import pygame
import numpy as np
import random
 
# 初始化pygame
pygame.init()
 
# 屏幕配置
SCREEN_WIDTH, SCREEN_HEIGHT = 1200, 800
screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
pygame.display.set_caption("粉色粒子汇聚爱心")
clock = pygame.time.Clock()
 
# 颜色定义
BLACK = (0, 0, 0)
# 粉色系（爱心粒子）
PINK_COLORS = [
    (255, 150, 200),
    (255, 100, 160),
    (255, 70, 130),
    (255, 180, 220)
]
 
# 常量配置（优化流畅度）
PARTICLE_COUNT = 4500
BASE_SCALE = 12.0
BREATH_SPEED = 0.08
BREATH_RANGE = 0.8
TRAIL_ALPHA = 18
WOBBLE_AMPLITUDE = 0.6
 
 
def calculate_heart_shape(t, scale=1, offset_x=0, offset_y=0):
    x = 16 * np.sin(t) ** 3
    y = 13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)
    return x * scale + offset_x, -y * scale + offset_y
 
 
class Particle:
    def __init__(self, target_x, target_y, initial_scale):
        self.target_x = target_x
        self.target_y = target_y
        self.current_global_scale = initial_scale
 
        # 【横向范围加大】左右-450~450，从下方大范围升起
        self.x = SCREEN_WIDTH // 2 + random.uniform(-450, 450)
        self.y = SCREEN_HEIGHT + random.uniform(50, 250)
 
        self.speed = random.uniform(1.3, 2.6)
        self.acceleration = 0.14
        self.velocity_x = 0.0
        self.velocity_y = 0.0
        self.has_arrived = False
 
        self.wobble_phase = random.uniform(0, np.pi * 2)
        self.size = random.randint(2, 5)
        self.alpha = random.uniform(0.75, 1.0)
        self.rotation = random.uniform(0, np.pi * 2)
        self.rotation_speed = random.uniform(-0.07, 0.07)
 
        self.color = random.choice(PINK_COLORS)
 
    def update(self, global_scale):
        self.current_global_scale = global_scale
        scaled_target_x = self.target_x * (self.current_global_scale / BASE_SCALE)
        scaled_target_y = self.target_y * (self.current_global_scale / BASE_SCALE)
        self.rotation += self.rotation_speed
 
        if self.has_arrived:
            wobble = WOBBLE_AMPLITUDE * np.sin(pygame.time.get_ticks() * 0.01 + self.wobble_phase)
            self.x = scaled_target_x + wobble
            self.y = scaled_target_y + wobble
            return
 
        dx = scaled_target_x - self.x
        dy = scaled_target_y - self.y
        distance = np.hypot(dx, dy)
 
        if distance < 3:
            self.has_arrived = True
            self.x = scaled_target_x
            self.y = scaled_target_y
            return
 
        dx /= distance
        dy /= distance
        self.velocity_x += dx * self.acceleration
        self.velocity_y += dy * self.acceleration
 
        vel_mag = np.hypot(self.velocity_x, self.velocity_y)
        if vel_mag > self.speed:
            self.velocity_x = (self.velocity_x / vel_mag) * self.speed
            self.velocity_y = (self.velocity_y / vel_mag) * self.speed
 
        self.x += self.velocity_x
        self.y += self.velocity_y
 
    def draw(self, screen):
        # 简化绘制，提升流畅度
        s = pygame.Surface((self.size * 2, self.size * 2), pygame.SRCALPHA)
        c = (*self.color, int(self.alpha * 255))
        pygame.draw.circle(s, c, (self.size, self.size), self.size)
 
        rot = pygame.transform.rotate(s, np.degrees(self.rotation))
        rect = rot.get_rect(center=(int(self.x), int(self.y)))
        screen.blit(rot, rect)
 
        if self.has_arrived:
            glow = pygame.Surface((self.size * 4, self.size * 4), pygame.SRCALPHA)
            glow_c = (*PINK_COLORS[0], int(self.alpha * 50))
            pygame.draw.circle(glow, glow_c, (self.size * 2, self.size * 2), self.size * 1.8)
            screen.blit(glow, (int(self.x) - self.size * 2, int(self.y) - self.size * 2))
 
 
def generate_heart_coordinates(num_points=PARTICLE_COUNT):
    t_values = np.linspace(0, 2 * np.pi, num_points)
    return list(zip(*calculate_heart_shape(
        t_values,
        scale=BASE_SCALE,
        offset_x=SCREEN_WIDTH // 2,
        offset_y=SCREEN_HEIGHT // 3
    )))
 
 
def main():
    heart_coords = generate_heart_coordinates()
    particles = [Particle(x, y, BASE_SCALE) for x, y in heart_coords]
 
    trail_surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    trail_surface.fill((*BLACK, TRAIL_ALPHA))
 
    breath_phase = 0.0
 
    running = True
    while running:
        clock.tick(60)
 
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
 
        current_scale = BASE_SCALE + BREATH_RANGE * np.sin(breath_phase)
        breath_phase += BREATH_SPEED
 
        screen.blit(trail_surface, (0, 0))
 
        for p in particles:
            p.update(current_scale)
            p.draw(screen)
 
        pygame.display.flip()
 
    pygame.quit()
 
 
if __name__ == "__main__":
    main()