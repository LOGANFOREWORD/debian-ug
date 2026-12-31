#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Debian Ug - Task Manager leggero, monitor prestazioni e dischi per
Debian 13 con sessione grafica X11 (Xfce).

Un solo file, GTK 3 + PyGObject + Cairo, lettura diretta di /proc e /sys.
Nessuna dipendenza esterna (psutil facoltativo, non usato).

Uso:
    python3 k16-taskmanager.py             # avvia la GUI
    python3 k16-taskmanager.py --dischi    # apre la scheda Dischi
    python3 k16-taskmanager.py --info      # apre la scheda Info
    python3 k16-taskmanager.py --sort pid  # ordina la tabella processi
    python3 k16-taskmanager.py --massimizza
    python3 k16-taskmanager.py --dump      # stampa un riepilogo testuale
    python3 k16-taskmanager.py --check-update  # controlla GitHub senza GUI

Icona: cerca debian-ug.png accanto allo script, in ~/bin e nel tema hicolor.
"""

import os
import re
import sys
import time
import glob
import pwd
import math
import json
import shutil
import zipfile
import hashlib
import tempfile
import threading
import subprocess
import urllib.error
import urllib.request

APP_NAME = "Debian Ug"
APP_VERSION = "1.3.3"
GITHUB_REPO = "LOGANFOREWORD/debian-ug"
GITHUB_API = "https://api.github.com/repos/" + GITHUB_REPO
GITHUB_RAW_VERSION = "https://raw.githubusercontent.com/%s/main/VERSION" % GITHUB_REPO
GITHUB_RAW_PY = "https://raw.githubusercontent.com/%s/main/k16-taskmanager.py" % GITHUB_REPO
GITHUB_ZIP_MAIN = "https://github.com/%s/archive/refs/heads/main.zip" % GITHUB_REPO
GITHUB_TAGS = GITHUB_API + "/tags"
USER_AGENT = "DebianUg/%s" % APP_VERSION

# -----------------------------------------------------------------------------
# Percorsi di sistema
# -----------------------------------------------------------------------------
PROC = "/proc"
SYS = "/sys"
CPUINFO = PROC + "/cpuinfo"
MEMINFO = PROC + "/meminfo"
STAT = PROC + "/stat"
LOADAVG = PROC + "/loadavg"
HWMON_GLOB = SYS + "/class/hwmon/hwmon*"
DRM_BASE = SYS + "/class/drm/card0/device"

KIB = 1024.0
MIB = 1024.0 ** 2
GIB = 1024.0 ** 3


# -----------------------------------------------------------------------------
# Piccoli helper
# -----------------------------------------------------------------------------
def _read(path):
    """Legge un file testuale. Ritorna None se non leggibile."""
    try:
        with open(path, "r") as f:
            return f.read()
    except Exception:
        return None


def _read_bytes(path, limit=65536):
    """Legge pochi KiB da un file di /proc o /sys. None se non leggibile."""
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return None
    try:
        chunks = []
        remaining = limit
        while remaining > 0:
            buf = os.read(fd, remaining if remaining < 8192 else 8192)
            if not buf:
                break
            chunks.append(buf)
            remaining -= len(buf)
        return b"".join(chunks)
    except OSError:
        return None
    finally:
        os.close(fd)


def _read_text_fast(path, limit=65536):
    raw = _read_bytes(path, limit=limit)
    if raw is None:
        return None
    return raw.decode("utf-8", "replace")


def _read_int(path):
    """Legge un intero da un file. Ritorna None se assente/non leggibile."""
    txt = _read(path)
    if txt is None:
        return None
    txt = txt.strip()
    if not txt:
        return None
    try:
        return int(txt)
    except ValueError:
        return None


def _read_float(path):
    txt = _read(path)
    if txt is None:
        return None
    txt = txt.strip()
    if not txt:
        return None
    try:
        return float(txt)
    except ValueError:
        return None


def installed_version():
    """Versione installata: file VERSION accanto allo script, altrimenti APP_VERSION."""
    here = os.path.dirname(os.path.abspath(__file__))
    home = os.path.expanduser("~")
    for path in (
        os.path.join(here, "VERSION"),
        os.path.join(home, ".local", "lib", "debian-ug", "VERSION"),
        os.path.join(home, "bin", "VERSION"),
        "/usr/lib/debian-ug/VERSION",
        "/usr/local/lib/debian-ug/VERSION",
    ):
        txt = _read(path)
        if txt:
            ver = txt.strip().split()[0]
            if re.match(r"^\d+(\.\d+)*$", ver):
                return ver
    return APP_VERSION


def parse_version(text):
    """Converte '1.2.0' o 'v1.2.0' in tupla di interi. None se non valida."""
    if not text:
        return None
    text = str(text).strip()
    if text.lower().startswith("v"):
        text = text[1:]
    parts = []
    for tok in text.split("."):
        if not tok.isdigit():
            return None
        parts.append(int(tok))
    return tuple(parts) if parts else None


def version_newer(remote, local):
    a = parse_version(remote)
    b = parse_version(local)
    if a is None or b is None:
        return False
    n = max(len(a), len(b))
    a = a + (0,) * (n - len(a))
    b = b + (0,) * (n - len(b))
    return a > b


def _http_get(url, timeout=12, max_bytes=12 * 1024 * 1024):
    """GET HTTPS verso GitHub. Nessun token, solo URL pubblici."""
    if not (url.startswith("https://api.github.com/")
            or url.startswith("https://raw.githubusercontent.com/")
            or url.startswith("https://github.com/")
            or url.startswith("https://codeload.github.com/")
            or url.startswith("https://objects.githubusercontent.com/")):
        raise ValueError("URL non consentito")
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json, application/octet-stream, text/plain, */*",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("risposta troppo grande")
        return data, dict(resp.headers), getattr(resp, "status", 200)


def check_github_update():
    """
    Controlla GitHub se esiste una versione piu' nuova.
    Ritorna un dict con chiavi: ok, local, remote, newer, source, message, zip_url.
    """
    local = installed_version()
    result = {
        "ok": False,
        "local": local,
        "remote": None,
        "newer": False,
        "source": None,
        "message": "",
        "zip_url": GITHUB_ZIP_MAIN,
        "deb_url": None,
        "notes": "",
    }
    # 1) release ufficiale, se esiste
    try:
        raw, _hdrs, _st = _http_get(GITHUB_API + "/releases/latest", timeout=10, max_bytes=512 * 1024)
        info = json.loads(raw.decode("utf-8", "replace"))
        tag = (info.get("tag_name") or "").strip()
        remote = tag[1:] if tag.lower().startswith("v") else tag
        if parse_version(remote):
            result["remote"] = remote
            result["source"] = "release"
            result["notes"] = (info.get("name") or tag)
            zip_url = info.get("zipball_url") or GITHUB_ZIP_MAIN
            deb_url = None
            for asset in info.get("assets") or []:
                name = (asset.get("name") or "").lower()
                url = asset.get("browser_download_url") or ""
                if not url.startswith("https://"):
                    continue
                if name.endswith(".deb") and deb_url is None:
                    deb_url = url
                elif name.endswith(".zip"):
                    zip_url = url
            result["zip_url"] = zip_url
            result["deb_url"] = deb_url
            result["ok"] = True
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            result["message"] = "GitHub release: HTTP %s" % exc.code
    except Exception as exc:
        result["message"] = "GitHub release: %s" % exc

    # 2) file VERSION sul ramo main. Il parametro evita una 404 rimasta in cache CDN.
    if not result["ok"]:
        try:
            raw, _hdrs, _st = _http_get(
                GITHUB_RAW_VERSION + "?t=%d" % int(time.time()),
                timeout=10, max_bytes=4096)
            remote = raw.decode("utf-8", "replace").strip().split()[0]
            if parse_version(remote):
                result["remote"] = remote
                result["source"] = "VERSION"
                result["zip_url"] = GITHUB_ZIP_MAIN
                result["ok"] = True
        except urllib.error.HTTPError as exc:
            result["message"] = "GitHub VERSION: HTTP %s" % exc.code
        except Exception as exc:
            result["message"] = "GitHub VERSION: %s" % exc

    # 3) APP_VERSION nel file principale del ramo main
    if not result["ok"]:
        try:
            raw, _hdrs, _st = _http_get(
                GITHUB_RAW_PY + "?t=%d" % int(time.time()),
                timeout=12, max_bytes=512 * 1024)
            body = raw.decode("utf-8", "replace")
            m = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', body, re.M)
            remote = m.group(1) if m else ""
            if parse_version(remote):
                result["remote"] = remote
                result["source"] = "APP_VERSION"
                result["zip_url"] = GITHUB_ZIP_MAIN
                result["ok"] = True
        except urllib.error.HTTPError as exc:
            result["message"] = "GitHub APP_VERSION: HTTP %s" % exc.code
        except Exception as exc:
            result["message"] = "GitHub APP_VERSION: %s" % exc

    if not result["ok"]:
        if not result["message"]:
            result["message"] = "Impossibile leggere la versione su GitHub."
        return result

    result["newer"] = version_newer(result["remote"], local)
    if result["newer"]:
        result["message"] = "Disponibile aggiornamento %s (installata %s)." % (result["remote"], local)
    else:
        result["message"] = "Debian Ug e' aggiornato (versione %s)." % local
    return result


def _safe_zip_members(zf):
    names = []
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if name.startswith("/") or ".." in name.split("/"):
            raise ValueError("archivio con percorsi non sicuri")
        names.append(name)
    return names


def _find_zip_file(names, filename):
    filename = filename.lower()
    hits = [n for n in names if n.lower().endswith("/" + filename) or n.lower() == filename]
    hits.sort(key=lambda n: n.count("/"))
    return hits[0] if hits else None


def apply_github_update(zip_url=None):
    """
    Scarica lo zip da GitHub e installa i file nella home utente.
    Non usa token e non chiede sudo. Fa backup prima di sovrascrivere.
    Ritorna (ok, messaggio).
    """
    url = zip_url or GITHUB_ZIP_MAIN
    home = os.path.expanduser("~")
    tmpdir = tempfile.mkdtemp(prefix="debian-ug-upd-")
    try:
        raw, _hdrs, _st = _http_get(url, timeout=40, max_bytes=20 * 1024 * 1024)
        zip_path = os.path.join(tmpdir, "update.zip")
        with open(zip_path, "wb") as f:
            f.write(raw)
        extract_dir = os.path.join(tmpdir, "src")
        os.makedirs(extract_dir, exist_ok=True)
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = _safe_zip_members(zf)
            zf.extractall(extract_dir)
        py_name = _find_zip_file(names, "k16-taskmanager.py")
        if not py_name:
            return False, "Nello zip GitHub manca k16-taskmanager.py."
        src_root = os.path.join(extract_dir, os.path.dirname(py_name))
        new_py = os.path.join(src_root, "k16-taskmanager.py")
        if not os.path.isfile(new_py):
            return False, "File applicazione non trovato dopo l'estrazione."
        with open(new_py, "r", encoding="utf-8", errors="replace") as f:
            body = f.read()
        if "Debian Ug" not in body and "DebianUgWindow" not in body:
            return False, "Il file scaricato non sembra Debian Ug."

        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = os.path.join(home, ".local", "share", "debian-ug", "backup-update-" + stamp)
        os.makedirs(backup, exist_ok=True)
        targets = [
            os.path.join(home, "bin", "k16-taskmanager.py"),
            os.path.join(home, ".local", "lib", "debian-ug", "k16-taskmanager.py"),
            os.path.join(home, "bin", "debian-ug.png"),
            os.path.join(home, "bin", "VERSION"),
            os.path.join(home, ".local", "lib", "debian-ug", "VERSION"),
        ]
        for path in targets:
            if os.path.isfile(path):
                shutil.copy2(path, os.path.join(backup, os.path.basename(path) + "." + hashlib.sha1(path.encode()).hexdigest()[:8]))

        os.makedirs(os.path.join(home, "bin"), exist_ok=True)
        os.makedirs(os.path.join(home, ".local", "lib", "debian-ug"), exist_ok=True)
        dest_py = [
            os.path.join(home, "bin", "k16-taskmanager.py"),
            os.path.join(home, ".local", "lib", "debian-ug", "k16-taskmanager.py"),
        ]
        # se l'app gira da /usr ed e' scrivibile, aggiorna anche quella copia
        for extra in ("/usr/lib/debian-ug/k16-taskmanager.py", "/usr/local/lib/debian-ug/k16-taskmanager.py"):
            if os.path.isfile(extra) and os.access(extra, os.W_OK):
                dest_py.append(extra)
        running = os.path.abspath(__file__)
        if os.path.isfile(running) and os.access(running, os.W_OK) and running not in dest_py:
            dest_py.append(running)
        for dest in dest_py:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(prefix=".debian-ug-", dir=os.path.dirname(dest) or ".")
            os.close(fd)
            try:
                shutil.copy2(new_py, tmp_path)
                os.chmod(tmp_path, 0o755)
                os.replace(tmp_path, dest)
            except Exception:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
                raise

        ver_src = os.path.join(src_root, "VERSION")
        remote_ver = None
        if os.path.isfile(ver_src):
            with open(ver_src, encoding="utf-8", errors="replace") as f:
                remote_ver = f.read().strip().split()[0]
        else:
            m = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', body, re.M)
            remote_ver = m.group(1) if m else None
        if remote_ver and parse_version(remote_ver):
            for dest in (
                os.path.join(home, "bin", "VERSION"),
                os.path.join(home, ".local", "lib", "debian-ug", "VERSION"),
            ):
                with open(dest, "w", encoding="utf-8") as f:
                    f.write(remote_ver + "\n")

        icon_name = _find_zip_file(names, "debian-ug.png")
        if icon_name:
            icon_src = os.path.join(extract_dir, icon_name)
            if os.path.isfile(icon_src):
                shutil.copy2(icon_src, os.path.join(home, "bin", "debian-ug.png"))
                shutil.copy2(icon_src, os.path.join(home, ".local", "lib", "debian-ug", "debian-ug.png"))
                for size in (16, 24, 32, 48, 64, 128, 256, 512):
                    sized = _find_zip_file(names, "debian-ug-%d.png" % size)
                    src_icon = os.path.join(extract_dir, sized) if sized else icon_src
                    dest_dir = os.path.join(home, ".local", "share", "icons", "hicolor",
                                            "%dx%d" % (size, size), "apps")
                    os.makedirs(dest_dir, exist_ok=True)
                    if os.path.isfile(src_icon):
                        shutil.copy2(src_icon, os.path.join(dest_dir, "debian-ug.png"))
                pix_dir = os.path.join(home, ".local", "share", "pixmaps")
                os.makedirs(pix_dir, exist_ok=True)
                shutil.copy2(icon_src, os.path.join(pix_dir, "debian-ug.png"))
                refresh_user_icon_cache()

        launcher = os.path.join(home, "bin", "debian-ug")
        with open(launcher, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\nexec python3 \"%s/bin/k16-taskmanager.py\" \"$@\"\n" % home)
        os.chmod(launcher, 0o755)
        return True, ("Aggiornamento installato. Backup in %s. "
                      "Riavvio di Debian Ug in corso." % backup)
    except Exception as exc:
        return False, "Aggiornamento non riuscito: %s" % exc
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def apply_github_deb(deb_url):
    """Scarica il .deb della release e lo installa. sudo solo se non chiede password."""
    if not deb_url:
        return False, "Nessun pacchetto .deb nella release GitHub."
    home = os.path.expanduser("~")
    tmpdir = tempfile.mkdtemp(prefix="debian-ug-deb-")
    try:
        raw, _hdrs, _st = _http_get(deb_url, timeout=40, max_bytes=20 * 1024 * 1024)
        deb_path = os.path.join(tmpdir, "debian-ug.deb")
        with open(deb_path, "wb") as f:
            f.write(raw)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = os.path.join(home, ".local", "share", "debian-ug", "backup-update-" + stamp)
        os.makedirs(backup, exist_ok=True)
        live = os.path.join(home, "bin", "k16-taskmanager.py")
        if os.path.isfile(live):
            shutil.copy2(live, os.path.join(backup, "k16-taskmanager.py"))
        try:
            subprocess.check_call(
                ["sudo", "-n", "apt-get", "install", "-y", deb_path],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
            return True, ("Pacchetto .deb installato con apt. Backup in %s. "
                          "Riavvio di Debian Ug in corso." % backup)
        except Exception:
            pass
        extract_dir = os.path.join(tmpdir, "root")
        os.makedirs(extract_dir, exist_ok=True)
        subprocess.check_call(["dpkg-deb", "-x", deb_path, extract_dir], timeout=30)
        new_py = os.path.join(extract_dir, "usr", "lib", "debian-ug", "k16-taskmanager.py")
        if not os.path.isfile(new_py):
            return False, "Nel pacchetto .deb manca k16-taskmanager.py."
        os.makedirs(os.path.join(home, "bin"), exist_ok=True)
        os.makedirs(os.path.join(home, ".local", "lib", "debian-ug"), exist_ok=True)
        for dest in (
            os.path.join(home, "bin", "k16-taskmanager.py"),
            os.path.join(home, ".local", "lib", "debian-ug", "k16-taskmanager.py"),
        ):
            shutil.copy2(new_py, dest)
            os.chmod(dest, 0o755)
        ver_src = os.path.join(extract_dir, "usr", "lib", "debian-ug", "VERSION")
        if os.path.isfile(ver_src):
            for dest in (
                os.path.join(home, "bin", "VERSION"),
                os.path.join(home, ".local", "lib", "debian-ug", "VERSION"),
            ):
                shutil.copy2(ver_src, dest)
        icon_src = os.path.join(extract_dir, "usr", "lib", "debian-ug", "debian-ug.png")
        if os.path.isfile(icon_src):
            shutil.copy2(icon_src, os.path.join(home, "bin", "debian-ug.png"))
            lib_icon = os.path.join(home, ".local", "lib", "debian-ug", "debian-ug.png")
            os.makedirs(os.path.dirname(lib_icon), exist_ok=True)
            shutil.copy2(icon_src, lib_icon)
        install_user_icons_from_dir(extract_dir)
        return True, ("Pacchetto .deb estratto nella home, senza sudo. Backup in %s. "
                      "Riavvio di Debian Ug in corso." % backup)
    except Exception as exc:
        return False, "Installazione .deb non riuscita: %s" % exc
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def refresh_user_icon_cache():
    """Ricostruisce la cache icone utente, cosi' il menu non tiene l'icona vecchia."""
    icons = os.path.join(os.path.expanduser("~"), ".local", "share", "icons", "hicolor")
    if not os.path.isdir(icons):
        return
    cache = os.path.join(icons, "icon-theme.cache")
    try:
        if os.path.isfile(cache):
            os.remove(cache)
    except OSError:
        pass
    try:
        subprocess.check_call(
            ["gtk-update-icon-cache", "-f", "-t", icons],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
    except Exception:
        pass


def install_user_icons_from_dir(src_root):
    """Copia le icone hicolor 16-512 dalla cartella estratta, se presenti."""
    home = os.path.expanduser("~")
    copied = False
    for size in (16, 24, 32, 48, 64, 128, 256, 512):
        candidates = (
            os.path.join(src_root, "assets", "debian-ug-%d.png" % size),
            os.path.join(src_root, "usr", "share", "icons", "hicolor",
                         "%dx%d" % (size, size), "apps", "debian-ug.png"),
        )
        src = next((path for path in candidates if os.path.isfile(path)), None)
        if not src:
            continue
        dest_dir = os.path.join(home, ".local", "share", "icons", "hicolor",
                                "%dx%d" % (size, size), "apps")
        os.makedirs(dest_dir, exist_ok=True)
        shutil.copy2(src, os.path.join(dest_dir, "debian-ug.png"))
        copied = True
    pix = os.path.join(src_root, "assets", "debian-ug-256.png")
    if not os.path.isfile(pix):
        pix = os.path.join(src_root, "usr", "share", "pixmaps", "debian-ug.png")
    if os.path.isfile(pix):
        pix_dir = os.path.join(home, ".local", "share", "pixmaps")
        os.makedirs(pix_dir, exist_ok=True)
        shutil.copy2(pix, os.path.join(pix_dir, "debian-ug.png"))
        copied = True
    if copied:
        refresh_user_icon_cache()
    return copied


def read_system_info():
    """Dati di sistema letti una volta: file piccoli, nessuna scansione pesante."""
    info = {
        "debian": "n/d",
        "kernel": "n/d",
        "desktop": "n/d",
        "cpu": "n/d",
        "gpu": "n/d",
        "ram": "n/d",
    }
    try:
        with open("/etc/os-release", "r", encoding="utf-8", errors="replace") as fh:
            vals = {}
            for line in fh:
                if "=" in line:
                    key, val = line.rstrip("\n").split("=", 1)
                    vals[key] = val.strip().strip('"')
        info["debian"] = vals.get("PRETTY_NAME") or vals.get("VERSION") or "n/d"
    except Exception:
        pass
    try:
        info["kernel"] = os.uname().release
    except Exception:
        pass
    desktop = os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or ""
    session = os.environ.get("XDG_SESSION_TYPE") or ""
    if desktop and session:
        info["desktop"] = "%s (%s)" % (desktop, session)
    elif desktop or session:
        info["desktop"] = desktop or session
    try:
        with open("/proc/cpuinfo", "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.lower().startswith("model name") or line.lower().startswith("cpu model"):
                    info["cpu"] = line.split(":", 1)[1].strip()
                    break
    except Exception:
        pass
    drm = find_drm_device()
    if drm:
        gpu_name = None
        for rel in ("product_name", "label"):
            path = os.path.join(drm, rel)
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    gpu_name = fh.read().strip()
            except Exception:
                gpu_name = None
            if gpu_name:
                break
        if not gpu_name:
            try:
                with open(os.path.join(drm, "uevent"), "r", encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        if line.startswith("PCI_ID="):
                            gpu_name = "PCI " + line.split("=", 1)[1].strip()
                            break
            except Exception:
                gpu_name = None
        info["gpu"] = gpu_name or "Radeon"
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    kib = int(line.split()[1])
                    info["ram"] = "%.1f GiB" % (kib / 1024.0 / 1024.0)
                    break
    except Exception:
        pass
    return info


def read_uptime_text():
    try:
        with open("/proc/uptime", "r", encoding="utf-8") as fh:
            return _fmt_uptime(float(fh.read().split()[0]))
    except Exception:
        return "n/d"


def load_info_icon_pixbuf(size=112):
    """Icona grande per la scheda Info: preferisce il PNG 512 ufficiale."""
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
    except Exception:
        return None
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(here, "assets", "debian-ug-512.png"),
        os.path.join(os.path.dirname(here), "assets", "debian-ug-512.png"),
        os.path.join(here, "debian-ug.png"),
        find_icon_path(),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            try:
                pix = GdkPixbuf.Pixbuf.new_from_file(path)
                return pix.scale_simple(size, size, GdkPixbuf.InterpType.BILINEAR)
            except Exception:
                continue
    return None


def read_self_usage(prev):
    """CPU e RSS di questo processo, solo da /proc/self. Nessun timer extra."""
    ticks = None
    rss_kib = None
    try:
        with open("/proc/self/stat", "r", encoding="utf-8") as fh:
            stat = fh.read()
        rparen = stat.rfind(")")
        fields = stat[rparen + 2:].split()
        ticks = int(fields[11]) + int(fields[12])
    except Exception:
        ticks = None
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    rss_kib = int(line.split()[1])
                    break
    except Exception:
        rss_kib = None
    now = time.monotonic()
    cpu = None
    if prev and ticks is not None and prev.get("ticks") is not None:
        dt = now - prev.get("t", now)
        dticks = ticks - prev["ticks"]
        clk = os.sysconf("SC_CLK_TCK") or 100
        if dt > 0 and dticks >= 0 and clk:
            cpu = (dticks / float(clk)) / dt * 100.0
    return {"t": now, "ticks": ticks, "cpu": cpu, "rss_kib": rss_kib}


def apply_available_update(info):
    """Installa l'aggiornamento: preferisce il .deb della release, altrimenti lo zip."""
    info = info or {}
    deb_url = info.get("deb_url")
    if deb_url:
        ok, msg = apply_github_deb(deb_url)
        if ok:
            return ok, msg
    return apply_github_update(info.get("zip_url") or GITHUB_ZIP_MAIN)


