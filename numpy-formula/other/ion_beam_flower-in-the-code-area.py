"""在 PyCharm 代码编辑区上方播放三维离子光束花。

默认：Windows 透明无边框覆盖层；代码页保持可见。
调试：python ion_beam_flower.py --windowed  使用普通深色窗口。
依赖：python -m pip install glfw PyOpenGL Pillow
"""

from __future__ import annotations

import argparse
import ctypes
import math
import os
import sys
import time

try:
    import glfw
    from OpenGL.GL import (
        GL_ARRAY_BUFFER, GL_BLEND, GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT,
        GL_DEPTH_TEST, GL_FALSE, GL_FLOAT, GL_TRUE,
        GL_FRAGMENT_SHADER, GL_LINES, GL_ONE, GL_ONE_MINUS_SRC_ALPHA,
        GL_POINTS, GL_PROGRAM_POINT_SIZE, GL_RENDERER, GL_SRC_ALPHA,
        GL_STATIC_DRAW, GL_VENDOR, GL_VERSION, GL_VERTEX_SHADER,
        GL_TRIANGLES,
        glBindBuffer, glBindVertexArray, glBlendFuncSeparate, glBufferData,
        glClear, glClearColor, glDeleteBuffers, glDeleteProgram, glDisable, glDepthMask,
        glDeleteVertexArrays, glDrawArrays, glEnable, glEnableVertexAttribArray,
        glGenBuffers, glGenVertexArrays, glGetString, glGetUniformLocation,
        glUniform1f, glUniform1i, glUniform3f, glUniformMatrix4fv,
        glUniform2f, glUniform4f,
        glUseProgram, glVertexAttribPointer, glViewport,
    )
    from OpenGL.GL.shaders import compileProgram, compileShader
    from OpenGL.GL import (
        GL_FRAMEBUFFER, GL_FRAMEBUFFER_COMPLETE, GL_COLOR_ATTACHMENT0,
        GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, GL_DEPTH_COMPONENT24,
        GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_TEXTURE_MAG_FILTER, GL_LINEAR,
        GL_RGBA16F, GL_RGBA, GL_TEXTURE0, GL_UNSIGNED_BYTE,
        glGenFramebuffers, glBindFramebuffer, glFramebufferTexture2D,
        glCheckFramebufferStatus, glDeleteFramebuffers, glGenTextures,
        glBindTexture, glTexImage2D, glTexParameteri, glActiveTexture,
        glDeleteTextures, glGenRenderbuffers, glBindRenderbuffer,
        glRenderbufferStorage, glFramebufferRenderbuffer, glDeleteRenderbuffers,
    )
    from PIL import Image, ImageDraw, ImageFont
except ImportError as exc:
    raise SystemExit("缺少依赖，请在 PyCharm 当前解释器中运行：python -m pip install glfw PyOpenGL Pillow") from exc


# ===== 在这里调整动画 =====
WINDOW_WIDTH, WINDOW_HEIGHT = 1280, 800  # 仅 --windowed 模式使用
PARTICLE_COUNT = 210000                   # 较慢显卡可降到 85000
PETAL_COUNT = 9                           # 中层花瓣数；其他层自动增减
ROTATION_SPEED = 0.085                    # 缓慢转向速度
FLOW_SPEED = 0.075                        # 沿花瓣流动的周数/秒
POINT_SIZE = 2.0
GLOW_STRENGTH = 1.05
CAMERA_DISTANCE = 7.2                    # 放大花束约 20%，仍保留完整茎束
CAMERA_PITCH = 0.22                      # 稍俯视，保留饱满的正面轮廓
STEM_LENGTH = 0.78                       # 握束处以下露出的短茎长度
STEM_WIDTH = 0.15                        # 握束处的半径
BUNDLE_SPREAD = 0.38                     # 底端茎丝散开的半径
BUNDLE_STRANDS = 42                      # 收束在一起的细茎数量
PETAL_DETAIL = 1.15                      # 瓣面细颗粒强度
EXPOSURE = 2.0                           # HDR曝光，保留亮部粉红层次
FPS_LIMIT = 60
PINK = (1.00, 0.46, 0.59)
MAGENTA = (1.00, 0.16, 0.38)
WHITE = (1.00, 0.94, 0.93)
VIOLET = (0.58, 0.38, 0.92)
WARM = (1.00, 0.76, 0.59)
CODE_BACKDROP = True                      # B 键也可临时开关
# ===== 花语与氛围：修改后重新 Run 即可 =====
TO_NAME = "亲爱的你"
BLESSING_LINES = [
    "愿你眼里有光，心中有暖，",
    "每一个平凡的日子，",
    "都有小小的欢喜。",
    "这束花，送给独一无二的你。",
]
FROM_NAME = "一直惦念你的人"
BLESSING_DATE = ""                       # 例如 "2026.10.28"；留空则不显示
TEXT_FONT_PATH = ""                     # 可填写支持中文的 .ttf/.ttc 字体完整路径
SHOW_BLESSING = True                     # T 键临时开关
FALLING_PETALS = 12                      # 设为 0 关闭；D 键开关氛围装饰
FIREFLY_COUNT = 35
INCOMING_PARTICLES = 8500                # 从四周汇聚到花瓣的粒子数；0 关闭
INCOMING_SPEED = 0.065                   # 每秒完成的汇聚周期，越小越舒缓
BUTTERFLY_COUNT = 3                      # 建议 3；0 关闭
BUTTERFLY_SIZE = 0.22                    # 蝴蝶半翼展（世界坐标）
AMBIENT_GLOW = 0.22
# 覆盖层内的绘制区域：左、下、宽、高；适配常见的项目栏和底部 Run 栏。
# 若 PyCharm 布局不同，可改成 (0.0, 0.0, 1.0, 1.0)。
EDITOR_VIEWPORT = (0.10, 0.12, 0.87, 0.84)
# ========================


PETAL_COMMON = """
const float PI = 3.141592653589793;
const float TAU = 6.283185307179586;
// 整数散列避免 sin(大编号) 的浮点精度损失，花茎不会坍缩成几列亮点。
float hash(float x) {
    uint n = floatBitsToUint(x);
    n ^= n >> 16; n *= 0x7feb352du;
    n ^= n >> 15; n *= 0x846ca68bu; n ^= n >> 16;
    return float(n >> 8) / 16777216.0;
}

int tier_count(int tier) {
    if (tier == 0) return u_petals + 2;
    if (tier == 1) return u_petals;
    if (tier == 2) return max(5, u_petals - 1);
    if (tier == 3) return max(4, u_petals - 3);
    if (tier == 5) return 15;
    return max(4, u_petals - 5);
}

// 三维卷瓣：u 沿花托到瓣缘，v 横跨一整片花瓣。
vec3 petal_surface(int tier, int petal, float u, float v) {
    // 五组小瓣簇围绕主体，打散外侧整齐的一圈，让花团更像手捧花。
    if (tier == 5) {
        float group = floor(float(petal) / 3.0);
        float member = mod(float(petal), 3.0);
        float around = TAU * (group + 0.12) / 5.0;
        float a = around + TAU * member / 3.0 + v * 0.85;
        float w = u * (1.0 - 0.23 * v*v);
        float r = 0.04 + 0.53 * sin(w * 2.3);
        vec3 center = vec3(1.63*cos(around),
                           -0.30+0.20*sin(group*2.7), 1.63*sin(around));
        float y = 0.76*w + 0.05*sin(v*9.0+group)*pow(u,5.0);
        return center + vec3(r*cos(a),y,r*sin(a));
    }
    int count = tier_count(tier);
    float k = float(tier);
    float seed = float(petal) + k * 31.0;
    float base_y = -0.68 + k * 0.32;
    float reach = tier == 0 ? 2.12 : (tier == 1 ? 1.83 :
                  (tier == 2 ? 1.40 : (tier == 3 ? 0.93 : 0.48)));
    float rise = tier == 0 ? 1.56 : (tier == 1 ? 1.98 :
                 (tier == 2 ? 2.00 : (tier == 3 ? 1.77 : 1.38)));
    reach *= 0.93 + 0.14 * hash(seed + 4.2);
    rise *= 0.92 + 0.16 * hash(seed + 8.7);
    // 每片花瓣先鼓起再内卷；错位、倾斜和圆肩避免整圈裙边。
    float center_angle = TAU * (float(petal) + k * 0.381) / float(count);
    center_angle += 0.09 * (hash(seed + 2.1) - 0.5);
    float w = u * (1.0 - 0.22 * pow(abs(v), 2.4));
    float width = TAU / float(count) * 0.72
                  * (0.12 + 0.88 * sin(PI * u * 0.73));
    float angle = center_angle + v * width + 0.12 * sin(PI*w) * sin(seed);
    float r = 0.10 + reach * sin(w * (2.04 + 0.11 * k));
    float y = base_y + rise * w + 0.13 * (1.0-v*v) * sin(PI*w);
    float fold = sin(v * 13.0 + w * 5.0 + seed * 1.7);
    r += (0.035 * sin(PI*u) + 0.055 * pow(u, 6.0)) * fold;
    y += 0.085 * sin(v * 8.0 + seed * 2.3) * pow(u, 5.0);
    y += 0.11 * v * sin(seed * 4.1) * u;
    y += 0.018 * sin(u_time * 0.70 + seed) * sin(PI*u);
    return vec3(r * cos(angle), y, r * sin(angle));
}

vec3 flower_turn(vec3 p) {
    float turn = 0.11 * sin(u_time * u_rotation * 2.0);
    p.xz = mat2(cos(turn), -sin(turn), sin(turn), cos(turn)) * p.xz;
    float sway = 0.015 * sin(u_time * 0.32);
    p.xy = mat2(cos(sway), -sin(sway), sin(sway), cos(sway)) * p.xy;
    return p;
}
"""

