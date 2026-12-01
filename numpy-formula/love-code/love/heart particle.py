import pygame
from pygame.locals import *
from OpenGL.GL import *
from OpenGL.GLU import *
import numpy as np
import math
import random
import colorsys


class Particle3D:
    """3D粒子类，包含位置、速度、锚点及物理运动逻辑"""
    def __init__(self, t, particle_id):
        # 1. 基于心形参数方程计算初始锚点位置
        x = 16 * (math.sin(t) ** 3)
        y = 13 * math.cos(t) - 5 * math.cos(2*t) - 2 * math.cos(3*t) - math.cos(4*t)
        z = math.sin(t) * 0.8

        self.anchor = np.array([x, y, z], dtype=np.float32)
        self.pos = self.anchor.copy()
        self.vel = np.array([0.0, 0.0, 0.0], dtype=np.float32)

        # 简谐振动参数
        self.amp = random.uniform(2.0, 4.0)       # 振幅 2‑4 单位
        self.freq = random.uniform(0.02, 0.03)    # 频率 0.02‑0.03 弧度/帧
        self.phase = random.uniform(0, 2 * math.pi) # 随机初始相位
        self.id = particle_id

        # 爆炸回归状态标记
        self.is_exploded = False

    def update(self, frame_count, mouse_pos_3d, is_mouse_moving, is_exploding, explosion_frames):
        """每帧更新粒子状态"""
        if is_exploding:
            # 爆炸状态：粒子受放射状速度影响，80帧后回归
            self.pos += self.vel
            self.vel *= 0.95  # 空气阻力
            explosion_frames[0] -= 1
            if explosion_frames[0] <= 0:
                self.is_exploded = False
        else:
            # 正常状态：简谐振动 + 鼠标斥力
            # 简谐振动偏移
            offset = math.sin(frame_count * self.freq + self.phase) * self.amp
            target_pos = self.anchor + np.array([offset * 0.5, offset * 0.5, offset * 0.3])

            # 鼠标斥力计算
            if is_mouse_moving and mouse_pos_3d is not None:
                diff = self.pos - mouse_pos_3d
                dist = np.linalg.norm(diff)
                if dist < 20.0 and dist > 0.1:  # 影响半径20单位
                    force = (diff / dist) * 0.6   # 斥力系数0.6
                    self.vel += force

            # 阻尼与位置更新
            self.vel *= 0.93  # 阻尼0.93
            self.pos += self.vel
            # 弹性回归到振动目标点
            self.pos += (target_pos - self.pos) * 0.1

    def explode(self, mouse_pos_3d):
        """触发爆炸效果"""
        self.is_exploded = True
        direction = self.pos - mouse_pos_3d
        dist = np.linalg.norm(direction)
        if dist > 0.1:
            direction /= dist
        speed = random.uniform(3.0, 10.0)  # 速度 3‑10 单位/帧
        self.vel = direction * speed


def hsv_to_rgb(h, s, v):
    """HSV转RGB辅助函数"""
    return colorsys.hsv_to_rgb(h % 1.0, s, v)


