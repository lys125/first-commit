import glfw, moderngl, numpy as np
NC, PP, NS, NPN, NPS, NPG, NM, ND, NCC = 5, 6, 8, 15000, 400, 6000, 10000, 10000, 2400
CR, CH, CT, CRo = 1.5, 0.9, np.radians(50), np.radians(12)
PL, PW, PB, PTE, PT0, PT1, PC = 1.5, 0.1, 0.06, 0.7, 0.7, -2.45, 2.5
GT, FOV, CD, CE, W, H = 8., 70., 10., 35, 1280, 800
BR = np.array([200,0,0], np.float32) / 255
GR = np.array([55,120,45], np.float32) / 255
COL = np.array([
    BR*[.30,.006,.006], BR*[.45,.35,.40], BR*[.85,.04,.04], BR*[1.4,0,1.3],
    BR*[.14,.004,.003], GR*[.22,.47,.18], BR*[1.5,1.3,1.35], GR*[.22,.47,.18],
], np.float32)
PSZ = np.array([.05,.045,.045,.052,.15,.04,.06,.02], np.float32)
PBR = np.array([.5,.65,.55,1.6,5.,.35,1.6,.45], np.float32)
FAN, LS, OR = np.radians(55), 1.2, .22
OE, UE, WZS = (.6,1.), (3.,6.5), (1.,2.2)
HC = np.array([0.,0.,.45], np.float32)
hr0, hr1, hri, hz0 = .03, .08, .18, .45
CP = np.array([[0,0,.5],[.08,.05,-1.4],[.25,.08,-3.1],
               [.48,.07,-4.8],[.66,-.04,-6.3],[.76,-.18,-7.9]])
SRAD, SJIT, DFR, DBS = .2, .012, .3, .04
DLF, DSZ = (3.,7.), (.5,1.5)
rng = np.random.default_rng()
Z = lambda n: np.zeros(n, np.float32)
cat = lambda *ps: np.concatenate(ps).astype(np.float32)
def petal(npn):
    n = 400; u = np.linspace(0, 1, n)
    th = PT0 + (PT1 - PT0) * u**2.2 - PC * np.clip((u - .75) / .25, 0, 1)**2
    ds = PL / (n - 1)
    x = np.concatenate([[0], np.cumsum(.5 * (np.cos(th[1:]) + np.cos(th[:-1])) * ds)])
    z = np.concatenate([[0], np.cumsum(.5 * (np.sin(th[1:]) + np.sin(th[:-1])) * ds)])
    uu = rng.uniform(0, 1, npn)
    xi, zi = np.interp(uu, u, x), np.interp(uu, u, z)
    sh = (uu**.3 + PB * (1 - uu)) * (1 - uu)**PTE
    sh /= sh.max()
    v = rng.uniform(-1, 1, npn)
    wv = 1 + .12 * np.sin(np.pi * v * 5) * np.sin(np.pi * uu)
    return xi, PW*sh*v*wv, zi + .18*v**2*PW*sh, np.abs(v), uu.astype(np.float32)
