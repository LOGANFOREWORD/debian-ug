#!/usr/bin/env python3
"""Build the Debian Ug presentation from static real captures.

Every output frame is composed on a 2x canvas with float affine transforms,
then downscaled once with Lanczos. There is no frame-to-frame resampling and
no integer crop. MP4 is 1920x1080 at 60 fps. WebP is 1280x720 at 30 fps.
"""
import os
import subprocess

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, "media")
FONT = "/usr/share/fonts/truetype/macos/Inter-Regular.ttf"
FONT_B = "/usr/share/fonts/truetype/macos/Inter-Bold.ttf"
BG = (11, 18, 32, 255)
DURATION = 15.0
WINDOW_FRAC = 0.86
ZOOM_MAX = 1.08


def font(path, size):
    return ImageFont.truetype(path, size)


def clamp(t, a=0.0, b=1.0):
    return a if t < a else b if t > b else t


def ease_in_out(t):
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def ease_out(t):
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def lerp(a, b, t):
    return a + (b - a) * t


def framed_window(shot, content_w):
    """Rounded screenshot with a soft shadow. content_w is the screenshot width."""
    shot = shot.convert("RGB")
    content_h = int(round(content_w * shot.size[1] / shot.size[0]))
    shot = shot.resize((content_w, content_h), Image.Resampling.LANCZOS)
    radius = max(12, int(round(content_w * 0.012)))
    pad = max(18, int(round(content_w * 0.018)))
    card = Image.new("RGBA", (content_w + pad * 2, content_h + pad * 2), (0, 0, 0, 0))
    shadow = Image.new("RGBA", card.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle(
        (pad, pad + 6, pad + content_w - 1, pad + content_h + 8),
        radius,
        fill=(0, 0, 0, 170),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=max(8, pad // 2)))
    card = Image.alpha_composite(card, shadow)
    mask = Image.new("L", (content_w, content_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, content_w - 1, content_h - 1), radius, fill=255)
    card.paste(shot, (pad, pad), mask)
    return card


def affine_place(src, canvas_size, cx, cy, scale, opacity=1.0):
    """Place src so its centre lands at (cx, cy), scaled uniformly. Float path."""
    if opacity <= 0.001 or scale <= 0.001:
        return Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    sw, sh = src.size
    inv = 1.0 / scale
    # PIL AFFINE maps output (x, y) to source (ax + by + c, dx + ey + f).
    coeffs = (
        inv, 0.0, sw * 0.5 - cx * inv,
        0.0, inv, sh * 0.5 - cy * inv,
    )
    layer = src.transform(
        canvas_size,
        Image.Transform.AFFINE,
        coeffs,
        resample=Image.Resampling.BICUBIC,
        fillcolor=(0, 0, 0, 0),
    )
    if opacity < 0.999:
        alpha = layer.getchannel("A").point(lambda a: int(a * opacity))
        layer.putalpha(alpha)
    return layer


def render_text(text, face, size, fill):
    f = font(face, size)
    dummy = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    bbox = dummy.textbbox((0, 0), text, font=f)
    w = bbox[2] - bbox[0] + 8
    h = bbox[3] - bbox[1] + 8
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4 - bbox[0], 4 - bbox[1]), text, font=f, fill=fill)
    return im


def caption_image(text, size):
    f = font(FONT_B, size)
    dummy = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    bbox = dummy.textbbox((0, 0), text, font=f)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad_x, pad_y = int(size * 0.85), int(size * 0.42)
    w, h = tw + pad_x * 2, th + pad_y * 2
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle((0, 0, w - 1, h - 1), h // 2, fill=(16, 28, 46, 230))
    draw.text((pad_x - bbox[0], pad_y - bbox[1]), text, font=f, fill=(232, 238, 246, 255))
    return im


class Scene:
    def __init__(self, width, height, supersample=2):
        self.out_w = width
        self.out_h = height
        self.ss = supersample
        self.w = width * supersample
        self.h = height * supersample
        self.icon = Image.open(os.path.join(ROOT, "assets", "debian-ug-512.png")).convert("RGBA")
        self.icon = self.icon.resize((1024, 1024), Image.Resampling.LANCZOS)
        glow = self.icon.getchannel("A").filter(ImageFilter.GaussianBlur(28))
        glow_im = Image.new("RGBA", self.icon.size, (62, 196, 214, 0))
        glow_im.putalpha(glow.point(lambda a: int(a * 0.55)))
        self.glow = glow_im
        self.title = render_text("Debian Ug", FONT_B, int(self.h * 0.072), (244, 247, 251, 255))
        self.subtitle = render_text(
            "Lightweight task manager for Debian 13",
            FONT,
            int(self.h * 0.032),
            (125, 222, 207, 255),
        )
        banner = Image.open(os.path.join(ROOT, "assets", "banner.png")).convert("RGBA")
        banner_w = int(self.w * 0.86)
        banner_h = int(round(banner_w * banner.size[1] / banner.size[0]))
        self.banner = banner.resize((banner_w, banner_h), Image.Resampling.LANCZOS)
        content_w = int(round(self.w * WINDOW_FRAC * 1.12))
        self.shots = {
            "processi": framed_window(Image.open(os.path.join(MEDIA, "screenshot-processi.png")), content_w),
            "dischi": framed_window(Image.open(os.path.join(MEDIA, "screenshot-dischi.png")), content_w),
            "info": framed_window(Image.open(os.path.join(MEDIA, "screenshot-info.png")), content_w),
        }
        self.captions = {
            "processi": caption_image("Live CPU, RAM, GPU, VRAM and GTT", int(self.h * 0.028)),
            "dischi": caption_image("Disk space, reads and writes", int(self.h * 0.028)),
            "info": caption_image("Updates from the Info tab", int(self.h * 0.028)),
        }
        # Display scale: framed card width equals WINDOW_FRAC of the canvas at zoom 1.
        self.base_scale = (self.w * WINDOW_FRAC) / self.shots["processi"].size[0]

    def blank(self):
        return Image.new("RGBA", (self.w, self.h), BG)

    def window_layer(self, key, zoom, pan_x, pan_y, opacity):
        card = self.shots[key]
        scale = self.base_scale * zoom
        draw_h = card.size[1] * scale
        # Keep the title bar and tabs inside the frame. Extra height is cropped
        # at the bottom, under the caption, while the window stays >= 85% wide.
        top = self.h * 0.028 + pan_y * self.h
        cx = self.w * 0.5 + pan_x * self.w
        cy = top + draw_h * 0.5
        return affine_place(card, (self.w, self.h), cx, cy, scale, opacity)

    def caption_layer(self, key, opacity):
        if opacity <= 0.001:
            return None
        cap = self.captions[key]
        cx = self.w * 0.5
        cy = self.h * 0.935
        return affine_place(cap, (self.w, self.h), cx, cy, 1.0, opacity)

    def opening(self, t):
        canvas = self.blank()
        # 0.00-0.20 hold dark, then icon ease-out through 1.35 s.
        local = clamp((t - 0.15) / 1.20)
        appear = ease_out(local)
        scale = lerp(0.72, 1.0, appear) * (self.h * 0.34) / self.icon.size[1]
        opacity = appear
        cx, cy = self.w * 0.5, self.h * 0.40
        canvas = Image.alpha_composite(canvas, affine_place(self.glow, (self.w, self.h), cx, cy, scale * 1.08, opacity * 0.9))
        canvas = Image.alpha_composite(canvas, affine_place(self.icon, (self.w, self.h), cx, cy, scale, opacity))
        title_t = ease_out(clamp((t - 0.55) / 0.70))
        slide = (1.0 - title_t) * self.h * 0.025
        canvas = Image.alpha_composite(
            canvas,
            affine_place(self.title, (self.w, self.h), self.w * 0.5, self.h * 0.68 + slide, 1.0, title_t),
        )
        canvas = Image.alpha_composite(
            canvas,
            affine_place(self.subtitle, (self.w, self.h), self.w * 0.5, self.h * 0.76 + slide, 1.0, title_t),
        )
        return canvas

    def shot(self, key, zoom, pan_x, pan_y, caption_opacity):
        canvas = self.blank()
        canvas = Image.alpha_composite(canvas, self.window_layer(key, zoom, pan_x, pan_y, 1.0))
        cap = self.caption_layer(key, caption_opacity)
        if cap is not None:
            canvas = Image.alpha_composite(canvas, cap)
        return canvas

    def end_card(self, opacity):
        canvas = self.blank()
        canvas = Image.alpha_composite(
            canvas,
            affine_place(self.banner, (self.w, self.h), self.w * 0.5, self.h * 0.50, 1.0, opacity),
        )
        return canvas

    def frame_rgba(self, t):
        """Compose one supersampled frame at time t seconds."""
        # Timeline, seconds:
        # 0.0-2.0 opening
        # 2.0-2.5 crossfade to processes
        # 2.5-6.3 Ken Burns processes
        # 6.3-6.8 crossfade to disks, gentle pan
        # 6.8-9.2 disks
        # 9.2-9.7 crossfade to info
        # 9.7-11.6 info
        # 11.6-12.1 crossfade to end card
        # 12.1-14.1 end card hold
        # 14.1-15.0 fade to the opening dark frame
        if t < 2.0:
            return self.opening(t)

        def processes(u):
            zoom = lerp(1.0, ZOOM_MAX, ease_in_out(u))
            cap = ease_out(clamp((u - 0.08) / 0.18))
            if u > 0.92:
                cap *= 1.0 - ease_in_out((u - 0.92) / 0.08)
            return self.shot("processi", zoom, 0.0, lerp(0.0, -0.012, ease_in_out(u)), cap)

        def disks(u):
            pan = lerp(-0.012, 0.012, ease_in_out(u))
            cap = ease_out(clamp(u / 0.12))
            if u > 0.90:
                cap *= 1.0 - ease_in_out((u - 0.90) / 0.10)
            return self.shot("dischi", 1.02, pan, 0.0, cap)

        def info(u):
            cap = ease_out(clamp(u / 0.12))
            if u > 0.90:
                cap *= 1.0 - ease_in_out((u - 0.90) / 0.10)
            return self.shot("info", 1.015, 0.0, 0.0, cap)

        if t < 2.5:
            a = self.opening(2.0)
            b = processes(0.0)
            return Image.blend(a, b, ease_in_out((t - 2.0) / 0.5))
        if t < 6.3:
            return processes((t - 2.5) / 3.8)
        if t < 6.8:
            a = processes(1.0)
            b = disks(0.0)
            return Image.blend(a, b, ease_in_out((t - 6.3) / 0.5))
        if t < 9.2:
            return disks((t - 6.8) / 2.4)
        if t < 9.7:
            a = disks(1.0)
            b = info(0.0)
            return Image.blend(a, b, ease_in_out((t - 9.2) / 0.5))
        if t < 11.6:
            return info((t - 9.7) / 1.9)
        if t < 12.1:
            a = info(1.0)
            b = self.end_card(1.0)
            return Image.blend(a, b, ease_in_out((t - 11.6) / 0.5))
        if t < 14.1:
            return self.end_card(1.0)
        fade = ease_in_out((t - 14.1) / 0.9)
        return Image.blend(self.end_card(1.0), self.blank(), fade)

    def frame(self, t):
        hi = self.frame_rgba(t).convert("RGB")
        return hi.resize((self.out_w, self.out_h), Image.Resampling.LANCZOS)


def encode(scene, fps, dest, kind):
    n = int(round(DURATION * fps))
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", "%dx%d" % (scene.out_w, scene.out_h),
        "-r", str(fps),
        "-i", "-",
    ]
    if kind == "mp4":
        cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium", "-movflags", "+faststart", dest]
    elif kind == "webp":
        cmd += ["-c:v", "libwebp", "-lossless", "0", "-q:v", "64", "-loop", "0", "-an", dest]
    else:
        raise SystemExit(kind)
    err_path = dest + ".ffmpeg.log"
    err_file = open(err_path, "w", encoding="utf-8")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err_file)
    try:
        for i in range(n):
            t = i / float(fps)
            frame = scene.frame(t)
            proc.stdin.write(frame.tobytes())
            if i % fps == 0:
                print(kind, "frame", i, "/", n, flush=True)
        proc.stdin.close()
        code = proc.wait()
    except Exception:
        proc.kill()
        raise
    finally:
        err_file.close()
    if code != 0:
        with open(err_path, encoding="utf-8", errors="replace") as f:
            raise SystemExit(f.read()[-2000:])
    os.remove(err_path)
    print(dest, os.path.getsize(dest))


