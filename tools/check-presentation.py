#!/usr/bin/env python3
"""Self-check the presentation for jitter, zoom direction and loop match."""
import os
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageStat

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MP4 = os.path.join(ROOT, "media", "debian-ug.mp4")


def extract(times, dest_dir):
    paths = []
    for i, t in enumerate(times):
        path = os.path.join(dest_dir, "f-%02d.png" % i)
        subprocess.check_call([
            "ffmpeg", "-y", "-ss", "%.4f" % t, "-i", MP4, "-frames:v", "1", path,
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        paths.append(path)
    return paths


def mean_abs(a, b, box):
    da = a.crop(box)
    db = b.crop(box)
    diff = ImageChops.difference(da, db)
    stat = ImageStat.Stat(diff)
    return sum(stat.mean) / len(stat.mean)


def main():
    if not os.path.isfile(MP4):
        raise SystemExit("missing " + MP4)
    tmp = tempfile.mkdtemp(prefix="debian-ug-check-")
    # Background corner stays static while the Processes window pushes in.
    times = [2.6 + i / 60.0 for i in range(12)]
    paths = extract(times, tmp)
    frames = [Image.open(p).convert("RGB") for p in paths]
    corner = (8, 8, 80, 80)
    deltas = [mean_abs(frames[i], frames[i + 1], corner) for i in range(len(frames) - 1)]
    print("static corner mean abs delta", ["%.3f" % d for d in deltas])
    if max(deltas) > 1.5:
        raise SystemExit("static region moved: max delta %.3f" % max(deltas))

    # Zoom must increase: the window edge moves outward, so a band just outside
    # the initial window becomes brighter as the frame grows. Sample the left
    # margin column and require the lit width to be non-decreasing.
    widths = []
    for im in frames:
        px = im.load()
        lit = 0
        y = 80
        for x in range(im.size[0] // 2):
            r, g, b = px[x, y]
            if r + g + b > 90:
                lit = im.size[0] // 2 - x
                break
        widths.append(lit)
    print("left lit extent", widths)
    for a, b in zip(widths, widths[1:]):
        if b + 1 < a:
            raise SystemExit("zoom reversed: %s" % widths)

    loop = extract([0.0, 14.9667], tmp)
    first = Image.open(loop[0]).convert("RGB")
    last = Image.open(loop[1]).convert("RGB")
    loop_delta = mean_abs(first, last, (0, 0, first.size[0], first.size[1]))
    print("loop mean abs delta", "%.3f" % loop_delta)
    if loop_delta > 4.0:
        raise SystemExit("loop frames differ: %.3f" % loop_delta)
    print("ok")


if __name__ == "__main__":
    main()
