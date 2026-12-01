"""Render a flying fiber-optic butterfly above a full-frame Python editor."""

import argparse
import json
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from editor import PythonEditor


HERE = Path(__file__).resolve().parent
SIZE = WIDTH, HEIGHT = 1920, 1080
FPS, SECONDS = 30, 12
TEST_SECONDS = 3
TAU = math.tau
PEARL = np.array([255, 249, 243])
SILVER = np.array([222, 234, 255])
CAMERA_DISTANCE, LENS = 7.4, 365

# Control points and tangents use world units and world units per second.
FLIGHT_TIMES = np.array([0, 2, 3.5, 4.95, 5.5, 6.7, 8, 9.7, 12])
FLIGHT_POINTS = np.array([
    (-.13, .03, .91), (-.40, .085, .96), (-.73, .08, -.02),
    (-.27, .005, -1.85), (.12, -.008, -1.83), (.69, -.17, -1.21),
    (1.00, -.36, -.35), (1.85, -.82, 4.2), (3.2, -2.35, 21),
])
FLIGHT_TANGENTS = np.array([
    (-.09, .025, 0), (-.19, .015, -.15), (0, -.03, -1.55),
    (.69, -.09, -.18), (.64, -.125, .43), (.37, -.14, .63),
    (.29, -.16, 1.2), (.49, -.38, 4.6), (.60, -.76, 8.8),
])

# Angles increase clockwise in image space, starting at the right.
SPECTRUM = np.array([
    (0, 112, 255, 32), (35, 12, 247, 104), (66, 18, 244, 186),
    (96, 14, 212, 240), (123, 22, 137, 255), (151, 57, 70, 255),
    (183, 119, 69, 255), (210, 224, 41, 255), (234, 255, 35, 203),
    (254, 255, 49, 159), (272, 255, 68, 101), (292, 255, 116, 40),
    (313, 255, 209, 43), (334, 232, 250, 56), (360, 112, 255, 32),
])

# Each lobe has two cubic sweeps running from the hinge to the tip.
WING_EDGES = np.array([
    [[(.024, -.01), (.29, -.58), (.79, -.38), (1.21, -.70)],
     [(.024, -.01), (.72, .055), (.98, -.045), (1.21, -.70)]],
    [[(.021, .054), (.57, .005), (.56, .57), (.94, .69)],
     [(.021, .054), (.13, .58), (.38, .81), (.94, .69)]],
])


def spectrum(angle):
    degrees = np.rad2deg(angle) % 360
    return np.stack([np.interp(degrees, SPECTRUM[:, 0], channel)
                     for channel in SPECTRUM[:, 1:].T], axis=-1)


def bezier(controls, u):
    u = np.asarray(u)[..., None]
    v = 1 - u
    return v**3 * controls[..., 0, :] + 3 * v**2 * u * controls[..., 1, :] + (
        3 * v * u**2 * controls[..., 2, :] + u**3 * controls[..., 3, :]
    )


def wing_surface(lobe, side, u, v, depth):
    leading = bezier(WING_EDGES[lobe, 0], u)
    trailing = bezier(WING_EDGES[lobe, 1], u)
    x, y = (leading + (trailing - leading) * v[..., None]).T
    return np.column_stack((side * x, y, depth))


@dataclass
class Flight:
    center: np.ndarray
    velocity: np.ndarray
    rotation: np.ndarray
    fold: np.ndarray


def flight_path(t):
    index = int(np.clip(np.searchsorted(FLIGHT_TIMES, t, side="right") - 1,
                        0, len(FLIGHT_TIMES) - 2))
    duration = FLIGHT_TIMES[index + 1] - FLIGHT_TIMES[index]
    u = np.clip((t - FLIGHT_TIMES[index]) / duration, 0, 1)
    start, end = FLIGHT_POINTS[index:index + 2]
    outgoing, incoming = FLIGHT_TANGENTS[index:index + 2] * duration
    # Cubic Hermite interpolation matches the velocity on both sides of each keyframe.
    a = 2 * (start - end) + outgoing + incoming
    b = 3 * (end - start) - 2 * outgoing - incoming
    center = ((a * u + b) * u + outgoing) * u + start
    velocity = ((3 * a * u + 2 * b) * u + outgoing) / duration
    return center, velocity


