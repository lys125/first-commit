import curses
import random

def rain(win):
    win.nodelay(True)
    curses.start_color()
    curses.init_pair(1, curses.COLOR_GREEN, curses.COLOR_BLACK)
    h, w = win.getmaxyx()
    drops = [0]*w
    while True:
        for i in range(w):
            if random.random() > 0.97:
                drops[i] = 0
            if drops[i] < h-1:
                win.addch(drops[i], i, chr(random.randint(48,122)), curses.color_pair(1))
                drops[i] += 1
        win.refresh()
        if win.getch() != -1:
            break
curses.wrapper(rain)