def relaunch_debian_ug():
    """Riavvia Debian Ug dopo un aggiornamento, sul DISPLAY corrente."""
    home = os.path.expanduser("~")
    target = os.path.join(home, ".local", "lib", "debian-ug", "k16-taskmanager.py")
    if not os.path.isfile(target):
        target = os.path.join(home, "bin", "k16-taskmanager.py")
    if not os.path.isfile(target):
        target = os.path.abspath(__file__)
    env = os.environ.copy()
    env.setdefault("DISPLAY", ":0")
    helper = os.path.join(tempfile.gettempdir(), "debian-ug-relaunch.sh")
    with open(helper, "w", encoding="utf-8") as f:
        f.write("#!/bin/sh\n")
        f.write("sleep 0.8\n")
        f.write("export DISPLAY=\"${DISPLAY:-:0}\"\n")
        f.write("exec python3 \"%s\"\n" % target.replace('"', ""))
    os.chmod(helper, 0o755)
    subprocess.Popen(
        ["/bin/sh", helper],
        env=env,
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def read_ram_frequency_mts():
    """
    Legge la frequenza della RAM dal sistema, in MT/s.
    Non inventa il valore: se nessuna fonte e' leggibile ritorna None.
    """
    speeds = []

    # 1) EDAC, se il kernel lo espone
    for path in glob.glob("/sys/devices/system/edac/mc/mc*/dimm*/dimm_mem_speed"):
        val = _read_int(path)
        if val and val > 0:
            speeds.append(val)
    for path in glob.glob("/sys/devices/system/edac/mc/mc*/dimm*/dimm_speed"):
        txt = _read(path) or ""
        m = re.search(r"(\d+)\s*(MT/s|MHz)?", txt, re.I)
        if m:
            speeds.append(int(m.group(1)))

    # 2) DMI type 17, solo se i raw sono leggibili dall'utente
    if not speeds:
        for entry in glob.glob("/sys/firmware/dmi/entries/17-*"):
            raw_path = os.path.join(entry, "raw")
            try:
                with open(raw_path, "rb") as f:
                    data = f.read()
            except Exception:
                continue
            if len(data) < 0x17:
                continue
            conf = 0
            if len(data) >= 0x22:
                conf = int.from_bytes(data[0x20:0x22], "little")
            speed = int.from_bytes(data[0x15:0x17], "little")
            use = conf if conf not in (0, 0xFFFF) else speed
            if use not in (0, 0xFFFF) and 200 <= use <= 20000:
                speeds.append(use)

    # 3) dmidecode, anche da /usr/sbin, solo se gira senza password
    if not speeds:
        cmds = (
            ["dmidecode", "-t", "memory"],
            ["/usr/sbin/dmidecode", "-t", "memory"],
            ["sudo", "-n", "/usr/sbin/dmidecode", "-t", "memory"],
        )
        for cmd in cmds:
            try:
                out = subprocess.check_output(
                    cmd, stderr=subprocess.DEVNULL, timeout=3)
            except Exception:
                continue
            txt = out.decode("utf-8", "replace")
            for m in re.finditer(r"Configured Memory Speed:\s*(\d+)\s*MT/s", txt):
                speeds.append(int(m.group(1)))
            if not speeds:
                for m in re.finditer(r"^\s*Speed:\s*(\d+)\s*MT/s", txt, re.M):
                    speeds.append(int(m.group(1)))
            if speeds:
                break

    # 4) log del kernel, solo se riportano una frequenza numerica
    if not speeds:
        blobs = []
        try:
            blobs.append(subprocess.check_output(
                ["journalctl", "-k", "-b", "0", "--no-pager"],
                stderr=subprocess.DEVNULL, timeout=4).decode("utf-8", "replace"))
        except Exception:
            pass
        try:
            blobs.append(subprocess.check_output(
                ["dmesg"], stderr=subprocess.DEVNULL, timeout=3).decode("utf-8", "replace"))
        except Exception:
            pass
        for txt in blobs:
            for m in re.finditer(r"(\d{3,5})\s*MT/s", txt):
                val = int(m.group(1))
                if 800 <= val <= 12000:
                    speeds.append(val)
            for m in re.finditer(r"(?:LPDDR5X?|DDR5|DDR4)[- ](\d{3,5})", txt, re.I):
                val = int(m.group(1))
                if 800 <= val <= 12000:
                    speeds.append(val)

    if not speeds:
        return None
    # valore piu' frequente, poi il massimo
    counts = {}
    for s in speeds:
        counts[s] = counts.get(s, 0) + 1
    return sorted(counts.items(), key=lambda kv: (kv[1], kv[0]))[-1][0]


def _fmt_bytes(n):
    """Formatta byte in modo leggibile (KiB/MiB/GiB)."""
    if n is None:
        return "n/d"
    if n >= GIB:
        return "%.2f GiB" % (n / GIB)
    if n >= MIB:
        return "%.1f MiB" % (n / MIB)
    if n >= KIB:
        return "%.0f KiB" % (n / KIB)
    return "%d B" % n


def _fmt_pct(p):
    if p is None:
        return "n/d"
    return "%.1f%%" % p


def _fmt_cap(n):
    """Capacita' in unita' decimali, come le mostra Windows (GB, MB, KB)."""
    if n is None:
        return "n/d"
    n = float(n)
    if n >= 1e12:
        return "%.2f TB" % (n / 1e12)
    if n >= 1e9:
        return "%.0f GB" % (n / 1e9)
    if n >= 1e6:
        return "%.0f MB" % (n / 1e6)
    if n >= 1e3:
        return "%.0f KB" % (n / 1e3)
    return "%d B" % int(n)


def _fmt_rate(n):
    """Velocita' di lettura/scrittura disco."""
    if n is None:
        return "n/d"
    if n >= 1e9:
        return "%.2f GB/s" % (n / 1e9)
    if n >= 1e6:
        return "%.1f MB/s" % (n / 1e6)
    if n >= 1e3:
        return "%.0f KB/s" % (n / 1e3)
    return "%d B/s" % int(n)


def _fmt_uptime(seconds):
    if seconds is None:
        return "n/d"
    seconds = int(seconds)
    giorni, resto = divmod(seconds, 86400)
    ore, resto = divmod(resto, 3600)
    minuti = resto // 60
    if giorni:
        return "%dg %dh %02dm" % (giorni, ore, minuti)
    return "%dh %02dm" % (ore, minuti)


def _state_label(code):
    return {
        "R": "In esecuzione",
        "S": "In attesa",
        "D": "Attesa disco",
        "Z": "Zombie",
        "T": "Sospeso",
        "t": "Tracciato",
        "I": "Inattivo",
        "X": "Terminato",
    }.get(code, code or "n/d")


# -----------------------------------------------------------------------------
# Dischi: capacita' (statvfs), periferiche e traffico I/O
# -----------------------------------------------------------------------------
FS_SKIP = {
    "tmpfs", "devtmpfs", "proc", "sysfs", "devpts", "cgroup", "cgroup2",
    "pstore", "securityfs", "debugfs", "tracefs", "configfs", "fusectl",
    "mqueue", "hugetlbfs", "ramfs", "autofs", "bpf", "efivarfs",
    "binfmt_misc", "rpc_pipefs", "nsfs", "overlay", "squashfs", "fuse.gvfsd-fuse",
}


def _unescape_mount(s):
    """Decodifica i caratteri octal-esadecimali usati in /proc/mounts."""
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), s)


def list_disks():
    """Ritorna i filesystem reali montati con capienza, usato e libero."""
    txt = _read(PROC + "/mounts") or ""
    visti = set()
    dischi = []
    for line in txt.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        device, mount, fstype = parts[0], _unescape_mount(parts[1]), parts[2]
        if not device.startswith("/dev/") or fstype in FS_SKIP:
            continue
        if mount in visti:
            continue
        try:
            st = os.statvfs(mount)
        except OSError:
            continue
        total = st.f_blocks * st.f_frsize
        libero = st.f_bfree * st.f_frsize
        disponibile = st.f_bavail * st.f_frsize
        usato = max(0, total - libero)
        base = usato + disponibile
        pct = (usato / float(base) * 100.0) if base else 0.0
        if mount == "/":
            etichetta = "Sistema (SSD)"
        elif mount == "/boot/efi":
            etichetta = "Avvio EFI"
        elif mount == "/home":
            etichetta = "Dati utente (home)"
        else:
            etichetta = mount
        visti.add(mount)
        dischi.append({
            "device": device,
            "mount": mount,
            "fstype": fstype,
            "label": etichetta,
            "total": total,
            "used": usato,
            "free": disponibile,
            "pct": pct,
        })
    dischi.sort(key=lambda d: (0 if d["mount"] == "/" else 1, d["mount"]))
    return dischi


def _block_base(name):
    """Da nvme0n1p2 / sda1 / mmcblk0p1 al nome del disco fisico."""
    if name.startswith(("nvme", "mmcblk")):
        return re.sub(r"p\d+$", "", name)
    return re.sub(r"\d+$", "", name)