def smooth(start, end, t):
    u = np.clip((t - start) / (end - start), 0, 1)
    return u * u * (3 - 2 * u)


def flight(t):
    center, velocity = flight_path(t)
    vx, vy, vz = velocity
    turn = smooth(3.65, 5.95, t) * (1 - .56 * smooth(7.3, 10, t))
    bank = .18 * np.tanh(vx * 2) + .085 * turn
    yaw = .23 * np.tanh(vx * 2.3) + .11 * turn
    pitch = .065 + .085 * np.tanh(-vz / 2.8) + .075 * np.tanh(vy * 2)
    cb, sb, cy, sy, cp, sp = np.cos(bank), np.sin(bank), np.cos(yaw), np.sin(yaw), np.cos(pitch), np.sin(pitch)
    rotation = (np.array([[cb, -sb, 0], [sb, cb, 0], [0, 0, 1]])
                @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
                @ np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]]))
    beat = TAU * (1.66 * t + .12 * np.sin(t * 1.23) + .045 * np.sin(t * 2.17))
    side = np.array([-1, 1])
    phase = beat - .23 * np.arange(2)[:, None] + side * (.11 + .16 * turn + .06 * np.sin(t * 2.1))
    sweep = ((1 - np.cos(phase)) / 2) ** 1.35
    fold = .14 + (.83 - .10 * turn * side) * sweep - .14 * np.sin(phase) + .055 * turn * side
    center[1] -= .018 * np.cos(beat) * (1 - .55 * smooth(7, 12, t))
    return Flight(center, velocity, rotation, fold)


def project(world):
    zoom = CAMERA_DISTANCE / (CAMERA_DISTANCE + world[:, 2])
    return world[:, :2] * (zoom * LENS)[:, None] + (WIDTH / 2, HEIGHT * .52), zoom


def wing_world(points, lobes, pose):
    x, y, z = points.T
    hinge = pose.fold[lobes, (x > 0).astype(int)]
    span = np.abs(x)
    fold = hinge + span**1.65 * (.10 * np.sin(hinge * 2) + .07 * np.sin(hinge + .35))
    turned = np.column_stack((x * np.cos(fold),
                              y + .057 * span**2 * np.sin(hinge + .23),
                              z - span * np.sin(fold)))
    return turned @ pose.rotation.T + pose.center


def project_wings(points, lobes, pose):
    return project(wing_world(points, lobes, pose))


