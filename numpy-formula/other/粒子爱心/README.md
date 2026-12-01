# 光纤粒子爱心 · 横屏 002

在 Windows 64 位电脑上安装 Python 3.12，解压 ZIP，再在解压目录打开 PowerShell。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe particle_heart_landscape.py --cover particle_heart_landscape_002.png --audio particle_heart_landscape_002.wav
```

输出 1920×1080、30 FPS、12 秒 H.264 MP4，以及指定的 PNG 和双声道 WAV。依赖安装需要联网。Windows x64 的 imageio-ffmpeg 安装包内置 FFmpeg。分享包内的程序可以自行合成图像、代码背景和原创音乐。

无音轨版使用独立文件名：

```powershell
.\.venv\Scripts\python.exe particle_heart_landscape.py --mute --output particle_heart_landscape_002_silent.mp4
```

`config.json` 可修改随机种子与光纤数量。视频规格固定。`fiber_paths` 生成带深度的心形光纤，`project` 负责透视投影，`Scene.frame` 用连续时间推进光纤、光点和波面。右侧留出暗色空间，左侧弱化显示运行脚本中的真实算法。`soundtrack` 合成环境音与星光音色。