PETAL_VERTEX = """#version 330 core
uniform mat4 u_view, u_projection;
uniform float u_time, u_rotation;
uniform int u_petals, u_tier, u_petal;
out vec2 v_uv;
out vec3 v_world;
flat out int v_tier;
flat out int v_petal;
""" + PETAL_COMMON + """
void main() {
    const int U_SEG = 64;
    const int V_SEG = 40;
    int cell = gl_VertexID / 6;
    int corner = gl_VertexID % 6;
    int iu = cell / V_SEG;
    int iv = cell % V_SEG;
    int du = (corner == 1 || corner == 2 || corner == 4) ? 1 : 0;
    int dv = (corner == 2 || corner == 4 || corner == 5) ? 1 : 0;
    float u = float(iu + du) / float(U_SEG);
    float v = -1.0 + 2.0 * float(iv + dv) / float(V_SEG);
    vec3 p = flower_turn(petal_surface(u_tier, u_petal, u, v));
    v_uv = vec2(u, v);
    v_world = p;
    v_tier = u_tier;
    v_petal = u_petal;
    gl_Position = u_projection * u_view * vec4(p, 1.0);
}
"""

PETAL_FRAGMENT = """#version 330 core
uniform vec3 u_pink, u_magenta, u_white, u_warm;
uniform float u_detail;
uniform int u_shape_only;
in vec2 v_uv;
in vec3 v_world;
flat in int v_tier;
flat in int v_petal;
out vec4 color;
float noise(vec2 p) {
    uvec2 q = uvec2(ivec2(p));
    uint n = q.x * 1597334677u ^ q.y * 3812015801u;
    n ^= n >> 16; n *= 2246822519u; n ^= n >> 13;
    return float(n >> 8) / 16777216.0;
}
void main() {
    float u = v_uv.x;
    float v = v_uv.y;
    vec3 base;
    if (v_tier == 0) base = mix(u_magenta, u_pink, 0.30);
    else if (v_tier == 1) base = mix(u_magenta, u_pink, 0.80);
    else if (v_tier == 2) base = mix(u_pink, u_white, 0.42);
    else if (v_tier == 5) base = mix(u_pink, u_white, 0.52);
    else base = mix(u_warm, u_white, 0.76);
    float front = smoothstep(-2.2, 2.2, v_world.z);
    float white_amount = v_tier == 0 ? 0.58 * front :
                         (v_tier == 1 ? 0.18 * front : 0.0);
    base = mix(base, u_white, white_amount);
    float shade = (0.50 + 0.50 * u)
                  * (1.0 - 0.28 * pow(abs(v), 1.6));
    shade += 0.12 * (1.0 - v * v) * sin(3.14159265 * u);
    shade += 0.16 * smoothstep(0.91, 1.0, u);
    shade *= 0.94 + 0.06 * sin(float(v_petal) * 2.7 + float(v_tier));
    vec3 normal = normalize(cross(dFdx(v_world), dFdy(v_world)));
    float light = 0.40 + 0.60 * abs(dot(normal, normalize(vec3(-0.4,0.8,0.6))));
    // 瓣面只留暗色承托与离散细粒，避免连续的塑料亮面。
    vec2 cell = vec2(u * 630.0, (v+1.0) * 240.0);
    float grain = noise(floor(cell) + float(v_petal * 53 + v_tier * 719));
    float dot_shape = 1.0-smoothstep(0.18,0.60,length(fract(cell)-0.5));
    float fleck = smoothstep(0.48,0.95,grain) * dot_shape;
    float vein = 0.78 + 0.22 * sin(v*49.0 + u*13.0);
    float energy = 0.065 + u_detail * fleck * vein;
    if (u_shape_only == 1) energy = 0.55;
    color = vec4(base * shade * light * energy, 0.96);
    // 为同一曲面上的流动粒子留极小深度余量，背面粒子仍被遮挡。
    gl_FragDepth = min(1.0, gl_FragCoord.z + 0.00012);
}
"""

