#!/usr/bin/env python3
"""Generate the site's 1200x630 default social preview image."""
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import math

W, H = 1200, 630
im = Image.new("RGB", (W, H))
px = im.load()
for y in range(H):
    t = y / max(1, H - 1)
    color = (int(8 + 8*t), int(24 + 16*t), int(45 + 20*t))
    for x in range(W):
        px[x, y] = color

d = ImageDraw.Draw(im, "RGBA")
# Subtle geometric newsroom texture.
for x in range(-H, W, 90):
    d.line((x, 0, x + H, H), fill=(70, 120, 160, 28), width=2)
for y in range(0, H, 72):
    d.line((0, y, W, y), fill=(90, 130, 170, 18), width=1)
# World-map inspired globe.
for r in (118, 155, 192):
    d.ellipse((835-r, 185-r, 835+r, 185+r), outline=(65, 135, 190, 100), width=3)
d.arc((690, 35, 980, 335), 65, 295, fill=(120, 180, 220, 130), width=3)
d.arc((735, -5, 935, 375), 0, 360, fill=(120, 180, 220, 80), width=2)
# Moroccan red emblem and green star.
d.ellipse((82, 92, 340, 350), fill=(174, 20, 38, 255), outline=(245, 85, 85, 255), width=6)
pts = []
for i in range(10):
    a = -math.pi/2 + i*math.pi/5
    r = 92 if i % 2 == 0 else 38
    pts.append((211 + math.cos(a)*r, 221 + math.sin(a)*r))
d.line(pts + [pts[0]], fill=(0, 150, 82, 255), width=9, joint="curve")
# Brand typography.
font_bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
font_regular = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()
d.text((380, 205), "NewsMorocco", font=font(font_bold, 92), fill=(255,255,255,255), stroke_width=1, stroke_fill=(3,12,25,255))
d.rounded_rectangle((390, 328, 1015, 402), radius=18, fill=(178, 25, 42, 245))
d.text((425, 345), "MOROCCO & WORLD NEWS", font=font(font_bold, 34), fill=(255,255,255,255))
arabic = "أخبار المغرب والعالم"
d.text((425, 430), arabic, font=font(font_regular, 42), fill=(238,245,250,255), direction="rtl", language="ar")
# Red and green broadcast ribbons.
d.polygon([(0, 530), (1200, 410), (1200, 465), (0, 585)], fill=(185, 25, 42, 235))
d.polygon([(0, 585), (1200, 465), (1200, 495), (0, 615)], fill=(0, 112, 72, 235))
Path("og-default.jpg").write_bytes(b"")
im.save("og-default.jpg", "JPEG", quality=88, optimize=True, progressive=True)
print("Generated og-default.jpg: 1200x630")