lx, ly, lz, le, lt, lc = [], [], [], [], [], []
sx, sy, sz, sp, sr, sc = [], [], [], [], [], []
hx, hy, hz, he, EP = [], [], [], [], []
for c in range(NC):
    ca = c*2*np.pi/NC + .2
    cc = np.array([CR*np.cos(ca), CR*np.sin(ca), CH])
    lz_ = np.array([np.sin(CT)*np.cos(ca), np.sin(CT)*np.sin(ca), np.cos(CT)])
    lx_ = np.array([-np.sin(ca), np.cos(ca), 0.])
    ly_ = np.cross(lz_, lx_); ly_ /= np.linalg.norm(ly_)
    R = np.column_stack([np.cross(ly_, lz_), ly_, lz_])
    for p in range(PP):
        pang = p*2*np.pi/PP + c*CRo
        px, py, pz, pe, pt = petal(NPN)
        c_, s_ = np.cos(pang), np.sin(pang)
        w = R @ np.stack([px*c_ - py*s_, px*s_ + py*c_, pz])
        lx.append(w[0]+cc[0]); ly.append(w[1]+cc[1]); lz.append(w[2]+cc[2])
        le.append(pe); lt.append(pt); lc.append(np.tile(cc, (len(px), 1)))
    for s in range(NS):
        phi = (s/(NS-1) - .5) * 2*FAN
        dx, dy = np.cos(ca+phi), np.sin(ca+phi)
        t = np.linspace(0, 1, NPS)
        out = t ** rng.uniform(*OE); up = t ** rng.uniform(*UE)
        wz = rng.uniform(*WZS)
        or_ = OR * np.sqrt(rng.uniform()) * out
        oa = rng.uniform(0, 2*np.pi)
        a = cc[0] + 2.2*LS*out*dx + or_*np.cos(oa)
        b = cc[1] + 2.2*LS*out*dy + or_*np.sin(oa)
        d = cc[2] + LS*up*wz
        sx.append(a); sy.append(b); sz.append(d)
        sp.append(t); sr.append(.55 + .45*t)
        sc.append(np.tile(cc, (NPS, 1)))
        EP.append([a[-1], b[-1], d[-1]])
    tg = rng.uniform(0, 1, NPG)
    rt = hri + (CR-hri)*(1.5*tg - .5*tg**2)
    zt = hz0 + (cc[2]-hz0)*tg**1.6
    tx = (CR-hri)*(1.5-tg)*np.cos(ca); ty = (CR-hri)*(1.5-tg)*np.sin(ca)
    tz = 1.6*(cc[2]-hz0)*tg**.6
    tl = np.sqrt(tx**2 + ty**2 + tz**2) + 1e-9
    tx, ty, tz = tx/tl, ty/tl, tz/tl
    nx, ny = ty, -tx; nl = np.sqrt(nx**2 + ny**2) + 1e-9; nx, ny = nx/nl, ny/nl
    mx, my, mz = tz*tx, tz*ty, -(tx**2 + ty**2)
    ml = np.sqrt(mx**2 + my**2 + mz**2) + 1e-9; mx, my, mz = mx/ml, my/ml, mz/ml
    RR = hr0 + (hr1-hr0)*tg
    rho = RR * np.sqrt(rng.uniform(0, 1, NPG))
    th = rng.uniform(0, 2*np.pi, NPG)
    he.append(np.clip(rho/(RR+1e-9), 0, 1).astype(np.float32))
    hx.append(rt*np.cos(ca) + rho*(np.cos(th)*nx + np.sin(th)*mx))
    hy.append(rt*np.sin(ca) + rho*(np.cos(th)*ny + np.sin(th)*my))
    hz.append(zt + rho*np.sin(th)*mz)
lx, ly, lz, le, lt, lc = [cat(*x) for x in (lx,ly,lz,le,lt,lc)]
sx, sy, sz, sp, sr, sc = [cat(*x) for x in (sx,sy,sz,sp,sr,sc)]
hx, hy, hz, he = [cat(*x) for x in (hx,hy,hz,he)]
AP = np.array(EP, np.float32)
ts = rng.uniform(0, 1, NM); ta = np.linspace(0, 1, 6)
bx, by, bz = (np.interp(ts, ta, CP[:, i]) for i in range(3))
ag = rng.uniform(0, 2*np.pi, NM)
rr = SRAD * rng.uniform(0, 1, NM)**.1
MR = np.clip(rr/SRAD, 0, 1).astype(np.float32)
MX, MY, MZ = bx + rr*np.cos(ag), by + rr*np.sin(ag), bz + rng.normal(0, SJIT, NM)
ns = 1400
rc = np.concatenate([np.full(ns, .24, np.float32),
                     .24 * np.cbrt(rng.uniform(0, 1, NCC-ns))]).astype(np.float32)
thc = np.arccos(2*rng.uniform(0, 1, NCC) - 1)
phc = rng.uniform(0, 2*np.pi, NCC)
CX = (rc*np.sin(thc)*np.cos(phc)).astype(np.float32)
CY = (rc*np.sin(thc)*np.sin(phc)).astype(np.float32)
CZ = (HC[2] + rc*np.cos(thc)).astype(np.float32)
nL, nS, nC, nMx, nH = len(lx), len(sx), len(CX), len(MX), len(hx)
PX = cat(lx, sx, CX, MX, hx)
PY = cat(ly, sy, CY, MY, hy)
PZ = cat(lz, sz, CZ, MZ, hz)
CL = np.vstack([lc, sc, np.zeros((nC+nMx+nH, 3), np.float32)]).astype(np.float32)
E = cat(le, Z(nS+nC+nMx), he)
T = cat(lt, sp, Z(nC+nMx+nH))
K = np.repeat([0,2,4,5,7], [nL,nS,nC,nMx,nH]).astype(np.int32)
R = cat(Z(nL), sr, Z(nC), MR, Z(nH))
N = len(PX)
inst = np.column_stack([
    PX, PY, PZ, COL[K],
    PSZ[K] * rng.uniform(.7, 1.3, N).astype(np.float32),
    PBR[K] * rng.uniform(.6, 1., N).astype(np.float32) * (1 + .6*E),
    rng.uniform(0, 2*np.pi, N).astype(np.float32),
    K, T, E, R, *CL.T]).astype(np.float32)
