import pygame, math, random
pygame.init()
W,H=800,600
sc=pygame.display.set_mode((W,H))
clock=pygame.time.Clock()
pts=[]
for _ in range(300):
    pts.append([random.randint(0,W),random.randint(0,H),random.random()*0.02+0.01])
t=0
while True:
    for e in pygame.event.get():
        if e.type==pygame.QUIT:exit()
    sc.fill((0,0,0))
    t+=0.03
    for p in pts:
        # 蝴蝶轮廓极坐标，上下振翅用sin(t)
        r=120*math.sin(t+p[2]*10)
        x=W//2 + r*math.cos(p[2]*math.pi*2)
        y=H//2 + r*math.sin(p[2]*math.pi*2)*0.6
        p[0]+=(x-p[0])*0.05
        p[1]+=(y-p[1])*0.05
        pygame.draw.circle(sc,(255,120,200),(p[0],p[1]),2)
    pygame.display.flip()
    clock.tick(60)