def save_stills(scene):
    out_dir = os.path.join(MEDIA, "presentation-stills")
    os.makedirs(out_dir, exist_ok=True)
    marks = {
        "01-opening.png": 1.4,
        "02-processi.png": 4.4,
        "03-dischi.png": 8.0,
        "04-end.png": 13.0,
    }
    paths = []
    for name, t in marks.items():
        path = os.path.join(out_dir, name)
        scene.frame(t).save(path, "PNG")
        paths.append(path)
        print(path)
    return paths


def main():
    mp4_scene = Scene(1920, 1080, supersample=2)
    save_stills(mp4_scene)
    encode(mp4_scene, 60, os.path.join(MEDIA, "debian-ug.mp4"), "mp4")
    webp_scene = Scene(1280, 720, supersample=2)
    webp = os.path.join(MEDIA, "debian-ug.webp")
    encode(webp_scene, 30, webp, "webp")
    if os.path.getsize(webp) > 8 * 1024 * 1024:
        raise SystemExit("webp is over 8 MB")
    # GIF stays available for older viewers, rebuilt from the smooth MP4.
    gif = os.path.join(MEDIA, "debian-ug.gif")
    subprocess.check_call([
        "ffmpeg", "-y", "-i", os.path.join(MEDIA, "debian-ug.mp4"),
        "-vf", "fps=15,scale=960:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer",
        gif,
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(gif, os.path.getsize(gif))


if __name__ == "__main__":
    main()
