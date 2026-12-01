import pygame
from PIL import Image

pygame.init()
gif_path = "test.gif"

im = Image.open(gif_path)
frames = []
durations = []
try:
    while True:
        frame = im.convert("RGBA")
        dur = im.info.get("duration", 100)
        durations.append(dur)
        data = frame.tobytes()
        surf = pygame.image.frombuffer(data, frame.size, "RGBA")
        frames.append(surf)
        im.seek(im.tell() + 1)
except EOFError:
    pass

# 直接拿 GIF 第一帧的原生尺寸开窗口，不缩放
W, H = frames[0].get_size()
screen = pygame.display.set_mode((W, H))
clock = pygame.time.Clock()

idx = 0
last_time = pygame.time.get_ticks()
running = True
while running:
    now = pygame.time.get_ticks()
    screen.fill((0,0,0))
    screen.blit(frames[idx], (0, 0))

    if now - last_time > durations[idx]:
        idx = (idx + 1) % len(frames)
        last_time = now

    for e in pygame.event.get():
        if e.type == pygame.QUIT:
            running = False
    pygame.display.flip()
    clock.tick(60)
pygame.quit()