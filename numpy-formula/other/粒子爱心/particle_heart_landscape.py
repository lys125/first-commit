import argparse
import io
import json
import keyword
import os
import subprocess
import tempfile
import tokenize
import wave
from pathlib import Path

import numpy as np
from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
SIZE = (1920, 1080)
FPS, SECONDS = 30, 12
TAU = 2 * np.pi
PALETTE = np.array([[40, 119, 255], [85, 85, 255], [168, 89, 255], [255, 110, 203]])


def ease(lo, hi, value):
    u = np.clip((value - lo) / (hi - lo), 0, 1)
    return u * u * (3 - 2 * u)


def heart_outline(angle):
    x = 16 * np.sin(angle) ** 3
    y = 13 * np.cos(angle)
    y -= 5 * np.cos(2 * angle)
    y -= 2 * np.cos(3 * angle)
    y -= np.cos(4 * angle)
    return x / 16, (y + 17) / 29


def fiber_paths(u, reach, side, bend, depth, phase, spread, height):
    # 底端固定在焦点，曲线在途中向实心内部收拢。
    sweep = u ** (1 + bend)
    angle = np.pi - side * reach * sweep
    x, y = heart_outline(angle)
    x *= spread * (1 - bend * np.sin(np.pi * u))
    y *= height
    z = depth * np.sin(np.pi * u * .87)
    x += .035 * np.sin(phase + u * 15) * np.sin(np.pi * u)
    return x, y, z


def project(x, y, z, turn, pulse):
    # 绕竖轴轻转，再以透视比例投影各层光纤。
    c, s = np.cos(turn), np.sin(turn)
    xx = x * c + z * s
    zz = z * c - x * s
    zoom = 1 / (1 - zz * .31)
    return 960 + xx * 414 * zoom * pulse, 818 - y * 596 * zoom * pulse


def palette(value):
    step = np.clip(value, 0, .9999) * (len(PALETTE) - 1)
    index = step.astype(int)
    mix = (step - index)[..., None]
    return PALETTE[index] * (1 - mix) + PALETTE[index + 1] * mix


def code_overlay():
    # 显示正在执行的源文件，着色使用 Python 自带的分词器。
    path = Path(__file__).resolve()
    source = path.read_text(encoding="utf-8")
    words = {}
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.start[0] != token.end[0]:
            continue
        color = {tokenize.NUMBER: (190, 137, 209), tokenize.STRING: (115, 181, 226),
                 tokenize.COMMENT: (104, 129, 189)}.get(token.type, (160, 179, 213))
        if keyword.iskeyword(token.string):
            color = (198, 139, 229)
        for col in range(token.start[1], token.end[1]):
            words[token.start[0], col] = color
    fonts = Path(os.environ.get("WINDIR", ".")) / "Fonts"
    try:
        code = ImageFont.truetype(str(fonts / "consola.ttf"), 15)
        cjk = ImageFont.truetype(str(fonts / "msyh.ttc"), 14)
    except OSError:
        code = cjk = ImageFont.load_default(size=15)
    layer = Image.new("RGB", (660, 880), (7, 10, 22))
    draw = ImageDraw.Draw(layer)
    draw.rectangle((0, 0, 659, 35), fill=(16, 20, 38))
    draw.text((19, 9), path.name, font=code, fill=(158, 175, 224))
    draw.line((56, 36, 56, 860), fill=(49, 59, 88))
    lines = source.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("def heart_outline"))
    for row, line in enumerate(lines[start:start + 43]):
        number, y = start + row + 1, 45 + row * 19
        draw.text((45, y), str(number), anchor="ra", font=code, fill=(100, 118, 155))
        if line.lstrip().startswith("#"):
            draw.text((102, y), line.strip(), font=cjk, fill=(112, 134, 185))
            continue
        for col, char in enumerate(line[:67]):
            draw.text((69 + col * 8, y), char, font=code,
                      fill=words.get((number, col), (160, 179, 213)))
    y, x = np.ogrid[:880, :660]
    fade = np.clip((666 - x) / 270, 0, 1) * np.clip((875 - y) / 140, 0, 1)
    fade *= .40
    return Image.fromarray((np.asarray(layer) * fade[..., None]).astype(np.uint8))