class Butterfly:
    def __init__(self, rng):
        self.fibers = []
        self.fill = []
        self.tips = []
        self.body = self.body_curves()
        u = np.linspace(.015, 1, 61)
        for side in (-1, 1):
            for lobe in range(2):
                # The denser bundles sweep from the root into the outer filaments.
                n = 128
                bundle = rng.integers(0, 6, n)
                edge = np.take([.025, .19, .39, .57, .78, .975], bundle)
                anchor = np.clip(edge + rng.normal(0, .028, n), -.07, 1.07)
                swing = np.take([-.09, .34, .18, -.21, -.26, .055], bundle)
                swing += rng.normal(0, .09, n)
                crossing = np.take([-.02, -.17, .22, -.12, .19, .027], bundle)
                crossing += rng.normal(0, .075, n)
                phase = rng.uniform(0, TAU, n)
                v = (anchor[:, None] + swing[:, None] * np.sin(np.pi * u)
                     + crossing[:, None] * np.sin(TAU * u)
                     + .026 * np.sin(3 * np.pi * u + phase[:, None]))
                spread = rng.uniform(.90, 1.045, n)
                travel = .015 + (u - .015) * spread[:, None]
                height = .044 * np.sin(np.pi * u) * np.cos(phase[:, None] + 2 * u)
                fibers = wing_surface(np.full(n * len(u), lobe), side,
                                      travel.ravel(), v.ravel(), height.ravel()).reshape(n, len(u), 3)
                # Lift each starting filament slightly off the shared wing hinge.
                fibers[:, :, 1] += rng.normal(0, .012, (n, 1)) * (1 - u) ** 3
                angle = np.arctan2(fibers[:, 36, 1] * 1.43, fibers[:, 36, 0])
                tint = spectrum(angle)
                white = PEARL if side > 0 and lobe == 0 else SILVER
                chroma = np.where((anchor < .1) | (anchor > .91), .23, .06)
                ink = white + (tint - white) * chroma[:, None]
                brightness = rng.uniform(.18, .32, n)
                self.fibers.append((lobe, fibers, ink, brightness, phase))
                self.tips.append((lobe, fibers[::6, -6, :], tint[::6]))

                count = 2050
                along = rng.beta(2.3, 1.75, count)
                cross = np.clip(rng.uniform(-.055, 1.055, count), -.08, 1.08)
                self.fill.append((lobe, side, along, cross, rng.uniform(0, TAU, count),
                                  rng.uniform(.34, 1.03, count),
                                  rng.choice(count, 75, replace=False)))

    @staticmethod
    def body_curves():
        y = np.linspace(-.117, .255, 66)
        curves = []
        for angle in np.linspace(0, TAU, 17, endpoint=False):
            radius = (.026 * np.exp(-((y + .028) / .099) ** 2)
                      + .014 * np.sin(np.pi * (y + .117) / .372))
            x = radius * np.cos(angle) + .011 * np.sin(8 * y)
            curves.append(np.column_stack((x, y, radius * np.sin(angle))))
        for side in (-1, 1):
            for bend in (0, .008, .014):
                antenna = np.array([
                    [(0.014, -.092), (.022 + bend, -.22), (.058, -.315), (.119, -.287)],
                    [(.119, -.287), (.166, -.262), (.148 + bend, -.213), (.119, -.23)],
                ])
                shape = bezier(antenna[:, None], np.linspace(0, 1, 36)).reshape(-1, 2)
                curves.append(np.column_stack((side * shape[:, 0], shape[:, 1],
                                               -.016 - bend - .20 * abs(shape[:, 1]))))
        return curves

    def draw(self, t, pose):
        # Accumulate each filament as light, retaining the dark gaps between bundles.
        layer = np.zeros((HEIGHT, WIDTH, 3), np.float32)
        tail = Image.new("RGB", SIZE)
        draw = ImageDraw.Draw(tail)
        history = [flight(t - delay) for delay in np.linspace(0, .27, 11)]
        for lobe, tips, color in self.tips:
            projected = [project_wings(tips, lobe, past) for past in history]
            paths = np.array([xy for xy, _ in projected])
            zoom = np.array([depth for _, depth in projected])
            relative = tips[:, :2] / np.linalg.norm(tips[:, :2], axis=1)[:, None]
            distance = np.linspace(0, 1, len(history))[:, None, None]
            paths += relative * distance**1.3 * zoom[..., None] * np.linspace(47, 143, len(tips))[None, :, None]
            paths[:, :, 1] += distance[:, :, 0] ** 2 * zoom * np.linspace(-31, 30, len(tips))
            for index in reversed(range(len(history) - 1)):
                fade = (1 - index / (len(history) - 1)) ** 1.65
                for path, tint in zip(paths[index:index + 2].transpose(1, 0, 2), color):
                    tint = tint * .67 + SILVER * .33
                    draw.line([tuple(p) for p in path], fill=rgb(tint * .48 * fade))

        for lobe, fibers, color, gain, phase in self.fibers:
            n, samples, _ = fibers.shape
            xy, _ = project_wings(fibers.reshape(-1, 3), lobe, pose)
            path = xy.reshape(n, samples, 2)
            distance = np.linalg.norm(np.diff(path, axis=1), axis=2)
            detail = np.arange(7) / 7
            points = path[:, :-1, None] + np.diff(path, axis=1)[:, :, None] * detail[None, None, :, None]
            u = np.linspace(0, 1, samples - 1)
            wave = .84 + .25 * np.sin(17 * u - t * 8.6 + phase[:, None]) ** 2
            strength = (.2 + .8 * np.sin(np.pi * (.04 + .88 * u)) ** .70)
            radiance = color[:, None, :] * (gain[:, None] * wave * strength * distance / len(detail))[..., None]
            splat(layer, points.reshape(-1, 2), np.repeat(radiance.reshape(-1, 3), len(detail), axis=0))

        for lobe, side, along, cross, phase, gain, sparks in self.fill:
            u = .047 + .91 * ((along + t * (.095 + .035 * np.sin(phase))) % 1)
            v = cross + .054 * np.sin(phase + u * 12 - t * 4)
            points = wing_surface(lobe, side, u, v, .023 * np.sin(phase + u * 5))
            xy, _ = project_wings(points, lobe, pose)
            tint = spectrum(np.arctan2(points[:, 1] * 1.43, points[:, 0]))
            tint = SILVER * .82 + tint * .18
            pulse = (.37 + .63 * np.sin(phase + t * 3.5) ** 2) * np.sin(np.pi * u)**.5
            intensity = tint * (gain * pulse)[:, None]
            splat(layer, xy, intensity)
            splat(layer, xy[sparks] + (.45, 0), intensity[sparks] * .74)

        for i, curve in enumerate(self.body):
            xy, _ = project(curve @ pose.rotation.T + pose.center)
            samples = xy[:-1, None] + np.diff(xy, axis=0)[:, None] * (np.arange(6) / 6)[None, :, None]
            fade = np.sin(np.linspace(.28, 2.92, len(xy) - 1)) ** .63
            color = SILVER * .385 if i < 17 else PEARL * .26
            splat(layer, samples.reshape(-1, 2), np.repeat(fade[:, None] * color, 6, axis=0))
        # Keep the hot white thorax small enough to show the layered abdomen and wings.
        xy, zoom = project(np.array([[0, -.019, -.028]]) @ pose.rotation.T + pose.center)
        ox, oy = np.mgrid[-14:15, -22:23]
        core = np.exp(-((ox / 5.0) ** 2 + (oy / 10.0) ** 2)).ravel()
        core_points = xy + np.column_stack((ox.ravel(), oy.ravel())) * zoom[:, None]
        splat(layer, core_points, core[:, None] * PEARL * (1.23 * zoom[0]**2))
        return exposed(layer, 1.12), tail


