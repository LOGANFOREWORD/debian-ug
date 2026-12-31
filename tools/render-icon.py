#!/usr/bin/env python3
"""Export Debian Ug icon PNGs from the SVG masters."""
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICON_DIR = os.path.join(ROOT, "assets", "icon")
ASSETS = os.path.join(ROOT, "assets")
SIZES = (16, 24, 32, 48, 64, 128, 256, 512)


def render(svg, dest, size):
    subprocess.check_call([
        "rsvg-convert", "-w", str(size), "-h", str(size), "-o", dest, svg,
    ])


def main():
    # Rebuild masters from the official swirl before rasterising.
    subprocess.check_call(["python3", os.path.join(ROOT, "tools", "build-icon-svg.py")])
    full = os.path.join(ICON_DIR, "debian-ug.svg")
    small = os.path.join(ICON_DIR, "debian-ug-small.svg")
    for size in SIZES:
        src = small if size <= 32 else full
        dest = os.path.join(ASSETS, "debian-ug-%d.png" % size)
        render(src, dest, size)
        print(dest)
    # Window icon and root copy: 256 px is enough and stays sharp.
    render(full, os.path.join(ASSETS, "debian-ug.png"), 256)
    render(full, os.path.join(ROOT, "debian-ug.png"), 256)
    print("done")


if __name__ == "__main__":
    main()
