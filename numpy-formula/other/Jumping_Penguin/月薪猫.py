from __future__ import annotations

import argparse
import math
import random
import sys
import time
import tkinter as tk
from pathlib import Path

from PIL import Image, ImageTk

from sound_player import SoundPlayer
from animation_loader import (
    AnimationFrame,
    load_animation,
    locate_animation_path,
    trim_frames_to_content,
)

AFFECTION_MESSAGE = "我真的特别爱你"
DEFAULT_SCALE = 2.5
MAX_SCREEN_FRACTION = 0.95
TRANSPARENT_KEY_RGB = (1, 2, 3)
TRANSPARENT_KEY_HEX = "#010203"


def parse_command_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Show GIF animation(s) (Tkinter).")
    parser.add_argument("--animation", default="gifs", help="Directory with GIFs or single GIF path.")
    parser.add_argument("--smooth", action="store_true", help="Use antialiased scaling.")
    parser.add_argument("--no-sound", action="store_true", help="Disable sound.")
    parser.add_argument("--sound", default="music.mp3", help="MP3 file to play.")
    parser.add_argument("--no-topmost", action="store_true", help="Do not keep windows always on top.")
    parser.add_argument("--alpha-threshold", type=int, default=200)
    parser.add_argument("--no-trim", action="store_true")
    # 兼容旧参数
    parser.add_argument("--scale", type=float, default=DEFAULT_SCALE)
    parser.add_argument("--fit", type=float, default=None)
    parser.add_argument("--layout", default="overlap")
    parser.add_argument("--overlap", type=float, default=1.2)
    parser.add_argument("--fps", action="store_true")
    parser.add_argument("--dither", action="store_true")
    parser.add_argument("--dither-levels", type=int, default=32)
    parser.add_argument("--margin-rows", type=int, default=1)
    parser.add_argument("--half-block", action="store_true")
    parser.add_argument("--transparent", action="store_true")
    return parser.parse_args()


def get_bundled_resource_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def find_optional_resource(file_path, extra_folders):
    requested = Path(file_path)
    if requested.exists():
        return requested
    for folder in (Path.cwd(), *extra_folders):
        candidate = folder / requested.name
        if candidate.exists():
            return candidate
    return requested


def discover_gif_files(source, resource_dir: Path) -> list[Path]:
    p = Path(source)
    if p.is_dir():
        gifs = sorted({c.resolve() for c in p.iterdir() if c.suffix.lower() == ".gif"})
        if not gifs:
            raise FileNotFoundError(f"No GIF files found in directory: {p}")
        return gifs
    return [locate_animation_path(p, extra_dirs=(resource_dir,))]


def harden_alpha(image: Image.Image, cutoff: int) -> Image.Image:
    if cutoff <= 0:
        return image.convert("RGBA")
    rgba = image.convert("RGBA")
    alpha = rgba.getchannel("A").point(lambda a: 255 if a >= cutoff else 0)
    rgba.putalpha(alpha)
    return rgba


def fit_size_single(source_size, scale, screen_width, screen_height, fit_height_fraction):
    sw, sh = source_size
    if fit_height_fraction is not None:
        fraction = max(0.1, min(0.95, fit_height_fraction))
        target_h = max(1, int(round(screen_height * fraction)))
        target_w = max(1, int(round(target_h * sw / sh)))
    else:
        clamped_scale = max(0.05, min(8.0, scale))
        target_w = max(1, int(round(sw * clamped_scale)))
        target_h = max(1, int(round(sh * clamped_scale)))

    shrink = min(
        1.0,
        (screen_width * MAX_SCREEN_FRACTION) / target_w,
        (screen_height * MAX_SCREEN_FRACTION) / target_h,
    )
    return max(1, int(round(target_w * shrink))), max(1, int(round(target_h * shrink)))


def build_frames(
    frames: list[AnimationFrame],
    target_size: tuple[int, int],
    background_rgb: tuple[int, int, int],
    smooth: bool,
    alpha_threshold: int,
) -> tuple[list[ImageTk.PhotoImage], list[int]]:
    resample = Image.Resampling.LANCZOS if smooth else Image.Resampling.NEAREST
    background = Image.new("RGBA", target_size, (*background_rgb, 255))

    photos: list[ImageTk.PhotoImage] = []
    durations: list[int] = []
    for frame in frames:
        resized = frame.image.convert("RGBA").resize(target_size, resample)
        hardened = harden_alpha(resized, alpha_threshold)
        composed = Image.alpha_composite(background, hardened).convert("RGB")
        photos.append(ImageTk.PhotoImage(composed))
        durations.append(max(10, int(round(frame.duration * 1000))))
    return photos, durations


