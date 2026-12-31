#!/usr/bin/env python3
"""Build the README presentation from real Debian Ug captures.

Uses only the committed screenshots, the live process frames, the new icon
and the banner. Output: media/debian-ug.webp, media/debian-ug.gif, media/debian-ug.mp4.
"""
import os
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, "media")
SOURCE = os.path.join(MEDIA, "source")
W, H = 1280, 720
FPS = 24
FONT = "/usr/share/fonts/truetype/macos/Inter-Regular.ttf"
FONT_B = "/usr/share/fonts/truetype/macos/Inter-Bold.ttf"


def font(path, size):
    return ImageFont.truetype(path, size)


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def fit(im, box_w, box_h):
    im = im.convert("RGB")
    scale = min(box_w / im.size[0], box_h / im.size[1])
    size = (max(1, int(im.size[0] * scale)), max(1, int(im.size[1] * scale)))
    return im.resize(size, Image.Resampling.LANCZOS)


def blank():
    return Image.new("RGB", (W, H), "#0b1220")


def caption(draw, text, y=668):
    f = font(FONT_B, 26)
    tw = draw.textlength(text, font=f)
    x = (W - tw) / 2
    draw.rounded_rectangle((x - 18, y - 10, x + tw + 18, y + 36), 10, fill="#132033")
    draw.text((x, y), text, font=f, fill="#e8eef6")


def paste_center(canvas, im, y=36):
    x = (W - im.size[0]) // 2
    canvas.paste(im, (x, y))


