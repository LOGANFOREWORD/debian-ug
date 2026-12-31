#!/usr/bin/env python3
"""Render the English Debian Ug banner from the new icon and a real screenshot."""
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "banner.png")
SVG_OUT = os.path.join(ROOT, "assets", "banner.svg")
ICON = os.path.join(ROOT, "assets", "debian-ug-512.png")
SHOT = os.path.join(ROOT, "media", "screenshot-processi.png")
FONT = "/usr/share/fonts/truetype/macos/Inter-Regular.ttf"
FONT_B = "/usr/share/fonts/truetype/macos/Inter-Bold.ttf"

W, H = 1600, 500
CHIPS = ["CPU", "RAM", "GPU", "VRAM", "GTT", "Disks", "Info"]


def font(path, size):
    return ImageFont.truetype(path, size)


def rounded_paste(base, im, xy, radius):
    im = im.convert("RGBA")
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.size[0] - 1, im.size[1] - 1), radius, fill=255)
    base.paste(im, xy, mask)


def main():
    canvas = Image.new("RGB", (W, H), "#0b1220")
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, 10, H), fill="#A80030")

    icon = Image.open(ICON).convert("RGBA").resize((188, 188), Image.Resampling.LANCZOS)
    canvas.paste(icon, (48, 156), icon)

    draw.text((268, 128), "Debian Ug", font=font(FONT_B, 56), fill="#f4f7fb")
    draw.text((270, 200), "A lightweight task manager for Debian 13 (Xfce)", font=font(FONT, 24), fill="#7ddecf")

    x = 270
    y = 252
    chip_font = font(FONT_B, 16)
    chip_boxes = []
    for chip in CHIPS:
        tw = draw.textlength(chip, font=chip_font)
        box = (x, y, x + tw + 22, y + 32)
        draw.rounded_rectangle(box, 8, fill="#1a2b44")
        draw.text((x + 11, y + 6), chip, font=chip_font, fill="#d5e4f5")
        chip_boxes.append((chip, box))
        x += tw + 32

    draw.text(
        (270, 308),
        "GTK 3, /proc and /sys, midnight-blue theme, v1.3.2",
        font=font(FONT, 20),
        fill="#9bb0c7",
    )

    shot = Image.open(SHOT).convert("RGB")
    shot.thumbnail((620, 400), Image.Resampling.LANCZOS)
    shadow = Image.new("RGBA", (shot.size[0] + 28, shot.size[1] + 28), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((10, 12, shot.size[0] + 18, shot.size[1] + 20), 16, fill=(0, 0, 0, 150))
    shadow = shadow.filter(ImageFilter.GaussianBlur(8))
    sx = W - shot.size[0] - 40
    sy = (H - shot.size[1]) // 2
    canvas.paste(shadow, (sx - 12, sy - 8), shadow)
    rounded_paste(canvas, shot, (sx, sy), 14)

    canvas.save(OUT, "PNG")
    print(OUT, canvas.size, "shot", shot.size, "at", sx, sy)

    chip_svg = []
    for chip, (x0, y0, x1, y1) in chip_boxes:
        chip_svg.append(
            f'  <rect x="{x0:.1f}" y="{y0:.1f}" width="{x1-x0:.1f}" height="{y1-y0:.1f}" rx="8" fill="#1a2b44"/>'
        )
        chip_svg.append(
            f'  <text x="{x0+11:.1f}" y="{y0+22:.1f}" font-family="Inter, sans-serif" font-size="16" font-weight="700" fill="#d5e4f5">{chip}</text>'
        )
    svg = f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
  <rect width="{W}" height="{H}" fill="#0b1220"/>
  <rect width="10" height="{H}" fill="#A80030"/>
  <image xlink:href="debian-ug-512.png" x="48" y="156" width="188" height="188"/>
  <text x="268" y="172" font-family="Inter, sans-serif" font-size="56" font-weight="700" fill="#f4f7fb">Debian Ug</text>
  <text x="270" y="222" font-family="Inter, sans-serif" font-size="24" fill="#7ddecf">A lightweight task manager for Debian 13 (Xfce)</text>
{chr(10).join(chip_svg)}
  <text x="270" y="328" font-family="Inter, sans-serif" font-size="20" fill="#9bb0c7">GTK 3, /proc and /sys, midnight-blue theme, v1.3.2</text>
  <image xlink:href="../media/screenshot-processi.png" x="{sx}" y="{sy}" width="{shot.size[0]}" height="{shot.size[1]}"/>
</svg>
'''
    with open(SVG_OUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print(SVG_OUT)


if __name__ == "__main__":
    main()