class Scene:
    def __init__(self, seed, count):
        rng = np.random.default_rng(seed)
        self.u = np.linspace(0, 1, 97)[None, :]
        self.side = rng.choice([-1, 1], count)[:, None]
        self.reach = rng.uniform(.92, 3.23, (count, 1))
        shell = rng.random(count) < .28
        self.bend = rng.uniform(.10, .68, (count, 1))
        self.bend[shell] *= .17
        self.depth = rng.uniform(-.55, .55, (count, 1))
        self.phase = rng.uniform(0, TAU, (count, 1))
        internal = rng.random((count, 1)) < .43
        self.spread = np.where(internal, rng.uniform(.12, .87, (count, 1)), 1)
        self.height = np.where(internal, rng.uniform(.54, .96, (count, 1)), 1)
        self.gain = rng.uniform(.20, .75, count)
        self.thickness = rng.choice([1, 2], count, p=[.94, .06])
        self.hue = rng.uniform(0, 1, count)
        self.delay = rng.uniform(0, .66, count)

        self.ids = rng.integers(0, count, 2350)
        self.particle_u = rng.random(len(self.ids))
        self.speed = rng.choice([1, 2, 3, 4], len(self.ids), p=[.41, .38, .17, .04])
        self.radii = np.clip(rng.lognormal(-.18, .68, len(self.ids)), .35, 4)
        self.particle_light = rng.uniform(.35, 1, len(self.ids))
        self.floor_depth = rng.uniform(-.65, 1.15, 110)[:, None]
        self.floor_phase = rng.uniform(0, TAU, (110, 1))
        self.floor_side = np.tile([-1, 1], 55)[:, None]
        self.floor_sparks = rng.integers(0, 110, 620)
        self.floor_u = rng.random(620)
        self.air = rng.uniform([70, 70, 0, 0], [1870, 1010, TAU, 1], (550, 4))
        self.burst = rng.uniform([0, .21, 0], [TAU, 1, 1], (520, 3))
        self.bg = self.background()

    def background(self):
        y, x = np.ogrid[:1080, :1920]
        mist = np.exp(-((x-960)/620)**2-((y-628)/390)**2)
        horizon = np.exp(-((y-828)/143)**2-((x-960)/820)**2)
        pixels = np.array([3, 4, 12]) + mist[..., None]*[13, 7, 29]
        pixels += horizon[..., None]*[7, 4, 18]
        base = Image.fromarray(pixels.astype(np.uint8))
        editor = Image.new("RGB", SIZE)
        editor.paste(code_overlay(), (22, 48))
        return ImageChops.add(base, editor)

    def frame(self, t):
        theta = TAU * t / 12
        rise = ease(0, 3.1, t) * (1 - ease(10.55, 12, t))
        formed = ease(1.25, 3.3, t) * (1 - ease(10.7, 12, t))
        breathing = ease(4.8, 5.6, t) * (1 - ease(7.75, 8.5, t))
        surge = np.exp(-((t - 8.72)/.57)**2)
        beat = 1 + .052 * breathing * np.sin((t-5)*TAU*.82) + .024*surge
        phase = self.phase + theta * 3
        x, y, z = fiber_paths(self.u, self.reach, self.side, self.bend, self.depth,
                              phase, self.spread, self.height)
        z += .045 * np.sin(phase + self.u * 9)*np.sin(np.pi*self.u)
        x, y = project(x, y, z, .14*np.sin(theta*2), beat)
        paths = np.stack((x, y), axis=-1)
        limit = np.clip((.12 + rise*1.18 - self.delay*(1-rise)) * 96, 0, 96)
        fibers = Image.new("RGB", SIZE)
        draw = ImageDraw.Draw(fibers)
        for k in range(4):
            a, b = k*24, (k+1)*24
            local_x = np.clip((x[:, (a+b)//2]-960)/420, -1, 1)
            hue = .39 + .24*local_x + .58*(self.hue-.5)
            hue += k*.09 + .22*self.depth[:, 0] + .10*np.sin(phase[:, 0]+k)
            rgb = palette(hue) * (self.gain*(.47+.47*formed+.21*surge))[:, None]
            rgb *= (.76+.24*np.cos(phase[:, 0]+k*1.4))[:, None]
            for j in np.flatnonzero(limit > a+1):
                stop = min(b, int(limit[j]))
                draw.line([tuple(p) for p in paths[j, a:stop+1].astype(int)],
                          fill=tuple(rgb[j].astype(int).tolist()), width=int(self.thickness[j]))

        waves = Image.new("RGB", SIZE)
        floor = ImageDraw.Draw(waves)
        u = self.u
        depth = self.floor_depth
        direction = self.floor_side
        wx = 960 + direction*u*(1030+depth*145)
        motion = TAU*(u*2.16) - theta*4 + self.floor_phase
        ridge = np.sin(motion)*(.6+.4*np.sin(u*8+self.floor_phase))
        wy = 818 + depth*228*u + u**.9*ridge*(30+36*breathing+25*surge)
        # 远处的拱线从两侧回落，在后景与横向波面相接。
        wy -= (depth < -.13)*np.exp(-((u-.41)/.23)**2)*u*195
        wave_coords = np.stack((wx, wy), axis=-1)
        for j in np.argsort(depth[:, 0]):
            h = .21 + .64 * ((depth[j, 0]+.65)/1.8)
            rgb = palette(np.array(h)) * (.13+.15*formed+.18*breathing+.23*surge)
            floor.line([tuple(p) for p in wave_coords[j].astype(int)],
                       fill=tuple(rgb.astype(int).tolist()), width=1)

        sparks = Image.new("RGB", SIZE)
        light = ImageDraw.Draw(sparks)
        for px, py, phase0, d in self.air:
            px += (7+29*d)*np.cos(theta+phase0)
            py += (9+25*d)*np.sin(theta+phase0)
            strength = int(17+d*d*75*(.64+.36*np.cos(phase0+theta*2)))
            light.point((px, py), fill=(strength//2, strength*2//3, strength))
        sp = (self.particle_u + self.speed * t/12) % 1
        ids = self.ids
        indices = np.clip((sp*96).astype(int), 0, 95)
        frac = (sp*96-indices)[:, None]
        positions = paths[ids, indices]*(1-frac) + paths[ids, indices+1]*frac
        previous = paths[ids, np.maximum(indices-2, 0)]
        taper = ease(0, .035, sp)*(1-ease(.95, 1, sp))
        power = self.particle_light*taper*ease(-.03, .02, (limit[ids]/96-sp))
        power *= .37 + .63*formed + .28*surge
        colors = palette(.36+.24*(positions[:, 0]-960)/420+.55*(self.hue[ids]-.5)+.29*sp)
        colors += (255-colors)*np.clip((self.radii-1)*.31, 0, .86)[:, None]
        for i in np.flatnonzero(power > .07):
            px, py = positions[i]
            r = self.radii[i]
            color = tuple(np.clip(colors[i]*power[i], 0, 255).astype(int).tolist())
            if r > 1.1:
                light.line((*previous[i], px, py), fill=tuple(c//2 for c in color))
                light.ellipse((px-r, py-r, px+r, py+r), fill=color)
            else:
                light.point((px, py), fill=color)

        flood = (self.floor_u + 2*t/12) % 1
        for i, j in enumerate(self.floor_sparks):
            p = flood[i]
            k = int(p*96)
            px, py = wave_coords[j, k]*(1-p*96+k) + wave_coords[j, k+1]*(p*96-k)
            d = (depth[j, 0]+.65)/1.8
            brightness = int((36+140*d)*np.sin(np.pi*p)**.55*(.50+.5*formed+.24*surge))
            r = .43 + 2.5*d**3*p
            light.ellipse((px-r, py-r, px+r, py+r), fill=(brightness*3//4, brightness*3//5, min(255, brightness)))

        # 以连续的扩散函数投放局部光屑，再渐隐。
        expansion = ease(8.02, 9.75, t)
        visibility = ease(8.05, 8.55, t)*(1-ease(9.25, 10.25, t))
        if visibility > 0:
            for angle, speed, near in self.burst:
                distance = expansion*speed*(570+near*290)
                px = 960+np.cos(angle)*distance
                py = 818+np.sin(angle)*distance*.47
                power = int((98+154*near)*visibility)
                light.line((px-np.cos(angle)*19*near, py-np.sin(angle)*9*near, px, py),
                           fill=(power*3//4, power*2//3, power))
        center = .24 + .56*formed + .30*surge + .11*breathing*np.sin(theta*9)
        r = 4 + 8*center
        light.ellipse((960-r, 818-r, 960+r, 818+r), fill=(185, 177, 255))
        light.ellipse((955, 813, 965, 823), fill=(246, 248, 255))
        for shift in (0, 2, 4):
            extent = (19+120*center)/(1+shift*.48)
            draw_color = (int(65+63*center), int(67+66*center), int(124+100*center))
            light.line((960-extent, 818+shift, 960+extent, 818+shift),
                       fill=tuple(c//(1+shift) for c in draw_color))

        cores = ImageChops.screen(ImageChops.screen(fibers, waves), sparks)
        result = self.bg.copy()
        for factor, blur, gain in ((3, 2, 1.7), (8, 4, 2.6), (16, 5, 2.6)):
            low = cores.resize((1920//factor, 1080//factor), Image.Resampling.BOX)
            blurred = low.filter(ImageFilter.GaussianBlur(blur))
            lut = [min(255, int(i*gain)) for i in range(256)]
            result = ImageChops.screen(result, blurred.point(lut*3).resize(SIZE, Image.Resampling.BILINEAR))
        return ImageChops.screen(result, cores)


def soundtrack(path, seed):
    # 用振荡器、包络和短延迟合成原创双声道氛围音乐。
    rate = 48000
    t = np.arange(rate*SECONDS) / rate
    fade = ease(0, .38, t)*(1-ease(11.36, 12, t))
    left = .087*np.sin(TAU*55*t + .17*np.sin(TAU*t/6))
    right = .089*np.sin(TAU*55*t + .15*np.sin(TAU*t/6+.5))
    for i, freq in enumerate((110, 164.814, 220, 261.626, 329.628)):
        env = .020*(.61+.39*np.cos(TAU*t/12+i))
        left += env*np.sin(TAU*freq*t+.30*np.sin(TAU*t/4+i))
        right += env*np.sin(TAU*(freq+.23)*t+.31*np.sin(TAU*t/4+i+.4))
    rng = np.random.default_rng(seed)
    for i, start in enumerate((.55, 1.32, 2.08, 3.10, 4.54, 5.48, 6.43, 7.53, 8.18, 8.49, 8.78, 9.24, 10.36, 11.02)):
        freq = (659.255, 880, 987.767, 1318.51, 1046.502)[i % 5]
        for channel, delay in ((left, 0), (right, .031)):
            d = np.maximum(t-start-delay, 0)
            env = (1-np.exp(-82*d))*np.exp(-3.5*d)
            channel += (.027+.021*rng.random())*env*(np.sin(TAU*freq*d)+.16*np.sin(TAU*freq*2.02*d))
    surge = np.exp(-((t-8.60)/.72)**2)
    left += .063*surge*np.sin(TAU*(73*t+1.7*np.sin(TAU*t/4)))
    right += .063*surge*np.sin(TAU*(73*t+1.7*np.sin(TAU*t/4))+.23)
    pcm = (np.clip(np.column_stack((left, right))*fade[:, None], -1, 1)*32767).astype("<i2")
    with wave.open(str(path), "wb") as out:
        out.setparams((2, 2, rate, 0, "NONE", "not compressed"))
        out.writeframes(pcm.tobytes())


def render(config, output, cover=None, audio_out=None, mute=False):
    if [config[key] for key in ("width", "height", "fps", "seconds")] != [*SIZE, FPS, SECONDS]:
        raise ValueError("本作品固定为 1920×1080、30 FPS、12 秒")
    scene = Scene(config["seed"], config["fibers"])
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        video = Path(temp)/"render.mp4"
        audio = Path(temp)/"music.wav"
        if not mute or audio_out is not None:
            soundtrack(audio, config["seed"])
        args = [get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostdin",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1920x1080", "-r", "30", "-i", "-"]
        args += ["-an"] if mute else ["-i", str(audio), "-c:a", "aac", "-b:a", "224k"]
        args += ["-c:v", "libx264", "-preset", "fast", "-threads", "4", "-crf", "17",
                 "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(video)]
        still = None
        with subprocess.Popen(args, stdin=subprocess.PIPE) as encoder:
            try:
                for n in range(FPS*SECONDS):
                    frame = scene.frame(n/FPS)
                    if cover is not None and n == 191:
                        still = frame
                    encoder.stdin.write(frame.tobytes())
            finally:
                encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("FFmpeg 编码失败")
        video.replace(output)
        if cover is not None:
            cover = cover.resolve()
            cover.parent.mkdir(parents=True, exist_ok=True)
            still.save(cover)
        if audio_out is not None:
            audio_out = audio_out.resolve()
            audio_out.parent.mkdir(parents=True, exist_ok=True)
            audio_out.write_bytes(audio.read_bytes())


def main():
    parser = argparse.ArgumentParser(description="渲染横屏光纤粒子爱心")
    parser.add_argument("--config", type=Path, default=HERE/"config.json")
    parser.add_argument("--output", type=Path, default=HERE/"particle_heart_landscape_002.mp4")
    parser.add_argument("--cover", type=Path)
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--mute", action="store_true", help="生成没有音轨的视频")
    args = parser.parse_args()
    render(json.loads(args.config.read_text(encoding="utf-8")),
           args.output, args.cover, args.audio, args.mute)


if __name__ == "__main__":
    main()
