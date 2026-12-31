# Debian Ug

![Debian Ug presentation](media/debian-ug.webp)

![Debian Ug banner](assets/banner.png)

**Debian Ug 1.3.3** is a very lightweight GTK 3 task manager for **Debian 13** on **Xfce**. It is built for a mini PC that runs local LLMs on an AMD APU (Radeon 680M). The window shows live CPU, RAM, GPU, VRAM and GTT, plus per-process GPU memory, so you can see how much VRAM, GTT and RAM a model server such as LM Studio or llama.cpp is using.

The interface is in Italian. This README is in English.

Debian Ug is a single Python file. It reads `/proc` and `/sys` directly. It does not use `psutil` and it does not open DRM devices of its own.

The icon shows a system monitor and the official Debian Open Use swirl. Debian Ug is not affiliated with the Debian project.

## What it is for

On a Ryzen mini PC with a Radeon 680M, GPU memory is shared with system RAM. A model server can occupy VRAM and GTT at the same time, and the usual process list does not show that split. Debian Ug puts those numbers on screen:

- live CPU, RAM, GPU, VRAM and GTT
- per-process VRAM and GTT, next to CPU and RAM
- disk space, plus read and write activity
- a self-update from GitHub releases, with no token and no sudo

Idle cost on the reference machine is about **0.4% CPU** and about **70 MiB RAM**.

## Preview

Processes tab, real capture on Debian 13 Xfce (Ryzen 7 7735HS, Radeon 680M):

![Debian Ug Processes tab](media/screenshot-processi.png)

Processes tab with a selected row:

![Debian Ug Processes tab with a selected row](media/screenshot-processi-selezionato.png)

Disks tab:

![Debian Ug Disks tab](media/screenshot-dischi.png)

Info tab:

![Debian Ug Info tab](media/screenshot-info.png)

The presentation above uses the same real captures. A GIF fallback is in [`media/debian-ug.gif`](media/debian-ug.gif), and an MP4 is in [`media/debian-ug.mp4`](media/debian-ug.mp4).

Icon:

![Debian Ug icon](assets/debian-ug-512.png)

## Features

- **Five cards always visible**: CPU (percent, frequency, load, temperature and one square per logical core), RAM with frequency, GPU, GTT and disk. Each memory card shows **used / total / free**.
- **Two-minute charts** for CPU, RAM, VRAM, GTT and disk occupancy.
- **Process table** with PID, name, user, CPU %, RAM, GPU %, VRAM and GTT. You can filter, sort, open details and end a process after confirmation.
- **Disks tab**: capacity of `/` and `/boot/efi`, a read/write chart, and free space over time.
- **Info tab**: aligned cards for the installed version, Debian Ug's own CPU and RAM, the update check against `LOGANFOREWORD/debian-ug`, and install of the new release. The footprint is read from `/proc/self` on the existing refresh. The update uses no token, keeps a backup, replaces the app files and icons, and restarts Debian Ug. It does not delete models.
- **Single instance**: a second launch raises the window that is already open. `--dischi` opens Disks, `--info` opens Info.
- **Refresh every 2 seconds**.
- **Midnight-blue theme**, close to the icon colours.

## Resource use

Measured on `python3 k16-taskmanager.py`, window open, Processes tab, 2 s interval. Idle CPU sample: 8.000 seconds. Same Xvfb method before and after 1.3.0.

| Item | 1.2.0 | 1.3.0 |
|---|---|---|
| Process RSS | 70 404 KiB (68.8 MiB) | 71 316 KiB (69.6 MiB) |
| Threads | 6 | 5 |
| Mean idle CPU (8.000 s) | 1.375 % | 0.375 % |

1.3.0 uses about a quarter of the idle CPU of 1.2.0. RSS stays around 70 MiB. Later releases keep that collection path.

## Requirements

| Item | Value |
|---|---|
| System | Debian 13 (trixie). Test reference: Debian 13.8, Xfce |
| Python | 3.9 or newer. Test reference: Python 3.13.5 |
| Packages | `python3`, `python3-gi`, `python3-gi-cairo`, `gir1.2-gtk-3.0`, `python3-cairo` |
| Libraries | GTK 3, PyGObject, Cairo |
| RAM | at least 128 MiB free for the application |
| Disk | at least 2 MiB for the program, icon and launcher |
| Graphics | an X11 session. Test reference: Xfce on X11 |
| Kernel | `/proc` and `/sys` mounted |

GPU, VRAM and GTT appear when the driver exposes the matching nodes. If a node is missing, the card shows `n/d`. RAM frequency appears only when the system makes it readable.

## Privacy

Debian Ug reads only `/proc` and `/sys` for monitoring. It makes no network connection except the optional update check and download from GitHub releases, started from the Info tab or `--check-update`. There is no telemetry.

## Install

One command, no clone:

```bash
curl -fsSL https://github.com/LOGANFOREWORD/debian-ug/releases/latest/download/install.sh | bash
```

Then start `~/.local/bin/debian-ug` or **Applications → System → Debian Ug**.

The same installer, from the project folder:

```bash
chmod +x install.sh uninstall.sh build-deb.sh pack-release.sh
./install.sh
```

Without root, `install.sh` installs or updates the current user:

