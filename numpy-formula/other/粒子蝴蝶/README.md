# 粒子蝴蝶 002

1920×1080、30 FPS、12 秒的无声 H.264 横屏动画。珍珠白与银白光纤根据翅面的三维形变逐帧绘制。0 至 2 秒在粒子场中扇翼，2 至 5 秒飞近镜头，5 至 8 秒向右上转弯，8 至 12 秒飞远并融入星空。翅缘和腹部在途经的位置持续发出逐渐散开的彩色尾迹。背景使用铺满画幅的深色 Python 编辑器，滚动显示动画脚本。

## 独立渲染

安装 Python 3.12 后在本目录打开 PowerShell。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe particle_butterfly.py --config config.json --test-start 3.65 --output particle_butterfly_002_flight_test.mp4
.\.venv\Scripts\python.exe particle_butterfly.py --config config.json --output particle_butterfly_002.mp4 --cover particle_butterfly_002.png
```

预览指定时间的画面可以使用 `--preview preview.png --time 0.25`。配置文件中的 `seed` 控制粒子采样，`particle_count` 控制外围粒子密度，`cover_time` 指定封面的时间点。

项目根目录可通过 `python deliver.py particle_butterfly --version 002 --cover --media-folders` 一次生成视频、封面和源码包。渲染器使用 NumPy、Pillow 和 imageio-ffmpeg，安装依赖后可离线运行。