class HeartParticleEffect:
    """主渲染与交互控制类"""
    def __init__(self):
        pygame.init()
        self.width, self.height = 900, 700
        self.screen = pygame.display.set_mode((self.width, self.height), DOUBLEBUF | OPENGL)
        pygame.display.set_caption("3D Dynamic Heart Particle Effect")

        # 初始化OpenGL
        glClearColor(0.0, 0.0, 0.0, 1.0)
        gluPerspective(45, (self.width / self.height), 0.1, 100.0)
        glTranslatef(0.0, 0.0, -45)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glPointSize(3.0)

        # 生成1200个粒子
        self.particles = [Particle3D(t, i) for i, t in enumerate(np.linspace(0, 2*math.pi, 1200))]

        # 交互与动画状态
        self.angle = 0.0
        self.frame_count = 0
        self.mouse_pos_3d = None
        self.is_mouse_moving = False
        self.explosion_frames = [0]
        self.is_exploding = False

        self.clock = pygame.time.Clock()

    def get_3d_mouse_pos(self):
        """简单的鼠标2D转3D坐标映射（投影到z=0平面）"""
        mouse_x, mouse_y = pygame.mouse.get_pos()
        # 将屏幕坐标转换为OpenGL坐标
        x = (mouse_x / self.width) * 2.0 - 1.0
        y = -((mouse_y / self.height) * 2.0 - 1.0)
        # 简单的视场角反算 (FOV=45, z=-45)
        aspect = self.width / self.height
        z_dist = 45.0
        world_x = x * math.tan(math.radians(45)/2) * z_dist * aspect
        world_y = y * math.tan(math.radians(45)/2) * z_dist
        return np.array([world_x, world_y, 0.0], dtype=np.float32)

    def draw_heart_wireframe(self):
        """绘制半透明红色心形线框"""
        glColor4f(1.0, 0.0, 0.0, 0.2)  # 红色，透明度0.2
        glBegin(GL_LINE_LOOP)
        for t in np.linspace(0, 2*math.pi, 100):
            x = 16 * (math.sin(t) ** 3)
            y = 13 * math.cos(t) - 5 * math.cos(2*t) - 2 * math.cos(3*t) - math.cos(4*t)
            z = math.sin(t) * 0.8
            glVertex3f(x, y, z)
        glEnd()

    def run(self):
        """主循环"""
        while True:
            self.clock.tick(60)  # 锁定60FPS
            self.frame_count += 1

            # 1. 事件处理
            for event in pygame.event.get():
                if event.type == QUIT:
                    pygame.quit()
                    return
                elif event.type == MOUSEBUTTONDOWN and event.button == 1:
                    # 左键点击触发爆炸
                    self.mouse_pos_3d = self.get_3d_mouse_pos()
                    self.is_exploding = True
                    self.explosion_frames[0] = 80
                    for p in self.particles:
                        p.explode(self.mouse_pos_3d)
                elif event.type == MOUSEMOTION:
                    self.is_mouse_moving = True
                    self.mouse_pos_3d = self.get_3d_mouse_pos()
                elif event.type == MOUSEBUTTONUP:
                    self.is_mouse_moving = False

            # 2. 拖尾效果：使用半透明黑色清屏
            glEnable(GL_BLEND)
            glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
            glColor4f(0.0, 0.0, 0.0, 12/255.0)
            glBegin(GL_QUADS)
            glVertex3f(-50, -50, -10)
            glVertex3f(50, -50, -10)
            glVertex3f(50, 50, -10)
            glVertex3f(-50, 50, -10)
            glEnd()

            # 深度测试用于正确遮挡
            glEnable(GL_DEPTH_TEST)
            glClear(GL_DEPTH_BUFFER_BIT)

            # 3. 绕Y轴匀速旋转 (0.5度/帧)
            self.angle += 0.5
            glPushMatrix()
            glRotatef(self.angle, 0, 1, 0)  # 仅旋转场景视角

            # 绘制心形线框
            self.draw_heart_wireframe()

            # 4. 更新并绘制粒子
            glBegin(GL_POINTS)
            for p in self.particles:
                p.update(self.frame_count, self.mouse_pos_3d, self.is_mouse_moving,
                         self.is_exploding, self.explosion_frames)

                # 彩虹拖尾颜色 (HSV色相循环)
                hue = (p.id / 1200.0) + (self.frame_count * 0.005)
                r, g, b = hsv_to_rgb(hue, 1.0, 1.0)
                glColor3f(r, g, b)
                glVertex3f(*p.pos)
            glEnd()

            glPopMatrix()

            # 检查爆炸结束
            if self.explosion_frames[0] <= 0:
                self.is_exploding = False

            pygame.display.flip()


if __name__ == "__main__":
    effect = HeartParticleEffect()
    effect.run()