class Wake:
    def __init__(self, rng):
        self.times = np.arange(0, SECONDS, 1 / 105)
        body_lanes = np.linspace(-1, 1, 8)
        body = np.column_stack((.105 * body_lanes, np.full(8, .145), .025 * body_lanes))
        # Emit from the abdomen and from two points on each actual wing edge.
        wings = np.concatenate([
            wing_surface(lobe, side, np.array([.65, .89]), np.ones(2), np.zeros(2))
            for side in (-1, 1) for lobe in range(2)
        ])
        lobes = np.tile(np.repeat(np.arange(2), 2), 2)
        self.origins = np.empty((len(self.times), len(body) + len(wings), 3))
        self.drift = np.empty_like(self.origins)
        for i, t in enumerate(self.times):
            pose = flight(t)
            origin = self.origins[i]
            origin[:len(body)] = body @ pose.rotation.T + pose.center
            origin[len(body):] = wing_world(wings, lobes, pose)
            flow = -.18 * pose.velocity / max(.7, np.linalg.norm(pose.velocity))
            self.drift[i] = flow
            self.drift[i, :len(body), 1] += body_lanes * .13
            self.drift[i, len(body):, :2] += wings[:, :2] * .17
        self.colors = spectrum(np.r_[np.linspace(0, TAU, len(body), endpoint=False),
                                    np.arctan2(wings[:, 1] * 1.43, wings[:, 0])])
        shape = self.origins.shape[:2]
        self.life = rng.uniform(1.85, 4.85, shape)
        self.scatter = rng.normal(0, .13, self.origins.shape)
        self.energy = rng.uniform(.20, 1.03, shape)
        self.size = rng.lognormal(-.36, .53, shape)
        self.source_strength = .13 + .87 * smooth(3.3, 5.12, self.times)
        self.source_strength *= 1 - .64 * smooth(9.8, SECONDS, self.times)

    def samples(self, t):
        lo, hi = np.searchsorted(self.times, [t - self.life.max(), t], side="right")
        age = (t - self.times[lo:hi])[:, None]
        span = slice(lo, hi)
        drift = self.drift[span] * (1 - np.exp(-age[..., None] * 1.1)) / 1.1
        spine = self.origins[span] + drift
        release = np.clip(1 - age / self.life[span], 0, 1) ** 1.65
        strength = self.source_strength[span, None] * release
        world = spine + self.scatter[span] * age[..., None] * .79
        return span, spine, world, strength

    def draw(self, t):
        span, spine, world, strength = self.samples(t)
        trails = Image.new("RGB", SIZE)
        draw = ImageDraw.Draw(trails)
        # Faint strands connect successive points of emission to show the path through the turn.
        paths, depth = project(spine[::4, :8].reshape(-1, 3))
        paths = paths.reshape(-1, 8, 2)
        powers = strength[::4, :8] * depth.reshape(-1, 8).clip(.16, 1.5)
        for a, b, power in zip(paths[:-1], paths[1:], powers[1:]):
            for start, end, tint, gain in zip(a, b, self.colors, power):
                draw.line([tuple(start), tuple(end)], fill=rgb(tint * gain * .83), width=2)
        xy, depth = project(world.reshape(-1, 3))
        size = (self.size[span].ravel() * depth).clip(.48, 4.8)
        energy = (strength * self.energy[span]).ravel() * depth.clip(.22, 1.53) * 1.77
        color = np.tile(self.colors, (world.shape[0], 1))
        layer = np.zeros((HEIGHT, WIDTH, 3), np.float32)
        splat(layer, xy, color * energy[:, None])
        for i in np.flatnonzero((energy > .26) & (size > 1.26)):
            x, y = xy[i]
            if -6 < x < WIDTH + 6 and -6 < y < HEIGHT + 6:
                r = size[i] * .82
                tint = color[i] * .89 + PEARL * .11
                draw.ellipse((x-r, y-r, x+r, y+r), fill=rgb(tint * energy[i] * .86))
        return ImageChops.lighter(exposed(layer, 1.1), trails)