srng = np.random.default_rng(7)
dk = (srng.random(ND) < DFR).astype(np.int32)
dpos = np.zeros((ND, 3), np.float32); dvel = np.zeros((ND, 3), np.float32)
dcol = np.zeros((ND, 3), np.float32); dph = srng.uniform(0, 2*np.pi, ND).astype(np.float32)
dl = np.zeros(ND, np.float32); dm = np.ones(ND, np.float32); dz = np.zeros(ND, np.float32)
DC = np.array([BR*.7, BR*1., BR*1.3], np.float32)
def respawn(idx):
    n = len(idx)
    if n == 0: return
    m = srng.random(n) < .6
    th = np.arccos(1 - 2*srng.random(n)); ph = srng.uniform(0, 2*np.pi, n)
    r0 = .4 + srng.uniform(0, .15, n)
    pc = np.stack([r0*np.sin(th)*np.cos(ph), r0*np.sin(th)*np.sin(ph),
                   HC[2]+r0*np.cos(th)], 1)
    ps = AP[srng.integers(0, len(AP), n)] + srng.normal(0, .06, (n, 3))
    pos = np.where(m[:, None], ps, pc).astype(np.float32)
    do = pos - HC; do /= np.linalg.norm(do, axis=1, keepdims=True) + 1e-6
    v = do * srng.uniform(.3, 1., n)[:, None]
    v[:, 0] += -do[:, 1] * srng.uniform(1., 3.5, n)
    v[:, 1] +=  do[:, 0] * srng.uniform(1., 3.5, n)
    v[:, 2] += srng.uniform(.05, .4, n) + srng.normal(0, .06, n)
    dpos[idx] = pos; dvel[idx] = v.astype(np.float32)
    dl[idx] = 1.
    dm[idx] = srng.uniform(*DLF, n).astype(np.float32)
    dz[idx] = srng.uniform(*DSZ, n).astype(np.float32)
    dcol[idx] = DC[srng.integers(0, len(DC), n)]
respawn(np.arange(ND))
dl = srng.uniform(0, 1, ND).astype(np.float32)
glfw.init()
for h, v in [(glfw.CONTEXT_VERSION_MAJOR,3), (glfw.CONTEXT_VERSION_MINOR,3),
             (glfw.OPENGL_PROFILE,glfw.OPENGL_CORE_PROFILE)]:
    glfw.window_hint(h, v)
win = glfw.create_window(W, H, "曼珠沙华", None, None)
glfw.make_context_current(win); glfw.swap_interval(1)
ctx = moderngl.create_context()
S = {"dist": CD, "elev": np.radians(CE), "drag": False, "mouse": (0., 0.),
     "sy": 0., "t0": None, "tc": None, "zoom": 1.}
def on_mb(w, b, a, m):
    if b == glfw.MOUSE_BUTTON_LEFT:
        S["drag"] = (a == glfw.PRESS)
        if S["drag"]: S["mouse"] = glfw.get_cursor_pos(w)
def on_mm(w, x, y):
    if S["drag"]:
        S["elev"] = float(np.clip(S["elev"] - (y-S["mouse"][1]) * .005, np.radians(5), np.radians(80)))
        S["mouse"] = (x, y)
def on_sc(w, xo, yo):
    S["dist"] = float(np.clip(S["dist"] + yo * .5, 3., 30.))
def on_kc(w, k, s, a, m):
    if a in (glfw.PRESS, glfw.REPEAT):
        if k == glfw.KEY_UP: S["sy"] = min(S["sy"] + .03, .9)
        elif k == glfw.KEY_DOWN: S["sy"] = max(S["sy"] - .03, -.9)
        elif k == glfw.KEY_R: S["t0"] = S["tc"] = None