class AnimationWindow:
    def __init__(
        self, root: tk.Tk, photos: list[ImageTk.PhotoImage], durations: list[int],
        target_size: tuple[int, int], position: tuple[int, int], topmost: bool, on_close
    ) -> None:
        self.root = root
        self.photos = photos
        self.durations = durations
        self.on_close = on_close
        self.destroyed = False
        
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)

        border_size = 6
        win_w = target_size[0] + border_size
        win_h = target_size[1] + border_size
        self.top.geometry(f"{win_w}x{win_h}+{position[0]}+{position[1]}")
        
        if topmost:
            try: self.top.wm_attributes("-topmost", True)
            except tk.TclError: pass

        self.frame = tk.Frame(self.top, bg="#ff85a2", bd=3)
        self.frame.pack(fill=tk.BOTH, expand=True)

        self.label = tk.Label(self.frame, bd=0, highlightthickness=0, bg="black", image=self.photos[0])
        self.label.pack(fill=tk.BOTH, expand=True)

        self.top.bind("<Double-Button-1>", lambda e: self._request_close())
        self.top.bind("<Button-3>", lambda e: self._request_close())

        self.index = 0
        self.next_due = time.perf_counter() + self.durations[0] / 1000.0

    def tick(self, now: float) -> None:
        if self.destroyed: return
        if now >= self.next_due:
            self.index = (self.index + 1) % len(self.photos)
            try:
                self.label.configure(image=self.photos[self.index])
            except tk.TclError:
                return
            self.next_due = max(now, self.next_due) + self.durations[self.index] / 1000.0

    def _request_close(self) -> None:
        if self.on_close: self.on_close()

    def destroy(self) -> None:
        self.destroyed = True
        try: self.top.destroy()
        except tk.TclError: pass