FLOW_VERTEX = """#version 330 core
uniform mat4 u_view, u_projection;
uniform float u_time, u_rotation, u_flow, u_point_size;
uniform float u_size_scale, u_trail;
uniform float u_stem_length, u_stem_width;
uniform float u_bundle_spread;
uniform int u_bundle_strands;
uniform int u_count, u_petals;
uniform vec3 u_pink, u_magenta, u_white, u_violet, u_warm;
out vec3 v_color;
out float v_alpha;
""" + PETAL_COMMON + """
void main() {
    int id = gl_VertexID;
    float fid = float(id);
    float h0 = hash(fid * 0.731 + 1.0);
    float h1 = hash(fid * 1.213 + 9.0);
    float h2 = hash(fid * 2.913 + 4.0);
    float size_factor = mix(0.70, 1.30, hash(fid * 3.31));
    vec3 p;
    float brightness;
    int surface_end = int(float(u_count) * 0.72);
    int rim_end = int(float(u_count) * 0.83);
    int core_end = int(float(u_count) * 0.86);
    int stem_end = int(float(u_count) * 0.97);

    if (id < surface_end) {
        float choice = hash(fid * 0.083 + 7.0);
        int tier = choice < 0.28 ? 0 : (choice < 0.52 ? 1 :
                   (choice < 0.70 ? 2 : (choice < 0.82 ? 3 :
                   (choice < 0.88 ? 4 : 5))));
        int petal = int(hash(fid * 0.417 + 3.0)
                        * float(tier_count(tier)));
        float phase = fract(h0 + u_time * u_flow
                        * (0.61 + 0.07 * float(tier)) - u_trail);
        float u = sqrt(phase); // 根部少、鼓起的瓣面多，避免放射状白色聚束
        float v = h1 * 2.0 - 1.0;
        p = petal_surface(tier, petal, u, v);
        float flutter = 0.008 + 0.025 * pow(u, 3.0);
        p += flutter * vec3(sin(fid * 1.7 + u_time * 3.0),
                            cos(fid * 2.0 + u_time * 2.7),
                            sin(fid * 1.3 + u_time * 2.5));
        brightness = (0.48 + 0.32 * h2 + 0.14 * u)
                     * (0.70 + 0.30 * smoothstep(0.0, 0.20, u));
        if (tier == 0) v_color = mix(u_magenta, u_pink, 0.40 + 0.30 * h2);
        else if (tier == 1) v_color = mix(u_pink, u_white, 0.18 + 0.20 * h2);
        else if (tier == 2) v_color = mix(u_pink, u_white, 0.48 + 0.30 * h2);
        else if (tier == 5) v_color = mix(u_pink, u_white, 0.38+0.30*h2);
        else v_color = mix(u_warm, u_white, 0.68 + 0.24 * h2);
        if (tier == 0) v_color = mix(v_color, u_white,
                    0.70 * smoothstep(-0.6,1.6,p.z));
    } else if (id < rim_end) {
        // 稀疏光丝沿实体花瓣的卷边流动。
        float choice = hash(fid * 0.091 + 5.0);
        int tier = choice < 0.28 ? 0 : (choice < 0.52 ? 1 :
                   (choice < 0.70 ? 2 : (choice < 0.82 ? 3 :
                   (choice < 0.90 ? 4 : 5))));
        int petal = int(hash(fid * 0.377)
                        * float(tier_count(tier)));
        float phase = fract(h0 + u_time * u_flow * 0.49 - u_trail);
        float u = 0.88 + 0.12 * h1;
        float v = phase * 2.0 - 1.0;
        p = petal_surface(tier, petal, u, v);
        p += 0.033 * vec3(sin(fid * 1.4 + u_time * 2.5),
                           cos(fid * 2.3 + u_time * 2.8),
                           sin(fid * 1.9 + u_time * 3.2));
        brightness = 0.40 + 0.25 * h2;
        v_color = tier >= 2 ? mix(u_pink, u_white, 0.72)
                            : mix(u_pink, u_white, 0.18 + 0.26 * h2);
        size_factor *= 0.74;
    } else if (id < core_end) {
        // 小范围暖白花心，粒子附着于最内层花瓣。
        int tier = 4;
        int petal = int(hash(fid * 0.377) * float(tier_count(tier)));
        float u = fract(h0 + u_time * u_flow * 0.35 - u_trail);
        float v = (h1 - 0.5) * 1.3;
        p = petal_surface(tier, petal, u, v);
        brightness = 0.22 + 0.13 * h2;
        v_color = mix(u_warm, u_white, 0.60 + 0.30 * h2);
        size_factor *= 0.72;
    } else if (id < stem_end) {
        // 独立细茎沿固定轨迹流动：上方接花团，中部收腰，下端短而散开。
        float u = fract(h0 + u_time * u_flow * 0.50 - u_trail);
        float strand = floor(h1*float(u_bundle_strands));
        float seed = hash(strand+91.3);
        float a = strand * 2.39996323;
        float radial = sqrt(0.18+0.82*hash(strand+42.1));
        float waist_y = -1.22;
        float radius, y, gather;
        if (u < 0.40) {
            float t = u/0.40;
            radius = mix(u_bundle_spread*(0.80+0.35*seed),
                         u_stem_width, smoothstep(0.0,1.0,t));
            y = waist_y - u_stem_length*(0.76+0.24*seed)*(1.0-t);
            gather = 0.0;
        } else {
            float t = (u-0.40)/0.60;
            radius = u_stem_width + 1.34*pow(t,1.45);
            y = mix(waist_y, -0.04+0.18*seed, t);
            gather = t;
        }
        a += 0.20*sin(PI*u)*(seed-0.5);
        p = vec3(radial*radius*cos(a), y, radial*radius*sin(a));
        // 细丝厚度远小于整个茎束，保留丝与丝之间的空隙。
        float fuzz = 0.010+0.018*gather;
        p += fuzz*vec3(sin(fid*1.7+u_time), cos(fid*2.9),sin(fid*2.3));
        brightness = 0.19 + 0.14*h2 + 0.13*gather;
        brightness *= smoothstep(0.0,0.045,u);
        v_color = mix(u_magenta, mix(u_warm,u_white,0.85),
                      0.10+0.86*smoothstep(0.38,0.65,u));
        size_factor *= 0.65;
    } else if (id < int(float(u_count)*0.995)) {
        // 淡色花托的褶边沿汇聚方向展开，衔接下垂的小瓣与握束处。
        float u = fract(h0 + u_time*u_flow*0.25-u_trail);
        float a = TAU*h1;
        float r = u_stem_width + 1.37*pow(u,1.40);
        r *= 0.91+0.09*sin(a*9.0+u*4.0);
        p = vec3(r*cos(a), -1.22+1.25*u+0.08*sin(a*7.0)*u, r*sin(a));
        p += 0.025*vec3(sin(fid),cos(fid*2.0),sin(fid*3.0));
        v_color = mix(u_pink,u_white,0.73);
        brightness = 0.24 + 0.12*u;
        size_factor *= 0.72;
    } else {
        // 花瓣外侧很少量的漂浮能量尘埃。
        int tier = h2 < 0.65 ? 0 : 1;
        int petal = int(hash(fid * 0.377)
                        * float(tier_count(tier)));
        float u = 0.76 + 0.24 * h0;
        float v = (h1 - 0.5) * 2.35;
        p = petal_surface(tier, petal, u, v);
        brightness = 0.040 + 0.070 * h2;
        v_color = mix(u_pink, u_violet, h2);
        size_factor *= 0.50;
    }

    p = flower_turn(p);
    brightness *= 0.90 + 0.10 * sin(fid * 1.37
                                    + u_time * (3.1 + 3.0 * h2));
    v_alpha = max(brightness, 0.0);
    vec4 eye = u_view * vec4(p, 1.0);
    gl_Position = u_projection * eye;
    gl_PointSize = clamp(u_point_size * u_size_scale * size_factor
                         * 9.2 / max(4.0, -eye.z), 1.0, 38.0);
}
"""

FLOW_FRAGMENT = """#version 330 core
in vec3 v_color;
in float v_alpha;
uniform float u_pass_alpha;
uniform float u_softness;
uniform float u_glow;
out vec4 color;
void main() {
    vec2 p = gl_PointCoord * 2.0 - 1.0;
    float r2 = dot(p, p);
    if (r2 > 1.0) discard;
    float a = min(v_alpha * exp(-u_softness * r2)
                  * u_pass_alpha * u_glow, 0.75);
    color = vec4(v_color, a);
}
"""

BOX_VERTEX = """#version 330 core
layout(location = 0) in vec3 a_pos;
uniform mat4 u_view, u_projection;
void main() { gl_Position = u_projection * u_view * vec4(a_pos, 1.0); }
"""

BOX_FRAGMENT = """#version 330 core
out vec4 color;
void main() { color = vec4(0.61, 0.60, 0.73, 0.022); }
"""

BACKDROP_VERTEX = """#version 330 core
out vec2 v_uv;
void main() {
    vec2 p = vec2((gl_VertexID == 1) ? 3.0 : -1.0,
                  (gl_VertexID == 2) ? 3.0 : -1.0);
    v_uv = p * 0.5 + 0.5;
    gl_Position = vec4(p, 0.0, 1.0);
}
"""

BACKDROP_FRAGMENT = """#version 330 core
in vec2 v_uv;
out vec4 color;
void main() {
    vec2 q = (v_uv - vec2(0.50, 0.57)) * vec2(1.75, 2.05);
    float a = 0.62 * exp(-dot(q, q) * 2.0);
    color = vec4(0.010, 0.009, 0.025, a);
}
"""

TONEMAP_FRAGMENT = """#version 330 core
uniform sampler2D u_scene;
uniform float u_exposure;
in vec2 v_uv;
out vec4 color;
void main() {
    vec4 scene = texture(u_scene, v_uv);
    float a = scene.a;
    vec3 rgb = scene.rgb / max(a, 0.0001) * u_exposure;
    // 按峰值压缩 HDR，防止加色把玫红和粉红截成纯白。
    float peak = max(rgb.r, max(rgb.g, rgb.b));
    rgb /= 1.0 + peak;
    rgb = pow(max(rgb, vec3(0.0)), vec3(0.65));
    color = vec4(rgb * a, a);
}
"""