for fn, cb in [(glfw.set_mouse_button_callback, on_mb), (glfw.set_cursor_pos_callback, on_mm),
               (glfw.set_scroll_callback, on_sc), (glfw.set_key_callback, on_kc)]:
    fn(win, cb)
PROJ = """
    float ce = cos(u_elev), se = sin(u_elev);
    vec3 q = vec3(p.x, p.y*ce - p.z*se, p.y*se + p.z*ce);
    float zc = q.y + u_dist;
    if (zc < 0.3) DISCARD
    float th = tan(radians(27.5)), asp = u_res.x / u_res.y;
    gl_Position = vec4(q.x / (zc * th * asp), q.z / (zc * th), 0.0, 1.0);
    gl_PointSize = max(1.0, in_size * u_focal / zc);
"""
VS = """
#version 330
uniform float u_time, u_elev, u_dist, u_focal;
uniform vec2 u_res;
uniform float u_grow;
in vec3 in_pos, in_color, in_cluster;
in float in_size, in_bri, in_phase, in_kind, in_tip, in_edge, in_r;
out vec3 v_color; out float v_alpha;
const vec3 CENTER = vec3(0.0, 0.0, 0.45);
#define DISCARD { gl_Position = vec4(2,2,0,1); gl_PointSize = 0.0; v_color = vec3(0); v_alpha = 0.0; return; }
float grow_mask(float k, float t) {
    if (k > 6.5) return smoothstep(0.0, 1.0, (u_grow - 0.28) / 0.22);
    if (k > 4.5) return smoothstep(0.0, 1.0, (u_grow - clamp((in_pos.z + 7.9) / 8.0, 0.0, 1.0) * 0.22) / 0.06);
    if (k > 3.5) return smoothstep(0.0, 1.0, (u_grow - 0.42) / 0.18);
    if (k > 2.5) return smoothstep(0.0, 1.0, (u_grow - 0.90) / 0.10);
    float gd = (k > 1.5 ? 0.72 : 0.50) + t * (k > 1.5 ? 0.10 : 0.15);
    float lim = k > 1.5 ? 0.90 : 0.75;
    return smoothstep(0.0, 1.0, (u_grow - gd) / (lim - gd + 1e-5));
}
void main() {
    float tip = smoothstep(0.55, 1.0, in_tip);
    float m = grow_mask(in_kind, in_tip);
    vec3 base = in_kind > 6.5 ? CENTER
              : in_kind > 4.5 ? vec3(0.76, -0.18, -7.9)
              : in_kind > 2.5 ? CENTER : in_cluster;
    vec3 p = mix(base, in_pos, m);
    if (in_kind > 3.5 && in_kind < 4.5)
        p = CENTER + (p - CENTER) * (1.0 + 0.08 * sin(u_time * 3.0));
    p *= 1.0 + 0.02 * sin(u_time * 1.5);
    float w = 0.012 * sin(u_time * 1.6 + in_pos.x * 3.0 + in_pos.y * 3.0 + in_pos.z * 2.0);
    p += vec3(w, w * 0.5, w * 0.3);
    if (in_kind > 1.5 && in_kind < 2.5) {
        float s = 0.03 * sin(u_time * 2.0 + in_pos.x * 2.0 + in_pos.y * 2.0);
        p.x += s; p.y += s * 0.5;
    }
    """ + PROJ + """
    float b = in_bri * (0.6 + 0.4 * sin(u_time * 1.5 + in_phase))
                     * (1.0 + 0.08 * sin(u_time * 1.5)) * exp(-zc * 0.08);
    if (in_kind < 1.5) b *= 0.85 + 0.35 * sin(u_time * 2.0 + in_pos.x * 4.0 - in_pos.z * 2.0);
    if (in_kind > 3.5 && in_kind < 4.5) {
        float d = length(in_pos - CENTER);
        b *= (0.92 + 0.08 * sin(u_time * 3.0)) * (1.0 + 0.9 * exp(-d * 10.0));
    }
    if (in_kind > 1.5 && in_kind < 2.5) b *= 1.0 + 1.5 * smoothstep(0.85, 1.0, in_tip);
    if (in_kind < 2.5) b *= 1.0 + 0.15 * tip;
    if (in_kind < 1.5) {
        float eb = smoothstep(0.72, 1.0, in_edge);
        b *= 1.0 + 0.25 * eb * (0.05 + 0.95 * smoothstep(0.4, 1.0, sin(in_tip * 10.0 - u_time * 5.0)));
    } else if (in_kind < 2.5) {
        float beads = pow(0.5 + 0.5 * sin(in_tip * 80.0), 3.0);
        float fl = 0.05 + 0.95 * smoothstep(0.4, 1.0, sin(in_tip * 12.0 - u_time * 6.0 + in_phase * 0.5));
        b *= 1.0 + 0.6 * beads + 0.8 * fl;
        b *= 1.0 + 1.2 * smoothstep(0.5, 1.0, in_r) * (0.3 + 0.7 * smoothstep(0.3, 1.0, sin(in_tip * 15.0 - u_time * 7.0 + in_phase)));
    } else if (in_kind > 4.5 && in_kind < 5.5) {
        b *= 1.0 + 8.0 * smoothstep(0.7, 1.0, in_r);
    }
    b *= m;
    if (in_kind > 6.5) b *= 1.0 + 8.0 * smoothstep(0.55, 1.0, in_edge);
    vec3 c = in_color;
    if (in_kind > 3.5 && in_kind < 4.5) {
        float d = length(in_pos - CENTER);
        c *= 0.10;
        c = mix(c, vec3(0.55, 0.010, 0.006), exp(-d * 20.0) * 1.5);
        c += vec3(0.35, 0.005, 0.003) * smoothstep(0.17, 0.24, d) * 0.7;
    }
    c = clamp(mix(vec3(dot(c, vec3(0.333))), c, 1.6), 0.0, 1.0);
    if (in_kind < 1.5) {
        c = mix(c, vec3(0.52, 0.0015, 0.0015), tip * 0.95);
        c.g *= 1.0 - 0.90 * tip; c.b *= 1.0 - 0.90 * tip;
        float eb = smoothstep(0.72, 1.0, in_edge);
        c.g *= 1.0 - eb * 0.70; c.b *= 1.0 - eb * 0.70;
        c.g = min(c.g, c.r * 0.010); c.b = min(c.b, c.r * 0.010);
    } else if (in_kind < 2.5) {
        float fl = smoothstep(0.4, 1.0, sin(in_tip * 12.0 - u_time * 6.0 + in_phase * 0.5));
        float ol = smoothstep(0.5, 1.0, in_r);
        c.g *= 1.0 - fl * 0.25 - ol * 0.20;
        c.b *= 1.0 - fl * 0.25 - ol * 0.20;
    } else if (in_kind > 3.5 && in_kind < 4.5) {
        c.g = min(c.g, c.r * 0.030);
        c.b = min(c.b, c.r * 0.012);
    } else if (in_kind > 6.5) {
        c = mix(c, vec3(0.28, 0.58, 0.24), smoothstep(0.55, 1.0, in_edge) * 0.02);
    }
    v_color = c; v_alpha = b;
}
"""
FS = """
#version 330
in vec3 v_color; in float v_alpha; out vec4 f_color;
void main() {
    vec2 c = gl_PointCoord - vec2(0.5);
    float r = length(c) * 2.0;
    if (r > 1.0) discard;
    f_color = vec4(v_color * v_alpha, pow(1.0 - r, 2.5));
}
"""
DUST_VS = """
#version 330
uniform float u_time, u_elev, u_dist, u_focal;
uniform vec2 u_res;
in vec3 in_pos, in_color;
in float in_bri, in_size, in_phase, in_kind, in_life;
out vec3 v_color; out float v_alpha;
#define DISCARD { gl_Position = vec4(2,2,0,1); gl_PointSize = 0.0; v_color = vec3(0); v_alpha = 0.0; return; }
void main() {
    float lf = clamp(in_life, 0.0, 1.0);
    if (lf <= 0.0) DISCARD
    vec3 p = in_pos;
    """ + PROJ + """
    float h = fract(sin(in_phase * 12.9898) * 43758.5453);
    float tw = 0.35 + 0.65 * (0.5 + 0.5 * sin(u_time * 1.6 + h * 40.0));
    float a = in_bri * (0.40 + 0.60 * tw) * (0.20 + 0.80 * lf);
    float lum = dot(in_color, vec3(0.333));
    vec3 cc = vec3(lum * 1.5, lum * 0.015, lum * 0.008);
    if (in_kind > 0.5) {
        float flash = 1.0 - smoothstep(0.0, 0.075, abs(lf - (0.20 + 0.55 * h)));
        float boost = flash * (0.10 + 0.90 * pow(0.5 + 0.5 * sin(u_time * 65.0 + h * 40.0), 4.0));
        if (boost > 0.001) {
            a *= 1.0 + 7.0 * boost;
            cc = mix(cc, vec3(1.0, 0.02, 0.02), boost * 0.95);
            gl_PointSize *= 1.0 + 1.8 * boost;
        }
    }
    v_color = cc;
    v_alpha = a * exp(-zc * 0.05);
}
"""
DUST_FS = """
#version 330
in vec3 v_color; in float v_alpha; out vec4 f_color;
void main() {
    vec2 c = gl_PointCoord - vec2(0.5);
    float r = length(c) * 2.0;
    if (r > 1.0) discard;
    vec3 c3 = v_color * v_alpha;
    c3.g = min(c3.g, c3.r * 0.04);
    c3.b = min(c3.b, c3.r * 0.02);
    f_color = vec4(c3, pow(1.0 - r, 2.5));
}
"""
QVS = """
#version 330
in vec2 in_vert; out vec2 v_uv;
void main() { v_uv = in_vert * 0.5 + 0.5; gl_Position = vec4(in_vert, 0.0, 1.0); }
"""
BFS = """
#version 330
in vec2 v_uv; uniform sampler2D u_tex; uniform float u_thr; out vec4 f_color;
void main() {
    vec3 c = texture(u_tex, v_uv).rgb;
    f_color = vec4(c * smoothstep(u_thr, u_thr + 0.5, dot(c, vec3(0.299, 0.587, 0.114))), 1.0);
}
"""
LFS = """
#version 330
in vec2 v_uv; uniform sampler2D u_tex; uniform vec2 u_dir; out vec4 f_color;
void main() {
    float w[5] = float[](0.227027, 0.1945946, 0.1216216, 0.054054, 0.016216);
    vec3 c = texture(u_tex, v_uv).rgb * w[0];
    for (int i = 1; i < 5; i++) {
        c += texture(u_tex, v_uv + u_dir * float(i)).rgb * w[i];
        c += texture(u_tex, v_uv - u_dir * float(i)).rgb * w[i];
    }
    f_color = vec4(c, 1.0);
}
"""
CFS = """
#version 330
in vec2 v_uv;
uniform sampler2D u_scene, u_bloom;
uniform float u_intensity, u_shift_y;
out vec4 f_color;
void main() {
    vec2 uv = vec2(v_uv.x, v_uv.y - u_shift_y);
    vec2 tx = 1.0 / vec2(textureSize(u_bloom, 0));
    vec3 bl = vec3(
        texture(u_bloom, uv + vec2( 2.0 * tx.x, 0.0)).r,
        texture(u_bloom, uv).g,
        texture(u_bloom, uv - vec2( 2.0 * tx.x, 0.0)).b);
    vec3 c = texture(u_scene, uv).rgb + bl * u_intensity;
    float lum = dot(c, vec3(0.299, 0.587, 0.114));
    c *= (lum / (1.0 + lum)) / max(lum, 1e-5);
    c *= 1.0 - 0.75 * smoothstep(0.30, 0.75, distance(v_uv, vec2(0.5)));
    f_color = vec4(pow(c, vec3(1.0 / 2.2)), 1.0);
}
"""
prog = ctx.program(vertex_shader=VS, fragment_shader=FS)
vbo = ctx.buffer(inst.tobytes())
vao = ctx.vertex_array(prog, [
    (vbo, '3f 3f 1f 1f 1f 1f 1f 1f 1f 3f',
     'in_pos', 'in_color', 'in_size', 'in_bri',
     'in_phase', 'in_kind', 'in_tip', 'in_edge', 'in_r', 'in_cluster')])
