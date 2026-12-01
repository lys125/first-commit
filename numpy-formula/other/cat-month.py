import cv2
import time
import os
from rich.console import Console
from rich.text import Text

BLOCK = " "
console = Console()
#视频路径
VIDEO_PATH = r'G:\fofen\software-or-hardware\PCB_network_\VS_python\numpy-formula\other 2026-11-14 100610.mp4'
#像素块大小
PIXEL_SIZE = 3
#跳帧率播放
SKIP_FRAME = 1
#动画帧率
FRAME_DELAY = 0.01

#图片转为像素函数
def frame_to_pixel(frame, pixel_size):
    h, w = frame.shape[:2]
    #按终端列数反算块大小：一行像素数必须 <= 终端宽度，否则自动换行会让光标上移失效、画面错乱
    block = max(pixel_size, w // max(1, console.width - 1))
    small = cv2.resize(
        frame,
        (max(1, w // block), max(1, h // block)),
        interpolation=cv2.INTER_NEAREST
    )
    return small

#读取视频函数
def video_to_pixel(video_path, pixel_size, skip_frame):
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return

    frame_index = 0
    while True:
        ret, frame =cap.read()
        if not ret:
            break
        if frame_index % skip_frame == 0:
            yield frame_to_pixel(frame, pixel_size)
        frame_index += 1
    cap.release()

#图片转化为彩色字符串函数
def build_frame_buffer(img):
    h,w = img.shape[:2]
    fix_h=max(1, int(h * 0.5))
    img = cv2.resize(img,(w, fix_h),cv2.INTER_NEAREST)
    h,w = img.shape[:2]
    img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    full_frame = Text()
    for y in range(h):
        line_text = Text()
        row_data = img_rgb[y]
        for x in range(w):
            r,g,b = row_data[x]
            line_text.append(BLOCK, style=f'on rgb({r},{g},{b})')
        line_text.append('\n')
        full_frame.append(line_text)
    return full_frame, h

#main打印
def main():
    os.system('cls')

    prev_lines = 0

    for img in video_to_pixel(VIDEO_PATH, PIXEL_SIZE, SKIP_FRAME):
        frame_text, line_count = build_frame_buffer(img)

        if prev_lines > 0:
            print("\033[A" * prev_lines, end="")

        console.print(frame_text, end='')
        prev_lines = line_count

        time.sleep(FRAME_DELAY)

if __name__ == "__main__":
    main()