class Vortex:
    def __init__(self, rng, count):
        self.angle = rng.uniform(0, TAU, count)
        self.rng_phase = rng.uniform(0, TAU, count)
        self.depth = np.clip(rng.normal(.36, 1.58, count), -2.8, 4.25)
        self.lane = rng.integers(0, 5, count)
        self.width = rng.normal(0, 1, count)
        self.radius = rng.uniform(.12, 1.53, count)
        self.velocity = rng.uniform(.17, .66, count)
        self.size = rng.lognormal(-.4, .52, count)
        self.light = rng.uniform(.22, 1.0, count)
        self.large = rng.choice(count, count // 42, replace=False)
        self.glints = self.large[:count // 175]
        self.streaks = self.large[count // 175:]
        self.haze_y, self.haze_x = np.mgrid[0:HEIGHT:6, 0:WIDTH:6]
        self.stars = Image.new("RGB", SIZE)
        draw = ImageDraw.Draw(self.stars)
        points = rng.uniform((0, 0), SIZE, (970, 2))
        colors = spectrum(rng.uniform(0, TAU, len(points))) * rng.uniform(.04, .21, (len(points), 1))
        for point, color in zip(points, colors):
            draw.point(tuple(point), fill=rgb(color))

    def positions(self, t, pose, trailing_pose):
        phase = self.rng_phase
        # Lag increases toward the rim, leaving a wake behind the butterfly.
        lag = np.minimum(self.radius / 1.65, 1)[:, None]
        center = pose.center + (trailing_pose.center - pose.center) * lag
        fling = np.sin(TAU * (t / 2.9) - self.radius * 5)
        angle = (self.angle + self.velocity * t + .61 * self.radius
                 + .10 * np.sin(phase + t * .97))
        # Blend neighboring wingbeats to keep sparks continuous across the axes.
        right = .5 + .5 * np.sin(np.pi / 2 * np.clip(2 * np.cos(angle), -1, 1))
        lower = .5 + .5 * np.sin(np.pi / 2 * np.clip(2 * np.sin(angle), -1, 1))
        folded = np.sin(pose.fold)
        upper_beat = folded[0, 0] * (1 - right) + folded[0, 1] * right
        lower_beat = folded[1, 0] * (1 - right) + folded[1, 1] * right
        ripple = (upper_beat * (1 - lower) + lower_beat * lower - .5) * np.exp(-self.radius * .52)
        lanes = np.take([.30, .47, .65, .88, 1.14], self.lane)
        band = lanes + .095 * np.sin(4 * angle - self.lane * .79) + self.width * .066
        radius = (.66 * band + .34 * self.radius) * (1 + .18 * fling + .19 * ripple)
        radius += .16 * (self.radius > 1.22) * abs(self.width)
        z = self.depth + .35 * np.cos(2 * angle + phase)
        # Pull the luminous bands toward four wing tips, with open gaps at the top and bottom.
        stretch = .91 + .19 * np.cos(4 * (angle + .10))
        world = np.column_stack((radius * 1.75 * stretch * np.cos(angle),
                                 radius * 1.23 * stretch * np.sin(angle), z))
        world += center
        xy, scale = project(world)
        return xy, scale, angle, fling

    def haze(self, t, pose):
        past = flight(t - .30)
        center, zoom = project((pose.center * .55 + past.center * .45)[None])
        x = (self.haze_x - center[0, 0]) / (LENS * 1.54 * zoom[0])
        y = (self.haze_y - center[0, 1]) / (LENS * 1.13 * zoom[0])
        angle = np.arctan2(y, x)
        radius = np.hypot(x, y)
        flutter = .045 * np.mean(np.sin(pose.fold))
        drift = .06 * np.sin(t * 2.2 - radius * 6)
        wisp = np.zeros_like(radius)
        for k in range(8):
            curve = .38 + .077 * k + flutter + drift
            curve += .13 * np.cos(3 * angle - .51 * k - t * .62)
            curve += .083 * np.sin(5 * angle + k * .58 + .29 * t)
            breaks = (.52 + .48 * np.cos(3 * angle + .99 * k + .21 * t)) ** 2
            wisp += np.exp(-((radius - curve) / (.024 + k * .003)) ** 2) * breaks
        petal = .56 + .44 * np.cos(4 * angle - .34)
        mist = np.exp(-((radius - .72 - .08 * np.cos(4 * angle) - drift) / .34) ** 2)
        filaments = (.53 + .47 * np.cos(41 * radius - 6 * angle + 1.2 * t)) ** 2
        strength = (wisp * (.144 + .066 * filaments) + mist * (.06 + .20 * petal))
        strength *= np.clip(radius * 3.4 - .13, 0, 1)
        strength *= 1 - .91 * smooth(8.5, 12, t)
        color = spectrum(angle)
        fog = Image.fromarray(np.clip(strength[..., None] * color, 0, 245).astype(np.uint8))
        return fog.filter(ImageFilter.GaussianBlur(1.65)).resize(SIZE, Image.Resampling.BICUBIC)

    def draw(self, t, pose):
        xy, scale, angle, wave = self.positions(t, pose, flight(t - .42))
        before, _, _, _ = self.positions(t - .046, flight(t - .046), flight(t - .466))
        twinkle = (.59 + .41 * np.sin(self.rng_phase + t * 2.8) ** 4)
        energy = (self.light * twinkle * (.70 + .37 * scale) * (1 + .21 * wave))
        energy *= 1 - .87 * smooth(9.15, 12, t)
        tint = spectrum(angle + .041 * self.width)
        layer = np.zeros((HEIGHT, WIDTH, 3), np.float32)
        splat(layer, xy, tint * energy[:, None])

        trails = Image.new("RGB", SIZE)
        draw = ImageDraw.Draw(trails)
        radius = self.size * scale
        motion = xy - before
        for i in self.streaks:
            if not (-28 < xy[i, 0] < WIDTH + 28 and -28 < xy[i, 1] < HEIGHT + 28):
                continue
            p = xy[i]
            r = max(.43, min(radius[i] * 1.6, 5.1))
            hue = tint[i] * .83 + PEARL * .17
            length = min(3.1, scale[i] ** 2 * 1.35)
            q = p - motion[i] * length
            draw.line([tuple(q), tuple(p)], fill=rgb(hue * energy[i] * .55), width=max(1, round(r)))
            draw.ellipse((p[0]-r, p[1]-r, p[0]+r, p[1]+r), fill=rgb(hue * min(.85, energy[i] * 1.54)))
        for i in self.glints:
            p = xy[i]
            r = (3.4 + 8 * energy[i]) * scale[i] * (.7 + radius[i] * .43)
            hue = (tint[i] * .62 + PEARL * .38) * min(1, energy[i] * 2.5)
            star(draw, p, min(r, 26), hue, self.rng_phase[i] + .12 * t)
        return ImageChops.lighter(ImageChops.lighter(exposed(layer, 1.22), trails), self.stars)


def rgb(color):
    return tuple(np.clip(color, 0, 255).astype(np.uint8))


def star(draw, point, radius, color, angle):
    x, y = point
    for offset, ratio in ((0, 1), (np.pi / 2, .71), (np.pi / 4, .45), (-np.pi / 4, .43)):
        ray = np.array([np.cos(angle + offset), np.sin(angle + offset)]) * radius * ratio
        for fraction, gain in ((1, .22), (.61, .43), (.27, .76)):
            arm = ray * fraction
            draw.line([tuple(point - arm), tuple(point + arm)], fill=rgb(color * gain))
    center = max(.7, radius * .083)
    white = .32 * min(1, color.max() / 120)
    draw.ellipse((x-center, y-center, x+center, y+center), fill=rgb(color * .66 + PEARL * white))


def splat(layer, xy, intensity):
    x, y = xy.T
    visible = (x >= 0) & (x < WIDTH - 1) & (y >= 0) & (y < HEIGHT - 1)
    x, y, intensity = x[visible], y[visible], intensity[visible]
    ix, iy = x.astype(np.intp), y.astype(np.intp)
    dx, dy = x - ix, y - iy
    samples = (
        (0, 0, (1-dx) * (1-dy)), (1, 0, dx * (1-dy)),
        (0, 1, (1-dx) * dy), (1, 1, dx * dy),
    )
    pixels = layer.reshape(-1, 3)
    indices = iy * WIDTH + ix
    for u, v, weight in samples:
        np.add.at(pixels, indices + v * WIDTH + u, intensity * weight[:, None])


def exposed(layer, exposure):
    # A shoulder preserves the silver filaments in the densest overlaps.
    return Image.fromarray((250 * -np.expm1(-layer * (exposure / 190))).astype(np.uint8))


def bloom(layer, factor, radius, gain):
    small = layer.resize((WIDTH // factor, HEIGHT // factor), Image.Resampling.BOX)
    blurred = small.filter(ImageFilter.GaussianBlur(radius))
    levels = [min(255, round(gain * value)) for value in range(256)]
    return blurred.point(levels * 3).resize(SIZE, Image.Resampling.BILINEAR)


class Scene:
    def __init__(self, seed, particle_count):
        rng = np.random.default_rng(seed)
        self.butterfly = Butterfly(rng)
        self.vortex = Vortex(rng, particle_count)
        self.wake = Wake(rng)
        self.editor = PythonEditor(WIDTH, HEIGHT, Path(__file__))

    def frame(self, t):
        pose = flight(t)
        field = self.vortex.draw(t, pose)
        wings, tails = self.butterfly.draw(t, pose)
        wings = Image.blend(wings, Image.new("RGB", SIZE), .97 * smooth(10.45, 12, t))
        tails = ImageChops.screen(tails, self.wake.draw(t))
        base = Image.blend(Image.new("RGB", SIZE), self.editor.frame(t), .84)
        for light in (self.vortex.haze(t, pose), bloom(field, 9, 2.7, 3.0), bloom(field, 3, 1.3, 2.0),
                      field, bloom(tails, 4, 1.25, 1.6), tails,
                      bloom(wings, 6, 1.5, .91), bloom(wings, 2, 1.05, .84), wings):
            base = ImageChops.screen(base, light)
        return base


def render(scene, target, cover, cover_time, start=0.0, duration=SECONDS):
    target = target.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = get_ffmpeg_exe()
    with TemporaryDirectory(dir=target.parent) as temp:
        video = Path(temp) / "butterfly.mp4"
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
            "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{WIDTH}x{HEIGHT}",
            "-framerate", str(FPS), "-i", "pipe:0", "-an",
            "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709",
            "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-threads", "4",
            "-pix_fmt", "yuv420p", "-profile:v", "high", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart",
            str(video),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            try:
                for n in range(FPS * duration):
                    if n % FPS == 0:
                        print(f"Rendering {n // FPS:02d}/{duration} s", flush=True)
                    encoder.stdin.write(scene.frame(start + n / FPS).tobytes())
            finally:
                encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("FFmpeg video encoding failed")
        if cover is not None:
            cover.parent.mkdir(parents=True, exist_ok=True)
            scene.frame(cover_time).save(cover)
        video.replace(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=HERE / "config.json")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cover", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preview", type=Path, help="render a full-resolution still")
    mode.add_argument("--test-start", type=float, help="render three seconds starting at this scene time")
    parser.add_argument("--time", type=float, default=0.0, help="scene time for --preview")
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    count = config["particle_count"]
    if not isinstance(count, int) or not 1000 <= count <= 60000:
        parser.error("particle_count must be an integer between 1000 and 60000")
    cover_time = config["cover_time"]
    if not 0 <= args.time < SECONDS or not 0 <= cover_time < SECONDS:
        parser.error(f"preview and cover times must be in [0, {SECONDS})")
    if args.test_start is not None and (not 0 <= args.test_start <= SECONDS - TEST_SECONDS or args.cover):
        parser.error("--test-start requires a complete three-second interval without --cover")
    scene = Scene(config["seed"], count)
    if args.preview:
        args.preview.parent.mkdir(parents=True, exist_ok=True)
        scene.frame(args.time).save(args.preview)
    elif args.test_start is not None:
        render(scene, args.output or HERE / "particle_butterfly_002_flight_test.mp4",
               None, cover_time, start=args.test_start, duration=TEST_SECONDS)
    else:
        render(scene, args.output or HERE / "particle_butterfly_002.mp4", args.cover, cover_time)


if __name__ == "__main__":
    main()