INCOMING_VERTEX = """#version 330 core
uniform mat4 u_view, u_projection;
uniform float u_time, u_rotation, u_speed, u_size_scale, u_trail;
uniform int u_petals;
uniform vec3 u_pink, u_white, u_warm;
out vec3 v_color;
out float v_alpha;
""" + PETAL_COMMON + """
void main() {
    float id = float(gl_VertexID);
    float h = hash(id+1.3), h1 = hash(id+72.8), h2 = hash(id+135.7);
    int lane = gl_VertexID % 6;
    float side = lane % 2 == 0 ? -1.0 : 1.0;
    // 固定随机轨迹随时间推进，重生端渐隐，避免整片光点同时跳动。
    float age = fract(h + u_time*u_speed*(0.8+0.4*h2)-u_trail);
    int tier = lane >= 4 ? 1 : 0;
    int petal = int(hash(id+381.0)*float(tier_count(tier)));
    float dest_u = 0.65+0.30*h2;
    float dest_v = (h1-0.5)*1.8;
    vec3 dest = petal_surface(tier,petal,dest_u,dest_v);
    vec3 start, ctrl;
    if (lane < 2) {
        start = vec3(side*(3.1+0.5*h1),-0.5+1.9*h2,-0.2+h);
        ctrl = vec3(side*2.9,1.3+0.6*h2,0.7);
    } else if (lane < 4) {
        start = vec3(side*(1.3+1.5*h1),-2.6-0.25*h2,0.3+h);
        ctrl = vec3(side*2.9,-0.8,1.0);
    } else {
        start = vec3(side*(1.3+1.4*h1),2.8+0.3*h2,-0.4+h);
        ctrl = vec3(side*1.6,2.6,0.6);
    }
    float t = min(age/0.84,1.0);
    float q = 1.0-t;
    vec3 near_dest = mix(ctrl,dest,0.72)+vec3(0.0,0.22,0.25);
    vec3 p = q*q*q*start+3.0*q*q*t*ctrl+3.0*q*t*t*near_dest+t*t*t*dest;
    // 最后一段真正落到共享的花瓣曲面上，随瓣面流动后消退。
    if (age > 0.84) {
        p = petal_surface(tier,petal,min(0.995,dest_u+(age-0.84)*0.4),dest_v);
    }
    p += vec3(sin(id+u_time),cos(id*1.3+u_time),sin(id*2.1))
         * (0.035*(1.0-t)+0.007);
    p = flower_turn(p+vec3(0.0,0.008,0.015));
    v_color = mix(u_pink,mix(u_warm,u_white,0.8),h2*0.72);
    float pulse = 0.62+0.38*pow(0.5+0.5*sin(age*27.0-u_time*1.3+float(lane)),3.0);
    v_alpha = (0.05+0.26*t)*pulse*smoothstep(0.0,0.20,age)
              *(1.0-smoothstep(0.91,1.0,age));
    vec4 eye = u_view*vec4(p,1.0);
    gl_Position = u_projection*eye;
    gl_PointSize = clamp((1.1+0.9*h1)*u_size_scale*7.2/max(3.0,-eye.z),1.0,20.0);
}
"""

BUTTERFLY_VERTEX = """#version 330 core
uniform mat4 u_view, u_projection;
uniform float u_time, u_rotation, u_size;
uniform int u_petals;
out vec2 v_local;
flat out int v_part, v_butterfly;
""" + PETAL_COMMON + """
void main() {
    int butterfly = gl_VertexID/18;
    int part = (gl_VertexID%18)/6;
    int c = gl_VertexID%6;
    vec2 uv = vec2((c==1 || c==2 || c==4) ? 1.0 : 0.0,
                  (c==2 || c==4 || c==5) ? 1.0 : -1.0);
    float id = float(butterfly), t = u_time;
    vec3 p;
    float rest = 0.0;
    if (butterfly%3 == 0) {
        p = vec3(-1.1+0.85*sin(t*0.32+id),2.15+0.28*cos(t*0.43+id),0.7);
    } else if (butterfly%3 == 1) {
        p = vec3(2.15+0.32*sin(t*0.39+id),0.65+0.60*sin(t*0.29+id),0.9);
    } else {
        p = vec3(-1.95+0.35*sin(t*0.37+id),0.55+0.6*sin(t*0.32+id),1.2);
        rest = smoothstep(0.65,0.90,sin(t*0.22-0.7));
        vec3 perch = flower_turn(petal_surface(0,4,0.98,0.15))+vec3(0.0,0.10,0.18);
        p = mix(p,perch,rest);
    }
    p.y += (1.0-rest)*0.035*sin(t*3.2+id);
    // 翅膀绕身体转动，改变投影宽度与深度，而不是缩放整只蝴蝶。
    float flap = 0.15+(0.95-0.65*rest)*(0.5+0.5*sin(t*(7.0-4.0*rest)+id*2.3));
    float side = part==0 ? -1.0 : 1.0;
    vec3 local = part==2 ? vec3((uv.x*2.0-1.0)*0.18,uv.y,0.0)
                        : vec3(side*uv.x*cos(flap),uv.y,uv.x*sin(flap));
    float bank = 0.28*sin(t*0.8+id*2.0);
    local.xy = mat2(cos(bank),-sin(bank),sin(bank),cos(bank))*local.xy;
    local *= u_size*(0.9+0.10*sin(id+1.0));
    // 相机空间的翅面在换视角后仍可辨认；为两翼预留边距，避免被视口裁掉。
    vec4 eye = u_view*vec4(p,1.0);
    vec2 limit = max(vec2(0.1),vec2(-eye.z/u_projection[0][0],
                        -eye.z/u_projection[1][1])-vec2(u_size*1.5));
    eye.xy = clamp(eye.xy,-limit,limit);
    eye.xyz += local;
    gl_Position = u_projection*eye;
    v_local = uv;
    v_part = part;
    v_butterfly = butterfly;
}
"""

BUTTERFLY_FRAGMENT = """#version 330 core
in vec2 v_local;
flat in int v_part, v_butterfly;
out vec4 color;
void main() {
    vec2 p = v_local;
    if (v_part==2) {
        float x = (p.x*2.0-1.0)*0.18;
        float body = (1.0-smoothstep(0.022,0.045,abs(x)))
                     *(1.0-smoothstep(0.48,0.65,abs(p.y)));
        float antenna_x = 0.025+0.22*max(0.0,p.y-0.42);
        float antenna = (1.0-smoothstep(0.007,0.018,abs(abs(x)-antenna_x)))
                        *smoothstep(0.40,0.5,p.y)*(1.0-smoothstep(0.85,0.98,p.y));
        color = vec4(0.45,0.22,0.16,max(body,antenna)*0.95);
        return;
    }
    vec2 top = (p-vec2(0.53,0.30))/vec2(0.49,0.65);
    vec2 bottom = (p-vec2(0.36,-0.42))/vec2(0.33,0.43);
    float shape = min(dot(top,top),dot(bottom,bottom));
    float alpha = 1.0-smoothstep(0.87,1.0,shape);
    if (alpha<0.01) discard;
    vec3 tint = v_butterfly%3==0 ? vec3(1.0,0.58,0.69) :
                 (v_butterfly%3==1 ? vec3(1.0,0.88,0.68) : vec3(1.0,0.80,0.82));
    float veins = pow(abs(sin(atan(p.y,p.x)*9.0+p.x*3.0)),18.0);
    float edge = smoothstep(0.66,0.96,shape);
    vec3 wing = mix(tint,vec3(0.50,0.23,0.28),edge*0.45+veins*0.18);
    wing *= 0.72+0.28*p.x;
    color = vec4(wing,alpha*0.90);
}
"""

DECOR_VERTEX = """#version 330 core
uniform float u_time;
uniform vec2 u_resolution;
uniform vec4 u_reserved;
uniform int u_petals;
out vec2 v_local;
out float v_opacity;
flat out int v_kind;
float rand(float x) { return fract(sin(x*12.9898+78.233)*43758.5453); }
void main() {
    int id = gl_VertexID / 6;
    int c = gl_VertexID % 6;
    vec2 q = vec2((c==1 || c==2 || c==4) ? 1.0 : -1.0,
                  (c==2 || c==4 || c==5) ? 1.0 : -1.0);
    float f = float(id);
    float h = rand(f+3.0), h2 = rand(f+49.0);
    v_kind = id < u_petals ? 0 : 1;
    vec2 center;
    vec2 size;
    float angle;
    if (v_kind == 0) {
        // 三条留白带：两侧边缘和花束与文字间，避免花瓣遮住祝福语。
        float lane = rand(f+71.0);
        float x = lane < 0.38 ? 0.015+0.085*h :
                  (lane < 0.72 ? 0.49+0.07*h : 0.94+0.055*h);
        float progress = fract(h2 + u_time*(0.025+0.018*h));
        center = vec2(x+0.014*sin(u_time*0.6+f), 1.08-1.16*progress);
        size = vec2(7.0+7.0*h, 11.0+10.0*h);
        size.x *= 0.35+0.65*abs(cos(u_time*0.75+f));
        angle = f + u_time*(0.3+0.4*h);
        v_opacity = (0.28+0.35*h)*smoothstep(0.0,0.10,progress)
                    *(1.0-smoothstep(0.87,1.0,progress));
    } else {
        center = vec2(fract(h+0.018*sin(u_time*0.22+f)),
                      fract(h2+u_time*(0.005+0.005*h)));
        size = vec2(3.0+6.0*rand(f+29.0));
        angle = 0.0;
        float safe_text = 1.0-0.90*smoothstep(0.55,0.65,center.x)
                                *(1.0-smoothstep(0.91,0.97,center.x));
        v_opacity = safe_text*(0.15+0.32*pow(0.5+0.5*sin(u_time*1.2+f),3.0));
    }
    if (u_reserved.z > 0.0) {
        vec2 d = abs(center-u_reserved.xy-u_reserved.zw*0.5)-u_reserved.zw*0.5;
        v_opacity *= smoothstep(0.0,0.045,max(d.x,d.y));
    }
    vec2 offset = mat2(cos(angle),-sin(angle),sin(angle),cos(angle))*(q*size);
    gl_Position = vec4(center*2.0-1.0+offset/u_resolution*2.0,0.0,1.0);
    v_local = q;
}
"""

