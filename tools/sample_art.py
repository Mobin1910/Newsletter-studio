"""Synthetic sample imagery for screenshots and demos (no real people, places or accounts).

Covers are quiet landscapes with a chapel silhouette; the portrait is a neutral
silhouette placeholder; QR codes have real finder patterns but encode nothing.
"""
from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SCENES = {
    #            sky top          sky bottom       sun             hills (far, near)                  ground
    "dawn":    ((38, 52, 92), (232, 170, 132), (255, 222, 180), ((92, 82, 110), (60, 54, 82)), (34, 30, 46)),
    "evening": ((24, 30, 64), (182, 104, 96), (255, 196, 150), ((70, 50, 76), (46, 34, 56)), (26, 20, 34)),
    "garden":  ((96, 140, 168), (214, 224, 206), (255, 248, 226), ((104, 128, 98), (74, 98, 70)), (48, 66, 46)),
    "night":   ((10, 14, 36), (46, 54, 96), (236, 232, 214), ((36, 40, 70), (22, 24, 46)), (14, 14, 28)),
}


def _lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def cover_art(path: Path, scene: str = "dawn", size=(1300, 1838), seed: int = 3) -> Path:
    top, bottom, sun, (far, near), ground = SCENES[scene]
    w, h = size
    rnd = random.Random(seed + len(scene))
    img = Image.new("RGB", size)
    d = ImageDraw.Draw(img)
    horizon = int(h * 0.64)
    for y in range(h):
        t = min(1.0, y / horizon)
        d.line([(0, y), (w, y)], fill=_lerp(top, bottom, t ** 1.4))
    glow = Image.new("L", size, 0)
    gd = ImageDraw.Draw(glow)
    cx, cy = int(w * 0.68), int(h * (0.22 if scene == "night" else 0.5))
    for r in range(int(w * 0.5), 0, -6):
        gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=int(110 * (1 - r / (w * 0.5)) ** 2))
    img = Image.composite(Image.new("RGB", size, sun), img, glow)
    d = ImageDraw.Draw(img)
    r = int(w * (0.035 if scene == "night" else 0.06))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=sun)
    if scene == "night":
        for _ in range(140):
            x, y = rnd.randrange(w), rnd.randrange(int(h * 0.55))
            s = rnd.choice((1, 1, 2, 2, 3))
            d.ellipse([x, y, x + s, y + s], fill=(236, 232, 220))

    def hills(colour, base, amp, freq, phase):
        pts = [(0, h)]
        for x in range(0, w + 20, 20):
            pts.append((x, base + amp * math.sin(x / w * freq * math.pi + phase) + amp * 0.4 * math.sin(x / w * 7 + phase)))
        pts.append((w, h))
        d.polygon(pts, fill=colour)

    hills(far, horizon - 40, 46, 2.2, 0.6)
    hills(near, horizon + 40, 34, 1.4, 2.1)
    # chapel silhouette on the near hill
    bx, by = int(w * 0.28), horizon + 18
    d.rectangle([bx, by - 130, bx + 150, by + 40], fill=ground)
    d.polygon([(bx - 12, by - 128), (bx + 75, by - 210), (bx + 162, by - 128)], fill=ground)
    d.rectangle([bx + 58, by - 300, bx + 92, by - 170], fill=ground)
    d.polygon([(bx + 50, by - 298), (bx + 75, by - 352), (bx + 100, by - 298)], fill=ground)
    d.rectangle([bx + 72, by - 400, bx + 78, by - 350], fill=ground)
    d.rectangle([bx + 62, by - 386, bx + 88, by - 380], fill=ground)
    lit = _lerp(sun, (255, 230, 170), 0.5)
    for i in range(3):
        d.rectangle([bx + 22 + i * 42, by - 90, bx + 38 + i * 42, by - 50], fill=lit if scene in ("evening", "night") else _lerp(ground, sun, 0.25))
    # the artwork carries its own progressive dark gradient towards the bottom, as a cover brief asks for:
    # the composed text sits on it, so the application never needs to add a band of its own
    fade = Image.new("L", size)
    start = int(h * 0.52)
    for y in range(start, h):
        t = (y - start) / (h - start)
        fade.paste(int(255 * min(1.0, (t * t * (3 - 2 * t)) * 1.05)), (0, y, w, y + 1))
    img = Image.composite(Image.new("RGB", size, _lerp(ground, (8, 8, 18), 0.55)), img, fade)
    # fine grain so it reads as a photograph, not a vector
    noise = Image.effect_noise(size, 18).convert("L").filter(ImageFilter.GaussianBlur(0.6))
    img = Image.blend(img, Image.merge("RGB", (noise, noise, noise)), 0.05)
    img.save(path, quality=92)
    return path


def portrait(path: Path, size=(560, 640)) -> Path:
    w, h = size
    img = Image.new("RGB", size)
    d = ImageDraw.Draw(img)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=_lerp((214, 206, 196), (168, 160, 152), y / h))
    tone = (120, 108, 104)
    d.ellipse([w * 0.31, h * 0.16, w * 0.69, h * 0.55], fill=tone)
    d.rounded_rectangle([w * 0.08, h * 0.58, w * 0.92, h * 1.2], radius=int(w * 0.3), fill=(92, 84, 86))
    d.polygon([(w * 0.44, h * 0.58), (w * 0.5, h * 0.7), (w * 0.56, h * 0.58)], fill=(236, 232, 226))
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    img.save(path)
    return path


def qr_code(path: Path, seed: int = 11, modules: int = 29, box: int = 14) -> Path:
    rnd = random.Random(seed)
    size = (modules + 8) * box
    img = Image.new("RGB", (size, size), "white")
    d = ImageDraw.Draw(img)

    def cell(x, y):
        d.rectangle([(x + 4) * box, (y + 4) * box, (x + 5) * box - 1, (y + 5) * box - 1], fill="black")

    finders = [(0, 0), (modules - 7, 0), (0, modules - 7)]
    for x in range(modules):
        for y in range(modules):
            if any(fx - 1 <= x <= fx + 7 and fy - 1 <= y <= fy + 7 for fx, fy in finders):
                continue
            if rnd.random() < 0.48:
                cell(x, y)
    for fx, fy in finders:
        for i in range(7):
            for j in range(7):
                if i in (0, 6) or j in (0, 6) or (2 <= i <= 4 and 2 <= j <= 4):
                    cell(fx + i, fy + j)
    img.save(path)
    return path
