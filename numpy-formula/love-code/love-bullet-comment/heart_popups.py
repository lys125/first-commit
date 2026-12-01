import ctypes
import math
import random
import sys
import tkinter as tk
from ctypes import wintypes


CARD_COUNT = 50
SCATTER_COUNT = 100
SCATTER_SCALE = 1.20
INTERVAL_MS = 120
ACCENTS = ["#ff5c9a", "#b16cff", "#54c9ff", "#ffc46b", "#ff789d"]
TIPS = [
    "好好爱自己", "好好吃饭", "记得休息", "今天开心", "别熬夜", "多穿一点",
    "身体健康", "顺顺利利", "愿你被温柔以待", "遇见你真好", "你值得被爱",
]


def enable_dpi_awareness():
    # 必须在创建 Tk 窗口之前设置，避免缩放后的屏幕尺寸与窗口坐标不一致。
    if sys.platform != "win32":
        return
    try:
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except (AttributeError, OSError):
        pass
    try:
        if ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0:
            return
    except (AttributeError, OSError):
        pass
    ctypes.windll.user32.SetProcessDPIAware()


def desktop_bounds(root):
    # 采用主屏工作区的完整坐标，避开任务栏。
    if sys.platform == "win32":
        rectangle = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rectangle), 0):
            return rectangle.left, rectangle.top, rectangle.right, rectangle.bottom
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def heart_points(count, bounds, outer_width, outer_height):
    left, top, right, bottom = bounds
    raw = []
    for index in range(count):
        angle = index / count * math.tau
        x = 16 * math.sin(angle) ** 3
        y = -(13 * math.cos(angle) - 5 * math.cos(2 * angle)
              - 2 * math.cos(3 * angle) - math.cos(4 * angle))
        raw.append((x, y))
    minimum_x = min(point[0] for point in raw)
    maximum_x = max(point[0] for point in raw)
    minimum_y = min(point[1] for point in raw)
    maximum_y = max(point[1] for point in raw)
    middle_x = (minimum_x + maximum_x) / 2
    middle_y = (minimum_y + maximum_y) / 2
    scale = min(
        (right - left - outer_width) * 0.70 / (maximum_x - minimum_x),
        (bottom - top - outer_height) * 0.78 / (maximum_y - minimum_y),
    )
    # 按整个爱心的包围框居中，而不是把曲线原点当作视觉中心。
    return [
        (round((left + right - outer_width) / 2 + (x - middle_x) * scale),
         round((top + bottom - outer_height) / 2 + (y - middle_y) * scale))
        for x, y in raw
    ]


class HeartPopups:
    def __init__(self, root):
        self.root = root
        self.root.withdraw()
        self.root.bind_all("<Escape>", self.close)
        self.closed = False
        self.windows = []
        self.bounds = desktop_bounds(root)
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96)
        self.width = round(124 * self.scale)
        self.height = round(56 * self.scale)
        self.outer_width = self.width + round(16 * self.scale)
        self.outer_height = self.height + round(39 * self.scale)
        self.points = heart_points(CARD_COUNT, self.bounds, self.outer_width, self.outer_height)
        self.root.after(100, self.show_heart)

    def popup(self, x, y, message, size_scale=1.0):
        width = round(self.width * size_scale)
        height = round(self.height * size_scale)
        window = tk.Toplevel(self.root)
        window.withdraw()
        window.title("给你的小心意")
        window.geometry(f"{width}x{height}+{x}+{y}")
        window.resizable(False, False)
        window.attributes("-topmost", True)
        accent = random.choice(ACCENTS)
        card = tk.Frame(window, bg=accent, padx=2, pady=2)
        card.pack(fill="both", expand=True)
        tk.Label(
            card, text=message, bg="#160d27", fg="#fff2fb",
            font=("Microsoft YaHei", -round(14 * self.scale * size_scale), "bold"),
            wraplength=width - round(12 * self.scale * size_scale), justify="center",
        ).pack(fill="both", expand=True)
        window.deiconify()
        self.windows.append(window)

    def show_heart(self, index=0):
        if self.closed:
            return
        if index == CARD_COUNT:
            self.root.after(2800, self.begin_scatter)
            return
        message = "对自己好一点" if index == CARD_COUNT - 1 else TIPS[index % len(TIPS)]
        self.popup(*self.points[index], message)
        self.root.after(INTERVAL_MS, self.show_heart, index + 1)

    def clear_windows(self):
        for window in self.windows:
            if window.winfo_exists():
                window.destroy()
        self.windows.clear()
        self.root.update_idletasks()

    def begin_scatter(self):
        self.clear_windows()
        left, top, right, bottom = self.bounds
        scatter_outer_width = round(self.width * SCATTER_SCALE) + (self.outer_width - self.width)
        scatter_outer_height = round(self.height * SCATTER_SCALE) + (self.outer_height - self.height)
        usable_width = max(0, right - left - scatter_outer_width)
        usable_height = max(0, bottom - top - scatter_outer_height)
        self.scatter_points = []
        # 分层随机分布覆盖整个主屏，避免大量卡片偶然集中在左侧。
        for row in range(SCATTER_COUNT // 10):
            for column in range(10):
                x = left + (column + random.uniform(0.15, 0.85)) / 10 * usable_width
                y = top + (row + random.uniform(0.15, 0.85)) / (SCATTER_COUNT // 10) * usable_height
                self.scatter_points.append((round(x), round(y)))
        random.shuffle(self.scatter_points)
        self.show_scatter()

    def show_scatter(self, index=0):
        if self.closed:
            return
        if index == SCATTER_COUNT:
            self.root.after(6000, self.close)
            return
        self.popup(*self.scatter_points[index], random.choice(TIPS), size_scale=SCATTER_SCALE)
        self.root.after(35, self.show_scatter, index + 1)

    def close(self, _event=None):
        if self.closed:
            return
        self.closed = True
        self.root.destroy()


def main():
    enable_dpi_awareness()
    root = tk.Tk()
    HeartPopups(root)
    root.mainloop()


if __name__ == "__main__":
    main()