DECOR_FRAGMENT = """#version 330 core
in vec2 v_local;
in float v_opacity;
flat in int v_kind;
out vec4 color;
void main() {
    vec2 p = v_local;
    if (v_kind == 0) {
        float width = 0.72*sqrt(max(0.0,1.0-p.y*p.y))*(0.85+0.15*p.y);
        float a = (1.0-smoothstep(width-0.14,width,abs(p.x)))
                   *(1.0-smoothstep(0.87,1.0,abs(p.y)));
        vec3 pink = mix(vec3(0.70,0.19,0.34),vec3(1.0,0.70,0.75),
                        0.5+0.35*p.x+0.15*p.y);
        color = vec4(pink, a*v_opacity);
    } else {
        float r2 = dot(p,p);
        float a = exp(-r2*4.0)*0.45+exp(-r2*34.0)*0.55;
        color = vec4(1.0,0.80,0.48,a*v_opacity);
    }
}
"""

AMBIENT_FRAGMENT = """#version 330 core
in vec2 v_uv;
uniform vec2 u_center;
uniform vec2 u_extent;
uniform float u_strength, u_time;
uniform int u_panel;
out vec4 color;
void main() {
    if (u_panel == 1) {
        vec2 q = (v_uv-u_center)/max(u_extent,vec2(0.001));
        float a = 0.78*exp(-pow(q.x,4.0)-pow(q.y,4.0));
        color = vec4(0.015,0.010,0.020,a);
        return;
    }
    vec2 q = (v_uv-u_center)/vec2(0.20,0.032);
    float a = exp(-dot(q,q)*2.0)*u_strength*(0.92+0.08*sin(u_time*0.7));
    color = vec4(0.62,0.29,0.40,a);
}
"""

TEXT_VERTEX = """#version 330 core
uniform vec4 u_rect;
out vec2 v_uv;
void main() {
    int c = gl_VertexID;
    vec2 q = vec2((c==1 || c==2 || c==4) ? 1.0 : 0.0,
                  (c==2 || c==4 || c==5) ? 1.0 : 0.0);
    gl_Position = vec4((u_rect.xy+q*u_rect.zw)*2.0-1.0,0.0,1.0);
    v_uv = vec2(q.x,1.0-q.y);
}
"""

TEXT_FRAGMENT = """#version 330 core
uniform sampler2D u_text;
uniform float u_time;
in vec2 v_uv;
out vec4 color;
void main() {
    vec4 ink = texture(u_text,v_uv);
    float delay = 0.7+floor(v_uv.y*11.0)*0.42;
    color = vec4(ink.rgb,ink.a*smoothstep(delay,delay+1.4,u_time));
}
"""


def create_blessing_texture():
    """启动时将中文排版成一张纹理，之后每帧只在 GPU 上淡入显示。"""
    font_root = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")
    candidates = [TEXT_FONT_PATH] if TEXT_FONT_PATH else []
    candidates += [os.path.join(font_root, name) for name in
                   ("simkai.ttf", "simsun.ttc", "msyh.ttc", "msyh.ttf", "simhei.ttf")]
    font_path = next((p for p in candidates if p and os.path.isfile(p)), None)
    if not font_path:
        raise RuntimeError("找不到中文字体，请在 TEXT_FONT_PATH 填写中文 .ttf/.ttc 字体路径")
    print("祝福语字体:", font_path)
    sheet = Image.new("RGBA", (640, 720))
    draw = ImageDraw.Draw(sheet)
    regular = ImageFont.truetype(font_path, 32)
    title = ImageFont.truetype(font_path, 54)
    small = ImageFont.truetype(font_path, 25)
    draw.text((12, 16), "一 束 花 · 一 份 惦 念", font=small, fill=(199,157,139,255))
    # 名字过长时自动缩小；正文按字符宽度换行，不截掉用户后来修改的内容。
    while draw.textlength(TO_NAME, font=title) > 612 and title.size > 16:
        title = ImageFont.truetype(font_path, title.size-2)
    draw.text((12, 80), TO_NAME, font=title, fill=(255,222,222,255))
    draw.line((14, 162, 122, 162), fill=(190,132,119,220), width=2)

    def wrap_lines(font):
        wrapped = []
        for paragraph in BLESSING_LINES:
            for logical_line in str(paragraph).split("\n"):
                line = ""
                for char in logical_line:
                    if line and draw.textlength(line+char, font=font) > 608:
                        wrapped.append(line)
                        line = ""
                    line += char
                wrapped.append(line)
            wrapped.append(None)
        return wrapped

    lines = wrap_lines(regular)
    while len(lines)*(regular.size+7) > 370 and regular.size > 18:
        regular = ImageFont.truetype(font_path, regular.size-1)
        lines = wrap_lines(regular)
    y = 205
    for line in lines:
        if line is None:
            y += 12
        else:
            draw.text((12, y), line, font=regular, fill=(235,215,209,255))
            y += regular.size+16
    # 超长正文扩大纹理高度，显示时会等比缩小。
    if y+125 > sheet.height:
        expanded = Image.new("RGBA", (640, y+125))
        expanded.paste(sheet, (0,0))
        # 重新绘制正文，避免原画布之外的行丢失。
        sheet = expanded
        draw = ImageDraw.Draw(sheet)
        y = 205
        for line in lines:
            if line is None:
                y += 12
            else:
                draw.text((12,y), line, font=regular, fill=(235,215,209,255))
                y += regular.size+16
    if FROM_NAME:
        signature = "—— " + FROM_NAME
        while draw.textlength(signature, font=small) > 608 and small.size > 12:
            small = ImageFont.truetype(font_path, small.size-1)
        draw.text((12,y+26), signature, font=small, fill=(206,168,156,255))
    if BLESSING_DATE:
        draw.text((12,y+72), BLESSING_DATE, font=small, fill=(175,143,135,255))
    texture = glGenTextures(1)
    glBindTexture(GL_TEXTURE_2D, texture)
    glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,sheet.width,sheet.height,0,
                 GL_RGBA,GL_UNSIGNED_BYTE,sheet.tobytes())
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR)
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR)
    return texture, sheet.height / sheet.width


def perspective(aspect: float) -> tuple[float, ...]:
    f = 1.0 / math.tan(math.radians(47.0) * 0.5)
    n, far = 0.1, 50.0
    return (f / aspect, 0, 0, 0, 0, f, 0, 0,
            0, 0, (far + n) / (n - far), -1,
            0, 0, 2 * far * n / (n - far), 0)


def view_matrix(yaw: float, pitch: float, distance: float) -> tuple[float, ...]:
    eye = (distance * math.cos(pitch) * math.sin(yaw),
           distance * math.sin(pitch),
           distance * math.cos(pitch) * math.cos(yaw))
    forward = tuple(-x / distance for x in eye)
    length = math.hypot(forward[0], forward[2])
    right = (-forward[2] / length, 0.0, forward[0] / length)
    up = (-right[2] * forward[1],
          right[2] * forward[0] - right[0] * forward[2],
          right[0] * forward[1])
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    return (right[0], up[0], -forward[0], 0,
            right[1], up[1], -forward[1], 0,
            right[2], up[2], -forward[2], 0,
            -dot(right, eye), -dot(up, eye), dot(forward, eye), 1)


def matrix_uniform(program: int, name: str, values: tuple[float, ...]) -> None:
    glUniformMatrix4fv(glGetUniformLocation(program, name), 1, GL_FALSE,
                       (ctypes.c_float * 16)(*values))


