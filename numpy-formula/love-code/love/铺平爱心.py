import tkinter as tk
import random
import math
import time
import threading
 
# 全局变量：控制窗口实例、速度配置
control_root = None
RETURN_STEPS = 12        # 归位步数
STEP_INTERVAL = 0.004    # 归位动画间隔
CREATE_INTERVAL = 0.01   # 爱心生成速度
 
 
def get_heart_points(count, screen_width, screen_height, scale=26):
    """生成爱心形状坐标"""
    points = []
    for i in range(count):
        ratio = i / (count - 1)
        if ratio < 0.5:
            t = math.pi * (2 * ratio) ** 1.2
        else:
            t = math.pi + math.pi * (2 * (ratio - 0.5)) ** 0.8
        x = 16 * math.pow(math.sin(t), 3)
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        center_x = screen_width // 2
        center_y = screen_height // 2
        point_x = center_x + x * scale
        point_y = center_y - (y + 2) * scale
        points.append((int(point_x), int(point_y)))
    return points
 
 
def show_warm_tip(pos, root, window_list):
    """创建单个提示窗口"""
    window = tk.Toplevel(root)
    window.withdraw()
 
    x, y = pos
    window_width = 200
    window_height = 40
    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    x = max(0, min(x, screen_width - window_width))
    y = max(0, min(y, screen_height - window_height))
 
    window.title('温馨提示')
    window.geometry(f"{window_width}x{window_height}+{x}+{y}")
    window.resizable(False, False)
 
    tips = [
        '永伴欢喜呀~', '岁岁常安康', '每天都要甜甜蜜蜜',
        '三餐伴四季', '喜乐常相随', '好好爱着自己',
        '往后余生皆顺遂', '平安到白头', '岁岁年年皆欢喜',
        '万事胜意', '顺顺当当', '晚安好梦',
        '愿所有美好都降临于你', '别太辛苦', '今天过得幸福嘛',
        '冷暖自相知，喜乐常分享'
    ]
    tip = random.choice(tips)
    bg_colors = [
        'lightpink', 'skyblue', 'lightgreen', 'lavender',
        'lightyellow', 'plum', 'coral', 'bisque', 'aquamarine'
    ]
    bg = random.choice(bg_colors)
 
    label = tk.Label(
        window,
        text=tip,
        bg=bg,
        font=('微软雅黑', 13),
        width=20,
        height=2
    )
    label.pack()
 
    window.attributes('-topmost', True)
    window.deiconify()
    window_list.append((window, x, y))  # (窗口, 爱心原始x, 爱心原始y)
 
 
def spread_windows_instant(window_list):
    """【瞬间扩散】直接随机散开全屏，无动画"""
    if not window_list:
        return
 
    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    win_w, win_h = 200, 40
 
    for win, ox, oy in window_list:
        if not win.winfo_exists():
            continue
        tx = random.randint(0, screen_w - win_w)
        ty = random.randint(0, screen_h - win_h)
        win.geometry(f"200x40+{tx}+{ty}")
 
 
def return_windows_smoothly(window_list):
    """平滑返回爱心形状"""
    if not window_list:
        return
 
    for step in range(RETURN_STEPS):
        moved = False
        for window, orig_x, orig_y in window_list:
            if not window.winfo_exists():
                continue
            curr_geo = window.geometry().split('+')
            if len(curr_geo) < 3:
                continue
            curr_x = int(curr_geo[1])
            curr_y = int(curr_geo[2])
 
            dx = (orig_x - curr_x) / RETURN_STEPS
            dy = (orig_y - curr_y) / RETURN_STEPS
 
            if abs(dx) < 0.5 and abs(dy) < 0.5:
                continue
 
            new_x = int(curr_x + dx)
            new_y = int(curr_y + dy)
            window.geometry(f"200x40+{new_x}+{new_y}")
            moved = True
 
        if not moved:
            break
        time.sleep(STEP_INTERVAL)
 
 
def clear_all_windows(window_list):
    """一键清空"""
    for item in window_list[:]:
        window = item[0]
        if window.winfo_exists():
            try:
                window.destroy()
            except:
                pass
    window_list.clear()
 
 
def create_control_window(window_list):
    """控制中心"""
    global control_root
    control_root = tk.Tk()
    control_root.title('控制中心')
    control_root.geometry('240x180')
    control_root.attributes('-topmost', True)
    control_root.resizable(False, False)
 
    tk.Button(
        control_root, text='返回爱心形状', font=('微软雅黑', 12),
        bg='lightcoral', fg='white', relief=tk.FLAT,
        command=lambda: threading.Thread(
            target=return_windows_smoothly, args=(window_list,), daemon=True
        ).start()
    ).pack(pady=6, fill=tk.X, padx=10)
 
    tk.Button(
        control_root, text='瞬间扩散全屏', font=('微软雅黑', 12),
        bg='mediumpurple', fg='white', relief=tk.FLAT,
        command=lambda: spread_windows_instant(window_list)
    ).pack(pady=6, fill=tk.X, padx=10)
 
    tk.Button(
        control_root, text='一键清空窗口', font=('微软雅黑', 12),
        bg='lightblue', fg='white', relief=tk.FLAT,
        command=lambda: clear_all_windows(window_list)
    ).pack(pady=6, fill=tk.X, padx=10)
 
    control_root.mainloop()
 
 
def exit_program(root, window_list):
    clear_all_windows(window_list)
    if control_root:
        try:
            control_root.destroy()
        except:
            pass
    root.destroy()
 
 
def show_gift_prompt(root):
    prompt_win = tk.Toplevel(root)
    prompt_win.title('祝福')
    win_width = 320
    win_height = 160
    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    x = (screen_width - win_width) // 2
    y = (screen_height - win_height) // 2
    prompt_win.geometry(f"{win_width}x{win_height}+{x}+{y}")
    prompt_win.attributes('-topmost', True)
    prompt_win.resizable(False, False)
 
    tk.Label(prompt_win, text='你收到一封祝福，是否打开？',
             font=('微软雅黑', 14), pady=25).pack()
 
    def open_gift():
        prompt_win.destroy()
        run_main_logic(root)
 
    btn_frame = tk.Frame(prompt_win)
    btn_frame.pack(pady=10)
    tk.Button(btn_frame, text='打开', font=('微软雅黑', 12),
              bg='lightpink', width=9, relief=tk.FLAT, command=open_gift
              ).grid(row=0, column=0, padx=12)
    tk.Button(btn_frame, text='取消', font=('微软雅黑', 12),
              bg='lightgray', width=9, relief=tk.FLAT,
              command=lambda: (prompt_win.destroy(), root.destroy())
              ).grid(row=0, column=1, padx=12)
 
 
def run_main_logic(root):
    num_windows = 110
    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    heart_points = get_heart_points(num_windows, screen_width, screen_height)
    window_list = []
 
    def create_hearts():
        for i, pos in enumerate(heart_points):
            show_warm_tip(pos, root, window_list)
            time.sleep(CREATE_INTERVAL)
            if i % 10 == 0:
                try:
                    root.update()
                except:
                    pass
 
        # 爱心生成完 → 直接瞬间扩散
        time.sleep(0.2)
        spread_windows_instant(window_list)
 
        # 启动控制面板
        threading.Thread(
            target=create_control_window, args=(window_list,), daemon=True
        ).start()
 
    threading.Thread(target=create_hearts, daemon=True).start()
 
 
if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    root.bind('<Escape>', lambda e: exit_program(root, []))
    show_gift_prompt(root)
    root.mainloop()