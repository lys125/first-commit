import numpy as np
import pyvista as pv

def sample_sphere(radius, count, rng):
    u, v = rng.uniform(0, 1, count), rng.uniform(0, 1, count)
    theta = 2 * np.pi * u
    phi = np.arccos(2 * v - 1)
    x = radius * np.sin(phi) * np.cos(theta)
    y = radius * np.sin(phi) * np.sin(theta)
    z = radius * np.cos(phi)
    return np.column_stack([x, y, z])

pl = pv.Plotter()
pl.set_background("#070b22")
rng = np.random.default_rng(777)

# ---------- 地面 ----------
ground = pv.Disc(center=(0, 0, 0), inner=0, outer=7.2, r_res=120, c_res=240)
pl.add_mesh(ground, color="#0e1838", opacity=0.92)

# ---------- 树干 ----------
trunk = pv.Cylinder(center=(0, 1.2, 0), direction=(0, 1, 0), radius=0.36, height=2.4)
pl.add_mesh(trunk, color="#5c3c26", smooth_shading=True)

# ---------- 树冠层 ----------
cone_specs = [
    {"center": (0, 1.90, 0), "height": 1.80, "radius": 2.90, "color": "#1f7a34"},
    {"center": (0, 3.15, 0), "height": 1.60, "radius": 2.40, "color": "#269140"},
    {"center": (0, 4.25, 0), "height": 1.40, "radius": 1.90, "color": "#2da84c"},
    {"center": (0, 5.20, 0), "height": 1.20, "radius": 1.40, "color": "#39be5a"},
    {"center": (0, 5.95, 0), "height": 1.00, "radius": 1.00, "color": "#50d172"},
]

cones = []
for spec in cone_specs:
    cone = pv.Cone(
        center=spec["center"],
        direction=(0, 1, 0),
        height=spec["height"],
        radius=spec["radius"],
        resolution=48
    )
    actor = pl.add_mesh(
        cone,
        color=spec["color"],
        smooth_shading=True,
        specular=0.12
    )
    cones.append((cone, actor, np.array(spec["center"])))

# ---------- 树顶星星 ----------
star = pv.Sphere(center=(0, 6.6, 0), radius=0.26)
star_actor = pl.add_mesh(star, color="#ffe866", emissive=True)

star_halo = pv.Sphere(center=(0, 6.6, 0), radius=0.55)
pl.add_mesh(star_halo, color="#ffdd66", style="wireframe", opacity=0.35)

# ---------- 装饰球 ----------
ball_colors = ["#ff7888", "#ffdd70", "#70bbff", "#ff98cc", "#b888ff"]
baubles = []
for _ in range(80):
    ang = rng.uniform(0, 2 * np.pi)
    rr = rng.uniform(0.35, 2.5)
    yy = rng.uniform(1.6, 6.2)
    orig_pos = np.array([rr * np.cos(ang), yy, rr * np.sin(ang)])
    bauble = pv.Sphere(center=orig_pos, radius=0.085)
    actor = pl.add_mesh(bauble, color=rng.choice(ball_colors), smooth_shading=True)
    baubles.append((bauble, actor, orig_pos))

# ---------- 雪花粒子 ----------
snow_count = 1600
snow_pts = np.column_stack([
    rng.uniform(-6.5, 6.5, snow_count),
    rng.uniform(0, 10.5, snow_count),
    rng.uniform(-6.5, 6.5, snow_count),
])
snow_mesh = pv.PolyData(snow_pts)
pl.add_mesh(snow_mesh, color="#ffffff", style="points", point_size=3, opacity=0.85)

# ---------- 星空背景粒子 ----------
star_bg_pts = sample_sphere(radius=18, count=3200, rng=rng)
star_bg_mesh = pv.PolyData(star_bg_pts)
pl.add_mesh(star_bg_mesh, color="#b4ccff", style="points", point_size=1, opacity=0.75)

# ---------- 动画参数 ----------
step_count = 0

def rotate_point_around_axis(point, axis, angle_deg):
    """绕轴旋转点，返回新坐标"""
    angle = np.deg2rad(angle_deg)
    axis = axis / np.linalg.norm(axis)
    ux, uy, uz = axis
    cos_a = np.cos(angle)
    sin_a = np.sin(angle)
    rot_mat = np.array([
        [cos_a + ux**2 * (1 - cos_a), ux*uy*(1 - cos_a) - uz*sin_a, ux*uz*(1 - cos_a) + uy*sin_a],
        [uy*ux*(1 - cos_a) + uz*sin_a, cos_a + uy**2*(1 - cos_a), uy*uz*(1 - cos_a) - ux*sin_a],
        [uz*ux*(1 - cos_a) - uy*sin_a, uz*uy*(1 - cos_a) + ux*sin_a, cos_a + uz**2*(1 - cos_a)]
    ])
    return rot_mat.dot(point)

def tree_anim(step):
    global step_count
    step_count += 1

    # 树冠整体绕底部轻微摆动，顶部更明显
    sway_angle = 1.6 * np.sin(step_count * 0.04)

    for i, (cone, actor, orig_center) in enumerate(cones):
        # 越高的层，摆动角度越大
        layer_angle = sway_angle * (0.35 + 0.18 * i)
        new_center = rotate_point_around_axis(
            orig_center,
            axis=np.array([0, 0, 1]),
            angle_deg=layer_angle
        )
        cone.center = new_center
        cone.rotate_z(layer_angle, point=cone.center, inplace=True)
        cone.Modified()

    # 树顶星星明显呼吸闪烁
    star_scale = 1.0 + 0.35 * np.sin(step_count * 0.09)
    star.scale = (star_scale, star_scale, star_scale)
    star.Modified()

    # 装饰球更明显地轻微晃动
    for bauble, actor, orig_pos in baubles:
        dx = 0.06 * np.sin(step_count * 0.07 + orig_pos[0])
        dz = 0.06 * np.cos(step_count * 0.08 + orig_pos[2])
        dy = 0.04 * np.sin(step_count * 0.06 + orig_pos[1])
        bauble.center = (
            orig_pos[0] + dx,
            orig_pos[1] + dy,
            orig_pos[2] + dz
        )
        bauble.Modified()

    # 雪花加快下落，更容易看出动态
    snow_pts[:, 1] -= 0.045
    mask = snow_pts[:, 1] < 0.1
    snow_pts[mask, 1] = 10.4
    snow_pts[mask, 0] = rng.uniform(-6.5, 6.5, np.sum(mask))
    snow_pts[mask, 2] = rng.uniform(-6.5, 6.5, np.sum(mask))
    snow_mesh.points = snow_pts
    snow_mesh.Modified()

# ---------- 固定镜头 ----------
pl.camera_position = [
    (9.5, -11.0, 8.2),
    (0, 3.4, 0),
    (0, 0, 1)
]
pl.camera.zoom(0.82)

# ---------- 启动动画 ----------
pl.add_timer_event(max_steps=4000, duration=16, callback=tree_anim)
pl.show()