def storage_info(dischi):
    """Modello, capienza e tipo del disco che contiene i filesystem."""
    for d in dischi:
        name = d["device"].rsplit("/", 1)[-1]
        base = _block_base(name)
        sysdir = os.path.join(SYS, "class", "block", base)
        if not os.path.isdir(sysdir):
            continue
        model = (_read(os.path.join(sysdir, "device", "model")) or "").strip()
        size = _read_int(os.path.join(sysdir, "size"))
        rot = _read_int(os.path.join(sysdir, "queue", "rotational"))
        return {
            "name": base,
            "model": model or base,
            "size": size * 512 if size is not None else None,
            "rotational": bool(rot) if rot is not None else None,
        }
    return None


def parse_diskstats():
    """Contatori cumulativi letti/scritti (byte) per i dischi fisici."""
    nomi = set()
    try:
        nomi = set(os.listdir(SYS + "/block"))
    except OSError:
        pass
    res = {}
    txt = _read(PROC + "/diskstats") or ""
    for line in txt.splitlines():
        parts = line.split()
        if len(parts) < 14:
            continue
        name = parts[2]
        if nomi and name not in nomi:
            continue
        try:
            res[name] = (int(parts[5]) * 512, int(parts[9]) * 512)
        except ValueError:
            continue
    return res


# -----------------------------------------------------------------------------
# Parsing dei file di sistema
# -----------------------------------------------------------------------------
def parse_meminfo():
    """Ritorna un dict con i valori chiave di /proc/meminfo (in KiB)."""
    res = {}
    txt = _read(MEMINFO)
    if txt is None:
        return res
    for line in txt.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            key = parts[0].rstrip(":")
            try:
                res[key] = int(parts[1])
            except ValueError:
                pass
    return res


def parse_cpuinfo_freqs():
    """Ritorna la lista delle frequenze nominali (base) per core da /proc/cpuinfo."""
    freqs = []
    txt = _read(CPUINFO)
    if txt is None:
        return freqs
    cur = None
    for line in txt.splitlines():
        if line.startswith("cpu") and line.endswith(":"):
            cur = {}
        elif cur is not None and ":" in line:
            k, _, v = line.partition(":")
            cur[k.strip()] = v.strip()
    # raccogli i valori 'cpu MHz'
    for line in txt.splitlines():
        if "cpu MHz" in line:
            try:
                freqs.append(float(line.split(":", 1)[1].strip()))
            except Exception:
                pass
    return freqs


def parse_stat():
    """Ritorna i contatori di /proc/stat."""
    txt = _read(STAT)
    if txt is None:
        return {}
    lines = txt.splitlines()
    res = {}
    for line in lines:
        if line.startswith("cpu") and line[3] == " " or line.startswith("cpu"):
            # righe cpu0..cpuN e 'cpu'
            parts = line.split()
            if len(parts) >= 4:
                name = parts[0]
                vals = []
                for p in parts[1:]:
                    try:
                        vals.append(int(p))
                    except ValueError:
                        break
                if len(vals) >= 4:
                    res[name] = vals
    return res


def find_hwmon():
    """Individua gli hwmon per k10temp (CPU) e amdgpu (GPU)."""
    cpu_temp = None
    gpu_temp = None
    gpu_power = None
    for hw in sorted(glob.glob(HWMON_GLOB)):
        name = _read(os.path.join(hw, "name"))
        if name is None:
            continue
        name = name.strip()
        if name == "k10temp":
            t = _read_int(os.path.join(hw, "temp1_input"))
            if t is not None:
                cpu_temp = t / 1000.0
        elif name == "amdgpu":
            t = _read_int(os.path.join(hw, "temp1_input"))
            if t is not None:
                gpu_temp = t / 1000.0
            p = _read_int(os.path.join(hw, "power1_average"))
            if p is None:
                p = _read_int(os.path.join(hw, "power1_input"))
            if p is not None:
                gpu_power = p / 1e6  # microwatt -> watt
    return cpu_temp, gpu_temp, gpu_power


def find_drm_device():
    """Individua il device DRM della GPU (card0 o equivalente)."""
    for name in ("card0", "card1"):
        base = os.path.join(SYS, "class", "drm", name, "device")
        if os.path.isdir(base):
            return base
    # fallback: cerca un device con gpu_busy_percent
    for d in glob.glob(SYS + "/class/drm/card*/device"):
        if os.path.exists(os.path.join(d, "gpu_busy_percent")):
            return d
    return None


def parse_pp_dpm(dev_base, fname):
    """Legge pp_dpm_sclk / pp_dpm_mclk. Ritorna il clock della riga marcata con '*'.

    Formato tipico:
        0: 250Mhz
        * 1500Mhz      (riga corrente)
    Gestisce sia il '*' iniziale sia il '*' in coda.
    """
    txt = _read(os.path.join(dev_base, fname))
    if txt is None:
        return None
    best = None
    for line in txt.splitlines():
        line = line.strip()
        if not line:
            continue
        marked = "*" in line
        # estrae il valore numerico in MHz
        num = None
        for tok in line.replace("*", " ").split():
            t = tok.strip().lower()
            if t.endswith("mhz"):
                try:
                    num = float(t[:-3])
                except ValueError:
                    pass
                break
        if num is None:
            # prova a prendere l'ultimo token numerico
            for tok in line.replace("*", " ").split():
                try:
                    num = float(tok)
                    break
                except ValueError:
                    continue
        if num is None:
            continue
        if marked:
            return num
        if best is None:
            best = num
    return best


def parse_mem_info(dev_base):
    """Legge mem_info_vram_used/total, mem_info_gtt_used/total (in byte)."""
    res = {}
    for key in ("mem_info_vram_used", "mem_info_vram_total",
                "mem_info_gtt_used", "mem_info_gtt_total"):
        v = _read_int(os.path.join(dev_base, key))
        if v is not None:
            res[key] = v
    return res


# -----------------------------------------------------------------------------
# Memoria per processo (fdinfo DRM)
# -----------------------------------------------------------------------------
def _drm_size_bytes(text, default_unit="kib"):
    """Converte un valore fdinfo tipo '13838496 KiB' in byte."""
    parts = text.strip().split()
    if not parts:
        return 0
    try:
        val = int(parts[0])
    except ValueError:
        return 0
    unit = parts[1].lower() if len(parts) > 1 else default_unit
    mult = {"b": 1, "kb": 1024, "kib": 1024, "mb": 1024 ** 2, "mib": 1024 ** 2,
            "gb": 1024 ** 3, "gib": 1024 ** 3}.get(unit, 1024)
    return val * mult


def _drm_ns(text):
    parts = text.strip().split()
    try:
        return int(parts[0]) if parts else 0
    except ValueError:
        return 0


def pid_has_dri(pid):
    """True se il processo ha almeno un fd verso /dev/dri/."""
    fd_base = os.path.join(PROC, str(pid), "fd")
    try:
        with os.scandir(fd_base) as entries:
            for ent in entries:
                try:
                    if os.readlink(ent.path).startswith("/dev/dri/"):
                        return True
                except OSError:
                    continue
    except OSError:
        return False
    return False


def parse_fdinfo(pid):
    """Ritorna (vram_bytes, gtt_bytes, engine_ns, clients) per un PID.

    Legge /proc/<pid>/fdinfo/* e deduplica per drm-client-id, cosi' lo stesso
    client DRM aperto su piu' file descriptor viene contato una sola volta.
    """
    fd_dir = os.path.join(PROC, str(pid), "fdinfo")
    fd_base = os.path.join(PROC, str(pid), "fd")
    try:
        entries = os.listdir(fd_base)
    except Exception:
        return 0, 0, None, set()
    per_client = {}
    for fd in entries:
        try:
            if not os.readlink(os.path.join(fd_base, fd)).startswith("/dev/dri/"):
                continue
        except Exception:
            continue
        txt = _read_text_fast(os.path.join(fd_dir, fd), limit=8192)
        if txt is None or "drm-" not in txt:
            continue
        info = {}
        for line in txt.splitlines():
            if ":" not in line:
                continue
            k, _, v = line.partition(":")
            info[k.strip().lower()] = v.strip()
        if "drm-client-id" not in info and "drm-driver" not in info:
            continue
        cid = info.get("drm-client-id", "fd" + fd)
        if cid in per_client:
            continue
        if "drm-memory-vram" in info:
            vram = _drm_size_bytes(info["drm-memory-vram"])
        else:
            vram = _drm_size_bytes(info.get("drm-resident-vram", "0"))
        if "drm-memory-gtt" in info:
            gtt = _drm_size_bytes(info["drm-memory-gtt"])
        else:
            gtt = _drm_size_bytes(info.get("drm-resident-gtt", "0"))
        eng = None
        for k in ("drm-engine-gfx", "drm-engine-compute"):
            if k in info:
                eng = (eng or 0) + _drm_ns(info[k])
        per_client[cid] = (vram, gtt, eng)
    vram_total = sum(v[0] for v in per_client.values())
    gtt_total = sum(v[1] for v in per_client.values())
    engs = [v[2] for v in per_client.values() if v[2] is not None]
    return vram_total, gtt_total, (sum(engs) if engs else None), set(per_client)


