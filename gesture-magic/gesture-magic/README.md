# 手势魔法屋 🪄

一个通过摄像头手势变出 3D 物体的互动程序（本地运行，无任何外网依赖）。

## 运行方式

### 方式一：一键启动（推荐）

直接双击项目根目录下的 **`启动服务器.bat`**，会自动用绝对路径的 Python 启动 HTTP 服务并打开浏览器。

### 方式二：命令行启动

```bash
cd D:\ai开发专用\gesture-magic
python -m http.server 8000
```

⚠️ 如果 `python` 命令报 `ModuleNotFoundError: No module named 'encodings'`，说明 PowerShell/终端默认的 `python`（系统 Python）环境有问题。请用方式一的双击脚本，或者直接调用绝对路径：

```bash
C:\Users\admin\.workbuddy\binaries\python\versions\3.13.12\python.exe -m http.server 8000
```

浏览器打开 <http://localhost:8000> ，允许摄像头权限即可。
> 注意：必须通过 HTTP 服务访问（不能直接双击 HTML 文件），因为浏览器限制摄像头与 WebAssembly 在 `file://` 协议下运行。

## 手势对照

| 手势 | 动作 |
|------|------|
| ✊ 握拳 | 变出正方体 |
| ✋ 张开手掌 | 变出球体 |
| ✌️ 比 V | 变出圆锥 |
| 👍 竖大拇指 | 变出圆柱 |
| 👌 OK | 变出四面体 |
| 🤘 摇滚（食指+小指） | 清空全场 |

物体从手的位置「变出」并抛向场景，落地弹跳后停留 4 秒自动消失；场景同时最多存在 24 个物体，超出自动回收最老的。

## 无摄像头演示模式

摄像头被拒绝或不可用时自动进入演示模式：点击屏幕任意位置即可变出随机物体。

## 性能优化说明（规避卡顿）

- **降频识别**：手势检测每 2~5 帧才执行一次（按实时 FPS 自适应），渲染循环与识别解耦；
- **对象池**：全部 3D 物体预创建复用，生成/回收零分配，避免 GC 造成的卡顿；
- **廉价渲染**：关闭阴影贴图（改用假阴影贴片）、限制像素比 ≤ 1.75、Lambert 材质；
- **低分辨率输入**：摄像头仅取 320x240，GPU 委派推理；
- **去抖 + 冷却**：手势需连续 2 帧确认，触发后 650ms 冷却，防止连发误触。

## 目录结构

```
gesture-magic/
├── index.html              # 应用本体（单文件）
├── README.md
└── vendor/                 # 本地化依赖（离线可用）
    ├── three.min.js        # Three.js r128
    ├── vision_bundle.mjs   # MediaPipe tasks-vision
    ├── hand_landmarker.task# 手部关键点模型
    └── wasm/               # MediaPipe WASM 运行时
```
