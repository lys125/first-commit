import math, time
text = "Python好玩！"
t=0
while True:
    for i in range(20):
        print("\r"+" "*i+text,end="")
        time.sleep(0.04)
    for i in range(20,0,-1):
        print("\r"+" "*i+text,end="")
        time.sleep(0.04)