ctx.enable(moderngl.BLEND)
ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE
ctx.enable(moderngl.PROGRAM_POINT_SIZE)
dp = ctx.program(vertex_shader=DUST_VS, fragment_shader=DUST_FS)
dvb = ctx.buffer(reserve=ND * 11 * 4)
dva = ctx.vertex_array(dp, [
    (dvb, '3f 3f 1f 1f 1f 1f 1f',
     'in_pos', 'in_color', 'in_bri', 'in_size', 'in_phase', 'in_kind', 'in_life')])
def mkf(w, h):
    t = ctx.texture((w, h), 4, dtype='f2')
    return ctx.framebuffer(color_attachments=[t]), t
sfb, stx = mkf(W, H)
bfb, btx = mkf(W, H)
b1fb, b1tx = mkf(W, H)
b2fb, b2tx = mkf(W, H)
Q = ctx.buffer(np.array([-1, -1, 3, -1, -1, 3], np.float32).tobytes())
bp = ctx.program(vertex_shader=QVS, fragment_shader=BFS)
bv = ctx.vertex_array(bp, [(Q, '2f', 'in_vert')])
lp = ctx.program(vertex_shader=QVS, fragment_shader=LFS)
lv = ctx.vertex_array(lp, [(Q, '2f', 'in_vert')])
cp = ctx.program(vertex_shader=QVS, fragment_shader=CFS)
cv = ctx.vertex_array(cp, [(Q, '2f', 'in_vert')])
foc = lambda h: (h / 2) / np.tan(np.radians(FOV) / 2)
def set_cam(p, t_):
    p['u_time'].value = t_
    p['u_res'].value = (float(W), float(H))
    p['u_focal'].value = float(foc(H))
    p['u_elev'].value = S["elev"]
    p['u_dist'].value = S["dist"] * S["zoom"]
