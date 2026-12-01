import random
n=100000
in_circle=0
for _ in range(n):
    x,y=random.random(),random.random()
    if x**2+y**2 <=1:
        in_circle+=1
pi=4*in_circle/n
print(f"估算π={pi}")
