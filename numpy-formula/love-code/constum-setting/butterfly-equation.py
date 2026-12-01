import pygame
import numpy as np
import random

# 初始化 pygame
pygame.init()

# 屏幕设置（高清分辨率，效果更细腻）
WIDTH, HEIGHT = 1200, 800
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("粒子汇聚蝴蝶")
clock = pygame.time.Clock()

# 颜色定义（接近截图的粉紫色系）
BLACK = (0, 0, 0)
PINK = (255, 105, 180)  # 亮粉
LIGHT_PINK = (255, 182, 193)  # 淡粉
PURPLE = (186, 85, 211)  # 淡紫
PALE_PURPLE = (220, 180, 220)  # 淡粉紫


# 蝴蝶参数方程（经典数学公式）
def butterfly_shape(t, scale=1, offset_x=0, offset_y=0):
    # 拿到全局时间，用来控制扇动
    time_val = pygame.time.get_ticks() / 1000
    # 扇动幅度，0~0.4，sin实现来回扇动
    wing_amp = 0.35 * np.sin(time_val * 4)

    r = np.exp(np.sin(t)) - 2 * np.cos(4*t) + np.sin((2*t - np.pi)/24)**5
    x = r * np.sin(t)
    y = r * np.cos(t)

    # 左右区分：x>0右翅、x<0左翅，分别拉伸压缩
    mask_right = x > 0
    mask_left = x < 0
    x[mask_right] = x[mask_right] * (1 + wing_amp)
    x[mask_left] = x[mask_left] * (1 - wing_amp)

    return x * scale + offset_x, -y * scale + offset_y



# 粒子类（集成呼吸、拖尾、光晕逻辑）
class Particle:
    def __init__(self, target_x, target_y, global_scale):
        self.target_x = target_x
        self.target_y = target_y
        self.global_scale = global_scale  # 引用全局呼吸缩放值

        # 初始位置：屏幕底部随机（模拟从下方汇聚）
        self.x = random.randint(0, WIDTH)
        self.y = HEIGHT + random.randint(100, 300)

        # 物理属性
        self.speed = random.uniform(0.8, 2.2)
        self.acceleration = 0.12
        self.vx, self.vy = 0.0, 0.0
        self.arrived = False

        # 视觉属性
        self.base_color = random.choice([PINK, LIGHT_PINK, PURPLE, PALE_PURPLE])
        self.size = random.randint(1, 4)
        self.alpha = random.uniform(0.7, 1.0)  # 透明度
        self.wobble_phase = random.uniform(0, np.pi * 2)  # 粒子独立抖动相位

    def update(self, current_scale):
        # 更新全局缩放引用（实现呼吸效果）
        self.global_scale = current_scale

        # 目标位置随蝴蝶缩放同步变化
        scaled_target_x = self.target_x * (self.global_scale / 12)  # 基准scale=12
        scaled_target_y = self.target_y * (self.global_scale / 12)

        if not self.arrived:
            # 计算方向向量
            dx = scaled_target_x - self.x
            dy = scaled_target_y - self.y
            dist = np.sqrt(dx ** 2 + dy ** 2)

            if dist < 3:  # 到达阈值（更宽松，汇聚更丝滑）
                self.arrived = True
                self.x = scaled_target_x
                self.y = scaled_target_y
                return

            # 归一化方向 + 加速度
            dx /= dist
            dy /= dist
            self.vx += dx * self.acceleration
            self.vy += dy * self.acceleration

            # 限制最大速度
            vel_mag = np.sqrt(self.vx ** 2 + self.vy ** 2)
            if vel_mag > self.speed:
                self.vx = (self.vx / vel_mag) * self.speed
                self.vy = (self.vy / vel_mag) * self.speed

            # 更新位置
            self.x += self.vx
            self.y += self.vy

        else:
            # 到达后：独立呼吸抖动（不影响整体缩放）
            wobble_amt = 0.8 * np.sin(pygame.time.get_ticks() * 0.01 + self.wobble_phase)
            self.x = scaled_target_x + wobble_amt
            self.y = scaled_target_y + wobble_amt

    def draw(self, screen):
        # 绘制粒子本体（带透明度）
        surf = pygame.Surface((self.size * 2, self.size * 2), pygame.SRCALPHA)
        color = (*self.base_color, int(self.alpha * 255))
        pygame.draw.circle(surf, color, (self.size, self.size), self.size)
        screen.blit(surf, (int(self.x) - self.size, int(self.y) - self.size))

        # 绘制外围光晕（仅到达目标的粒子）
        if self.arrived:
            glow_surf = pygame.Surface((self.size * 4, self.size * 4), pygame.SRCALPHA)
            glow_color = (*LIGHT_PINK, int(self.alpha * 80))  # 低透明度光晕
            pygame.draw.circle(glow_surf, glow_color, (self.size * 2, self.size * 2), self.size * 2)
            screen.blit(glow_surf, (int(self.x) - self.size * 2, int(self.y) - self.size * 2))


# 生成蝴蝶所有目标点
def generate_butterfly_points(num_points=5000):
    t = np.linspace(0, 2 * np.pi, num_points)
    # 初始基准缩放（居中显示）
    return list(zip(*butterfly_shape(t, scale=90, offset_x=WIDTH // 2, offset_y=HEIGHT // 3)))


# 主程序核心逻辑
def main():
    # 生成基础目标点
    butterfly_points = generate_butterfly_points(num_points=5000)
    # 创建粒子列表（每个点对应一个粒子）
    particles = [Particle(x, y, 12.0) for x, y in butterfly_points]

    # 拖尾效果：创建专用缓存表面（黑色半透明，实现残留轨迹）
    trail_surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    trail_surface.fill((*BLACK, 20))  # 透明度20：拖尾残留长度适中

    # 呼吸动画参数
    breath_phase = 0.0
    breath_speed = 0.08  # 呼吸节奏
    base_scale = 12.0  # 基础缩放
    breath_range = 0.8  # 缩放幅度

    running = True
    while running:
        # 控制帧率（60FPS，保证流畅）
        clock.tick(60)

        # 1. 事件处理（关闭窗口可退出）
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        # 2. 呼吸缩放计算（正弦函数实现平滑呼吸）
        current_scale = base_scale + breath_range * np.sin(breath_phase)
        breath_phase += breath_speed

        # 3. 绘制拖尾（底层绘制，实现轨迹残留）
        screen.blit(trail_surface, (0, 0))

        # 4. 更新并绘制所有粒子
        for p in particles:
            p.update(current_scale)
            p.draw(screen)

        # 5. 刷新屏幕
        pygame.display.flip()
    # 退出程序
    pygame.quit()

# 修正这行！！！前后都要有空格
if __name__ == "__main__":
    main()  # 这行必须缩进