def load_frames():
    frame_dir = os.path.join(SOURCE, "processi-live-frames")
    frames = []
    if os.path.isdir(frame_dir):
        names = sorted(n for n in os.listdir(frame_dir) if n.endswith(".png"))
        for name in names:
            frames.append(Image.open(os.path.join(frame_dir, name)).convert("RGB"))
    if not frames:
        mp4 = os.path.join(SOURCE, "processi-live.mp4")
        tmp = tempfile.mkdtemp(prefix="debian-ug-frames-")
        subprocess.check_call([
            "ffmpeg", "-y", "-i", mp4, os.path.join(tmp, "frame-%03d.png"),
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for name in sorted(os.listdir(tmp)):
            frames.append(Image.open(os.path.join(tmp, name)).convert("RGB"))
    if not frames:
        raise SystemExit("missing live process frames")
    return frames


def live_source(frames, t):
    """Blend neighbouring real capture frames so the 10 fps source plays at 24 fps."""
    pos = max(0.0, min(0.999, t / 10.0)) * (len(frames) - 1)
    i0 = int(pos)
    i1 = min(len(frames) - 1, i0 + 1)
    frac = pos - i0
    if frac < 0.001 or i0 == i1:
        return frames[i0]
    return Image.blend(frames[i0], frames[i1], frac)


def live_frame(frames, t, scale=1.0):
    """Keep the whole real window visible. Zoom is a gentle scale, not a crop."""
    src = live_source(frames, t)
    fitted = fit(src, 1120, 580)
    if abs(scale - 1.0) < 0.001:
        return fitted
    size = (max(1, int(fitted.size[0] * scale)), max(1, int(fitted.size[1] * scale)))
    return fitted.resize(size, Image.Resampling.LANCZOS)


def crossfade(a, b, t):
    return Image.blend(a, b, ease(t))


def render_frames():
    icon = Image.open(os.path.join(ROOT, "assets", "debian-ug-512.png")).convert("RGBA")
    banner = Image.open(os.path.join(ROOT, "assets", "banner.png")).convert("RGB")
    disks = Image.open(os.path.join(MEDIA, "screenshot-dischi.png")).convert("RGB")
    info = Image.open(os.path.join(MEDIA, "screenshot-info.png")).convert("RGB")
    frames = load_frames()
    out = []

    for i in range(int(2.0 * FPS)):
        t = i / (2.0 * FPS)
        canvas = blank()
        draw = ImageDraw.Draw(canvas)
        scale = 0.86 + 0.14 * ease(t)
        side = int(220 * scale)
        ic = icon.resize((side, side), Image.Resampling.LANCZOS)
        alpha = int(80 + 175 * ease(min(1.0, t * 1.6)))
        faded = ic.copy()
        faded.putalpha(Image.eval(ic.getchannel("A"), lambda a: int(a * alpha / 255)))
        canvas.paste(faded, ((W - side) // 2, 150), faded)
        if t > 0.35:
            title_a = ease((t - 0.35) / 0.65)
            col = tuple(int(c * title_a + 11 * (1 - title_a)) for c in (244, 247, 251))
            draw.text((W // 2, 430), "Debian Ug", font=font(FONT_B, 54), fill=col, anchor="mm")
            draw.text(
                (W // 2, 486),
                "Lightweight task manager for Debian 13",
                font=font(FONT, 24),
                fill=col,
                anchor="mm",
            )
        out.append(canvas)

    live_n = int(5.2 * FPS)
    live_imgs = []
    for i in range(live_n):
        t = i / max(1, live_n - 1)
        canvas = blank()
        shot = live_frame(frames, t * 10.0, scale=0.94 + 0.06 * ease(t))
        paste_center(canvas, shot, 36)
        label = "Live CPU / RAM / GPU / VRAM / GTT" if t < 0.55 else "Per-process VRAM and GTT"
        caption(ImageDraw.Draw(canvas), label)
        live_imgs.append(canvas)
        out.append(canvas)

    disks_card = blank()
    paste_center(disks_card, fit(disks, 1180, 600), 28)
    caption(ImageDraw.Draw(disks_card), "Disks: space, reads and writes")
    for i in range(int(0.6 * FPS)):
        out.append(crossfade(live_imgs[-1], disks_card, i / (0.6 * FPS)))
    for _ in range(int(1.6 * FPS)):
        out.append(disks_card.copy())

    info_card = blank()
    paste_center(info_card, fit(info, 1180, 600), 28)
    caption(ImageDraw.Draw(info_card), "One-click updates from GitHub")
    for i in range(int(0.6 * FPS)):
        out.append(crossfade(disks_card, info_card, i / (0.6 * FPS)))
    for _ in range(int(1.5 * FPS)):
        out.append(info_card.copy())

    end = blank()
    ban = fit(banner, 1200, 400)
    paste_center(end, ban, (H - ban.size[1]) // 2)
    for i in range(int(0.6 * FPS)):
        out.append(crossfade(info_card, end, i / (0.6 * FPS)))
    for _ in range(int(1.4 * FPS)):
        out.append(end.copy())

    return out


def main():
    frames = render_frames()
    duration = len(frames) / float(FPS)
    print("frames", len(frames), "duration", round(duration, 2), "fps", FPS)
    tmp = tempfile.mkdtemp(prefix="debian-ug-anim-")
    for i, im in enumerate(frames):
        im.save(os.path.join(tmp, "f-%04d.png" % i))
    mp4 = os.path.join(MEDIA, "debian-ug.mp4")
    webp = os.path.join(MEDIA, "debian-ug.webp")
    gif = os.path.join(MEDIA, "debian-ug.gif")
    subprocess.check_call([
        "ffmpeg", "-y", "-framerate", str(FPS), "-i", os.path.join(tmp, "f-%04d.png"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22", "-movflags", "+faststart", mp4,
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.check_call([
        "ffmpeg", "-y", "-framerate", str(FPS), "-i", os.path.join(tmp, "f-%04d.png"),
        "-c:v", "libwebp", "-lossless", "0", "-q:v", "70", "-loop", "0", "-an", webp,
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.check_call([
        "ffmpeg", "-y", "-i", mp4,
        "-vf", "fps=24,scale=960:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer",
        gif,
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for path in (mp4, webp, gif):
        print(path, os.path.getsize(path))
        if os.path.getsize(path) > 8 * 1024 * 1024:
            raise SystemExit("%s is over 8 MB" % path)


if __name__ == "__main__":
    main()
