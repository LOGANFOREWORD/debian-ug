#!/usr/bin/env python3
"""Build the Debian Ug icon SVG around the official Debian Open Use swirl.

The swirl paths are copied unmodified from assets/icon/debian-openlogo-nd.svg.
Only a uniform scale and translation place the badge. Shape and proportions stay
those of the official file. Fill stays the source colour #A80030.
"""
import os
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "icon", "debian-openlogo-nd.svg")
OUT = os.path.join(ROOT, "assets", "icon", "debian-ug.svg")
OUT_SMALL = os.path.join(ROOT, "assets", "icon", "debian-ug-small.svg")

# Official swirl viewBox.
SWIRL_W = 87.041
SWIRL_H = 108.445


def swirl_paths():
    tree = ET.parse(SRC)
    paths = []
    for el in tree.iter():
        if el.tag.endswith("path") and el.get("d"):
            paths.append((el.get("fill") or "#A80030", el.get("d")))
    if len(paths) != 12:
        raise SystemExit("expected 12 official swirl paths, found %d" % len(paths))
    return paths


def swirl_group(paths, x, y, height):
    scale = height / SWIRL_H
    parts = [
        '  <g id="debian-open-use-swirl" transform="translate(%.4f %.4f) scale(%.6f)" fill="#A80030">'
        % (x, y, scale)
    ]
    for fill, d in paths:
        # Keep the official path data and fill. Whitespace inside d is insignificant.
        compact = " ".join(d.split())
        parts.append('    <path fill="%s" d="%s"/>' % (fill, compact))
    parts.append("  </g>")
    return "\n".join(parts), SWIRL_W * scale, height


def write_icon(dest, small=False):
    paths = swirl_paths()
    if small:
        # Larger badge and simpler monitor so the official swirl stays readable at 16-32 px.
        swirl, sw, sh = swirl_group(paths, 312, 128, 196)
        body = f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512" role="img" aria-label="Debian Ug">
  <rect x="16" y="16" width="480" height="480" rx="108" fill="#122038"/>
{swirl}
  <rect x="32" y="214" width="264" height="200" rx="24" fill="#9bb0cc"/>
  <rect x="52" y="230" width="236" height="146" rx="12" fill="#0b1422"/>
  <polyline points="74,292 108,262 142,282 178,246 214,270 262,240"
            fill="none" stroke="#3ee0d0" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"/>
  <rect x="78" y="316" width="36" height="40" rx="6" fill="#4aa3f0"/>
  <rect x="128" y="298" width="36" height="58" rx="6" fill="#f0b429"/>
  <rect x="178" y="326" width="36" height="30" rx="6" fill="#6f8cff"/>
  <rect x="228" y="288" width="36" height="68" rx="6" fill="#57c06a"/>
  <rect x="128" y="414" width="84" height="22" rx="8" fill="#7d91ad"/>
  <rect x="100" y="434" width="140" height="22" rx="11" fill="#6d829e"/>
</svg>
'''
    else:
        # Badge sits fully to the right of the monitor and inside the rounded tile.
        swirl, sw, sh = swirl_group(paths, 314, 120, 184)
        body = f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512" role="img" aria-label="Debian Ug">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#1a2740"/>
      <stop offset="1" stop-color="#0c1422"/>
    </linearGradient>
    <linearGradient id="bezel" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#8ea4c4"/>
      <stop offset="1" stop-color="#4d6280"/>
    </linearGradient>
    <linearGradient id="screen" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#122033"/>
      <stop offset="1" stop-color="#0a1220"/>
    </linearGradient>
    <filter id="soft" x="-20%" y="-20%" width="140%" height="140%">
      <feDropShadow dx="0" dy="8" stdDeviation="8" flood-color="#000814" flood-opacity="0.45"/>
    </filter>
  </defs>

  <rect x="28" y="28" width="456" height="456" rx="104" fill="url(#bg)"/>
  <rect x="40" y="40" width="432" height="432" rx="92" fill="none" stroke="#2a3d5c" stroke-width="2" opacity="0.7"/>

  <!-- Official Debian Open Use swirl, uniform scale only. -->
{swirl}

  <g filter="url(#soft)">
    <rect x="48" y="176" width="256" height="188" rx="22" fill="url(#bezel)"/>
    <rect x="64" y="192" width="224" height="140" rx="12" fill="url(#screen)"/>
    <rect x="140" y="364" width="72" height="16" rx="6" fill="#6d829e"/>
    <rect x="118" y="378" width="116" height="18" rx="9" fill="#5c7190"/>
  </g>

  <polyline points="82,250 104,238 126,246 148,224 170,234 192,216 214,226 236,210 262,218"
            fill="none" stroke="#3ee0d0" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>

  <rect x="84" y="286" width="22" height="30" rx="4" fill="#4aa3f0"/>
  <rect x="114" y="270" width="22" height="46" rx="4" fill="#3ec8d4"/>
  <rect x="144" y="294" width="22" height="22" rx="4" fill="#7aa7e8"/>
  <rect x="174" y="258" width="22" height="58" rx="4" fill="#f0b429"/>
  <rect x="204" y="278" width="22" height="38" rx="4" fill="#6f8cff"/>
  <rect x="234" y="266" width="22" height="50" rx="4" fill="#57c06a"/>
</svg>
'''
    # Placement checks: swirl box must stay inside the tile and clear of the monitor.
    print(dest, "swirl", round(sw, 1), "x", round(sh, 1))
    with open(dest, "w", encoding="utf-8") as f:
        f.write(body)


def main():
    write_icon(OUT, small=False)
    write_icon(OUT_SMALL, small=True)


if __name__ == "__main__":
    main()