- `~/.local/bin/debian-ug`
- `~/.local/lib/debian-ug/` (program, version, icon)
- a compatibility copy in `~/bin/`, also used by the GitHub update
- icons in `~/.local/share/icons/hicolor/`
- launcher `~/.local/share/applications/debian-ug.desktop`

Running `./install.sh` again updates the files already installed.

If the GTK packages are missing:

```bash
sudo apt update
sudo apt install python3 python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-cairo
```

The user installer does not ask for sudo.

System install, as root:

```bash
sudo ./install.sh --system
```

Or with the release `.deb`:

```bash
sudo apt install ./debian-ug_1.3.3_all.deb
```

Start:

```bash
debian-ug
debian-ug --dischi
debian-ug --info
debian-ug --check-update
```

### `.deb` package

```bash
./build-deb.sh
./pack-release.sh
```

Release files: `https://github.com/LOGANFOREWORD/debian-ug/releases`

## Update

From the Info tab, **Controlla aggiornamenti** then **Aggiorna da GitHub**. The same check from a terminal:

```bash
debian-ug --check-update
```

Or run the install command again. It replaces the installed files and keeps a backup.

## Uninstall

User install:

```bash
./uninstall.sh
```

To also remove the legacy copy in `~/bin`:

```bash
./uninstall.sh --purge-live
```

Or:

```bash
./install.sh --uninstall --purge-live
```

`.deb` package:

```bash
sudo apt remove debian-ug
```

System install:

```bash
sudo ./install.sh --system --uninstall
```

## Run from source

```bash
python3 k16-taskmanager.py
python3 k16-taskmanager.py --dischi
python3 k16-taskmanager.py --info
python3 k16-taskmanager.py --dump
python3 k16-taskmanager.py --check-update
```

`--dump` prints a text summary without opening the window.
`--check-update` reads the published GitHub version, with no token.

## Rebuild the graphics

```bash
python3 tools/render-icon.py
python3 tools/render-banner.py
python3 tools/make-presentation.py
```

The presentation script uses the real screenshots in `media/`, the icon and the banner. It renders 1920x1080 at 60 fps and 1280x720 at 30 fps from 2x masters.

## Files

| File | Contents |
|---|---|
| `k16-taskmanager.py` | The whole application |
| `VERSION` | Published version, read by the Info tab |
| `CHANGELOG.md` | Release notes |
| `debian-ug.png` | Window icon |
| `debian-ug.desktop` | Menu launcher |
| `install.sh` | Debian installer, including the one-line install |
| `uninstall.sh` | Uninstaller |
| `build-deb.sh` | Builds the `.deb` |
| `pack-release.sh` | Builds `.deb`, source tarball and SHA256SUMS |
| `assets/` | Icons 16–512 px, SVG masters and banner |
| `media/` | Real screenshots and the presentation animation |
| `tools/` | Scripts that export the icon, banner and animation |

## Changelog

### 1.3.3 - 31 December 2026

- Info tab laid out as midnight-blue cards, with Debian Ug's own CPU and RAM.
- Installed window, menu and hicolor icons use the official Debian Open Use swirl. Upgrade rebuilds the icon cache.
- Version 1.3.3.

### 1.3.2 - 31 December 2026

- New icon: the Debian-style swirl stays fully inside the rounded square, with smooth arcs and no clipped edges. PNG sizes 16 through 512, plus a simplified master for 16, 24 and 32 px.
- New English banner for v1.3.2, with the new icon and a real Processes screenshot.
- README rewritten in English, with real v1.3.1 screenshots from the mini PC and a presentation animation built from those captures.
- Application behaviour and the Italian interface are unchanged.

### 1.3.1 - 30 December 2026

- The top of the CPU card uses the same background as the RAM, GPU, GTT and disk cards.
- Core squares restored as in 1.2.0: one square per logical CPU, a 4x4 grid on the K16, coloured by load, with no box around them.

### 1.3.0 - 30 December 2026

- Process table header no longer uses a contrasting band.
- Lighter collection: fewer `/proc` files per process, cached hardware readings, labels and table updated only when they change or the tab is visible.
- New installer: user install without sudo, update over an existing install, uninstall, `.deb` package, menu entry and icon. Debian 13 also needs `python3-gi-cairo` for the charts.

### 1.2.0 - 29 December 2026

- Single logo, core squares, RAM frequency, Info tab with GitHub updates.

## Notes

- The application interface is in Italian.
- An X11 graphical session is required.
- Updates are checked and installed from the **Info** tab, against `https://github.com/LOGANFOREWORD/debian-ug`.
- The name **Debian Ug** is the application name. Debian Ug is not affiliated with the Debian project.

## Debian logo

The swirl in the icon, banner and presentation is the Debian Open Use Logo, the swirl only, without the Debian wordmark.

Debian Open Use Logo, Copyright (c) 1999 Software in the Public Interest, Inc. Released under the GNU Lesser General Public License, version 3 or later, and under Creative Commons Attribution-ShareAlike 3.0. Source: https://www.debian.org/logos/

The vector paths in `assets/icon/debian-openlogo-nd.svg` are the official `openlogo-nd.svg` file. The icon places that swirl with a uniform scale and a translation only. Shape, proportions and the source fill `#A80030` are unchanged.

Debian Ug is not affiliated with the Debian project.