def run_single_window(args, gif_path: Path, resource_dir: Path) -> int:
    frames = load_animation(gif_path)
    if not args.no_trim: frames = trim_frames_to_content(frames)
    if not frames: return 1

    root = tk.Tk()
    root.title(AFFECTION_MESSAGE)
    root.resizable(False, False)

    target_size = fit_size_single(
        frames[0].image.size, args.scale, root.winfo_screenwidth(), root.winfo_screenheight(), args.fit
    )
    photos, durations = build_frames(frames, target_size, (0,0,0), args.smooth, max(0, min(255, args.alpha_threshold)))
    
    root.configure(bg="black")
    label = tk.Label(root, bd=0, highlightthickness=0, bg="black")
    label.pack()

    if not args.no_topmost:
        root.wm_attributes("-topmost", True)

    root.update_idletasks()
    pos_x = max(0, (root.winfo_screenwidth() - target_size[0]) // 2)
    pos_y = max(0, (root.winfo_screenheight() - target_size[1]) // 2)
    root.geometry(f"+{pos_x}+{pos_y}")

    sound_path = find_optional_resource(args.sound, extra_folders=(resource_dir,))
    audio_player = None
    if not args.no_sound and sound_path.exists():
        try:
            audio_player = SoundPlayer(sound_path)
            audio_player.start()
        except Exception: pass

    state = {"index": 0, "next_due": time.perf_counter()}

    def tick() -> None:
        index = state["index"]
        label.configure(image=photos[index])
        now = time.perf_counter()
        state["next_due"] = max(now, state["next_due"]) + durations[index] / 1000.0
        state["index"] = (index + 1) % len(photos)
        delay_ms = max(1, int((state["next_due"] - time.perf_counter()) * 1000))
        root.after(delay_ms, tick)

    def on_close() -> None:
        if audio_player:
            try: audio_player.stop()
            except Exception: pass
        try: root.destroy()
        except tk.TclError: pass

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.bind_all("<Escape>", lambda e: on_close())
    root.after(0, tick)
    root.mainloop()
    return 0


def run_multi_window(args, gif_paths: list[Path], resource_dir: Path) -> int:
    root = tk.Tk()
    root.withdraw()
    root.title(AFFECTION_MESSAGE)
    
    screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
    base_dim = min(screen_w, screen_h)

    raw_frames = []
    for path in gif_paths:
        try:
            f = load_animation(path)
            if not args.no_trim: f = trim_frames_to_content(f)
            if f: raw_frames.append(f)
        except Exception: pass
    if not raw_frames: return 1

    # 增加窗口尺寸种类，特别是大窗口
    sizes = [base_dim // 14, base_dim // 12, base_dim // 10, base_dim // 8, base_dim // 6]
    photo_pools = []
    for size in sizes:
        pool = []
        for frames in raw_frames:
            photos, durations = build_frames(frames, (size, size), (0,0,0), args.smooth, 200)
            pool.append((photos, durations))
        photo_pools.append(pool)

    audio_player = None
    if not args.no_sound:
        sound_path = find_optional_resource(args.sound, extra_folders=(resource_dir,))
        if sound_path.exists():
            try:
                audio_player = SoundPlayer(sound_path)
                audio_player.start()
            except Exception: pass

    windows: list[AnimationWindow] = []
    closing = {"flag": False}

    def close_all(event=None) -> None:
        if closing["flag"]: return
        closing["flag"] = True
        for w in windows:
            w.destroy()
        try: root.destroy()
        except tk.TclError: pass
        if audio_player:
            try: audio_player.stop()
            except Exception: pass

    root.bind_all("<Escape>", close_all)

    # ====== 阶段 1：慢慢生成爱心轨迹 ======
    def phase_heart():
        if closing["flag"]: return
        num_heart = 70
        scale = min(screen_w / 45.0, screen_h / 45.0) * 0.85
        size = sizes[0] 
        
        def spawn_heart_point(i):
            if closing["flag"]: return
            
            if i < num_heart:
                th = i / num_heart * 2 * math.pi
                x = 16 * math.sin(th) ** 3
                y = 13 * math.cos(th) - 5 * math.cos(2 * th) - 2 * math.cos(3 * th) - math.cos(4 * th)
                sx = int(screen_w / 2 + x * scale - size / 2)
                sy = int(screen_h / 2 - y * scale - size / 2)
                sx = max(0, min(sx, screen_w - size))
                sy = max(0, min(sy, screen_h - size))
                
                photos, durations = random.choice(photo_pools[0])
                win = AnimationWindow(root, photos, durations, (size, size), (sx, sy), not args.no_topmost, close_all)
                windows.append(win)
                
                root.after(35, spawn_heart_point, i + 1)
            else:
                root.after(3000, phase_clear_heart)

        global_tick()
        spawn_heart_point(0)

    # ====== 阶段 2：爱心消失 ======
    def phase_clear_heart():
        if closing["flag"]: return
        for w in windows:
            w.destroy()
        windows.clear()
        root.after(100, phase_fill_screen)

    # ====== 阶段 3：疯狂铺满屏幕 ======
    def phase_fill_screen():
        if closing["flag"]: return
        # 数量从 120 提升到 350，绝对铺满
        num_fill = 350
        
        def spawn_next(index):
            if closing["flag"] or index >= num_fill: return
            
            # 铺满阶段使用 2, 3, 4 号池子（中大号），随机选择
            size_idx = random.choice([2, 3, 3, 4, 4])
            size = sizes[size_idx]
            sx = random.randint(0, max(0, screen_w - size))
            sy = random.randint(0, max(0, screen_h - size))
            
            photos, durations = random.choice(photo_pools[size_idx])
            win = AnimationWindow(root, photos, durations, (size, size), (sx, sy), not args.no_topmost, close_all)
            windows.append(win)
            
            # 每 10 毫秒生成一个，极速刷屏
            root.after(10, spawn_next, index + 1)
            
        spawn_next(0)

    def global_tick():
        if closing["flag"]: return
        now = time.perf_counter()
        for w in windows:
            w.tick(now)
        root.after(15, global_tick)

    # 启动！
    root.after(50, phase_heart)

    try:
        root.mainloop()
    except KeyboardInterrupt:
        pass
    finally:
        close_all()

    return 0


def main() -> int:
    args = parse_command_args()
    resource_dir = get_bundled_resource_dir()

    try:
        gif_paths = discover_gif_files(args.animation, resource_dir)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    multi_mode = Path(args.animation).is_dir() or len(gif_paths) > 1
    if multi_mode:
        return run_multi_window(args, gif_paths, resource_dir)

    return run_single_window(args, gif_paths[0], resource_dir)


if __name__ == "__main__":
    sys.exit(main())