# -----------------------------------------------------------------------------
# Collector: raccolta dati separata dalla GUI
# -----------------------------------------------------------------------------
class Collector:
    """Raccoglie dati da /proc e /sys in modo incrementale.

    Uso:
        c = Collector()
        c.update()          # raccoglie (richiamare ogni tick)
        data = c.snapshot() # dict con i dati per la GUI / il dump
    """

    def __init__(self):
        self.drm_base = find_drm_device()
        self._hwmon = self._discover_hwmon()
        self.cpu_temp, self.gpu_temp, self.gpu_power = self._read_hwmon()
        # stato incrementale
        self._prev_stat = {}          # contatori cpu precedente
        self._prev_proc_cpu = {}       # contatori cpu per processo precedente
        self._prev_proc_mem = {}       # rss per processo precedente
        self._prev_gpu_ns = {}         # ns gfx/compute per client precedente
        self._prev_diskstats = {}      # contatori letti/scritti per disco
        self._last_time = 0.0
        self._gpu_busy = None
        self._sclk = None
        self._mclk = None
        self._meminfo = {}
        self._vram_used = None
        self._vram_total = None
        self._gtt_used = None
        self._gtt_total = None
        self._loadavg = []
        self._cpuinfo_freqs = parse_cpuinfo_freqs()
        self._cores = self._count_cores()
        self._users = {}
        self._pid_uid = {}
        self._last_procs = []
        self._last_snapshot = None
        self._ram_freq_mts = read_ram_frequency_mts()
        self._cpu_freq_paths = self._discover_cpu_freq_paths()
        self._block_names = set()
        self._block_names_at = 0.0
        self._storage_cache = None
        self._storage_key = None
        self._tick = 0
        self._drm_pids = set()
        self._drm_checked = {}
        self._clk_tck = 100
        try:
            self._clk_tck = os.sysconf("SC_CLK_TCK") or 100
        except Exception:
            self._clk_tck = 100
        self._page_size = 4096
        try:
            self._page_size = os.sysconf("SC_PAGESIZE") or 4096
        except Exception:
            self._page_size = 4096

    def _count_cores(self):
        try:
            txt = _read(STAT)
            if txt:
                n = 0
                for line in txt.splitlines():
                    if line.startswith("cpu"):
                        n += 1
                if n > 0:
                    return max(1, n - 1)
        except Exception:
            pass
        try:
            return len(glob.glob(SYS + "/devices/system/cpu/cpu[0-9]*"))
        except Exception:
            return 1

    def _discover_cpu_freq_paths(self):
        paths = []
        try:
            for cdir in sorted(glob.glob(SYS + "/devices/system/cpu/cpu[0-9]*")):
                path = os.path.join(cdir, "cpufreq", "scaling_cur_freq")
                if os.path.exists(path):
                    paths.append(path)
        except Exception:
            pass
        return paths

    def _discover_hwmon(self):
        found = {"cpu_temp": None, "gpu_temp": None, "gpu_power": None}
        try:
            hwmons = sorted(glob.glob(HWMON_GLOB))
        except Exception:
            return found
        for hw in hwmons:
            name = _read(os.path.join(hw, "name"))
            if name is None:
                continue
            name = name.strip()
            if name == "k10temp" and found["cpu_temp"] is None:
                found["cpu_temp"] = os.path.join(hw, "temp1_input")
            elif name == "amdgpu":
                if found["gpu_temp"] is None:
                    found["gpu_temp"] = os.path.join(hw, "temp1_input")
                if found["gpu_power"] is None:
                    avg = os.path.join(hw, "power1_average")
                    inp = os.path.join(hw, "power1_input")
                    found["gpu_power"] = avg if os.path.exists(avg) else inp
        return found

    def _read_hwmon(self):
        cpu_temp = gpu_temp = gpu_power = None
        path = self._hwmon.get("cpu_temp")
        if path:
            t = _read_int(path)
            if t is not None:
                cpu_temp = t / 1000.0
        path = self._hwmon.get("gpu_temp")
        if path:
            t = _read_int(path)
            if t is not None:
                gpu_temp = t / 1000.0
        path = self._hwmon.get("gpu_power")
        if path:
            p = _read_int(path)
            if p is not None:
                gpu_power = p / 1e6
        if cpu_temp is None and gpu_temp is None and gpu_power is None:
            return find_hwmon()
        return cpu_temp, gpu_temp, gpu_power

    def _block_name_set(self, now):
        if self._block_names and (now - self._block_names_at) < 30.0:
            return self._block_names
        try:
            self._block_names = set(os.listdir(SYS + "/block"))
        except OSError:
            self._block_names = set()
        self._block_names_at = now
        return self._block_names

    # ------------------------------------------------------------------
    def update(self):
        """Esegue una raccolta completa. Ritorna il dict snapshot."""
        now = time.monotonic()
        dt = max(0.001, now - self._last_time) if self._last_time else 1.0
        self._last_time = now
        self._tick += 1

        # --- CPU totale e per core ---
        stat = parse_stat()
        cpu_pct_total = None
        core_pcts = []
        if stat:
            # totale
            cur = stat.get("cpu")
            prev = self._prev_stat.get("cpu")
            if cur and prev and len(cur) >= 4 and len(prev) >= 4:
                idle = cur[3] + (cur[4] if len(cur) > 4 else 0)
                pidle = prev[3] + (prev[4] if len(prev) > 4 else 0)
                total = sum(cur)
                ptot = sum(prev)
                d = total - ptot
                di = idle - pidle
                if d > 0:
                    cpu_pct_total = (d - di) / float(d) * 100.0
            # per core: un valore per ogni CPU logica, anche al primo campione
            core_names = [name for name in stat if name != "cpu" and name.startswith("cpu")]
            core_names.sort(key=lambda name: int(name[3:]) if name[3:].isdigit() else 0)
            for name in core_names:
                c = stat[name]
                p = self._prev_stat.get(name)
                pct = 0.0
                if c and p and len(c) >= 4 and len(p) >= 4:
                    idle = c[3] + (c[4] if len(c) > 4 else 0)
                    pidle = p[3] + (p[4] if len(p) > 4 else 0)
                    d = sum(c) - sum(p)
                    di = idle - pidle
                    if d > 0:
                        pct = (d - di) / float(d) * 100.0
                core_pcts.append(pct)
            self._prev_stat = {k: list(v) for k, v in stat.items()}

        # --- Frequenza attuale (media dei core) ---
        freq_mhz = None
        cur_freqs = []
        try:
            if not self._cpu_freq_paths:
                self._cpu_freq_paths = self._discover_cpu_freq_paths()
            for path in self._cpu_freq_paths:
                f = _read_int(path)
                if f is not None:
                    cur_freqs.append(f / 1000.0)  # kHz -> MHz
        except Exception:
            pass
        if cur_freqs:
            freq_mhz = sum(cur_freqs) / len(cur_freqs)
        elif self._cpuinfo_freqs:
            freq_mhz = sum(self._cpuinfo_freqs) / len(self._cpuinfo_freqs)

        # --- Load average ---
        loadavg = []
        la_txt = _read(LOADAVG)
        if la_txt:
            for tok in la_txt.split()[:3]:
                try:
                    loadavg.append(float(tok))
                except ValueError:
                    pass

        # --- Temperatura CPU / GPU: percorsi hwmon gia' risolti ---
        cpu_temp, gpu_temp_live, gpu_power_live = self._read_hwmon()
        self.cpu_temp = cpu_temp
        if gpu_temp_live is not None:
            self.gpu_temp = gpu_temp_live
        if gpu_power_live is not None:
            self.gpu_power = gpu_power_live

        # --- RAM / Swap ---
        meminfo = parse_meminfo()
        self._meminfo = meminfo
        mem_total = meminfo.get("MemTotal", 0)
        mem_avail = meminfo.get("MemAvailable", 0)
        mem_free = meminfo.get("MemFree", 0)
        swap_total = meminfo.get("SwapTotal", 0)
        swap_free = meminfo.get("SwapFree", 0)
        used_kib = max(0, mem_total - mem_avail)
        ram_used_gib = used_kib / (1024.0 * 1024.0)
        ram_total_gib = mem_total / (1024.0 * 1024.0)
        ram_free_gib = mem_avail / (1024.0 * 1024.0)
        ram_pct = (used_kib / float(mem_total) * 100.0) if mem_total else None
        swap_used_gib = (swap_total - swap_free) / (1024.0 * 1024.0)
        swap_total_gib = swap_total / (1024.0 * 1024.0)
        swap_pct = ((swap_total - swap_free) / float(swap_total) * 100.0) if swap_total else None

        # --- GPU ---
        gpu_busy = _read_int(os.path.join(self.drm_base, "gpu_busy_percent")) if self.drm_base else None
        sclk = parse_pp_dpm(self.drm_base, "pp_dpm_sclk") if self.drm_base else None
        mclk = parse_pp_dpm(self.drm_base, "pp_dpm_mclk") if self.drm_base else None
        gpu_temp = self.gpu_temp
        gpu_power = self.gpu_power
        if (gpu_temp is None or gpu_power is None) and self.drm_base:
            self._hwmon = self._discover_hwmon()
            cpu_temp, gpu_temp, gpu_power = self._read_hwmon()
            self.cpu_temp = cpu_temp
            self.gpu_temp = gpu_temp
            self.gpu_power = gpu_power

        # --- VRAM / GTT ---
        mi = parse_mem_info(self.drm_base) if self.drm_base else {}
        vram_used = mi.get("mem_info_vram_used")
        vram_total = mi.get("mem_info_vram_total")
        gtt_used = mi.get("mem_info_gtt_used")
        gtt_total = mi.get("mem_info_gtt_total")

        # --- Dischi: capacita' e traffico I/O ---
        dischi = list_disks()
        disco_sistema = next((d for d in dischi if d["mount"] == "/"), None)
        if disco_sistema is None and dischi:
            disco_sistema = dischi[0]
        storage_key = tuple((d["device"], d["mount"]) for d in dischi)
        if self._storage_cache is None or storage_key != self._storage_key:
            self._storage_cache = storage_info(dischi)
            self._storage_key = storage_key
        info_dischi = self._storage_cache
        ds = self._parse_diskstats_cached(now)
        letti_bps = scritti_bps = 0.0
        if self._prev_diskstats and dt > 0:
            for name, (rb, wb) in ds.items():
                prev = self._prev_diskstats.get(name)
                if prev is not None:
                    letti_bps += max(0, rb - prev[0]) / dt
                    scritti_bps += max(0, wb - prev[1]) / dt
        self._prev_diskstats = ds

        # --- Uptime ---
        uptime = None
        up_txt = _read_text_fast(PROC + "/uptime", limit=128)
        if up_txt:
            try:
                uptime = float(up_txt.split()[0])
            except (ValueError, IndexError):
                pass

        # --- Processi ---
        proc_list = self._collect_processes(dt)
        self._last_procs = proc_list

        snap = {
            "cpu_pct": cpu_pct_total,
            "core_pcts": core_pcts,
            "freq_mhz": freq_mhz,
            "loadavg": loadavg,
            "cpu_temp": cpu_temp,
            "ram_used_gib": ram_used_gib,
            "ram_total_gib": ram_total_gib,
            "ram_free_gib": ram_free_gib,
            "ram_pct": ram_pct,
            "ram_freq_mts": self._ram_freq_mts,
            "swap_used_gib": swap_used_gib,
            "swap_total_gib": swap_total_gib,
            "swap_pct": swap_pct,
            "gpu_busy": gpu_busy,
            "sclk": sclk,
            "mclk": mclk,
            "gpu_temp": gpu_temp,
            "gpu_power": gpu_power,
            "vram_used": vram_used,
            "vram_total": vram_total,
            "gtt_used": gtt_used,
            "gtt_total": gtt_total,
            "disks": dischi,
            "root_disk": disco_sistema,
            "storage": info_dischi,
            "disk_read_bps": letti_bps,
            "disk_write_bps": scritti_bps,
            "uptime": uptime,
            "procs": proc_list,
        }
        self._last_snapshot = snap
        return snap

    def _parse_diskstats_cached(self, now):
        nomi = self._block_name_set(now)
        res = {}
        txt = _read_text_fast(PROC + "/diskstats") or ""
        for line in txt.splitlines():
            parts = line.split()
            if len(parts) < 14:
                continue
            name = parts[2]
            if nomi and name not in nomi:
                continue
            try:
                res[name] = (int(parts[5]) * 512, int(parts[9]) * 512)
            except ValueError:
                continue
        return res

    # ------------------------------------------------------------------
    def _collect_processes(self, dt):
        """Raccoglie i dati dei processi (CPU%, RAM, VRAM, GTT, GPU%)."""
        prev_cpu = self._prev_proc_cpu
        prev_gpu = self._prev_gpu_ns
        cur_cpu = {}
        cur_gpu = {}
        procs = []
        try:
            pids = [d for d in os.listdir(PROC) if d.isdigit()]
        except Exception:
            pids = []
        page = self._page_size
        clk = self._clk_tck
        alive = set(pids)
        drm_recheck = 5
        for pid in pids:
            pdir = os.path.join(PROC, pid)
            try:
                stat_txt = _read_text_fast(os.path.join(pdir, "stat"), limit=2048)
                if not stat_txt:
                    continue
                lp = stat_txt.find("(")
                rp = stat_txt.rfind(")")
                if lp < 0 or rp < 0:
                    continue
                name = stat_txt[lp + 1:rp]
                parts = stat_txt[rp + 2:].split()
                # dopo ')': parts[0]=stato ... utime=parts[11], stime=parts[12],
                # threads=parts[17], rss pagine=parts[21]
                state_code = parts[0] if parts else "?"
                cpu_j = 0
                try:
                    cpu_j = int(parts[11]) + int(parts[12])
                except Exception:
                    pass
                cur_cpu[pid] = cpu_j
                cpu_pct = 0.0
                prev = prev_cpu.get(pid)
                if prev is not None and cpu_j >= prev:
                    cpu_pct = (cpu_j - prev) / float(clk) / dt * 100.0
                rss_bytes = 0
                threads = 0
                try:
                    if len(parts) > 21:
                        rss_bytes = int(parts[21]) * page
                    if len(parts) > 17:
                        threads = int(parts[17])
                except Exception:
                    pass
                uid = self._pid_uid.get(pid)
                if uid is None:
                    try:
                        uid = os.stat(pdir).st_uid
                    except OSError:
                        uid = None
                    if uid is not None:
                        self._pid_uid[pid] = uid
                user = "?"
                if uid is not None:
                    user = self._users.get(uid)
                    if user is None:
                        try:
                            user = pwd.getpwuid(uid).pw_name
                        except Exception:
                            user = str(uid)
                        self._users[uid] = user
                vram = 0
                gtt = 0
                eng_ns = None
                need_drm = False
                if pid in self._drm_pids:
                    need_drm = True
                else:
                    last = self._drm_checked.get(pid)
                    if last is None or (self._tick - last) >= drm_recheck:
                        if pid_has_dri(pid):
                            self._drm_pids.add(pid)
                            need_drm = True
                        self._drm_checked[pid] = self._tick
                if need_drm:
                    vram, gtt, eng_ns, _clients = parse_fdinfo(pid)
                    if vram == 0 and gtt == 0 and eng_ns is None and not pid_has_dri(pid):
                        self._drm_pids.discard(pid)
                gpu_pct = 0.0
                prev_ns = prev_gpu.get(pid)
                if eng_ns is not None:
                    if prev_ns is not None and eng_ns >= prev_ns:
                        gpu_pct = (eng_ns - prev_ns) / (dt * 1e9) * 100.0
                    cur_gpu[pid] = eng_ns
                procs.append({
                    "pid": int(pid),
                    "name": name,
                    "user": user,
                    "cpu_pct": cpu_pct,
                    "ram_mib": rss_bytes / float(MIB),
                    "vram_bytes": vram,
                    "gtt_bytes": gtt,
                    "gpu_pct": gpu_pct,
                    "state": state_code,
                    "threads": threads,
                })
            except Exception:
                continue
        self._prev_proc_cpu = cur_cpu
        if len(self._pid_uid) > 2 * len(pids) + 64:
            self._pid_uid = {k: v for k, v in self._pid_uid.items() if k in alive}
        if len(self._drm_checked) > 2 * len(pids) + 64:
            self._drm_checked = {k: v for k, v in self._drm_checked.items() if k in alive}
            self._drm_pids = {k for k in self._drm_pids if k in alive}
        self._prev_gpu_ns = cur_gpu
        return procs

    # ------------------------------------------------------------------
    def snapshot(self):
        """Ritorna l'ultimo snapshot raccolto (per uso senza update)."""
        return self._last_snapshot

    def dump(self):
        """Stampa su stdout un riepilogo testuale (modalita' --dump)."""
        # due campionamenti distanziati di 1 secondo
        self.update()
        time.sleep(1.0)
        data = self.update()
        print("=" * 60)
        print("RIEPILOGO PRESTAZIONI (Debian 13 / Xfce)")
        print("=" * 60)
        cpu = data["cpu_pct"]
        print("CPU: %s  (media)" % _fmt_pct(cpu))
        if data["core_pcts"]:
            print("Core: %s" % ", ".join("%.1f%%" % c for c in data["core_pcts"]))
        print("Frequenza media: %s MHz" % ("%.0f" % data["freq_mhz"] if data["freq_mhz"] else "n/d"))
        print("Load average: %s" % (", ".join("%.2f" % l for l in data["loadavg"]) if data["loadavg"] else "n/d"))
        print("Temperatura CPU: %s C" % ("%.1f" % data["cpu_temp"] if data["cpu_temp"] is not None else "n/d"))
        print("-" * 60)
        print("RAM: usata %.3f GiB / totale %.3f GiB / libera %.3f GiB (%s)" % (
            data["ram_used_gib"], data["ram_total_gib"], data["ram_free_gib"],
            _fmt_pct(data["ram_pct"])))
        freq = data.get("ram_freq_mts")
        print("Frequenza RAM: %s" % (("%d MT/s" % freq) if freq else "n/d"))
        print("Versione Debian Ug: %s" % installed_version())
        print("Swap: usata %.3f GiB / totale %.3f GiB (%s)" % (
            data["swap_used_gib"], data["swap_total_gib"], _fmt_pct(data["swap_pct"])))
        print("-" * 60)
        print("GPU Radeon 680M:")
        print("  Utilizzo: %s" % _fmt_pct(data["gpu_busy"]))
        print("  Clock SCLK: %s MHz" % ("%.0f" % data["sclk"] if data["sclk"] else "n/d"))
        print("  Clock MCLK: %s MHz" % ("%.0f" % data["mclk"] if data["mclk"] else "n/d"))
        print("  Temperatura: %s C" % ("%.1f" % data["gpu_temp"] if data["gpu_temp"] is not None else "n/d"))
        print("  Potenza: %s W" % ("%.2f" % data["gpu_power"] if data["gpu_power"] is not None else "n/d"))
        print("-" * 60)
        vu = data["vram_used"]; vt = data["vram_total"]
        gu = data["gtt_used"]; gt = data["gtt_total"]
        print("VRAM: usata %s / totale %s / libera %s (%s)" % (
            _fmt_bytes(vu) if vu is not None else "n/d",
            _fmt_bytes(vt) if vt is not None else "n/d",
            _fmt_bytes(vt - vu) if (vu is not None and vt is not None) else "n/d",
            _fmt_pct((vu / float(vt) * 100.0) if (vu and vt) else None)) if (vu is not None and vt is not None) else "VRAM: n/d")
        print("GTT: usata %s / totale %s / libera %s (%s)" % (
            _fmt_bytes(gu) if gu is not None else "n/d",
            _fmt_bytes(gt) if gt is not None else "n/d",
            _fmt_bytes(gt - gu) if (gu is not None and gt is not None) else "n/d",
            _fmt_pct((gu / float(gt) * 100.0) if (gu and gt) else None)) if (gu is not None and gt is not None) else "GTT: n/d")
        print("-" * 60)
        print("DISCHI:")
        for d in data.get("disks", []):
            print("  %s [%s, %s]: usati %s / liberi %s / totali %s (%s)" % (
                d["label"], d["mount"], d["device"], _fmt_cap(d["used"]),
                _fmt_cap(d["free"]), _fmt_cap(d["total"]), _fmt_pct(d["pct"])))
        st = data.get("storage")
        if st:
            print("  Disco: %s (%s%s)" % (
                st["model"], _fmt_cap(st["size"]),
                ", SSD" if st["rotational"] is False else ""))
        print("  Attivita': lettura %s / scrittura %s" % (
            _fmt_rate(data.get("disk_read_bps")), _fmt_rate(data.get("disk_write_bps"))))
        print("  Sistema acceso da: %s" % _fmt_uptime(data.get("uptime")))
        print("-" * 60)
        print("TABELLA PROCESSI (per uso VRAM/GTT):")
        print("%-8s %-24s %-10s %8s %10s %10s %10s %8s" % (
            "PID", "Nome", "Utente", "CPU%", "RAM(MiB)", "VRAM", "GTT", "GPU%"))
        for p in sorted(data["procs"], key=lambda x: (x["vram_bytes"] + x["gtt_bytes"]), reverse=True):
            print("%-8d %-24s %-10s %8.1f %10.1f %10s %10s %8.1f" % (
                p["pid"], p["name"][:24], p["user"][:10], p["cpu_pct"], p["ram_mib"],
                _fmt_bytes(p["vram_bytes"]), _fmt_bytes(p["gtt_bytes"]), p["gpu_pct"]))
        print("=" * 60)


# -----------------------------------------------------------------------------
# GUI (GTK 3 + Cairo)
# -----------------------------------------------------------------------------

def styled_label(text, css_class=None):
    """Gtk.Label con classe CSS (GTK 3 non ha la proprieta' css_name)."""
    from gi.repository import Gtk
    widget = Gtk.Label(label=text)
    if css_class:
        widget.get_style_context().add_class(css_class)
    widget.set_xalign(0.0)
    return widget