def make_box():
    x, top, bottom, z = 3.35, 2.62, -1.95, 3.10
    c = [(-x, bottom, -z), (x, bottom, -z), (x, top, -z), (-x, top, -z),
         (-x, bottom, z), (x, bottom, z), (x, top, z), (-x, top, z)]
    edges = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6),
             (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
    flat = [n for a, b in edges for vertex in (c[a], c[b]) for n in vertex]
    return (ctypes.c_float * len(flat))(*flat), len(edges) * 2


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def foreground_client_rect() -> tuple[int, int, int, int] | None:
    """读取启动脚本前处于前台的 PyCharm 客户区，不修改 IDE。"""
    if os.name != "nt":
        return None
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    user32.GetClientRect.argtypes = (ctypes.c_void_p, ctypes.POINTER(RECT))
    user32.ClientToScreen.argtypes = (ctypes.c_void_p, ctypes.POINTER(POINT))
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    rect = RECT()
    point = POINT(0, 0)
    if not user32.GetClientRect(ctypes.c_void_p(hwnd), ctypes.byref(rect)):
        return None
    if not user32.ClientToScreen(ctypes.c_void_p(hwnd), ctypes.byref(point)):
        return None
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width < 700 or height < 500:
        return None
    return point.x, point.y, width, height


def set_dpi_awareness() -> None:
    """让 Win32 窗口位置和 GLFW 像素尺寸采用一致的屏幕坐标。"""
    if os.name != "nt":
        return
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except AttributeError:
        user32.SetProcessDPIAware()


def main() -> None:
    parser = argparse.ArgumentParser(description="透明覆盖在代码编辑区的 GPU 粒子花")
    parser.add_argument("--windowed", action="store_true",
                        help="用普通窗口预览，方便排查透明窗口兼容性")
    parser.add_argument("--capture", metavar="PNG", help="隐藏窗口离屏绘制一帧并保存 PNG（检查用，需 Pillow）")
    parser.add_argument("--capture-time", type=float, default=2.0)
    parser.add_argument("--capture-frames", type=int, default=1,
                        help="隐藏窗口连续渲染指定帧数，保存最后一帧")
    parser.add_argument("--shape-only", action="store_true", help="只检查实体花型")
    args = parser.parse_args()
    if args.capture:
        args.windowed = True
    if PARTICLE_COUNT < 1000 or PETAL_COUNT < 5:
        raise ValueError("PARTICLE_COUNT 至少 1000，PETAL_COUNT 至少 5")
    if min(STEM_LENGTH, STEM_WIDTH, BUNDLE_SPREAD) <= 0 or BUNDLE_STRANDS < 3:
        raise ValueError("花茎尺寸必须大于 0，BUNDLE_STRANDS 至少 3")
    if not args.windowed and os.name != "nt":
        raise SystemExit("透明代码覆盖层需要 Windows；其他系统可用 --windowed")

    # 先记住 PyCharm 的位置，创建覆盖层后它就不再是前台窗口。
    set_dpi_awareness()
    target = foreground_client_rect() if not args.windowed else None
    if not glfw.init():
        raise RuntimeError("GLFW 初始化失败，请检查显卡驱动和桌面环境")
    window = None
    programs = []
    vaos = []
    buffers = []
    scene_fbo = scene_texture = scene_depth = 0
    text_texture = 0
    try:
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        glfw.window_hint(glfw.ALPHA_BITS, 8)
        glfw.window_hint(glfw.DEPTH_BITS, 24)
        glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        if args.windowed:
            width, height = WINDOW_WIDTH, WINDOW_HEIGHT
        else:
            glfw.window_hint(glfw.DECORATED, glfw.FALSE)
            glfw.window_hint(glfw.FLOATING, glfw.TRUE)
            glfw.window_hint(glfw.TRANSPARENT_FRAMEBUFFER, glfw.TRUE)
            if target is None:
                monitor = glfw.get_primary_monitor()
                target = glfw.get_monitor_workarea(monitor)
            _, _, width, height = target
        window = glfw.create_window(width, height, "离子光束花", None, None)
        if not window:
            raise RuntimeError("无法创建 OpenGL 3.3 窗口；请更新显卡驱动")
        if not args.windowed:
            if not glfw.get_window_attrib(window, glfw.TRANSPARENT_FRAMEBUFFER):
                raise RuntimeError("当前桌面/驱动不支持透明 OpenGL 帧缓冲；可用 --windowed 排查")
            glfw.set_window_pos(window, target[0], target[1])
        glfw.make_context_current(window)
        glfw.swap_interval(1)
        if not args.capture:
            glfw.show_window(window)

        renderer = glGetString(GL_RENDERER).decode(errors="replace")
        print("OpenGL:", glGetString(GL_VERSION).decode(errors="replace"))
        print("渲染器:", renderer)
        print("厂商:", glGetString(GL_VENDOR).decode(errors="replace"))
        if any(x in renderer.lower() for x in
               ("llvmpipe", "softpipe", "swiftshader", "gdi generic")):
            print("当前看起来在使用软件渲染；请检查 Windows 图形设置。")

        petal_program = compileProgram(
            compileShader(PETAL_VERTEX, GL_VERTEX_SHADER),
            compileShader(PETAL_FRAGMENT, GL_FRAGMENT_SHADER))
        flow = compileProgram(compileShader(FLOW_VERTEX, GL_VERTEX_SHADER),
                              compileShader(FLOW_FRAGMENT, GL_FRAGMENT_SHADER))
        box = compileProgram(compileShader(BOX_VERTEX, GL_VERTEX_SHADER),
                             compileShader(BOX_FRAGMENT, GL_FRAGMENT_SHADER))
        backdrop = compileProgram(compileShader(BACKDROP_VERTEX, GL_VERTEX_SHADER),
                                  compileShader(BACKDROP_FRAGMENT, GL_FRAGMENT_SHADER))
        tonemap = compileProgram(compileShader(BACKDROP_VERTEX, GL_VERTEX_SHADER),
                                 compileShader(TONEMAP_FRAGMENT, GL_FRAGMENT_SHADER))
        programs.extend((petal_program, flow, box, backdrop, tonemap))
        decor = compileProgram(compileShader(DECOR_VERTEX, GL_VERTEX_SHADER),
                               compileShader(DECOR_FRAGMENT, GL_FRAGMENT_SHADER))
        ambient = compileProgram(compileShader(BACKDROP_VERTEX, GL_VERTEX_SHADER),
                                 compileShader(AMBIENT_FRAGMENT, GL_FRAGMENT_SHADER))
        lettering = compileProgram(compileShader(TEXT_VERTEX, GL_VERTEX_SHADER),
                                   compileShader(TEXT_FRAGMENT, GL_FRAGMENT_SHADER))
        programs.extend((decor, ambient, lettering))
        incoming = compileProgram(compileShader(INCOMING_VERTEX, GL_VERTEX_SHADER),
                                  compileShader(FLOW_FRAGMENT, GL_FRAGMENT_SHADER))
        butterfly = compileProgram(compileShader(BUTTERFLY_VERTEX, GL_VERTEX_SHADER),
                                   compileShader(BUTTERFLY_FRAGMENT, GL_FRAGMENT_SHADER))
        programs.extend((incoming, butterfly))
        text_texture, text_aspect = create_blessing_texture()
        scene_fbo = glGenFramebuffers(1)
        scene_texture = glGenTextures(1)
        scene_depth = glGenRenderbuffers(1)
        scene_size = (0, 0)

        petal_vao = glGenVertexArrays(1)
        flow_vao = glGenVertexArrays(1)
        box_vao = glGenVertexArrays(1)
        backdrop_vao = glGenVertexArrays(1)
        vaos.extend((petal_vao, flow_vao, box_vao, backdrop_vao))
        box_vbo = glGenBuffers(1)
        buffers.append(box_vbo)
        vertices, line_count = make_box()
        glBindVertexArray(box_vao)
        glBindBuffer(GL_ARRAY_BUFFER, box_vbo)
        glBufferData(GL_ARRAY_BUFFER, ctypes.sizeof(vertices), vertices,
                     GL_STATIC_DRAW)
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, 0,
                              ctypes.c_void_p(0))
        glBindVertexArray(0)

        glEnable(GL_BLEND)
        glEnable(GL_PROGRAM_POINT_SIZE)
        yaw, pitch, distance = 0.02, CAMERA_PITCH, CAMERA_DISTANCE
        paused = False
        show_backdrop = CODE_BACKDROP
        show_particles = not args.shape_only
        show_text = SHOW_BLESSING
        show_decor = True
        last_t = last_d = False
        last_space = last_b = last_p = False
        last_mouse = None
        last_time = glfw.get_time()
        time_value = 0.0
        scroll_delta = [0.0]

        def on_scroll(_window, _x, y):
            scroll_delta[0] += y

        glfw.set_scroll_callback(window, on_scroll)
        frame_index = 0
        render_start = time.perf_counter()
        while not glfw.window_should_close(window):
            now = glfw.get_time()
            dt = min(now - last_time, 0.05)
            last_time = now
            glfw.poll_events()
            if glfw.get_key(window, glfw.KEY_ESCAPE) == glfw.PRESS:
                break
            space = glfw.get_key(window, glfw.KEY_SPACE) == glfw.PRESS
            if space and not last_space:
                paused = not paused
            last_space = space
            b_key = glfw.get_key(window, glfw.KEY_B) == glfw.PRESS
            if b_key and not last_b:
                show_backdrop = not show_backdrop
            last_b = b_key
            p_key = glfw.get_key(window, glfw.KEY_P) == glfw.PRESS
            if p_key and not last_p:
                show_particles = not show_particles
            last_p = p_key
            t_key = glfw.get_key(window, glfw.KEY_T) == glfw.PRESS
            if t_key and not last_t:
                show_text = not show_text
            last_t = t_key
            d_key = glfw.get_key(window, glfw.KEY_D) == glfw.PRESS
            if d_key and not last_d:
                show_decor = not show_decor
            last_d = d_key
            if not paused:
                time_value += dt
            if args.capture:
                time_value = args.capture_time + frame_index / 60.0
            yaw += (int(glfw.get_key(window, glfw.KEY_RIGHT) == glfw.PRESS)
                    - int(glfw.get_key(window, glfw.KEY_LEFT) == glfw.PRESS)) * dt * 0.8
            pitch += (int(glfw.get_key(window, glfw.KEY_UP) == glfw.PRESS)
                      - int(glfw.get_key(window, glfw.KEY_DOWN) == glfw.PRESS)) * dt * 0.8
            mouse = glfw.get_cursor_pos(window)
            if glfw.get_mouse_button(window, glfw.MOUSE_BUTTON_LEFT) == glfw.PRESS:
                if last_mouse is not None:
                    yaw += (mouse[0] - last_mouse[0]) * 0.005
                    pitch -= (mouse[1] - last_mouse[1]) * 0.005
                last_mouse = mouse
            else:
                last_mouse = None
            pitch = max(-1.15, min(1.15, pitch))
            distance = max(5.4, min(17.0, distance - scroll_delta[0] * 0.55))
            scroll_delta[0] = 0.0

            fb_w, fb_h = glfw.get_framebuffer_size(window)
            if fb_w <= 0 or fb_h <= 0:
                continue
            glBindFramebuffer(GL_FRAMEBUFFER, scene_fbo)
            if scene_size != (fb_w, fb_h):
                glBindTexture(GL_TEXTURE_2D, scene_texture)
                glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA16F, fb_w, fb_h, 0,
                             GL_RGBA, GL_FLOAT, None)
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
                glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
                                       GL_TEXTURE_2D, scene_texture, 0)
                glBindRenderbuffer(GL_RENDERBUFFER, scene_depth)
                glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, fb_w, fb_h)
                glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT,
                                           GL_RENDERBUFFER, scene_depth)
                if glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE:
                    raise RuntimeError("无法创建 HDR 帧缓冲")
                scene_size = (fb_w, fb_h)
            if args.windowed:
                vx, vy, vw, vh = 0, 0, fb_w, fb_h
            else:
                left, bottom, part_w, part_h = EDITOR_VIEWPORT
                vx, vy = int(fb_w * left), int(fb_h * bottom)
                vw, vh = int(fb_w * part_w), int(fb_h * part_h)
            glViewport(0, 0, fb_w, fb_h)
            if args.windowed:
                glClearColor(0.0003, 0.00035, 0.0007, 1.0)
            else:
                glClearColor(0.0, 0.0, 0.0, 0.0)
            glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
            # 横向窗口左花右字，窄窗口上花下字；隐藏祝福语时花束回到中央。
            portrait = vw/max(vh,1) < 1.15
            if not show_text:
                flower_rect = (vx,vy,vw,vh)
            elif portrait:
                flower_rect = (vx,vy+int(vh*0.40),vw,int(vh*0.60))
            else:
                flower_rect = (vx,vy,int(vw*0.65),vh)
            fx,fy,fw,fh = flower_rect
            glViewport(fx,fy,fw,fh)
            # 前景实体花瓣采用正常透明合成；粒子光效稍后使用加色。
            glBlendFuncSeparate(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA,
                                GL_ONE, GL_ONE_MINUS_SRC_ALPHA)

            if show_backdrop and not args.windowed:
                glUseProgram(backdrop)
                glBindVertexArray(backdrop_vao)
                glDrawArrays(GL_TRIANGLES, 0, 3)

            # 较窄的横向布局稍微后退，避免放大后切掉两侧花瓣。
            draw_distance = distance*max(1.0,0.90/(max(fw,1)/max(fh,1)))
            view = view_matrix(yaw, pitch, draw_distance)
            proj = perspective(max(fw, 1) / max(fh, 1))
            glUseProgram(box)
            matrix_uniform(box, "u_view", view)
            matrix_uniform(box, "u_projection", proj)
            glBindVertexArray(box_vao)
            glDrawArrays(GL_LINES, 0, line_count)

            # 真正的三维花瓣曲面。深度测试让前后交叠不依赖绘制顺序。
            glEnable(GL_DEPTH_TEST)
            glUseProgram(petal_program)
            matrix_uniform(petal_program, "u_view", view)
            matrix_uniform(petal_program, "u_projection", proj)
            glUniform1f(glGetUniformLocation(petal_program, "u_time"),
                        time_value)
            glUniform1f(glGetUniformLocation(petal_program, "u_rotation"),
                        ROTATION_SPEED)
            glUniform1i(glGetUniformLocation(petal_program, "u_petals"),
                        PETAL_COUNT)
            glUniform1f(glGetUniformLocation(petal_program, "u_detail"), PETAL_DETAIL)
            glUniform1i(glGetUniformLocation(petal_program, "u_shape_only"),
                        int(not show_particles))
            for name, rgb in (("u_pink", PINK), ("u_magenta", MAGENTA),
                              ("u_white", WHITE), ("u_warm", WARM)):
                glUniform3f(glGetUniformLocation(petal_program, name), *rgb)
            glBindVertexArray(petal_vao)
            for tier, count in enumerate((PETAL_COUNT + 2, PETAL_COUNT,
                                          max(5, PETAL_COUNT - 1),
                                          max(4, PETAL_COUNT - 3),
                                          max(4, PETAL_COUNT - 5), 15)):
                glUniform1i(glGetUniformLocation(petal_program, "u_tier"),
                            tier)
                for petal in range(count):
                    glUniform1i(glGetUniformLocation(petal_program,
                                                      "u_petal"), petal)
                    glDrawArrays(GL_TRIANGLES, 0, 64 * 40 * 6)
            # 粒子读取花瓣的深度但不写入，避免后侧光点透穿整朵花。
            glDepthMask(GL_FALSE)
            glBlendFuncSeparate(GL_SRC_ALPHA, GL_ONE, GL_ONE,
                                GL_ONE_MINUS_SRC_ALPHA)

            glUseProgram(flow)
            matrix_uniform(flow, "u_view", view)
            matrix_uniform(flow, "u_projection", proj)
            for name, value in (("u_time", time_value), ("u_flow", FLOW_SPEED),
                                ("u_rotation", ROTATION_SPEED),
                                ("u_point_size", POINT_SIZE),
                                ("u_stem_length", STEM_LENGTH),
                                ("u_stem_width", STEM_WIDTH),
                                ("u_bundle_spread", BUNDLE_SPREAD),
                                ("u_glow", GLOW_STRENGTH)):
                glUniform1f(glGetUniformLocation(flow, name), value)
            glUniform1i(glGetUniformLocation(flow, "u_count"), PARTICLE_COUNT)
            glUniform1i(glGetUniformLocation(flow, "u_bundle_strands"), BUNDLE_STRANDS)
            glUniform1i(glGetUniformLocation(flow, "u_petals"), PETAL_COUNT)
            for name, rgb in (("u_pink", PINK), ("u_magenta", MAGENTA),
                              ("u_white", WHITE), ("u_violet", VIOLET),
                              ("u_warm", WARM)):
                glUniform3f(glGetUniformLocation(flow, name), *rgb)
            glBindVertexArray(flow_vao)
            for size, opacity, softness, trail in (
                (4.2, 0.095, 2.8, 0.000),
                (1.6, 0.12, 3.1, 0.012),
                (1.25, 0.16, 4.0, 0.005),
                (1.0, 0.88, 4.5, 0.000),
            ):
                glUniform1f(glGetUniformLocation(flow, "u_size_scale"), size)
                glUniform1f(glGetUniformLocation(flow, "u_pass_alpha"), opacity)
                glUniform1f(glGetUniformLocation(flow, "u_softness"), softness)
                glUniform1f(glGetUniformLocation(flow, "u_trail"), trail)
                glDrawArrays(GL_POINTS, 0,
                             PARTICLE_COUNT if show_particles else 0)
            if show_decor and show_particles and INCOMING_PARTICLES > 0:
                glUseProgram(incoming)
                matrix_uniform(incoming,"u_view",view)
                matrix_uniform(incoming,"u_projection",proj)
                for name,value in (("u_time",time_value),("u_rotation",ROTATION_SPEED),
                                   ("u_speed",INCOMING_SPEED),("u_glow",GLOW_STRENGTH)):
                    glUniform1f(glGetUniformLocation(incoming,name),value)
                glUniform1i(glGetUniformLocation(incoming,"u_petals"),PETAL_COUNT)
                for name,rgb in (("u_pink",PINK),("u_white",WHITE),("u_warm",WARM)):
                    glUniform3f(glGetUniformLocation(incoming,name),*rgb)
                for size,opacity,trail in ((3.6,0.09,0.0),(1.4,0.26,0.008),(1.0,0.85,0.0)):
                    glUniform1f(glGetUniformLocation(incoming,"u_size_scale"),size)
                    glUniform1f(glGetUniformLocation(incoming,"u_pass_alpha"),opacity)
                    glUniform1f(glGetUniformLocation(incoming,"u_softness"),3.5)
                    glUniform1f(glGetUniformLocation(incoming,"u_trail"),trail)
                    glDrawArrays(GL_POINTS,0,INCOMING_PARTICLES)
            if show_decor and BUTTERFLY_COUNT > 0:
                glBlendFuncSeparate(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA,
                                    GL_ONE,GL_ONE_MINUS_SRC_ALPHA)
                glUseProgram(butterfly)
                matrix_uniform(butterfly,"u_view",view)
                matrix_uniform(butterfly,"u_projection",proj)
                for name,value in (("u_time",time_value),("u_rotation",ROTATION_SPEED),
                                   ("u_size",BUTTERFLY_SIZE)):
                    glUniform1f(glGetUniformLocation(butterfly,name),value)
                glUniform1i(glGetUniformLocation(butterfly,"u_petals"),PETAL_COUNT)
                glDrawArrays(GL_TRIANGLES,0,max(0,BUTTERFLY_COUNT)*18)
            glDepthMask(GL_TRUE)
            glDisable(GL_DEPTH_TEST)
            glBindFramebuffer(GL_FRAMEBUFFER, 0)
            glViewport(0, 0, fb_w, fb_h)
            glDisable(GL_BLEND)
            glUseProgram(tonemap)
            glActiveTexture(GL_TEXTURE0)
            glBindTexture(GL_TEXTURE_2D, scene_texture)
            glUniform1i(glGetUniformLocation(tonemap, "u_scene"), 0)
            glUniform1f(glGetUniformLocation(tonemap, "u_exposure"), EXPOSURE)
            glBindVertexArray(backdrop_vao)
            glDrawArrays(GL_TRIANGLES, 0, 3)
            glEnable(GL_BLEND)
            # 氛围与文字在色调映射之后合成，文字颜色不随花束曝光改变。
            glViewport(vx,vy,vw,vh)
            glBlendFuncSeparate(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA,
                                GL_ONE,GL_ONE_MINUS_SRC_ALPHA)
            glUseProgram(ambient)
            glUniform1f(glGetUniformLocation(ambient,"u_time"),time_value)
            glUniform1f(glGetUniformLocation(ambient,"u_strength"),AMBIENT_GLOW)
            glUniform1i(glGetUniformLocation(ambient,"u_panel"),0)
            glow_x = (fx-vx+fw*0.5)/max(vw,1)
            glow_y = (fy-vy+fh*0.13)/max(vh,1)
            glUniform2f(glGetUniformLocation(ambient,"u_center"),glow_x,glow_y)
            glDrawArrays(GL_TRIANGLES,0,3)
            if show_text:
                if portrait:
                    th = 0.36
                    tw = min(0.88, th*vh/(text_aspect*max(vw,1)))
                    text_rect = (0.5-tw/2,0.025,tw,th)
                else:
                    tw = 0.29
                    th = tw*vw*text_aspect/max(vh,1)
                    if th > 0.82:
                        tw *= 0.82/th
                        th = 0.82
                    text_rect = (0.69,0.52-th/2,tw,th)
                if show_backdrop:
                    glUniform1i(glGetUniformLocation(ambient,"u_panel"),1)
                    glUniform2f(glGetUniformLocation(ambient,"u_center"),
                                text_rect[0]+text_rect[2]/2,
                                text_rect[1]+text_rect[3]/2)
                    glUniform2f(glGetUniformLocation(ambient,"u_extent"),
                                text_rect[2]*0.65,text_rect[3]*0.65)
                    glDrawArrays(GL_TRIANGLES,0,3)
            if show_decor:
                glUseProgram(decor)
                glUniform1f(glGetUniformLocation(decor,"u_time"),time_value)
                glUniform2f(glGetUniformLocation(decor,"u_resolution"),vw,vh)
                glUniform1i(glGetUniformLocation(decor,"u_petals"),max(0,FALLING_PETALS))
                glUniform4f(glGetUniformLocation(decor,"u_reserved"),
                            *(text_rect if show_text else (0.0,0.0,0.0,0.0)))
                glDrawArrays(GL_TRIANGLES,0,6*(max(0,FALLING_PETALS)+max(0,FIREFLY_COUNT)))
            if show_text:
                glUseProgram(lettering)
                glBindTexture(GL_TEXTURE_2D,text_texture)
                glUniform1i(glGetUniformLocation(lettering,"u_text"),0)
                glUniform1f(glGetUniformLocation(lettering,"u_time"),time_value)
                glUniform4f(glGetUniformLocation(lettering,"u_rect"),*text_rect)
                glDrawArrays(GL_TRIANGLES,0,6)
            frame_index += 1
            if args.capture and frame_index >= max(1, args.capture_frames):
                from OpenGL.GL import glReadPixels
                pixels = glReadPixels(0, 0, fb_w, fb_h, GL_RGBA, GL_UNSIGNED_BYTE)
                Image.frombytes("RGBA", (fb_w, fb_h), pixels).transpose(
                    Image.Transpose.FLIP_TOP_BOTTOM).save(args.capture)
                print("已保存实际 OpenGL 帧:", args.capture)
                print("渲染帧数:", frame_index, "耗时:",
                      round(time.perf_counter()-render_start, 3), "秒（含读取和保存）")
                break
            glfw.swap_buffers(window)
            # swap_interval 通常限制帧率；某些驱动忽略它时也不让循环空转。
            if FPS_LIMIT > 0 and not args.capture:
                remaining = 1.0 / FPS_LIMIT - (glfw.get_time() - now)
                if remaining > 0:
                    time.sleep(remaining)
    finally:
        if window:
            glfw.make_context_current(window)
            if text_texture:
                glDeleteTextures(1,[text_texture])
            if scene_fbo:
                glDeleteFramebuffers(1, [scene_fbo])
                glDeleteTextures(1, [scene_texture])
                glDeleteRenderbuffers(1, [scene_depth])
            for value in buffers:
                glDeleteBuffers(1, [value])
            for value in vaos:
                glDeleteVertexArrays(1, [value])
            for value in programs:
                glDeleteProgram(value)
            glfw.destroy_window(window)
        glfw.terminate()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"运行失败：{error}", file=sys.stderr)
        raise
