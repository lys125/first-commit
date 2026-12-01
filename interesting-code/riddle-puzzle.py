import random
W,H=21,21
maze=[[1]*W for _ in range(H)]
def dfs(x,y):
    maze[y][x]=0
    dirs=[(0,2),(2,0),(0,-2),(-2,0)]
    random.shuffle(dirs)
    for dx,dy in dirs:
        nx,ny=x+dx,y+dy
        if 0<nx<W-1 and 0<ny<H-1 and maze[ny][nx]==1:
            maze[y+dy//2][x+dx//2]=0
            dfs(nx,ny)
dfs(1,1)
for row in maze:
    print("".join(["■"if i else "□" for i in row]))
