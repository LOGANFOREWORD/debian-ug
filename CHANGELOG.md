# Changelog

## 1.3.3 - 31 December 2026

- Info tab rebuilt with aligned midnight-blue cards that fill the window: version and icon, Debian Ug CPU and RAM with a 2 minute sparkline, updates, system details, how the update works, and credits. The footprint is read from `/proc/self` on the existing 2 second refresh, with no extra timer.
- Installed icons use the official Debian Open Use swirl. The installer and the in-app update replace the hicolor icons and rebuild the icon cache, so an upgrade from 1.3.1 or 1.3.2 does not keep the old icon.
- Version 1.3.3 in the Info tab, installer, banner and package.

## 1.3.2 - 31 December 2026

- New icon: the swirl stays fully inside the rounded square, with smooth arcs and no clipped edges. Exported at 16, 24, 32, 48, 64, 128, 256 and 512 px.
- New English banner for v1.3.2, using the new icon and a real Processes screenshot.
- README rewritten in English, with real screenshots from the Debian 13 Xfce mini PC and a presentation animation built from those captures.
- Application behaviour and the Italian interface are unchanged.

## 1.3.1 - 30 December 2026

- The top of the CPU card uses the same background as the RAM, GPU, GTT and disk cards. The darker rectangle behind the percentage, frequency, load, temperature and core squares is gone.
- Core squares restored as in 1.2.0: one square per logical CPU, a 4x4 grid on the K16, coloured by load, with no box around them.

## 1.3.0 - 30 December 2026

- Removed the contrasting band on the process table header (PID, Name, User, CPU %, RAM, GPU %, VRAM, GTT).
- Removed the contrasting box around the CPU core squares. The squares remain.
- Process row colours stay as in 1.2.0.
- Lighter collection: fewer `/proc` files per process, cached hwmon, CPU frequencies, disks and DRM clients, icons loaded once, labels and table updated only when they change or the tab is visible.
- New installer: user install without sudo, update over an existing install, uninstall, `.deb` package, menu entry and icon. Debian 13 also needs `python3-gi-cairo` for the charts. One command:
  `curl -fsSL https://github.com/LOGANFOREWORD/debian-ug/releases/latest/download/install.sh | bash`

## 1.2.0 - 29 December 2026

- Single logo, core squares, RAM frequency, Info tab with GitHub updates.