def find_icon_path():
    """Trova l'icona Debian Ug (monitor e swirl Debian)."""
    here = os.path.dirname(os.path.abspath(__file__))
    home = os.path.expanduser("~")
    candidates = [
        os.path.join(here, "debian-ug.png"),
        os.path.join(home, ".local", "lib", "debian-ug", "debian-ug.png"),
        os.path.join(home, "bin", "debian-ug.png"),
        os.path.join(home, ".local", "share", "icons", "hicolor",
                     "256x256", "apps", "debian-ug.png"),
        os.path.join(home, ".local", "share", "pixmaps", "debian-ug.png"),
        "/usr/lib/debian-ug/debian-ug.png",
        "/usr/local/lib/debian-ug/debian-ug.png",
        "/usr/share/pixmaps/debian-ug.png",
        "/usr/local/share/pixmaps/debian-ug.png",
        "/usr/share/icons/hicolor/256x256/apps/debian-ug.png",
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


_ICON_PIXBUFS = None


def load_icon_pixbufs():
    """Carica le icone Debian Ug nelle misure utili a titolo e pannello."""
    global _ICON_PIXBUFS
    if _ICON_PIXBUFS is not None:
        return _ICON_PIXBUFS
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
    except Exception:
        return []
    home = os.path.expanduser("~")
    pixbufs = []
    search_roots = (
        os.path.join(home, ".local", "share", "icons", "hicolor"),
        "/usr/share/icons/hicolor",
        "/usr/local/share/icons/hicolor",
    )
    for size in (16, 24, 32, 48, 64, 128, 256):
        loaded = False
        for root in search_roots:
            path = os.path.join(root, "%dx%d" % (size, size), "apps", "debian-ug.png")
            if os.path.isfile(path):
                try:
                    pixbufs.append(GdkPixbuf.Pixbuf.new_from_file(path))
                    loaded = True
                    break
                except Exception:
                    pass
        if loaded:
            continue
    if not pixbufs:
        path = find_icon_path()
        if path:
            try:
                pixbufs.append(GdkPixbuf.Pixbuf.new_from_file(path))
            except Exception:
                pass
    _ICON_PIXBUFS = pixbufs
    return pixbufs


def apply_window_icon(window):
    """Applica l'icona alla finestra. Su X11 va rifatta dopo realize/map."""
    pixbufs = load_icon_pixbufs()
    if not pixbufs:
        return None
    try:
        from gi.repository import Gtk
        Gtk.Window.set_default_icon_list(pixbufs)
        window.set_icon_list(pixbufs)
        window.set_icon(pixbufs[-1])
        window.set_icon_name("debian-ug")
        gdkwin = window.get_window()
        if gdkwin is not None:
            gdkwin.set_icon_list(pixbufs)
    except Exception:
        pass
    return pixbufs[-1]


def bind_window_icon(window):
    """Riapplica l'icona quando la finestra X11 e' davvero mappata."""
    def _reapply(*_args):
        apply_window_icon(window)
        return False
    window.connect("realize", _reapply)
    window.connect("map-event", _reapply)
    apply_window_icon(window)


def build_gui(collector):
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, Gdk, GLib, Pango, GdkPixbuf
    import cairo

    # --- colori di tema ---
    def hexcol(h):
        return Gdk.RGBA()
    # colore di base
    BG = (0.063, 0.086, 0.133)       # #101622, blu notte dell'icona
    FG = (0.910, 0.933, 0.965)
    ACCENT = (0.290, 0.639, 0.941)   # blu barre
    WARN = (0.941, 0.541, 0.235)
    OK = (0.341, 0.753, 0.416)
    MUTED_AXIS = (0.557, 0.671, 0.769)
    MUTED_LABEL = (0.490, 0.612, 0.722)

    # ------------------------------------------------------------------
    # Widget di disegno (sparkline / grafico)
    # ------------------------------------------------------------------
    class Sparkline(Gtk.DrawingArea):
        """Grafico leggero con griglia, scala, riempimento e ultimo valore."""
        def __init__(self, history, max_points=60, color=ACCENT, fill=True,
                     height=118, auto_scale=False, min_value=0.0, max_value=100.0,
                     floor_zero=False, axis_fmt=None, show_axis=True):
            super().__init__()
            self.history = history  # lista di float, max_points elementi
            self.max_points = max_points
            self.color = color
            self.fill = fill
            self.auto_scale = auto_scale
            self.min_value = min_value
            self.max_value = max_value
            self.floor_zero = floor_zero
            self.axis_fmt = axis_fmt or (lambda v: "%.0f" % v)
            self.show_axis = show_axis
            self.set_size_request(-1, height)
            self.connect("draw", self.on_draw)

        def _range(self):
            vals = self.history
            if not self.auto_scale:
                return self.min_value, self.max_value
            vmin, vmax = min(vals), max(vals)
            if self.floor_zero:
                lo = self.min_value
                hi = vmax * 1.15 if vmax > 0 else lo + 1.0
            else:
                span = vmax - vmin
                pad = max(span * 0.20, max(abs(vmax), 1.0) * 0.02)
                lo = max(0.0, vmin - pad)
                if self.min_value is not None:
                    lo = max(self.min_value, lo)
                hi = vmax + pad
            if hi <= lo:
                hi = lo + 1.0
            return lo, hi

        def on_draw(self, area, cr):
            w = area.get_allocated_width()
            h = area.get_allocated_height()
            vals = self.history
            n = len(vals)
            if n == 0 or w < 48 or h < 36:
                return
            cr.save()
            cr.rectangle(0, 0, w, h)
            cr.clip()
            left = 54 if self.show_axis else 6
            right = 10
            top = 10
            bottom = 24 if self.show_axis else 6
            plot_w = w - left - right
            plot_h = h - top - bottom
            if plot_w <= 8 or plot_h <= 8:
                cr.restore()
                return
            lo, hi = self._range()
            span = hi - lo
            # griglia orizzontale e scala a sinistra
            cr.set_line_width(1.0)
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(10.0)
            for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
                y = top + (1.0 - frac) * plot_h
                cr.set_source_rgba(1, 1, 1, 0.13 if frac in (0.0, 1.0) else 0.07)
                cr.move_to(left, y)
                cr.line_to(w - right, y)
                cr.stroke()
            cr.set_source_rgba(1, 1, 1, 0.18)
            cr.move_to(left, top)
            cr.line_to(left, top + plot_h)
            cr.stroke()
            if self.show_axis:
                cr.set_source_rgba(MUTED_AXIS[0], MUTED_AXIS[1], MUTED_AXIS[2], 0.98)
                for frac in (1.0, 0.5, 0.0):
                    y = top + (1.0 - frac) * plot_h
                    label = self.axis_fmt(lo + frac * span)
                    ext = cr.text_extents(label)
                    tx = max(2.0, left - 8 - ext.width)
                    if frac >= 0.99:
                        ty = y + ext.height
                    elif frac <= 0.01:
                        ty = y - 2
                    else:
                        ty = y + ext.height / 2.0
                    cr.move_to(tx, ty)
                    cr.show_text(label)
                xlab_y = top + plot_h + 16
                cr.set_source_rgba(MUTED_LABEL[0], MUTED_LABEL[1], MUTED_LABEL[2], 0.95)
                cr.move_to(left, xlab_y)
                cr.show_text("-2 min")
                lab = "ora"
                ext = cr.text_extents(lab)
                cr.move_to(max(left, w - right - ext.width), xlab_y)
                cr.show_text(lab)
            # punti allineati a destra: lo storico parte da sinistra e scorre
            offset = self.max_points - n
            denom = float(max(1, self.max_points - 1))
            cr.set_source_rgba(*self.color)
            cr.set_line_width(1.7)
            if self.fill and n >= 2:
                cr.move_to(left + (offset / denom) * plot_w, top + plot_h)
                for i, v in enumerate(vals):
                    x = left + ((offset + i) / denom) * plot_w
                    y = top + (1.0 - (v - lo) / span) * plot_h
                    cr.line_to(x, y)
                cr.line_to(left + ((offset + n - 1) / denom) * plot_w, top + plot_h)
                cr.close_path()
                cr.set_source_rgba(self.color[0], self.color[1], self.color[2], 0.22)
                cr.fill()
            cr.set_source_rgba(*self.color)
            last_x = last_y = 0.0
            for i, v in enumerate(vals):
                x = left + ((offset + i) / denom) * plot_w
                y = top + (1.0 - (v - lo) / span) * plot_h
                if i == 0:
                    cr.move_to(x, y)
                else:
                    cr.line_to(x, y)
                last_x, last_y = x, y
            if n >= 2:
                cr.stroke()
            cr.arc(last_x, last_y, 2.8, 0, 2 * math.pi)
            cr.fill()
            cr.restore()

        def queue_redraw(self):
            self.queue_draw()

        def append(self, value):
            self.history.append(value)
            if len(self.history) > self.max_points:
                del self.history[0]
            self.queue_draw()

        def stats(self, fmt="%.0f", unit="%"):
            vals = self.history
            if not vals:
                return "In raccolta..."
            media = sum(vals) / float(len(vals))
            return "max %s%s   media %s%s\n%d campioni" % (
                fmt % max(vals), unit, fmt % media, unit, len(vals))

    class CoreSquares(Gtk.DrawingArea):
        """Quadratini piccoli dei core CPU, da mettere a destra del riquadro."""
        def __init__(self, values, max_cores=16):
            super().__init__()
            self.values = list(values or [])
            self.max_cores = max_cores
            # Stessa misura della 1.2.0: griglia 4x4 dei core, senza riquadro.
            self.set_size_request(78, 78)
            self.set_hexpand(False)
            self.set_vexpand(False)
            self.get_style_context().add_class("coregrid")
            self.connect("draw", self.on_draw)

        def on_draw(self, area, cr):
            w = area.get_allocated_width()
            h = area.get_allocated_height()
            vals = self.values[:self.max_cores]
            n = len(vals)
            if n == 0 or w < 16 or h < 16:
                return
            cols = 4 if n > 8 else 2
            rows = int(math.ceil(n / float(cols)))
            gap = 3.0
            side = min((w - gap * (cols + 1)) / cols, (h - gap * (rows + 1)) / rows, 12.0)
            side = max(7.0, side)
            grid_w = cols * side + (cols - 1) * gap
            grid_h = rows * side + (rows - 1) * gap
            ox = max(0.0, (w - grid_w) / 2.0)
            oy = max(0.0, (h - grid_h) / 2.0)
            cr.save()
            # niente rettangolo di sfondo: solo i quadratini dei core
            for i, v in enumerate(vals):
                r = i // cols
                c = i % cols
                x = ox + c * (side + gap)
                y = oy + r * (side + gap)
                cr.set_source_rgba(1, 1, 1, 0.10)
                cr.rectangle(x, y, side, side)
                cr.fill()
                fill = max(0.0, min(100.0, v)) / 100.0
                if v >= 80:
                    col = WARN
                elif v >= 50:
                    col = (0.95, 0.75, 0.35)
                else:
                    col = ACCENT
                # anche a carico basso il quadratino resta visibile e colorato
                fh = max(2.0, side * fill) if fill > 0 else max(2.0, side * 0.18)
                cr.set_source_rgba(col[0], col[1], col[2], 0.95)
                cr.rectangle(x, y + side - fh, side, fh)
                cr.fill()
                cr.set_source_rgba(0.45, 0.62, 0.82, 0.95)
                cr.set_line_width(1.0)
                cr.rectangle(x + 0.5, y + 0.5, side - 1.0, side - 1.0)
                cr.stroke()
            cr.restore()

        def set_values(self, values):
            vals = list(values or [])
            if vals == self.values:
                return
            self.values = vals
            self.queue_draw()

    class MultiLineChart(Gtk.DrawingArea):
        """Grafico leggero per piu' serie (es. lettura e scrittura disco)."""
        def __init__(self, series, max_points=60, height=128, axis_fmt=None):
            super().__init__()
            self.series = series  # lista di dict: name, history, color
            self.max_points = max_points
            self.axis_fmt = axis_fmt or (lambda v: "%.0f" % v)
            self.set_size_request(-1, height)
            self.connect("draw", self.on_draw)

        def on_draw(self, area, cr):
            w = area.get_allocated_width()
            h = area.get_allocated_height()
            if w < 64 or h < 48:
                return
            cr.save()
            cr.rectangle(0, 0, w, h)
            cr.clip()
            left, right, top, bottom = 78, 12, 10, 24
            plot_w = w - left - right
            plot_h = h - top - bottom
            if plot_w <= 8 or plot_h <= 8:
                cr.restore()
                return
            tutti = [v for s in self.series for v in s["history"]]
            vmax = max(tutti) if tutti else 0.0
            lo = 0.0
            hi = vmax * 1.15 if vmax > 0 else 1.0
            span = hi - lo
            # griglia + etichette
            cr.set_line_width(1.0)
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(10.0)
            for frac in (0.0, 0.5, 1.0):
                y = top + (1.0 - frac) * plot_h
                cr.set_source_rgba(1, 1, 1, 0.13 if frac in (0.0, 1.0) else 0.07)
                cr.move_to(left, y)
                cr.line_to(w - right, y)
                cr.stroke()
                label = self.axis_fmt(lo + frac * span)
                ext = cr.text_extents(label)
                cr.set_source_rgba(MUTED_AXIS[0], MUTED_AXIS[1], MUTED_AXIS[2], 0.98)
                if frac >= 0.99:
                    ty = y + ext.height
                elif frac <= 0.01:
                    ty = y - 2
                else:
                    ty = y + ext.height / 2.0
                cr.move_to(max(2.0, left - 8 - ext.width), ty)
                cr.show_text(label)
            cr.set_source_rgba(1, 1, 1, 0.18)
            cr.move_to(left, top)
            cr.line_to(left, top + plot_h)
            cr.stroke()
            xlab_y = top + plot_h + 16
            cr.set_source_rgba(MUTED_LABEL[0], MUTED_LABEL[1], MUTED_LABEL[2], 0.95)
            cr.move_to(left, xlab_y)
            cr.show_text("-2 min")
            lab = "ora"
            ext = cr.text_extents(lab)
            cr.move_to(max(left, w - right - ext.width), xlab_y)
            cr.show_text(lab)
            denom = float(max(1, self.max_points - 1))
            for s in self.series:
                hist = s["history"]
                n = len(hist)
                if n == 0:
                    continue
                offset = self.max_points - n
                col = s["color"]
                cr.set_source_rgba(col[0], col[1], col[2], 0.95)
                cr.set_line_width(1.8)
                lx = ly = 0.0
                for i, v in enumerate(hist):
                    x = left + ((offset + i) / denom) * plot_w
                    y = top + (1.0 - (v - lo) / span) * plot_h
                    if i == 0:
                        cr.move_to(x, y)
                    else:
                        cr.line_to(x, y)
                    lx, ly = x, y
                if n >= 2:
                    cr.stroke()
                cr.arc(lx, ly, 2.8, 0, 2 * math.pi)
                cr.fill()
            cr.restore()

        def queue_redraw(self):
            self.queue_draw()

    class UsageBar(Gtk.DrawingArea):
        """Barra di utilizzo orizzontale (disco, memoria, ecc.)."""
        def __init__(self, pct=0.0, height=10):
            super().__init__()
            self.pct = float(pct or 0.0)
            self.set_size_request(-1, height)
            self.connect("draw", self.on_draw)

        def set_pct(self, pct):
            self.pct = max(0.0, min(100.0, float(pct or 0.0)))
            self.queue_draw()

        def on_draw(self, area, cr):
            w = area.get_allocated_width()
            h = area.get_allocated_height()
            if w <= 0 or h <= 0:
                return
            r = h / 2.0
            def rr(x, y, rw, rh, rad):
                rad = min(rad, rw / 2.0, rh / 2.0)
                cr.new_sub_path()
                cr.arc(x + rw - rad, y + rad, rad, -math.pi / 2, 0)
                cr.arc(x + rw - rad, y + rh - rad, rad, 0, math.pi / 2)
                cr.arc(x + rad, y + rh - rad, rad, math.pi / 2, math.pi)
                cr.arc(x + rad, y + rad, rad, math.pi, 3 * math.pi / 2)
                cr.close_path()
            cr.set_source_rgba(1, 1, 1, 0.10)
            rr(0, 0, w, h, r)
            cr.fill()
            if self.pct > 0:
                if self.pct >= 90:
                    col = (0.90, 0.32, 0.32)
                elif self.pct >= 75:
                    col = (0.95, 0.67, 0.30)
                else:
                    col = ACCENT
                fw = max(h, w * self.pct / 100.0)
                cr.set_source_rgba(col[0], col[1], col[2], 0.95)
                rr(0, 0, min(w, fw), h, r)
                cr.fill()

    # ------------------------------------------------------------------
    class DebianUgWindow(Gtk.Window):
        def __init__(self):
            super().__init__(title="Debian Ug")
            self.set_default_size(1760, 1200)
            self.set_size_request(1280, 860)
            self.set_position(Gtk.WindowPosition.CENTER)
            try:
                self.set_wmclass("debian-ug", "Debian Ug")
            except Exception:
                pass
            bind_window_icon(self)
            self.collector = collector
            self.paused = False
            self._minimized = False
            self.interval = 2.0  # secondi: 2 s tiene il programma leggero
            self.sort_col = "vram"
            self.sort_desc = True
            self.filter_text = ""
            self.history_free = []    # GB liberi su "/", max 60 campioni
            self.history_read = []    # byte/s lettura disco, max 60 campioni
            self.history_write = []   # byte/s scrittura disco, max 60 campioni
            self.history_disk = []    # percentuale usata su "/", max 60 campioni
            self.disk_cards = {}
            self.action_msg = ""
            self.connect("window-state-event", self.on_window_state)
            self.build_ui()
            self.start_timer()

        # ------------------------------------------------------------------
        def build_ui(self):
            # CSS tema blu notte, vicino ai colori dell'icona (#101622 / #121c2a / #3a465c)
            css = """
            * { font-family: "Sans", sans-serif; }
            window, dialog, notebook, notebook stack,
            scrolledwindow, viewport, undershoot, overshoot {
                background-image: none;
                background-color: #101622;
                color: #e8eef6;
            }
            box, grid {
                background-image: none;
                background-color: transparent;
                color: #e8eef6;
            }
            headerbar {
                background-image: none;
                background-color: #121c2a;
                color: #e8eef6;
                border-bottom: 1px solid #3a465c;
                box-shadow: none;
                min-height: 44px;
                padding: 4px 8px;
            }
            headerbar button {
                background-image: none;
                background-color: #1a2738;
                color: #e8eef6;
                border: 1px solid #3a465c;
            }
            .panel, #panel {
                background-image: none;
                background-color: #162233;
                border: 1px solid #2a3c54;
                border-radius: 8px;
                padding: 10px;
            }
            .apptitle { font-size: 16pt; font-weight: bold; color: #e8eef6; }
            .title { font-size: 12pt; font-weight: bold; color: #e8eef6; }
            .proctitle { font-size: 13pt; font-weight: bold; color: #e8eef6; }
            .diskbig { font-size: 12pt; font-weight: bold; color: #e8eef6; }
            .metric { font-size: 14pt; font-weight: bold; color: #e8eef6; }
            .value { font-size: 11pt; color: #d5e2f0; }
            .muted { font-size: 10pt; color: #8eabc4; }
            .accent { color: #4aa3f0; }
            .warn { color: #f08a3c; }
            .ok { color: #57c06a; }
            .gpu { font-size: 14pt; font-weight: bold; color: #3ec8d4; }
            .gtt { font-size: 14pt; font-weight: bold; color: #b39bff; }
            .disk { font-size: 14pt; font-weight: bold; color: #7ec8ff; }
            button {
                background-image: none;
                background-color: #1e3148;
                color: #e8eef6;
                border: 1px solid #3a465c;
                border-radius: 6px;
                padding: 5px 12px;
            }
            button:hover { background-color: #27415e; }
            button:disabled { color: #6b7f94; }
            entry {
                background-color: #0e1724;
                color: #e8eef6;
                border: 1px solid #3a465c;
                border-radius: 6px;
                padding: 6px 8px;
                font-size: 11pt;
            }
            treeview, treeview.view, .view {
                background-color: #0e1724;
                color: #e8eef6;
                font-size: 11.5pt;
            }
            treeview:selected, treeview.view:selected, .view:selected {
                background-color: #1d4f86;
                color: #ffffff;
            }
            scrolledwindow, scrolledwindow viewport {
                background-color: #0e1724;
            }
            treeview header,
            treeview header button,
            treeview header button:hover,
            treeview header button:active,
            treeview header button:checked,
            .view header button,
            .view header button:hover {
                background-image: none;
                background-color: #0e1724;
                color: #c5d7ea;
                font-size: 10.5pt;
                font-weight: bold;
                padding: 6px 8px;
                border: none;
                border-radius: 0;
                box-shadow: none;
                outline: none;
            }
            treeview header button {
                border-bottom: 1px solid #24364c;
                border-right: 1px solid #1a2a3c;
            }
            drawingarea, .coregrid, drawingarea.coregrid {
                background-image: none;
                background-color: transparent;
            }
            notebook { background-color: #101622; background-image: none; }
            notebook header, notebook header.top, notebook > header, notebook tabs {
                background-image: none;
                background-color: #101622;
                border-color: #3a465c;
            }
            notebook tab {
                background-image: none;
                background-color: #162233;
                color: #8eabc4;
                padding: 6px 18px;
                margin-right: 3px;
                border-radius: 6px 6px 0 0;
            }
            notebook tab:checked {
                background-image: none;
                background-color: #1e3148;
                color: #e8eef6;
                font-weight: bold;
            }
            notebook tab label { color: inherit; }
            combobox, combobox button {
                background-image: none;
                background-color: #1e3148;
                color: #e8eef6;
            }
            scrollbar slider { background-color: #3a465c; border-radius: 6px; }
            """
            try:
                provider = Gtk.CssProvider()
                provider.load_from_data(css.encode("utf-8"))
                Gtk.StyleContext.add_provider_for_screen(
                    Gdk.Screen.get_default(), provider,
                    Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            except Exception:
                pass

            # layout principale
            main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            main.set_border_width(10)
            self.add(main)

            # --- barra superiore: un solo logo, accanto al titolo ---
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            icon_pix = None
            try:
                pixbufs = load_icon_pixbufs()
                if pixbufs:
                    icon_pix = pixbufs[-1].scale_simple(28, 28, GdkPixbuf.InterpType.BILINEAR)
            except Exception:
                icon_pix = None
            if icon_pix is not None:
                top.pack_start(Gtk.Image.new_from_pixbuf(icon_pix), False, False, 0)
            top.pack_start(styled_label("Debian Ug", "apptitle"), False, False, 0)
            self.lbl_status = styled_label("", "muted")
            self.lbl_status.set_margin_start(8)
            top.pack_start(self.lbl_status, False, False, 0)
            header = Gtk.HeaderBar()
            header.set_show_close_button(True)
            header.set_title("Debian Ug")
            try:
                # niente icona extra nella HeaderBar: resta solo il logo accanto al titolo
                header.set_decoration_layout(":minimize,maximize,close")
            except Exception:
                pass
            top.set_hexpand(True)
            header.set_custom_title(top)
            self.set_titlebar(header)

            # --- schede: Processi / Dischi / Info ---
            self.notebook = Gtk.Notebook()
            self.notebook.connect("switch-page", self.on_switch_page)
            main.pack_start(self.notebook, True, True, 0)
            self._update_busy = False
            self._update_info = None

            # ================= scheda Processi =================
            page_proc = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            page_proc.set_border_width(8)
            self.notebook.append_page(page_proc, Gtk.Label(label="Processi"))

            # area prestazioni: CPU / RAM / GPU / GTT / DISCO, altezza fissa
            # cosi' lo spazio extra della finestra va alla tabella processi.
            perf = Gtk.Grid()
            perf.set_column_homogeneous(True)
            perf.set_column_spacing(8)
            perf.set_row_spacing(0)
            panels = (
                self.build_cpu_panel(),
                self.build_ram_panel(),
                self.build_gpu_panel(),
                self.build_gtt_panel(),
                self.build_disk_panel(),
            )
            for i, panel in enumerate(panels):
                panel.set_hexpand(True)
                panel.set_vexpand(False)
                perf.attach(panel, i, 0, 1, 1)
            page_proc.pack_start(perf, False, False, 0)

            # sezione processi: priorita' visiva e spazio verticale
            proc_head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            proc_head.set_margin_top(4)
            proc_head.pack_start(styled_label("Processi", "proctitle"), False, False, 0)
            self.lbl_count = styled_label("", "muted")
            proc_head.pack_end(self.lbl_count, False, False, 0)
            page_proc.pack_start(proc_head, False, False, 0)

            search_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.search_entry = Gtk.Entry()
            self.search_entry.set_placeholder_text("Filtra per nome, PID o utente...")
            self.search_entry.connect("changed", self.on_search)
            search_box.pack_start(self.search_entry, True, True, 0)
            page_proc.pack_start(search_box, False, False, 0)

            self.proc_tree = self.build_proc_table()
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            scroll.set_min_content_height(500)
            scroll.set_shadow_type(Gtk.ShadowType.IN)
            scroll.add(self.proc_tree)
            page_proc.pack_start(scroll, True, True, 0)

            # barra inferiore (azioni)
            bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            self.btn_kill = Gtk.Button(label="Termina processo")
            self.btn_kill.set_sensitive(False)
            self.btn_kill.connect("clicked", self.on_kill)
            bottom.pack_end(self.btn_kill, False, False, 0)
            self.btn_details = Gtk.Button(label="Dettagli")
            self.btn_details.set_sensitive(False)
            self.btn_details.connect("clicked", self.on_details)
            bottom.pack_end(self.btn_details, False, False, 0)
            self.lbl_hint = styled_label("Seleziona una riga per vedere i dettagli o terminarla", "muted")
            self.lbl_hint.set_ellipsize(Pango.EllipsizeMode.END)
            bottom.pack_start(self.lbl_hint, True, True, 0)
            page_proc.pack_start(bottom, False, False, 0)

            # ================= scheda Dischi =================
            page_disks = self.build_disks_page()
            self.notebook.append_page(page_disks, Gtk.Label(label="Dischi"))

            # ================= scheda Info =================
            page_info = self.build_info_page()
            self.notebook.append_page(page_info, Gtk.Label(label="Info"))

        # ------------------------------------------------------------------
        def build_disks_page(self):
            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            outer.pack_start(scroll, True, True, 0)
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            page.set_border_width(8)
            scroll.add(page)

            intro = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            intro.pack_start(styled_label("Spazio su disco", "apptitle"), False, False, 0)
            self.lbl_storage = styled_label("Disco: n/d", "muted")
            intro.pack_start(self.lbl_storage, False, False, 0)
            page.pack_start(intro, False, False, 0)

            # schede di capienza (/ e /boot/efi)
            self.disk_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            page.pack_start(self.disk_list_box, False, False, 0)

            # grafico attivita' del disco: lettura e scrittura
            act = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            act.set_name("panel")
            act_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            act_top.pack_start(styled_label("Attivita' del disco", "title"), False, False, 0)
            self.lbl_io_live = styled_label("Lettura n/d  -  Scrittura n/d", "muted")
            act_top.pack_end(self.lbl_io_live, False, False, 0)
            act.pack_start(act_top, False, False, 0)
            self.chart_disk_io = MultiLineChart([
                {"name": "Lettura", "history": self.history_read, "color": ACCENT},
                {"name": "Scrittura", "history": self.history_write, "color": (0.95, 0.60, 0.30)},
            ], max_points=60, height=140, axis_fmt=_fmt_rate)
            act.pack_start(self.chart_disk_io, False, False, 0)
            page.pack_start(act, False, False, 0)

            # grafico spazio libero di "/" nel tempo
            free = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            free.set_name("panel")
            free_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            free_top.pack_start(styled_label("Spazio libero nel tempo  -  /", "title"), False, False, 0)
            self.lbl_free_live = styled_label("Ora: n/d", "value")
            free_top.pack_end(self.lbl_free_live, False, False, 0)
            free.pack_start(free_top, False, False, 0)
            self.chart_disk_free = Sparkline(
                self.history_free, max_points=60, color=OK, height=120,
                auto_scale=True, floor_zero=False, min_value=0.0,
                axis_fmt=lambda v: "%.0f" % v)
            free.pack_start(self.chart_disk_free, False, False, 0)
            page.pack_start(free, False, False, 0)

            self.lbl_disk_footer = styled_label(
                "Lo spazio libero e' quello realmente disponibile per i tuoi file. "
                "I valori sono in GB decimali, come in Windows.", "muted")
            self.lbl_disk_footer.set_line_wrap(True)
            page.pack_start(self.lbl_disk_footer, False, False, 0)
            return outer

        def _make_disk_card(self, mount):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            card.set_name("panel")
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            lbl_title = styled_label("", "title")
            top.pack_start(lbl_title, False, False, 0)
            lbl_pct = styled_label("", "title")
            top.pack_end(lbl_pct, False, False, 0)
            card.pack_start(top, False, False, 0)
            bar = UsageBar(0.0, 16)
            card.pack_start(bar, False, False, 0)
            lbl_main = styled_label("", "diskbig")
            card.pack_start(lbl_main, False, False, 0)
            lbl_detail = styled_label("", "muted")
            card.pack_start(lbl_detail, False, False, 0)
            self.disk_cards[mount] = {
                "title": lbl_title, "pct": lbl_pct, "bar": bar,
                "main": lbl_main, "detail": lbl_detail, "widget": card,
            }
            return card

        def refresh_disks_page(self, data):
            dischi = data.get("disks", [])
            presenti = {d["mount"] for d in dischi}
            # crea le schede mancanti e aggiorna quelle esistenti
            for d in dischi:
                card = self.disk_cards.get(d["mount"])
                if card is None:
                    widget = self._make_disk_card(d["mount"])
                    card = self.disk_cards[d["mount"]]
                    self.disk_list_box.pack_start(widget, False, False, 0)
                    widget.show_all()
            for mnt in list(self.disk_cards):
                if mnt not in presenti:
                    self.disk_cards[mnt]["widget"].destroy()
                    del self.disk_cards[mnt]
            for d in dischi:
                c = self.disk_cards[d["mount"]]
                c["title"].set_text("%s  -  %s" % (d["label"], d["mount"]))
                c["pct"].set_text(_fmt_pct(d["pct"]))
                c["bar"].set_pct(d["pct"])
                c["main"].set_text("%s liberi su %s" % (_fmt_cap(d["free"]), _fmt_cap(d["total"])))
                c["detail"].set_text("Usati %s  -  Liberi %s  -  Dispositivo %s  -  Filesystem %s" % (
                    _fmt_cap(d["used"]), _fmt_cap(d["free"]), d["device"], d["fstype"]))

            st = data.get("storage")
            if st:
                tipo = "SSD" if st["rotational"] is False else ("HDD" if st["rotational"] else "disco")
                self.lbl_storage.set_text("Disco fisico: %s  -  %s %s  -  Lettura %s  -  Scrittura %s" % (
                    st["model"].strip(), tipo, _fmt_cap(st["size"]),
                    _fmt_rate(data.get("disk_read_bps")), _fmt_rate(data.get("disk_write_bps"))))
            else:
                self.lbl_storage.set_text("Disco fisico: n/d")
            self.lbl_disk_footer.set_text(
                "Spazio realmente disponibile per i tuoi file. Valori in GB decimali, come in Windows.  "
                "Sistema acceso da %s." % _fmt_uptime(data.get("uptime")))

            # etichette e grafici della sezione Dischi
            letti = data.get("disk_read_bps", 0.0)
            scritti = data.get("disk_write_bps", 0.0)
            self.lbl_io_live.set_text("Lettura %s  -  Scrittura %s" % (_fmt_rate(letti), _fmt_rate(scritti)))
            if self.history_free:
                self.lbl_free_live.set_text("Ora: %.0f GB" % self.history_free[-1])
            self.chart_disk_io.queue_redraw()
            self.chart_disk_free.queue_redraw()

        # ------------------------------------------------------------------
        def build_cpu_panel(self):
            panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            panel.set_name("panel")
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            left.pack_start(styled_label("CPU", "title"), False, False, 0)
            self.lbl_cpu = styled_label("CPU: n/d", "metric")
            left.pack_start(self.lbl_cpu, False, False, 0)
            self.lbl_freq = styled_label("Freq: n/d MHz", "muted")
            left.pack_start(self.lbl_freq, False, False, 0)
            self.lbl_load = styled_label("Load: n/d", "muted")
            left.pack_start(self.lbl_load, False, False, 0)
            self.lbl_temp = styled_label("Temp CPU: n/d C", "muted")
            left.pack_start(self.lbl_temp, False, False, 0)
            row.pack_start(left, True, True, 0)
            cores_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            cores_box.set_name("cores-box")
            cores_box.pack_start(styled_label("Core", "muted"), False, False, 0)
            self.bar_cores = CoreSquares([], max_cores=16)
            cores_box.pack_start(self.bar_cores, False, False, 0)
            row.pack_end(cores_box, False, False, 0)
            panel.pack_start(row, False, False, 0)
            self.spark_cpu = Sparkline([], max_points=60, color=ACCENT, height=100)
            panel.pack_start(self.spark_cpu, False, False, 0)
            return panel

        def build_ram_panel(self):
            panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            panel.set_name("panel")
            panel.pack_start(styled_label("RAM", "title"), False, False, 0)
            self.lbl_ram = styled_label("Usata: n/d", "metric")
            panel.pack_start(self.lbl_ram, False, False, 0)
            self.lbl_ram_tot = styled_label("Totale: n/d\nLibero: n/d", "value")
            self.lbl_ram_tot.set_line_wrap(True)
            panel.pack_start(self.lbl_ram_tot, False, False, 0)
            self.lbl_ram_freq = styled_label("Frequenza: n/d", "muted")
            panel.pack_start(self.lbl_ram_freq, False, False, 0)
            self.spark_ram = Sparkline([], max_points=60, color=OK, height=108)
            panel.pack_start(self.spark_ram, False, False, 0)
            return panel

        def _info_card(self, title):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            card.set_name("panel")
            card.set_hexpand(True)
            card.set_vexpand(True)
            card.pack_start(styled_label(title, "title"), False, False, 0)
            return card

        def _info_value(self, text, css_class="value"):
            label = styled_label(text, css_class)
            label.set_line_wrap(True)
            label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            label.set_xalign(0.0)
            label.set_hexpand(True)
            return label

        def build_info_page(self):
            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            outer.pack_start(scroll, True, True, 0)
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            page.set_border_width(8)
            scroll.add(page)

            grid = Gtk.Grid()
            grid.set_column_homogeneous(True)
            grid.set_row_homogeneous(True)
            grid.set_column_spacing(8)
            grid.set_row_spacing(8)
            grid.set_hexpand(True)
            grid.set_vexpand(True)

            version = self._info_card("Debian Ug")
            brand = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
            icon_pix = load_info_icon_pixbuf(168)
            if icon_pix is not None:
                brand.pack_start(Gtk.Image.new_from_pixbuf(icon_pix), False, False, 0)
            brand_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            brand_txt.set_valign(Gtk.Align.CENTER)
            self.lbl_info_ver = self._info_value(
                "Versione installata: %s" % installed_version(), "metric")
            brand_txt.pack_start(self.lbl_info_ver, False, False, 0)
            self.lbl_info_repo = self._info_value(
                "Repository: https://github.com/%s" % GITHUB_REPO, "muted")
            brand_txt.pack_start(self.lbl_info_repo, False, False, 0)
            brand.pack_start(brand_txt, True, True, 0)
            version.pack_start(brand, True, True, 0)
            grid.attach(version, 0, 0, 1, 1)

            foot = self._info_card("Consumo di Debian Ug")
            self.lbl_info_cpu = self._info_value("CPU: n/d", "metric")
            foot.pack_start(self.lbl_info_cpu, False, False, 0)
            self.lbl_info_ram = self._info_value("RAM: n/d", "value")
            foot.pack_start(self.lbl_info_ram, False, False, 0)
            foot.pack_start(self._info_value(
                "CPU di questo processo negli ultimi 2 minuti.", "muted"), False, False, 0)
            self.history_self_cpu = []
            self.spark_self_cpu = Sparkline(
                self.history_self_cpu, max_points=60, color=ACCENT, height=78,
                auto_scale=False, min_value=0.0, max_value=5.0,
                axis_fmt=lambda v: "%.1f" % v)
            foot.pack_start(self.spark_self_cpu, True, True, 0)
            grid.attach(foot, 1, 0, 1, 1)

            updates = self._info_card("Aggiornamenti")
            self.lbl_info_remote = self._info_value(
                "Versione su GitHub: controllo in corso...", "value")
            updates.pack_start(self.lbl_info_remote, False, False, 0)
            self.lbl_info_status = self._info_value("", "muted")
            updates.pack_start(self.lbl_info_status, False, False, 0)
            actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.btn_check_upd = Gtk.Button(label="Controlla aggiornamenti")
            self.btn_check_upd.connect("clicked", self.on_check_update)
            actions.pack_start(self.btn_check_upd, False, False, 0)
            self.btn_apply_upd = Gtk.Button(label="Aggiorna da GitHub")
            self.btn_apply_upd.set_sensitive(False)
            self.btn_apply_upd.connect("clicked", self.on_apply_update)
            actions.pack_start(self.btn_apply_upd, False, False, 0)
            updates.pack_start(actions, False, False, 0)
            self.lbl_info_msg = self._info_value("", "muted")
            updates.pack_start(self.lbl_info_msg, False, False, 0)
            grid.attach(updates, 0, 1, 1, 1)

            sysinfo = read_system_info()
            system = self._info_card("Sistema")
            self.lbl_info_debian = self._info_value("Debian: %s" % sysinfo["debian"], "value")
            self.lbl_info_kernel = self._info_value("Kernel: %s" % sysinfo["kernel"], "value")
            self.lbl_info_desktop = self._info_value("Sessione: %s" % sysinfo["desktop"], "value")
            self.lbl_info_cpu_model = self._info_value("CPU: %s" % sysinfo["cpu"], "value")
            self.lbl_info_gpu_model = self._info_value("GPU: %s" % sysinfo["gpu"], "value")
            self.lbl_info_ram_total = self._info_value("RAM totale: %s" % sysinfo["ram"], "value")
            self.lbl_info_uptime = self._info_value("Acceso da: %s" % read_uptime_text(), "value")
            for lab in (
                self.lbl_info_debian, self.lbl_info_kernel, self.lbl_info_desktop,
                self.lbl_info_cpu_model, self.lbl_info_gpu_model, self.lbl_info_ram_total,
                self.lbl_info_uptime,
            ):
                system.pack_start(lab, False, False, 0)
            grid.attach(system, 1, 1, 1, 1)

            note = self._info_card("Come funziona l'aggiornamento")
            note.pack_start(self._info_value(
                "La scheda Info legge la versione pubblicata su GitHub, senza token. "
                "Se c'e' una versione nuova, Aggiorna da GitHub scarica il pacchetto, "
                "fa un backup, installa i file e riavvia Debian Ug. "
                "Non chiede sudo interattivo e non tocca i modelli.",
                "muted"), False, False, 0)
            grid.attach(note, 0, 2, 1, 1)

            credits = self._info_card("Crediti e licenza")
            credits.pack_start(self._info_value(
                "Debian Ug. Il codice di questa applicazione e' nel repository del progetto.",
                "value"), False, False, 0)
            credits.pack_start(self._info_value(
                "Lo swirl e' il Debian Open Use Logo, Copyright (c) 1999 "
                "Software in the Public Interest, Inc., rilasciato sotto "
                "LGPL-3+ e CC BY-SA 3.0. Fonte: https://www.debian.org/logos/",
                "muted"), False, False, 0)
            credits.pack_start(self._info_value(
                "Debian Ug non e' affiliato al progetto Debian.",
                "muted"), False, False, 0)
            grid.attach(credits, 1, 2, 1, 1)

            page.pack_start(grid, True, True, 0)
            self._self_usage = None
            self._self_usage_ready = False
            return outer

        def refresh_info_footprint(self):
            """Aggiorna CPU e RAM proprie. Chiamata solo dal timer gia' esistente."""
            if not hasattr(self, "lbl_info_cpu"):
                return
            sample = read_self_usage(self._self_usage)
            self._self_usage = sample
            if sample.get("cpu") is None:
                cpu_txt = "CPU: n/d"
            else:
                cpu_txt = "CPU: %.1f %%" % sample["cpu"]
            if sample.get("rss_kib") is None:
                ram_txt = "RAM: n/d"
            else:
                ram_txt = "RAM: %.1f MiB" % (sample["rss_kib"] / 1024.0)
            self._set_label(self.lbl_info_cpu, cpu_txt)
            self._set_label(self.lbl_info_ram, ram_txt)
            if sample.get("cpu") is not None and hasattr(self, "spark_self_cpu"):
                # Il primo campione dopo l'avvio include il costo di apertura.
                if self._self_usage_ready:
                    self.spark_self_cpu.append(min(5.0, sample["cpu"]))
                self._self_usage_ready = True
            if hasattr(self, "lbl_info_uptime"):
                self._set_label(self.lbl_info_uptime, "Acceso da: %s" % read_uptime_text())

        def build_gpu_panel(self):
            panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            panel.set_name("panel")
            panel.pack_start(styled_label("GPU Radeon 680M", "title"), False, False, 0)
            self.lbl_gpu = styled_label("GPU: n/d", "gpu")
            panel.pack_start(self.lbl_gpu, False, False, 0)
            self.lbl_clocks = styled_label("SCLK/MCLK: n/d", "muted")
            panel.pack_start(self.lbl_clocks, False, False, 0)
            self.lbl_gtemp = styled_label("Temp GPU: n/d C", "muted")
            panel.pack_start(self.lbl_gtemp, False, False, 0)
            self.lbl_power = styled_label("Potenza: n/d W", "muted")
            panel.pack_start(self.lbl_power, False, False, 0)
            self.lbl_vram = styled_label("Usata: n/d\nTotale: n/d\nLibero: n/d", "value")
            self.lbl_vram.set_line_wrap(True)
            panel.pack_start(self.lbl_vram, False, False, 0)
            self.spark_vram = Sparkline([], max_points=60, color=(0.30, 0.85, 0.75), height=108)
            panel.pack_start(self.spark_vram, False, False, 0)
            return panel

        def build_gtt_panel(self):
            panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            panel.set_name("panel")
            panel.pack_start(styled_label("GTT", "title"), False, False, 0)
            self.lbl_gtt = styled_label("Usata: n/d", "gtt")
            panel.pack_start(self.lbl_gtt, False, False, 0)
            self.lbl_gtt_mem = styled_label("Totale: n/d\nLibero: n/d", "value")
            self.lbl_gtt_mem.set_line_wrap(True)
            panel.pack_start(self.lbl_gtt_mem, False, False, 0)
            self.spark_gtt = Sparkline([], max_points=60, color=(0.55, 0.45, 0.95), height=118)
            panel.pack_start(self.spark_gtt, False, False, 0)
            return panel

        def build_disk_panel(self):
            panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            panel.set_name("panel")
            panel.pack_start(styled_label("DISCO", "title"), False, False, 0)
            self.lbl_disk_short = styled_label("Disco: n/d", "disk")
            panel.pack_start(self.lbl_disk_short, False, False, 0)
            self.lbl_disk_cap = styled_label("Usato / Totale / Libero: n/d", "value")
            self.lbl_disk_cap.set_line_wrap(True)
            panel.pack_start(self.lbl_disk_cap, False, False, 0)
            self.bar_disk_root = UsageBar(0.0, 14)
            panel.pack_start(self.bar_disk_root, False, False, 0)
            self.lbl_disk_io = styled_label("Attivita': n/d", "muted")
            self.lbl_disk_io.set_line_wrap(True)
            panel.pack_start(self.lbl_disk_io, False, False, 0)
            self.spark_disk = Sparkline(self.history_disk, max_points=60,
                                        color=(0.45, 0.72, 0.98), height=108)
            panel.pack_start(self.spark_disk, False, False, 0)
            self.btn_go_disks = Gtk.Button(label="Dettagli dischi")
            self.btn_go_disks.connect("clicked", lambda b: self.show_page("dischi"))
            panel.pack_start(self.btn_go_disks, False, False, 0)
            return panel

        # ------------------------------------------------------------------
        def build_proc_table(self):
            """Tabella processi con ordinamento per colonna."""
            columns = [
                ("pid", "PID", 78, 0),
                ("name", "Nome", 260, 1),
                ("user", "Utente", 100, 2),
                ("cpu", "CPU %", 84, 3),
                ("ram", "RAM (MiB)", 108, 4),
                ("gpu", "GPU %", 84, 5),
                ("vram", "VRAM", 120, 6),
                ("gtt", "GTT", 120, 7),
            ]
            # GtkTreeView con model
            self.store = Gtk.ListStore(
                int,      # pid
                str,      # nome
                str,      # utente
                str,      # cpu % (formattato)
                str,      # ram MiB (formattato)
                str,      # gpu % (formattato)
                str,      # vram (formattata)
                str,      # gtt (formattata)
            )
            self.proc_tree = Gtk.TreeView(model=self.store)
            self.proc_tree.set_property("headers-clickable", True)
            self.proc_tree.set_enable_search(False)
            self.proc_tree.set_headers_visible(True)
            self.tree_cols = {}
            for key, label, width, i in columns:
                rend = Gtk.CellRendererText()
                rend.set_property("ypad", 5)
                rend.set_property("xpad", 6)
                col = Gtk.TreeViewColumn()
                col.set_title(label)
                col.pack_start(rend, True)
                col.add_attribute(rend, "text", i)
                col.set_resizable(True)
                col.set_clickable(True)
                if key == "name":
                    col.set_expand(True)
                    col.set_min_width(width)
                    rend.set_property("ellipsize", Pango.EllipsizeMode.END)
                else:
                    col.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
                    col.set_fixed_width(width)
                    if key in ("pid", "cpu", "ram", "gpu", "vram", "gtt"):
                        rend.set_property("xalign", 1.0)
                col.connect("clicked", self.on_col_clicked, key)
                self.proc_tree.append_column(col)
                self.tree_cols[key] = col
            self.col_map = {c[0]: c[3] for c in columns}
            self._update_sort_indicator()
            # selezione riga
            sel = self.proc_tree.get_selection()
            sel.connect("changed", self.on_selection_changed)
            self.proc_tree.connect("row-activated", self.on_row_activate)
            return self.proc_tree

        def _update_sort_indicator(self):
            if not hasattr(self, "tree_cols"):
                return
            for key, col in self.tree_cols.items():
                if key == self.sort_col:
                    col.set_sort_indicator(True)
                    col.set_sort_order(Gtk.SortType.DESCENDING if self.sort_desc else Gtk.SortType.ASCENDING)
                else:
                    col.set_sort_indicator(False)

        def show_page(self, name):
            """Apre la scheda 'processi', 'dischi' oppure 'info'."""
            if name == "dischi":
                self.notebook.set_current_page(1)
            elif name == "info":
                self.notebook.set_current_page(2)
            else:
                self.notebook.set_current_page(0)

        def on_switch_page(self, notebook, page, page_num):
            # la scheda Dischi si aggiorna solo quando viene aperta
            if page_num == 0:
                if hasattr(self, "lbl_count") and hasattr(self, "store"):
                    self.refresh_table()
            elif page_num == 1:
                snap = self.collector.snapshot()
                if snap:
                    self.refresh_disks_page(snap)
            elif page_num == 2:
                self.lbl_info_ver.set_text("Versione installata: %s" % installed_version())
                self.refresh_info_footprint()
                stale = self._update_info is None or not self._update_info.get("ok")
                if stale and not self._update_busy:
                    self.on_check_update(None)

        def on_check_update(self, _btn):
            if self._update_busy:
                return
            self._update_busy = True
            self.btn_check_upd.set_sensitive(False)
            self.btn_apply_upd.set_sensitive(False)
            self.lbl_info_remote.set_text("Versione su GitHub: controllo in corso...")
            self.lbl_info_status.set_text("")
            self.lbl_info_msg.set_text("")

            def worker():
                info = check_github_update()
                GLib.idle_add(self._finish_check_update, info)

            threading.Thread(target=worker, daemon=True).start()

        def _finish_check_update(self, info):
            self._update_busy = False
            self._update_info = info
            self.btn_check_upd.set_sensitive(True)
            remote = info.get("remote") or "n/d"
            if not info.get("ok"):
                self.lbl_info_remote.set_text("Versione su GitHub: n/d")
                self.lbl_info_status.set_text(info.get("message") or "Controllo non riuscito.")
            elif info.get("newer"):
                self.lbl_info_remote.set_text(
                    "Versione su GitHub: %s - nuova versione disponibile" % remote)
                self.lbl_info_status.set_text("")
            else:
                self.lbl_info_remote.set_text(
                    "Versione su GitHub: %s - sei aggiornato" % remote)
                self.lbl_info_status.set_text("")
            self.btn_apply_upd.set_sensitive(bool(info.get("ok") and info.get("newer")))
            if info.get("newer"):
                self.lbl_info_msg.set_text(
                    "L'installazione riavvia Debian Ug.")
            else:
                self.lbl_info_msg.set_text("")
            return False

        def on_apply_update(self, _btn):
            info = self._update_info or {}
            if self._update_busy:
                return
            if not info.get("newer"):
                self.lbl_info_msg.set_text("Nessun aggiornamento da installare.")
                return
            dialog = Gtk.Dialog(title="Aggiorna Debian Ug", parent=self, modal=True)
            dialog.add_button("Annulla", Gtk.ResponseType.CANCEL)
            dialog.add_button("Aggiorna", Gtk.ResponseType.OK)
            label = Gtk.Label()
            label.set_markup(
                "Scaricare e installare la versione <b>%s</b> da GitHub?\n\n"
                "I file attuali vengono copiati in un backup nella home.\n"
                "Al termine Debian Ug si riavvia da solo." % (info.get("remote") or "?"))
            dialog.get_content_area().pack_start(label, False, False, 8)
            dialog.show_all()
            resp = dialog.run()
            dialog.destroy()
            if resp != Gtk.ResponseType.OK:
                return
            self._update_busy = True
            self.btn_apply_upd.set_sensitive(False)
            self.btn_check_upd.set_sensitive(False)
            self.lbl_info_msg.set_text("Download e installazione in corso...")
            def worker():
                ok, msg = apply_available_update(info)
                GLib.idle_add(self._finish_apply_update, ok, msg)

            threading.Thread(target=worker, daemon=True).start()

        def _finish_apply_update(self, ok, msg):
            self._update_busy = False
            self.btn_check_upd.set_sensitive(True)
            self.lbl_info_msg.set_text(msg)
            if ok:
                self.lbl_info_status.set_text(
                    "Stato aggiornamenti: installato. Riavvio di Debian Ug...")
                self.btn_apply_upd.set_sensitive(False)
                try:
                    relaunch_debian_ug()
                except Exception as exc:
                    self.lbl_info_msg.set_text(
                        (self.lbl_info_msg.get_text() or "") + " Riavvio non riuscito: %s" % exc)
                    return False
                app = self.get_application()
                if app is not None:
                    app.quit()
                else:
                    self.destroy()
            else:
                self.btn_apply_upd.set_sensitive(True)
            return False

        def on_window_state(self, widget, event):
            # quando la finestra e' ridotta a icona non raccoglie dati
            self._minimized = bool(event.new_window_state & Gdk.WindowState.ICONIFIED)

        @staticmethod
        def _push(lst, value, max_len=60):
            lst.append(value)
            if len(lst) > max_len:
                del lst[0]

        # ------------------------------------------------------------------
        def start_timer(self):
            self.timer_id = None
            self.schedule_timer()

        def schedule_timer(self):
            if self.timer_id is not None:
                GLib.source_remove(self.timer_id)
            self.timer_id = GLib.timeout_add(int(self.interval * 1000), self.on_tick)

        def on_col_clicked(self, col, key):
            if self.sort_col == key:
                self.sort_desc = not self.sort_desc
            else:
                self.sort_col = key
                self.sort_desc = key in ("cpu", "ram", "gpu", "vram", "gtt")
            self._update_sort_indicator()
            self.refresh_table()

        def set_sort(self, key, descending=None):
            """Imposta colonna e verso di ordinamento della tabella processi."""
            valid = ("pid", "name", "user", "cpu", "ram", "gpu", "vram", "gtt")
            if key not in valid:
                return
            self.sort_col = key
            if descending is None:
                self.sort_desc = key in ("cpu", "ram", "gpu", "vram", "gtt")
            else:
                self.sort_desc = bool(descending)
            self._update_sort_indicator()
            self.refresh_table()

        def on_search(self, entry):
            self.filter_text = entry.get_text().strip().lower()
            self.refresh_table()

        def get_selected_proc(self):
            sel = self.proc_tree.get_selection()
            model, it = sel.get_selected()
            if it is None:
                return None
            pid = self.store.get_value(it, 0)
            for p in getattr(self.collector, "_last_procs", []):
                if p["pid"] == pid:
                    return p
            return None

        def on_selection_changed(self, sel):
            model, it = sel.get_selected()
            has_sel = it is not None
            self.btn_details.set_sensitive(has_sel)
            self.btn_kill.set_sensitive(has_sel)
            if not has_sel:
                self.lbl_hint.set_text("Seleziona una riga per vedere i dettagli o terminarla")
                return
            p = self.get_selected_proc()
            if p is not None:
                self.lbl_hint.set_text("Selezionato: %s (PID %d) - %s - %d thread" % (
                    p["name"], p["pid"], _state_label(p.get("state")), p.get("threads", 0)))

        def on_row_activate(self, tree, path, column):
            self.on_details(None)

        def on_details(self, btn):
            """Finestra con i dettagli del processo selezionato."""
            p = self.get_selected_proc()
            if p is None:
                return
            pid = p["pid"]
            cmdline = (_read(os.path.join(PROC, str(pid), "cmdline")) or "").replace("\x00", " ").strip()
            exe = ""
            try:
                exe = os.readlink(os.path.join(PROC, str(pid), "exe"))
            except OSError:
                pass
            dialog = Gtk.Dialog(title="Dettagli processo", parent=self, modal=True)
            dialog.add_button("Chiudi", Gtk.ResponseType.CLOSE)
            dialog.set_default_size(640, 420)
            dialog.set_resizable(False)
            content = dialog.get_content_area()
            content.set_border_width(14)
            content.set_spacing(6)
            grid = Gtk.Grid(column_spacing=14, row_spacing=5)
            rows = [
                ("Nome", p["name"]),
                ("PID", str(pid)),
                ("Utente", p["user"]),
                ("Stato", "%s (%s)" % (_state_label(p.get("state")), p.get("state", "?"))),
                ("Thread", str(p.get("threads", 0))),
                ("CPU", _fmt_pct(p["cpu_pct"])),
                ("RAM", "%.1f MiB" % p["ram_mib"]),
                ("GPU", _fmt_pct(p["gpu_pct"])),
                ("VRAM", _fmt_bytes(p["vram_bytes"])),
                ("GTT", _fmt_bytes(p["gtt_bytes"])),
                ("Eseguibile", exe or "n/d"),
            ]
            for r, (k, v) in enumerate(rows):
                kl = styled_label(k + ":", "muted")
                kl.set_xalign(0.0)
                vl = styled_label(v, "value")
                vl.set_xalign(0.0)
                vl.set_selectable(True)
                vl.set_line_wrap(True)
                vl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
                vl.set_max_width_chars(60)
                grid.attach(kl, 0, r, 1, 1)
                grid.attach(vl, 1, r, 1, 1)
            content.pack_start(grid, False, False, 0)
            cmd_title = styled_label("Comando:", "muted")
            cmd_title.set_xalign(0.0)
            content.pack_start(cmd_title, False, False, 0)
            sw = Gtk.ScrolledWindow()
            sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            sw.set_min_content_height(64)
            tv = Gtk.TextView()
            tv.set_editable(False)
            tv.set_cursor_visible(False)
            tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            tv.get_buffer().set_text(cmdline or "(comando non disponibile)")
            sw.add(tv)
            content.pack_start(sw, True, True, 0)
            dialog.show_all()
            dialog.run()
            dialog.destroy()

        # ------------------------------------------------------------------
        def on_tick(self):
            """Callback del timer: raccoglie dati e aggiorna la GUI."""
            if not self.paused and not self._minimized:
                data = self.collector.update()
                self.update_ui(data)
            return True  # continua il timer

        def _set_label(self, widget, text):
            if widget.get_text() != text:
                widget.set_text(text)

        def update_ui(self, data):
            # stato in alto
            self._set_label(self.lbl_status, "Aggiornato alle %s  -  acceso da %s" % (
                time.strftime("%H:%M:%S"), _fmt_uptime(data.get("uptime"))))
            # CPU
            cpu = data["cpu_pct"]
            self._set_label(self.lbl_cpu, "%s" % _fmt_pct(cpu))
            self._set_label(self.lbl_freq, "Freq: %s MHz" % ("%.0f" % data["freq_mhz"] if data["freq_mhz"] else "n/d"))
            la = data["loadavg"]
            self._set_label(self.lbl_load, "Load: %s" % (", ".join("%.2f" % l for l in la) if la else "n/d"))
            ct = data["cpu_temp"]
            self._set_label(self.lbl_temp, "Temp CPU: %s C" % ("%.1f" % ct if ct is not None else "n/d"))
            if cpu is not None:
                self.spark_cpu.append(cpu)
            self.bar_cores.set_values(data["core_pcts"])
            # RAM: usata / totale / libero
            self._set_label(self.lbl_ram, "Usata %.2f GiB" % data["ram_used_gib"])
            self._set_label(self.lbl_ram_tot, "Totale %.2f GiB\nLibero %.2f GiB" % (
                data["ram_total_gib"], data["ram_free_gib"]))
            ram_freq = data.get("ram_freq_mts")
            self._set_label(self.lbl_ram_freq, "Frequenza: %s" % (
                ("%d MT/s" % ram_freq) if ram_freq else "n/d"))
            if data["ram_pct"] is not None:
                self.spark_ram.append(data["ram_pct"])
            # GPU
            self._set_label(self.lbl_gpu, "%s" % _fmt_pct(data["gpu_busy"]))
            self._set_label(self.lbl_clocks, "SCLK/MCLK: %s / %s MHz" % (
                "%.0f" % data["sclk"] if data["sclk"] else "n/d",
                "%.0f" % data["mclk"] if data["mclk"] else "n/d"))
            gt = data["gpu_temp"]
            self._set_label(self.lbl_gtemp, "Temp GPU: %s C" % ("%.1f" % gt if gt is not None else "n/d"))
            gp = data["gpu_power"]
            self._set_label(self.lbl_power, "Potenza: %s W" % ("%.2f" % gp if gp is not None else "n/d"))
            vu = data["vram_used"]; vt = data["vram_total"]
            gu = data["gtt_used"]; gt = data["gtt_total"]
            if vu is not None and vt:
                self._set_label(self.lbl_vram, "Usata %s\nTotale %s\nLibero %s" % (
                    _fmt_bytes(vu), _fmt_bytes(vt), _fmt_bytes(vt - vu)))
                self.spark_vram.append(vu / float(vt) * 100.0)
            else:
                self._set_label(self.lbl_vram, "Usata: n/d\nTotale: n/d\nLibero: n/d")
            if gu is not None and gt:
                self._set_label(self.lbl_gtt, "Usata %s" % _fmt_bytes(gu))
                self._set_label(self.lbl_gtt_mem, "Totale %s\nLibero %s" % (
                    _fmt_bytes(gt), _fmt_bytes(gt - gu)))
                self.spark_gtt.append(gu / float(gt) * 100.0)
            else:
                self._set_label(self.lbl_gtt, "Usata: n/d")
                self._set_label(self.lbl_gtt_mem, "Totale: n/d\nLibero: n/d")
            rd = data.get("root_disk")
            if rd:
                self._set_label(self.lbl_disk_short, "%s usato" % _fmt_pct(rd["pct"]))
                self._set_label(self.lbl_disk_cap, "Usato %s\nTotale %s\nLibero %s" % (
                    _fmt_cap(rd["used"]), _fmt_cap(rd["total"]), _fmt_cap(rd["free"])))
                self.bar_disk_root.set_pct(rd["pct"])
                self.spark_disk.append(rd["pct"])
            else:
                self._set_label(self.lbl_disk_short, "n/d")
                self._set_label(self.lbl_disk_cap, "Usato / Totale / Libero: n/d")
                self.bar_disk_root.set_pct(0.0)
            letti = float(data.get("disk_read_bps", 0.0))
            scritti = float(data.get("disk_write_bps", 0.0))
            self._set_label(self.lbl_disk_io, "Lettura %s\nScrittura %s" % (
                _fmt_rate(letti), _fmt_rate(scritti)))
            self._push(self.history_read, letti)
            self._push(self.history_write, scritti)
            if rd:
                self._push(self.history_free, rd["free"] / 1e9)
            # le schede non visibili non si ridisegnano
            page = self.notebook.get_current_page()
            if page == 1:
                self.refresh_disks_page(data)
            elif page == 0:
                self.refresh_table()
            elif page == 2:
                self.refresh_info_footprint()

        def refresh_table(self):
            """Ricostruisce la tabella dei processi filtrata e ordinata."""
            tutti = self.collector._last_procs if hasattr(self.collector, "_last_procs") else []
            procs = tutti
            # filtro
            ft = self.filter_text
            if ft:
                try:
                    fpid = int(ft)
                except ValueError:
                    fpid = None
                filtered = []
                for p in procs:
                    if (ft in p["name"].lower() or ft in p["user"].lower()
                            or (fpid is not None and p["pid"] == fpid)):
                        filtered.append(p)
                procs = filtered
            else:
                procs = list(procs)
            if ft:
                self._set_label(self.lbl_count, "%d di %d processi" % (len(procs), len(tutti)))
            else:
                self._set_label(self.lbl_count, "%d processi" % len(tutti))
            # ordinamento
            key = self.sort_col
            desc = self.sort_desc
            if key == "pid":
                procs.sort(key=lambda p: p["pid"], reverse=desc)
            elif key == "name":
                procs.sort(key=lambda p: p["name"], reverse=desc)
            elif key == "user":
                procs.sort(key=lambda p: p["user"], reverse=desc)
            elif key == "cpu":
                procs.sort(key=lambda p: p["cpu_pct"], reverse=desc)
            elif key == "ram":
                procs.sort(key=lambda p: p["ram_mib"], reverse=desc)
            elif key == "gpu":
                procs.sort(key=lambda p: p["gpu_pct"], reverse=desc)
            elif key == "vram":
                procs.sort(key=lambda p: p["vram_bytes"], reverse=desc)
            elif key == "gtt":
                procs.sort(key=lambda p: p["gtt_bytes"], reverse=desc)
            # aggiorna il model in modo incrementale: riscrive solo le celle cambiate,
            # ricostruisce solo se cambia l'insieme o l'ordine dei PID.
            rows = [[
                p["pid"], p["name"], p["user"], "%.1f" % p["cpu_pct"], "%.1f" % p["ram_mib"],
                "%.1f" % p["gpu_pct"], _fmt_bytes(p["vram_bytes"]), _fmt_bytes(p["gtt_bytes"]),
            ] for p in procs]
            store = self.store
            same_order = len(store) == len(rows)
            if same_order:
                it = store.get_iter_first()
                for r in rows:
                    if it is None or store.get_value(it, 0) != r[0]:
                        same_order = False
                        break
                    it = store.iter_next(it)
            if same_order:
                it = store.get_iter_first()
                for r in rows:
                    for c in range(1, 8):
                        if store.get_value(it, c) != r[c]:
                            store.set_value(it, c, r[c])
                    it = store.iter_next(it)
            else:
                sel = self.proc_tree.get_selection()
                model, sit = sel.get_selected()
                sel_pid = store.get_value(sit, 0) if sit is not None else None
                store.clear()
                for r in rows:
                    it = store.append(r)
                    if sel_pid is not None and r[0] == sel_pid:
                        sel.select_iter(it)
            sel = self.proc_tree.get_selection()
            model, sit = sel.get_selected()
            if sit is not None:
                self.on_selection_changed(sel)

        # ------------------------------------------------------------------
        def on_kill(self, btn):
            """Azione Termina processo con conferma."""
            sel = self.proc_tree.get_selection()
            model, it = sel.get_selected()
            if it is None:
                self.lbl_hint.set_text("Nessuna riga selezionata.")
                return
            row = self.store[it]
            pid = row[0]
            name = row[1]
            # finestra di conferma
            dialog = Gtk.Dialog(title="Termina processo", parent=self)
            dialog.add_button("Annulla", Gtk.ResponseType.CANCEL)
            dialog.add_button("SIGTERM", Gtk.ResponseType.OK)
            dialog.add_button("SIGKILL (forza)", Gtk.ResponseType.OK + 1)
            dialog.set_default_size(360, 140)
            label = Gtk.Label()
            label.set_markup("<b>Processo:</b> %s\n<b>PID:</b> %d\n\n"
                             "Scegli il segnale di terminazione." % (name, pid))
            content = dialog.get_content_area()
            content.pack_start(label, False, False, 0)
            dialog.show_all()
            resp = dialog.run()
            if resp == Gtk.ResponseType.OK:
                try:
                    os.kill(pid, 15)  # SIGTERM
                    self.lbl_hint.set_text("SIGTERM inviato a PID %d" % pid)
                except Exception as e:
                    self.lbl_hint.set_text("Errore: %s" % e)
            elif resp == Gtk.ResponseType.OK + 1:
                try:
                    os.kill(pid, 9)  # SIGKILL
                    self.lbl_hint.set_text("SIGKILL inviato a PID %d" % pid)
                except Exception as e:
                    self.lbl_hint.set_text("Errore: %s" % e)
            dialog.destroy()

    # ------------------------------------------------------------------
    return DebianUgWindow()


# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------
def main():
    if "--dump" in sys.argv:
        Collector().dump()
        return 0
    if "--check-update" in sys.argv:
        info = check_github_update()
        print("Versione installata: %s" % info.get("local"))
        print("Versione GitHub: %s" % (info.get("remote") or "n/d"))
        print("Fonte: %s" % (info.get("source") or "n/d"))
        print("Aggiornamento disponibile: %s" % ("si" if info.get("newer") else "no"))
        print("Stato: %s" % (info.get("message") or "n/d"))
        print("Repository: https://github.com/%s" % GITHUB_REPO)
        return 0 if info.get("ok") else 1
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, Gio, GLib

    GLib.set_prgname("debian-ug")
    GLib.set_application_name("Debian Ug")
    try:
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
    except Exception:
        pass

    class K16Application(Gtk.Application):
        """Istanza unica: un secondo avvio riporta in primo piano la finestra."""
        def __init__(self):
            super().__init__(
                application_id="it.debian.Ug",
                flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
            self.win = None
            self._pagina_iniziale = "processi"
            self._sort_iniziale = None
            self._massimizza = False

        def do_command_line(self, command_line):
            args = command_line.get_arguments()
            vuole_dischi = "--dischi" in args or "--disk" in args
            vuole_info = "--info" in args
            sort_key = None
            if "--sort" in args:
                idx = args.index("--sort")
                if idx + 1 < len(args):
                    sort_key = args[idx + 1].strip().lower()
            if self.win is None:
                if vuole_info:
                    self._pagina_iniziale = "info"
                elif vuole_dischi:
                    self._pagina_iniziale = "dischi"
                else:
                    self._pagina_iniziale = "processi"
                self._sort_iniziale = sort_key
                self._massimizza = "--massimizza" in args
            self.activate()
            if self.win is not None:
                if vuole_info:
                    self.win.show_page("info")
                elif vuole_dischi:
                    self.win.show_page("dischi")
                else:
                    self.win.show_page("processi")
                if sort_key:
                    self.win.set_sort(sort_key)
                if "--massimizza" in args:
                    self.win.maximize()
            return 0

        def do_activate(self):
            if self.win is None:
                self.win = build_gui(Collector())
                self.add_window(self.win)
                self.win.show_all()
                apply_window_icon(self.win)
                self.win.show_page(self._pagina_iniziale)
                if self._sort_iniziale:
                    self.win.set_sort(self._sort_iniziale)
                self.win.resize(1760, 1200)
                self.win.move(80, 36)
                if self._massimizza:
                    self.win.maximize()
            else:
                apply_window_icon(self.win)
            self.win.present()

    app = K16Application()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