for n, v in [('u_elev', float(S["elev"])), ('u_dist', S["dist"]),
             ('u_focal', float(foc(H))), ('u_res', (float(W), float(H))), ('u_time', 0.)]:
    prog[n].value = dp[n].value = v
prog['u_grow'].value = 0.
pk = 1. / float(W)
prev = glfw.get_time(); t = 0.
while not glfw.window_should_close(win):
    glfw.poll_events()
    if glfw.get_key(win, glfw.KEY_ESCAPE) == glfw.PRESS:
        glfw.set_window_should_close(win, True)
    now = glfw.get_time()
    dt = min(now - prev, .05); prev = now; t += dt
    if S["t0"] is None: S["t0"] = now
    grow = 1. - (1. - min((now - S["t0"]) / GT, 1.))**3
    prog['u_grow'].value = grow
    if grow >= 1.:
        if S["tc"] is None: S["tc"] = now
        p = max(0., min(1., (now - S["tc"] - .5) / 6.))
        S["zoom"] = 1. - .5 * np.sin(np.pi * p)
    else:
        S["tc"] = None; S["zoom"] = 1.
    if grow >= .85:
        dvel *= (1. - 1.2 * dt); dvel[:, 2] -= .8 * dt
        dpos += dvel * dt; dl -= dt / dm
        respawn(np.where(dl <= 0)[0])
        lf = np.clip(dl, 0, 1)
        dvb.write(np.column_stack([dpos, dcol, lf*(1-.3*lf), dz*DBS, dph, dk, lf]).astype(np.float32).tobytes())
    sfb.use()
    ctx.viewport = (0, 0, W, H); ctx.clear(0, 0, 0, 1)
    set_cam(prog, t)
    vao.render(moderngl.POINTS, vertices=N)
    if grow >= .85:
        set_cam(dp, t)
        dva.render(moderngl.POINTS, vertices=ND)
    bfb.use(); ctx.clear(0, 0, 0, 1)
    stx.use(0); bp['u_tex'].value = 0; bp['u_thr'].value = 1.
    bv.render(moderngl.TRIANGLES)
    for s, d, dr in [(btx, b1fb, (pk*1.2, 0.)), (b1tx, b2fb, (0., pk*1.2)),
                     (b2tx, b1fb, (pk*2.4, 0.)), (b1tx, b2fb, (0., pk*2.4))]:
        d.use(); ctx.clear(0, 0, 0, 1); s.use(0)
        lp['u_tex'].value = 0; lp['u_dir'].value = dr
        lv.render(moderngl.TRIANGLES)
    ctx.screen.use()
    ctx.viewport = (0, 0, W, H); ctx.clear(0, 0, 0, 1)
    stx.use(0); b2tx.use(1)
    cp['u_scene'].value = 0; cp['u_bloom'].value = 1
    cp['u_intensity'].value = .42; cp['u_shift_y'].value = S["sy"]
    cv.render(moderngl.TRIANGLES)
    glfw.swap_buffers(win)
glfw.terminate()
