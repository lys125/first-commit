# play_seq.py
import os
import glob
import cv2

FPS = 24
# 这里改成你现在这个文件夹路径
FRAME_FOLDER = r"G:\fofen\software-or-hardware\PCB_network_\VS_python\numpy-formula\particle_galaxy\galaxy_light_frames_1sobo73k"

files = sorted(glob.glob(os.path.join(FRAME_FOLDER, "f*.png")))
if len(files) == 0:
    print("❌ 没有找到 fxxxx.png 帧文件！检查路径")
    exit()
print(f"✅ 一共 {len(files)} 帧，按Q键退出窗口")

cv2.namedWindow("galaxy preview", cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
delay_ms = int(1000 / FPS)

while True:
    for fpath in files:
        img = cv2.imread(fpath)
        cv2.imshow("galaxy preview", img)
        key = cv2.waitKey(delay_ms) & 0xFF
        if key == ord('q'):
            cv2.destroyAllWindows()
            exit()
