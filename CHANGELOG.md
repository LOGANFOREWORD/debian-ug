# Changelog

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
