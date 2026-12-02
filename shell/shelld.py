#!/usr/bin/env python3
"""Tenketsu Shell daemon: the backend of the Tenketsu OS desktop.
Serves the desktop UI (shell/ui) on 127.0.0.1:18700 and gives it a small, token-protected local API:
apps (from .desktop files), launch, open windows (wmctrl), files, system stats, wifi, volume, brightness, power.
Only the shell window gets the token (it's injected into the page served to localhost), and every request must
carry it + come from 127.0.0.1, so other web pages can't drive the system."""
import configparser
import glob
import json
import mimetypes
import os
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import threading
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
UI = os.path.join(HERE, "ui")
HOME = os.path.expanduser("~")
CONF_DIR = os.path.join(HOME, ".config", "tenketsu")
CONF = os.path.join(CONF_DIR, "shell.json")
TOKEN = secrets.token_hex(16)
PORT = int(os.environ.get("TK_SHELL_PORT", "18700"))
DEFAULTS = {"theme": "cyan", "wallpaper": "aurora", "name": "", "dock": ["tenketsu-one", "tk-search", "tk-files", "tk-docs",
            "org.gnome.Terminal", "xfce4-terminal", "chromium", "firefox-esr", "tk-settings", "tk-store"],
            "search_url": "http://127.0.0.1:18790/", "clock24": False, "setup_done": False, "wallpaper_file": "", "a11y": {}, "city": "", "bar": "dock"}


def run(cmd, timeout=6):
    try:
        r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip()
    except Exception:
        return ""


def have(x):
    return shutil.which(x) is not None


def apply_bar(style):
    """Keep maximized windows from covering the dock / taskbar: set Openbox's bottom margin, then reload Openbox."""
    rc = os.path.join(HOME, ".config/openbox/rc.xml")
    try:
        x = open(rc).read()
        x = re.sub(r"<bottom>\d+</bottom>", "<bottom>%d</bottom>" % (52 if style == "taskbar" else 84), x, count=1)
        x = re.sub(r"<top>\d+</top>", "<top>%d</top>" % (0 if style == "taskbar" else 0), x, count=1)
        open(rc, "w").write(x)
        run("openbox --reconfigure")
    except OSError:
        pass


def load_conf():
    try:
        with open(CONF) as f:
            return {**DEFAULTS, **json.load(f)}
    except Exception:
        return dict(DEFAULTS)


def save_conf(c):
    os.makedirs(CONF_DIR, exist_ok=True)
    with open(CONF, "w") as f:
        json.dump(c, f, indent=1)


# ---------------- apps ----------------
APP_DIRS = ["/usr/share/applications", "/usr/local/share/applications", os.path.join(HOME, ".local/share/applications"),
            "/var/lib/flatpak/exports/share/applications", os.path.join(HERE, "apps")]
ICON_DIRS = ["/usr/share/icons/Papirus/64x64/apps", "/usr/share/icons/hicolor/scalable/apps", "/usr/share/icons/hicolor/128x128/apps",
             "/usr/share/icons/hicolor/64x64/apps", "/usr/share/icons/hicolor/48x48/apps", "/usr/share/pixmaps",
             "/usr/share/icons/Adwaita/scalable/apps", os.path.join(HERE, "ui", "icons")]
_apps_cache = {"t": 0, "v": []}


def find_icon(name):
    if not name:
        return None
    if os.path.isabs(name) and os.path.isfile(name):
        return name
    for d in ICON_DIRS:
        for ext in (".svg", ".png", ".xpm"):
            p = os.path.join(d, name + ext)
            if os.path.isfile(p):
                return p
    return None


def apps():
    if time.time() - _apps_cache["t"] < 30:
        return _apps_cache["v"]
    seen, out = set(), []
    for d in APP_DIRS:
        for f in sorted(glob.glob(os.path.join(d, "*.desktop"))):
            aid = os.path.basename(f)[:-8]
            if aid in seen:
                continue
            cp = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                cp.read(f, encoding="utf-8")
                e = cp["Desktop Entry"]
            except Exception:
                continue
            if e.get("Type") != "Application" or e.get("NoDisplay", "").lower() == "true" or e.get("Hidden", "").lower() == "true":
                continue
            if e.get("OnlyShowIn") and "Tenketsu" not in e.get("OnlyShowIn"):
                continue
            seen.add(aid)
            out.append({"id": aid, "name": e.get("Name", aid), "comment": e.get("Comment", ""), "exec": e.get("Exec", ""),
                        "icon": find_icon(e.get("Icon", "")), "cats": [c for c in e.get("Categories", "").split(";") if c],
                        "terminal": e.get("Terminal", "").lower() == "true", "file": f})
    out.sort(key=lambda a: a["name"].lower())
    _apps_cache.update(t=time.time(), v=out)
    return out


def launch(aid=None, cmd=None, arg=None):
    if aid:
        a = next((x for x in apps() if x["id"] == aid), None)
        if not a:
            return False
        if have("gtk-launch") and not arg:
            subprocess.Popen(["gtk-launch", aid], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        parts = [p for p in shlex.split(a["exec"]) if not p.startswith("%")]
        if arg:
            parts.append(arg)
        if a["terminal"]:
            parts = [terminal()] + ["-e"] + parts
        subprocess.Popen(parts, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    if cmd in ("open",) and arg:
        subprocess.Popen(["xdg-open", arg], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    if cmd == "terminal":
        subprocess.Popen([terminal()], start_new_session=True, cwd=HOME)
        return True
    return False


def terminal():
    for t in ("xfce4-terminal", "gnome-terminal", "kgx", "foot", "alacritty", "xterm"):
        if have(t):
            return t
    return "xterm"


# ---------------- windows ----------------
def windows():
    out = []
    if not have("wmctrl"):
        return out
    active = run("xprop -root _NET_ACTIVE_WINDOW").split()[-1:] or [""]
    for line in run("wmctrl -lx").splitlines():
        p = line.split(None, 4)
        if len(p) < 5 or p[1] == "-1":
            continue
        wid, desk, wmclass, _, title = p
        if "tenketsu-shell" in wmclass.lower() or title == "Tenketsu Shell":
            continue
        out.append({"id": wid, "desk": int(desk) if desk.lstrip("-").isdigit() else 0, "cls": wmclass.split(".")[-1].lower(), "title": title,
                    "active": active[0] and int(wid, 16) == int(active[0], 16)})
    return out


def workspaces(go=None):
    if go is not None and have("wmctrl"):
        run(["wmctrl", "-s", str(int(go))])
    cur = run("xprop -root _NET_CURRENT_DESKTOP").split()[-1:] or ["0"]
    n = run("xprop -root _NET_NUMBER_OF_DESKTOPS").split()[-1:] or ["1"]
    try:
        return {"current": int(cur[0]), "count": int(n[0])}
    except ValueError:
        return {"current": 0, "count": 1}


def notifications(clear=False):
    """Notification history from dunst (the notification daemon), newest first."""
    if clear:
        run("dunstctl history-clear")
        return []
    try:
        d = json.loads(run("dunstctl history") or "{}")
    except ValueError:
        return []
    out = []
    for n in (d.get("data") or [[]])[0][:50]:
        g = lambda k: (n.get(k) or {}).get("data", "")
        out.append({"app": g("appname"), "title": g("summary"), "body": g("body"), "ts": g("timestamp")})
    return out


def win_op(wid, op):
    if not have("wmctrl") or not wid.startswith("0x"):
        return False
    if op == "focus":
        run(["wmctrl", "-ia", wid])
    elif op == "close":
        run(["wmctrl", "-ic", wid])
    elif op == "min":
        run(["xdotool", "windowminimize", str(int(wid, 16))]) if have("xdotool") else None
    return True


# ---------------- system ----------------
_cpu_prev = [0, 0]


def cpu():
    try:
        with open("/proc/stat") as f:
            v = list(map(int, f.readline().split()[1:]))
        idle, total = v[3] + v[4], sum(v)
        di, dt = idle - _cpu_prev[0], total - _cpu_prev[1]
        _cpu_prev[:] = [idle, total]
        return round(100 * (1 - di / dt)) if dt else 0
    except Exception:
        return 0


def mem():
    try:
        m = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":")
                m[k] = int(v.split()[0])
        return round(100 * (1 - m["MemAvailable"] / m["MemTotal"])), round(m["MemTotal"] / 1048576, 1)
    except Exception:
        return 0, 0


def battery():
    for b in glob.glob("/sys/class/power_supply/BAT*"):
        try:
            cap = int(open(b + "/capacity").read())
            st = open(b + "/status").read().strip()
            return {"pct": cap, "charging": st in ("Charging", "Full")}
        except Exception:
            pass
    return None


def wifi():
    if not have("nmcli"):
        return {"available": False}
    cur = run("nmcli -t -f ACTIVE,SSID,SIGNAL dev wifi").splitlines()
    on = run("nmcli radio wifi") == "enabled"
    active = next((l.split(":") for l in cur if l.startswith("yes:")), None)
    wired = any(l.startswith("ethernet:connected") for l in run("nmcli -t -f TYPE,STATE dev").splitlines())
    return {"available": True, "on": on, "ssid": active[1] if active else None,
            "signal": int(active[2]) if active and active[2].isdigit() else None, "wired": wired}


def wifi_list():
    rows = run("nmcli -t -f SSID,SIGNAL,SECURITY,IN-USE dev wifi list --rescan auto", timeout=15).splitlines()
    seen, out = set(), []
    for r in rows:
        p = r.rsplit(":", 3)
        if len(p) == 4 and p[0] and p[0] not in seen:
            seen.add(p[0])
            out.append({"ssid": p[0].replace("\\:", ":"), "signal": int(p[1] or 0), "secure": bool(p[2]), "inuse": p[3] == "*"})
    return sorted(out, key=lambda x: -x["signal"])


def volume(set_to=None, mute=None):
    if have("pactl"):
        if set_to is not None:
            run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{int(set_to)}%"])
        if mute is not None:
            run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if mute else "0"])
        v = run("pactl get-sink-volume @DEFAULT_SINK@")
        m = run("pactl get-sink-mute @DEFAULT_SINK@")
        try:
            pct = int(v.split("/")[1].strip().rstrip("%"))
        except Exception:
            pct = None
        return {"pct": pct, "muted": "yes" in m}
    return {"pct": None, "muted": False}


def brightness(set_to=None):
    devs = glob.glob("/sys/class/backlight/*")
    if not devs:
        return None
    d = devs[0]
    mx = int(open(d + "/max_brightness").read())
    if set_to is not None and have("brightnessctl"):
        run(["brightnessctl", "set", f"{max(5, int(set_to))}%"])
    return round(100 * int(open(d + "/brightness").read()) / mx)


def sysinfo():
    c = cpu()
    mp, mt = mem()
    du = shutil.disk_usage(HOME)
    osr = {}
    try:
        for line in open("/etc/os-release"):
            if "=" in line:
                k, v = line.strip().split("=", 1)
                osr[k] = v.strip('"')
    except Exception:
        pass
    return {"cpu": c, "mem": mp, "mem_total": mt, "disk": round(100 * du.used / du.total), "disk_free": round(du.free / 1e9, 1),
            "battery": battery(), "host": socket.gethostname(), "user": os.environ.get("USER", ""),
            "os": osr.get("PRETTY_NAME", "Tenketsu OS"), "kernel": os.uname().release.split("+")[0].split("-")[0], "uptime": int(float(open("/proc/uptime").read().split()[0])),
            "cpu_model": (run("grep -m1 'model name' /proc/cpuinfo").split(":", 1) + [""])[1].strip()}


# ---------------- files ----------------
def safe_path(p):
    p = os.path.realpath(os.path.expanduser(p or "~"))
    return p if os.path.exists(p) else HOME


def list_dir(p, hidden=False):
    p = safe_path(p)
    out = []
    try:
        for n in os.listdir(p):
            if n.startswith(".") and not hidden:
                continue
            fp = os.path.join(p, n)
            try:
                st = os.stat(fp)
            except OSError:
                continue
            isdir = os.path.isdir(fp)
            out.append({"name": n, "dir": isdir, "size": 0 if isdir else st.st_size, "mtime": int(st.st_mtime),
                        "mime": "" if isdir else (mimetypes.guess_type(n)[0] or "")})
    except PermissionError:
        return {"path": p, "error": "Permission denied", "items": []}
    out.sort(key=lambda x: (not x["dir"], x["name"].lower()))
    return {"path": p, "parent": os.path.dirname(p) if p != "/" else None, "items": out}


def file_op(op, path, name=None):
    p = safe_path(path)
    if not p.startswith(HOME) and op != "open":
        return {"ok": False, "error": "Only files in your home folder can be changed here."}
    try:
        if op == "mkdir":
            os.makedirs(os.path.join(p, os.path.basename(name)), exist_ok=False)
        elif op == "rename":
            os.rename(p, os.path.join(os.path.dirname(p), os.path.basename(name)))
        elif op == "trash":
            if have("gio"):
                run(["gio", "trash", p])
            else:
                td = os.path.join(HOME, ".local/share/Trash/files")
                os.makedirs(td, exist_ok=True)
                shutil.move(p, os.path.join(td, os.path.basename(p)))
        elif op == "open":
            launch(cmd="open", arg=p)
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ---------------- system settings (displays, night light, time, keyboard, updates, firewall, devices) ----------------
def in_terminal(cmd, title="Tenketsu"):
    subprocess.Popen([terminal(), "--title", title, "-e", "bash", "-c", cmd + "; echo; read -p 'Finished. Press Enter to close.'"]
                     if terminal() == "xfce4-terminal" else [terminal(), "-e", "bash", "-c", cmd + "; read -p 'Press Enter to close.'"],
                     start_new_session=True)


def displays():
    out, cur = [], None
    for line in run("xrandr --query").splitlines():
        if " connected" in line:
            name = line.split()[0]
            geo = next((t for t in line.split() if "x" in t and "+" in t), "")
            cur = {"name": name, "primary": " primary " in line, "active": bool(geo), "geometry": geo, "modes": [], "current": None}
            out.append(cur)
        elif " disconnected" in line:
            cur = None
        elif cur is not None and line.startswith("   "):
            p = line.split()
            mode = p[0]
            cur["modes"].append(mode)
            if "*" in line:
                cur["current"] = mode
    return out


def display_set(name, mode=None, layout=None):
    ds = displays()
    if not any(d["name"] == name for d in ds):
        return False
    if mode:
        if not re.fullmatch(r"\d+x\d+i?", mode):
            return False
        run(["xrandr", "--output", name, "--mode", mode])
    if layout in ("mirror", "extend", "only") and len(ds) > 1:
        prim = next((d for d in ds if d["primary"]), ds[0])["name"]
        if layout == "mirror":
            run(["xrandr", "--output", name, "--auto", "--same-as", prim])
        elif layout == "extend":
            run(["xrandr", "--output", name, "--auto", "--right-of", prim])
        elif layout == "only":
            for d in ds:
                if d["name"] != name:
                    run(["xrandr", "--output", d["name"], "--off"])
            run(["xrandr", "--output", name, "--auto", "--primary"])
    return True


def night_light(on=None):
    c = load_conf()
    if on is not None:
        c["night"] = bool(on)
        save_conf(c)
        run("redshift -x" if not on else "redshift -P -O 4300")
    return {"on": bool(c.get("night"))}


def time_info():
    d = {}
    for line in run("timedatectl show").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            d[k] = v
    zones = run("timedatectl list-timezones", 10).splitlines()
    return {"timezone": d.get("Timezone", ""), "ntp": d.get("NTP") == "yes", "zones": zones}


def time_set(tz=None, ntp=None):
    if tz and re.fullmatch(r"[A-Za-z_]+(/[A-Za-z_+\-0-9]+)*", tz):
        run(["pkexec", "timedatectl", "set-timezone", tz], 60)
    if ntp is not None:
        run(["pkexec", "timedatectl", "set-ntp", "true" if ntp else "false"], 60)
    return time_info()


KEYBOARDS = [("xkb:us::eng", "English (US)"), ("m17n:te:inscript2", "Telugu (InScript)"), ("m17n:te:itrans", "Telugu (phonetic: type 'telugu' → తెలుగు)"),
             ("m17n:hi:inscript2", "Hindi (InScript)"), ("m17n:hi:itrans", "Hindi (phonetic: type 'namaste' → नमस्ते)"),
             ("m17n:ta:itrans", "Tamil (phonetic)"), ("m17n:kn:itrans", "Kannada (phonetic)"), ("m17n:ml:itrans", "Malayalam (phonetic)"),
             ("m17n:bn:itrans", "Bengali (phonetic)"), ("m17n:mr:itrans", "Marathi (phonetic)")]


def keyboards(enable=None):
    if enable is not None:
        ids = [k for k in enable if k in dict(KEYBOARDS)] or ["xkb:us::eng"]
        if "xkb:us::eng" not in ids:
            ids.insert(0, "xkb:us::eng")
        run(["gsettings", "set", "org.freedesktop.ibus.general", "preload-engines", str(ids)])
        run(["ibus", "restart"])
    cur = run("gsettings get org.freedesktop.ibus.general preload-engines")
    on = re.findall(r"'([^']+)'", cur) or ["xkb:us::eng"]
    return {"all": [{"id": k, "name": n, "on": k in on} for k, n in KEYBOARDS], "switch": "Alt + Shift"}


def updates_check():
    rows = [l for l in run("apt list --upgradable 2>/dev/null", 30).splitlines() if "/" in l]
    fp = [l for l in run("flatpak remote-ls --updates --columns=application 2>/dev/null", 30).splitlines() if l.strip()]
    auto = os.path.exists("/etc/apt/apt.conf.d/20auto-upgrades")
    return {"apt": [r.split("/")[0] for r in rows][:200], "flatpak": fp[:100], "auto": auto,
            "last": run("stat -c %Y /var/lib/apt/periodic/update-success-stamp 2>/dev/null")}


def updates_install():
    in_terminal("pkexec sh -c 'apt-get update && apt-get -y full-upgrade && apt-get -y autoremove'; flatpak update -y --noninteractive",
                "Updating Tenketsu OS")
    return True


def firewall(on=None):
    if on is not None:
        run(["pkexec", "ufw", "--force", "enable" if on else "disable"], 60)
    st = run(["pkexec", "--disable-internal-agent", "ufw", "status"], 5) or ""
    return {"on": "Status: active" in st, "known": bool(st)}


def flathub_search(q):
    if not have("flatpak") or not q:
        return []
    out = []
    for line in run(["flatpak", "search", "--columns=name,description,application,remotes", q], 20).splitlines():
        p = line.split("\t")
        if len(p) >= 4 and "flathub" in p[3]:
            out.append({"name": p[0], "desc": p[1], "id": p[2]})
    return out[:40]


def flathub_install(app_id):
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+", app_id or ""):
        return False
    in_terminal(f"flatpak install -y --noninteractive flathub {app_id}", "Installing " + app_id)
    return True


def drivers():
    """Like Ubuntu's 'Additional Drivers': what hardware is there and which extra driver would help."""
    gpus = [l.split(": ", 1)[-1] for l in run("lspci").splitlines() if re.search(r"VGA|3D|Display", l)]
    nv = run("nvidia-detect 2>/dev/null", 20)
    rec = None
    m = re.search(r"It is recommended to install the\s+(\S+)\s+package", nv)
    if m:
        rec = m.group(1)
    installed = rec and "ii" in run(f"dpkg -l {rec} 2>/dev/null | tail -1")
    wifi = [l.split(": ", 1)[-1] for l in run("lspci").splitlines() if re.search(r"Network|Wireless", l)]
    return {"gpus": gpus, "wifi": wifi, "recommended": rec, "installed": bool(installed)}


def drivers_install(pkg):
    if not re.fullmatch(r"nvidia-(driver|tesla-\d+-driver|legacy-\d+xx-driver)", pkg or ""):
        return False
    in_terminal(f"pkexec sh -c 'apt-get update && apt-get install -y linux-headers-amd64 {pkg} firmware-misc-nonfree' && echo 'Restart the computer to use the new driver.'",
                "Installing driver")
    return True


SERVICES = {"ssh": ("ssh.service", "Remote login (SSH)"), "cockpit": ("cockpit.socket", "Web dashboard (Cockpit, port 9090)")}


def services(name=None, on=None):
    if name in SERVICES and on is not None:
        run(["pkexec", "systemctl", "enable" if on else "disable", "--now", SERVICES[name][0]], 60)
    return {k: {"label": v[1], "on": run(["systemctl", "is-active", v[0]]) == "active",
                "installed": bool(run(["systemctl", "list-unit-files", v[0], "--no-legend"]))} for k, v in SERVICES.items()}


def security_status():
    aa = run("aa-enabled 2>/dev/null") == "Yes"
    return {"apparmor": aa, "auditd": run(["systemctl", "is-active", "auditd"]) == "active",
            "firewall": firewall()["on"], "encrypted": "crypt" in run("lsblk -o TYPE")}


# Security Lab: Kali Linux tools inside a container (distrobox), so they can't break the main system.
KALI_GROUPS = [("kali-linux-default", "Kali default toolset", "The standard Kali set: nmap, Metasploit, Burp Suite, sqlmap, John, Hydra, Wireshark and more."),
               ("kali-tools-top10", "Top 10 tools", "The ten most-used Kali tools only. Small and quick."),
               ("kali-tools-web", "Web app testing", "Burp Suite, ZAP, sqlmap, nikto, ffuf, wfuzz…"),
               ("kali-tools-wireless", "Wireless", "Aircrack-ng, Kismet, Wifite, Reaver…"),
               ("kali-tools-passwords", "Passwords", "John the Ripper, Hashcat, Hydra, CeWL…"),
               ("kali-tools-forensics", "Forensics", "Autopsy, Sleuth Kit, Volatility, binwalk…"),
               ("kali-tools-reverse-engineering", "Reverse engineering", "Ghidra, radare2, gdb…"),
               ("kali-tools-information-gathering", "Information gathering", "nmap, recon-ng, theHarvester, amass…")]


def lab_status():
    have_box = bool(run("distrobox list --no-color 2>/dev/null | grep -w kali", 20))
    return {"distrobox": have("distrobox"), "kali": have_box, "groups": [{"pkg": p, "name": n, "desc": d} for p, n, d in KALI_GROUPS]}


def lab_action(what, pkg=None):
    if what == "setup":
        in_terminal("distrobox create --yes --name kali --image docker.io/kalilinux/kali-rolling:latest && "
                    "distrobox enter kali -- sudo sh -c 'apt-get update && apt-get install -y kali-tools-top10' && "
                    "distrobox-export --app wireshark 2>/dev/null; echo 'Kali toolbox ready. Open it from Security Lab.'",
                    "Setting up Security Lab")
        return True
    if what == "terminal":
        in_terminal("distrobox enter kali", "Kali (Security Lab)")
        return True
    if what == "install" and pkg in {g[0] for g in KALI_GROUPS}:
        in_terminal(f"distrobox enter kali -- sudo sh -c 'apt-get update && apt-get install -y {pkg}'", "Installing " + pkg)
        return True
    if what == "remove":
        in_terminal("distrobox rm --force kali", "Removing Security Lab")
        return True
    return False


# Arch box: Arch Linux + the AUR (via yay) in a container, for the newest software without risking the main system.
def arch_status():
    return {"distrobox": have("distrobox"), "arch": bool(run("distrobox list --no-color 2>/dev/null | grep -w arch", 20))}


def arch_action(what, pkg=None):
    if what == "setup":
        in_terminal("distrobox create --yes --name arch --image docker.io/library/archlinux:latest && "
                    "distrobox enter arch -- sh -c 'sudo pacman -Syu --noconfirm base-devel git && cd /tmp && "
                    "git clone https://aur.archlinux.org/yay-bin.git && cd yay-bin && makepkg -si --noconfirm' && "
                    "echo 'Arch box ready: open it and use pacman or yay (AUR).'", "Setting up Arch box")
        return True
    if what == "terminal":
        in_terminal("distrobox enter arch", "Arch box")
        return True
    if what == "install" and re.fullmatch(r"[a-z0-9@._+\-]+", pkg or ""):
        in_terminal(f"distrobox enter arch -- yay -S --noconfirm {pkg} && distrobox enter arch -- distrobox-export --app {pkg} 2>/dev/null; true",
                    "Installing " + pkg + " (AUR)")
        return True
    if what == "remove":
        in_terminal("distrobox rm --force arch", "Removing Arch box")
        return True
    return False


def aur_search(q):
    """Search the AUR through its public web API (no Arch box needed just to look)."""
    if not q:
        return []
    try:
        import urllib.parse
        import urllib.request
        u = "https://aur.archlinux.org/rpc/v5/search/" + urllib.parse.quote(q) + "?by=name-desc"
        d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "TenketsuOS"}), timeout=8).read())
        res = sorted(d.get("results", []), key=lambda x: -(x.get("Popularity") or 0))[:30]
        return [{"name": r["Name"], "desc": r.get("Description") or "", "id": r["Name"], "votes": r.get("NumVotes", 0)} for r in res]
    except Exception:
        return []


def snap_search(q):
    if not have("snap") or not q:
        return []
    out = []
    for line in run(["snap", "find", q], 20).splitlines()[1:]:
        p = line.split(None, 4)
        if len(p) >= 5:
            out.append({"name": p[0], "desc": p[4], "id": p[0]})
    return out[:30]


def snap_install(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9\-]*", name or ""):
        return False
    in_terminal(f"pkexec snap install {name}", "Installing " + name)
    return True


# ---------------- power & battery ----------------
LID = "/etc/systemd/logind.conf.d/tenketsu-lid.conf"


def power_info(profile=None, lid=None):
    if profile in ("power-saver", "balanced", "performance"):
        run(["powerprofilesctl", "set", profile])
    if lid in ("suspend", "lock", "ignore", "poweroff"):
        conf = f"[Login]\nHandleLidSwitch={lid}\nHandleLidSwitchExternalPower={lid}\n"
        run(["pkexec", "sh", "-c", f"mkdir -p /etc/systemd/logind.conf.d && printf '%s' '{conf}' > {LID} && systemctl kill -s HUP systemd-logind"], 60)
    cur_lid = "suspend"
    try:
        m = re.search(r"HandleLidSwitch=(\w+)", open(LID).read())
        cur_lid = m.group(1) if m else cur_lid
    except OSError:
        pass
    profiles = [l.strip(" *:") for l in run("powerprofilesctl list").splitlines() if l.strip().endswith(":")]
    return {"battery": battery(), "profile": run("powerprofilesctl get"), "profiles": profiles, "lid": cur_lid}


# ---------------- sound devices ----------------
def sound_devices(sink=None, source=None):
    if sink and re.fullmatch(r"[\w.\-:]+", sink):
        run(["pactl", "set-default-sink", sink])
    if source and re.fullmatch(r"[\w.\-:]+", source):
        run(["pactl", "set-default-source", source])

    def parse(kind):
        out, cur = [], {}
        for line in run(["pactl", "list", kind]).splitlines():
            line = line.strip()
            if line.startswith("Name:"):
                cur = {"name": line[5:].strip()}
                out.append(cur)
            elif line.startswith("Description:") and cur:
                cur["label"] = line[12:].strip()
        return [d for d in out if ".monitor" not in d["name"]]
    return {"outputs": parse("sinks"), "inputs": parse("sources"),
            "out": run("pactl get-default-sink"), "in": run("pactl get-default-source")}


# ---------------- accessibility ----------------
def a11y(opt=None, on=None):
    c = load_conf()
    a = c.get("a11y", {}) if isinstance(c.get("a11y"), dict) else {}
    if opt in ("bigtext", "contrast", "reader", "magnifier", "keyboard") and on is not None:
        a[opt] = bool(on)
        c["a11y"] = a
        save_conf(c)
        if opt == "reader":
            run("pkill -x orca") if not on else subprocess.Popen(["orca", "--replace"], start_new_session=True)
        if opt == "magnifier":
            run("pkill -x magnus") if not on else subprocess.Popen(["magnus"], start_new_session=True)
        if opt == "keyboard":
            run("pkill -x onboard") if not on else subprocess.Popen(["onboard"], start_new_session=True)
        if opt == "bigtext":
            run("gsettings set org.gnome.desktop.interface text-scaling-factor " + ("1.25" if on else "1.0"))
        push_event("conf")
    return a


# ---------------- users ----------------
def users():
    out = []
    for line in open("/etc/passwd"):
        p = line.split(":")
        if len(p) > 6 and 1000 <= int(p[2]) < 60000:
            admin = p[0] in run(["getent", "group", "sudo"])
            out.append({"name": p[0], "full": p[4].split(",")[0], "admin": admin, "me": p[0] == os.environ.get("USER")})
    return out


def user_add(name, full, admin):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{1,30}", name or ""):
        return False
    full = re.sub(r"[^\w .'-]", "", full or "")[:60]
    extra = " && usermod -aG sudo,netdev,bluetooth,lpadmin,plugdev,audio,video " + name if admin else " && usermod -aG netdev,bluetooth,plugdev,audio,video " + name
    in_terminal(f"pkexec sh -c 'adduser --gecos \"{full}\" {name}{extra}'", "Add user " + name)
    return True


# ---------------- default apps ----------------
DEFAULT_KINDS = {"browser": ["x-scheme-handler/http", "x-scheme-handler/https", "text/html"], "files": ["inode/directory"],
                 "music": ["audio/mpeg", "audio/flac", "audio/ogg"], "video": ["video/mp4", "video/x-matroska", "video/webm"],
                 "images": ["image/png", "image/jpeg"], "pdf": ["application/pdf"], "text": ["text/plain"]}


def default_apps(kind=None, app=None):
    if kind in DEFAULT_KINDS and app and re.fullmatch(r"[\w.\-]+\.desktop", app):
        for m in DEFAULT_KINDS[kind]:
            run(["xdg-mime", "default", app, m])
    out = {}
    for k, mimes in DEFAULT_KINDS.items():
        cur = run(["xdg-mime", "query", "default", mimes[0]])
        cands = sorted({a["id"] + ".desktop" for a in apps() if a.get("file") and
                        mimes[0].split("/")[0] in open(a["file"], encoding="utf-8", errors="ignore").read()})
        out[k] = {"current": cur, "options": [{"id": c, "name": next((a["name"] for a in apps() if a["id"] + ".desktop" == c), c)} for c in cands]}
    return out


# ---------------- wallpapers ----------------
WALL_DIRS = ["/usr/share/backgrounds", "/usr/share/wallpapers", os.path.join(HOME, "Pictures")]


def wallpapers():
    out = []
    for d in WALL_DIRS:
        for f in glob.glob(os.path.join(d, "**", "*.*"), recursive=True)[:200]:
            if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")) and os.path.getsize(f) > 20000:
                out.append(f)
    return out[:80]


# ---------------- backups ----------------
def backups(action=None):
    if action == "snapshot":
        in_terminal("pkexec timeshift --create --comments 'Made from Tenketsu Settings' --scripted", "Making a backup")
    elif action == "open":
        subprocess.Popen(["pkexec", "timeshift-launcher"] if have("timeshift-launcher") else ["timeshift-gtk"], start_new_session=True)
    return {"available": have("timeshift")}


_WX = {"t": 0, "v": None, "city": None}
WMO = {0: ("Clear", "☀️"), 1: ("Mostly clear", "🌤"), 2: ("Partly cloudy", "⛅"), 3: ("Cloudy", "☁️"), 45: ("Fog", "🌫"), 48: ("Fog", "🌫"),
       51: ("Drizzle", "🌦"), 53: ("Drizzle", "🌦"), 55: ("Drizzle", "🌦"), 61: ("Rain", "🌧"), 63: ("Rain", "🌧"), 65: ("Heavy rain", "🌧"),
       71: ("Snow", "🌨"), 73: ("Snow", "🌨"), 75: ("Heavy snow", "❄️"), 80: ("Showers", "🌦"), 81: ("Showers", "🌧"), 82: ("Heavy showers", "⛈"),
       95: ("Thunderstorm", "⛈"), 96: ("Thunderstorm", "⛈"), 99: ("Thunderstorm", "⛈")}


def weather():
    """Weather for the city the user typed in Settings. Only the city name / its coordinates go to Open-Meteo
    (free, no account, no key). Nothing is sent if no city is set. Cached 20 minutes."""
    city = (load_conf().get("city") or "").strip()
    if not city:
        return {"set": False}
    if _WX["v"] and _WX["city"] == city and time.time() - _WX["t"] < 1200:
        return _WX["v"]
    import urllib.parse
    import urllib.request
    get = lambda u: json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "TenketsuOS"}), timeout=8).read())
    try:
        g = get("https://geocoding-api.open-meteo.com/v1/search?count=1&name=" + urllib.parse.quote(city))["results"][0]
        f = get(f"https://api.open-meteo.com/v1/forecast?latitude={g['latitude']}&longitude={g['longitude']}"
                "&current=temperature_2m,apparent_temperature,weather_code,relative_humidity_2m,wind_speed_10m"
                "&daily=temperature_2m_max,temperature_2m_min,weather_code&forecast_days=4&timezone=auto")
        c = f["current"]
        desc, icon = WMO.get(c["weather_code"], ("", "🌡"))
        days = [{"date": d, "max": round(mx), "min": round(mn), "icon": WMO.get(w, ("", "🌡"))[1]}
                for d, mx, mn, w in zip(f["daily"]["time"], f["daily"]["temperature_2m_max"], f["daily"]["temperature_2m_min"], f["daily"]["weather_code"])]
        v = {"set": True, "city": g["name"], "temp": round(c["temperature_2m"]), "feels": round(c["apparent_temperature"]), "desc": desc,
             "icon": icon, "humidity": c["relative_humidity_2m"], "wind": round(c["wind_speed_10m"]), "days": days}
    except Exception:
        return {"set": True, "error": "Can't get the weather right now (offline?)", "city": city}
    _WX.update(t=time.time(), v=v, city=city)
    return v


def privacy_status():
    dns = run("resolvectl status 2>/dev/null | grep -m1 -i 'DNSOverTLS'")
    mac = run("grep -rh 'cloned-mac-address' /etc/NetworkManager/conf.d/ 2>/dev/null")
    enc = "crypt" in run("lsblk -o TYPE")
    return {"encrypted_disk": enc, "dns_encrypted": "yes" in dns.lower() or "opportunistic" in dns.lower(),
            "mac_random": "random" in mac or "stable" in mac, "telemetry": False, "firewall": firewall()["on"]}


def find_files(q):
    """Files whose name matches, newest index first (plocate is fast; falls back to a quick find in home)."""
    q = (q or "").strip()
    if len(q) < 2:
        return []
    if have("plocate"):
        out = run(["plocate", "-i", "-l", "40", "-b", q], 5).splitlines()
    if not have("plocate") or not out:
        out = run(["find", HOME, "-maxdepth", "5", "-iname", f"*{q}*", "-not", "-path", "*/.*"], 5).splitlines()[:40]
    home_first = sorted(out, key=lambda p: (not p.startswith(HOME), "/." in p, len(p)))
    return [{"path": p, "name": os.path.basename(p), "dir": os.path.isdir(p)} for p in home_first[:15]]


def tiles(what=None, on=None):
    """Quick-settings toggles: Bluetooth, airplane mode, battery saver."""
    if what == "bluetooth" and on is not None:
        run(["bluetoothctl", "power", "on" if on else "off"], 8)
    elif what == "airplane" and on is not None:
        run(["nmcli", "radio", "all", "off" if on else "on"])
        run(["rfkill", "block" if on else "unblock", "bluetooth"])
    elif what == "saver" and on is not None:
        run(["powerprofilesctl", "set", "power-saver" if on else "balanced"])
    bt = "Powered: yes" in run(["bluetoothctl", "show"], 5)
    radios = run("nmcli radio all")
    return {"bluetooth": bt, "airplane": "enabled" not in radios and bool(radios), "saver": run("powerprofilesctl get") == "power-saver",
            "night": bool(load_conf().get("night"))}


COMPONENTS_URL = "https://github.com/dattebayostorm-jpg/tenketsu-os/releases/download/components"


def components(update=False):
    """Tenketsu's own parts (desktop shell, search engine, apps) update separately from Debian packages:
    a tarball + .sha256 on our GitHub release, verified before anything is replaced."""
    cur = (open("/opt/tenketsu/VERSION").read().strip() if os.path.exists("/opt/tenketsu/VERSION") else "dev")
    latest = run(["curl", "-fsSL", "-m", "8", COMPONENTS_URL + "/VERSION"], 10).strip()
    if update and latest and latest != cur:
        in_terminal(
            "set -e; T=$(mktemp -d); cd $T; "
            f"curl -fL -o c.tgz {COMPONENTS_URL}/tenketsu-components.tar.gz; curl -fsSL -o c.sha {COMPONENTS_URL}/tenketsu-components.tar.gz.sha256; "
            "[ \"$(sha256sum c.tgz | cut -d' ' -f1)\" = \"$(cut -d' ' -f1 c.sha)\" ] || { echo 'Checksum mismatch: not installing.'; exit 1; }; "
            "pkexec sh -c \"tar -xzf $T/c.tgz -C /opt/tenketsu\"; echo 'Updated. Log out and back in to finish.'", "Updating Tenketsu")
    return {"current": cur, "latest": latest or None, "available": bool(latest and latest != cur)}


def dnd(on=None):
    """Do Not Disturb: pause pop-up notifications (they still go to the 🔔 history)."""
    if on is not None:
        run(["dunstctl", "set-paused", "true" if on else "false"])
    return {"on": run("dunstctl is-paused") == "true"}


def windows_apps(install=False):
    """Run Windows .exe programs with Bottles (Wine in a tidy app)."""
    have_b = "com.usebottles.bottles" in run("flatpak list --app --columns=application", 15)
    if install and not have_b:
        in_terminal("flatpak install -y --noninteractive flathub com.usebottles.bottles && "
                    "xdg-mime default com.usebottles.bottles.desktop application/x-ms-dos-executable application/x-msdownload application/x-msi",
                    "Setting up Windows apps")
    elif install:
        subprocess.Popen(["flatpak", "run", "com.usebottles.bottles"], start_new_session=True)
    return {"installed": have_b}


def phone_link(install=False):
    if install:
        in_terminal("pkexec apt-get install -y kdeconnect && kdeconnect-app &", "Installing Phone Link")
    return {"installed": have("kdeconnect-app")}


def power(op):
    cmds = {"lock": "light-locker-command -l || loginctl lock-session || xdg-screensaver lock", "logout": "openbox --exit",
            "suspend": "systemctl suspend", "reboot": "systemctl reboot", "shutdown": "systemctl poweroff"}
    if op in cmds:
        subprocess.Popen(cmds[op], shell=True, start_new_session=True)
        return True
    return False


# ---------------- store (curated Debian packages, installed with apt via a polkit prompt) ----------------
STORE = [
    ("Internet", "firefox-esr", "Firefox", "Fast, private web browser from Mozilla."),
    ("Internet", "thunderbird", "Thunderbird", "Email, calendar and contacts."),
    ("Internet", "telegram-desktop", "Telegram", "Messaging app."),
    ("Internet", "transmission-gtk", "Transmission", "Simple torrent client."),
    ("Office", "evince", "Document Viewer", "Open PDFs and documents."),
    ("Office", "gnome-calculator", "Calculator", "A simple and scientific calculator."),
    ("Office", "mousepad", "Mousepad", "A simple text editor."),
    ("Media", "vlc", "VLC", "Plays almost any video or music file."),
    ("Media", "rhythmbox", "Rhythmbox", "Music player and library."),
    ("Media", "obs-studio", "OBS Studio", "Record your screen and stream."),
    ("Media", "audacity", "Audacity", "Record and edit audio."),
    ("Graphics", "gimp", "GIMP", "Edit photos and images."),
    ("Graphics", "inkscape", "Inkscape", "Vector drawing and design."),
    ("Graphics", "krita", "Krita", "Digital painting."),
    ("Graphics", "ristretto", "Image Viewer", "Quick image viewer."),
    ("Development", "code-oss", "Code - OSS", "Code editor (open-source build)."),
    ("Development", "geany", "Geany", "Light and fast code editor."),
    ("Development", "git", "Git", "Version control."),
    ("Development", "python3-pip", "Python tools", "pip for installing Python packages."),
    ("Education", "stellarium", "Stellarium", "A planetarium on your computer."),
    ("Education", "geogebra", "GeoGebra", "Maths: geometry, graphs and algebra."),
    ("Education", "kalzium", "Kalzium", "Periodic table and chemistry tools."),
    ("Games", "supertuxkart", "SuperTuxKart", "Kart racing game."),
    ("Games", "0ad", "0 A.D.", "Real-time strategy game."),
    ("Games", "gnome-chess", "Chess", "Play chess."),
    ("System", "gparted", "GParted", "Partition editor."),
    ("System", "htop", "htop", "See what's using your computer."),
    ("System", "timeshift", "Timeshift", "System backups and restore points."),
]


def store():
    pk = [x[1] for x in STORE]
    out = run(["dpkg-query", "-W", "-f=${Package} ${Status}\n"] + pk, timeout=10)
    inst = [l.split()[0] for l in out.splitlines() if l.endswith("installed") and "not-installed" not in l]
    return {"apps": [{"cat": c, "pkg": p, "name": n, "desc": d} for c, p, n, d in STORE], "installed": inst}


def store_install(pkg):
    if pkg not in {x[1] for x in STORE}:
        return False
    subprocess.Popen([terminal(), "-e", "bash", "-c", f"pkexec apt-get install -y {pkg}; echo; read -p 'Finished. Press Enter to close.'"],
                     start_new_session=True)
    return True


# ---------------- events (Super key, conf changes) -> long-poll ----------------
EVENTS, EV_COND = [], threading.Condition()


def push_event(ev):
    with EV_COND:
        EVENTS.append(ev)
        del EVENTS[:-200]
        EV_COND.notify_all()


def wait_events(since):
    with EV_COND:
        total = len(EVENTS)
        if since >= total:
            EV_COND.wait(25)
            total = len(EVENTS)
        since = min(since, total)
        return {"n": total, "ev": EVENTS[since:]}


# ---------------- http ----------------
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, obj, code=200, ctype="application/json", raw=None):
        body = raw if raw is not None else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def authed(self):
        return self.client_address[0] == "127.0.0.1" and self.headers.get("X-TK") == TOKEN

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/wall":
            f = os.path.realpath(q.get("p", ""))
            if any(f.startswith(os.path.realpath(d)) for d in WALL_DIRS) and os.path.isfile(f):
                return self.reply(None, ctype=mimetypes.guess_type(f)[0] or "image/jpeg", raw=open(f, "rb").read())
            return self.reply({}, 404)
        if u.path == "/icon":
            f = q.get("p", "")
            if any(f.startswith(d) for d in ICON_DIRS) and os.path.isfile(f) and ".." not in f:
                return self.reply(None, ctype=mimetypes.guess_type(f)[0] or "image/png", raw=open(f, "rb").read())
            return self.reply({}, 404)
        if u.path.startswith("/api/"):
            if not self.authed():
                return self.reply({"error": "forbidden"}, 403)
            return self.api(u.path[5:], q, None)
        path = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
        f = os.path.normpath(os.path.join(UI, path))
        if not f.startswith(UI) or not os.path.isfile(f):
            return self.reply({}, 404)
        data = open(f, "rb").read()
        if path == "index.html":
            data = data.replace(b"__TK_TOKEN__", TOKEN.encode())
        self.reply(None, ctype=mimetypes.guess_type(f)[0] or "text/plain", raw=data)

    def do_POST(self):
        u = urlparse(self.path)
        if not self.authed():
            return self.reply({"error": "forbidden"}, 403)
        n = int(self.headers.get("Content-Length", 0) or 0)
        try:
            body = json.loads(self.rfile.read(min(n, 100000)) or b"{}")
        except Exception:
            body = {}
        return self.api(u.path[5:], {}, body)

    def api(self, ep, q, b):
        b = b or {}
        if ep == "events":
            return self.reply(wait_events(int(q.get("since", 0) or 0)))
        if ep == "event":
            push_event(str(b.get("ev", ""))[:40])
            return self.reply({"ok": True})
        if ep == "store":
            return self.reply(store())
        if ep == "store/install":
            return self.reply({"ok": store_install(b.get("pkg", ""))})
        if ep == "apps":
            return self.reply(apps())
        if ep == "launch":
            return self.reply({"ok": launch(b.get("id"), b.get("cmd"), b.get("arg"))})
        if ep == "workspaces":
            return self.reply(workspaces(b.get("go") if b else None))
        if ep == "notifs":
            return self.reply(notifications(bool(b.get("clear")) if b else False))
        if ep == "windows":
            return self.reply(windows())
        if ep == "win":
            return self.reply({"ok": win_op(b.get("id", ""), b.get("op", ""))})
        if ep == "sys":
            return self.reply(sysinfo())
        if ep == "status":
            return self.reply({"wifi": wifi(), "vol": volume(), "bright": brightness(), "battery": battery()})
        if ep == "wifi/list":
            return self.reply(wifi_list())
        if ep == "wifi/connect":
            args = ["nmcli", "dev", "wifi", "connect", b.get("ssid", "")]
            if b.get("password"):
                args += ["password", b["password"]]
            out = run(args, timeout=30)
            return self.reply({"ok": "successfully" in out, "msg": out[-200:]})
        if ep == "wifi/toggle":
            run(["nmcli", "radio", "wifi", "on" if b.get("on") else "off"])
            return self.reply({"ok": True})
        if ep == "volume":
            return self.reply(volume(b.get("pct"), b.get("muted")))
        if ep == "brightness":
            return self.reply({"pct": brightness(b.get("pct"))})
        if ep == "files":
            return self.reply(list_dir(q.get("path") or b.get("path"), q.get("hidden") == "1"))
        if ep == "file":
            return self.reply(file_op(b.get("op"), b.get("path"), b.get("name")))
        if ep == "displays":
            if b:
                return self.reply({"ok": display_set(b.get("name", ""), b.get("mode"), b.get("layout")), "list": displays()})
            return self.reply(displays())
        if ep == "night":
            return self.reply(night_light(b.get("on") if b else None))
        if ep == "time":
            return self.reply(time_set(b.get("tz"), b.get("ntp")) if b else time_info())
        if ep == "keyboards":
            return self.reply(keyboards(b.get("enable") if b else None))
        if ep == "updates":
            return self.reply(updates_check())
        if ep == "updates/install":
            return self.reply({"ok": updates_install()})
        if ep == "firewall":
            return self.reply(firewall(b.get("on") if b else None))
        if ep == "flathub":
            return self.reply(flathub_search(q.get("q") or b.get("q", "")))
        if ep == "flathub/install":
            return self.reply({"ok": flathub_install(b.get("id", ""))})
        if ep == "powerinfo":
            return self.reply(power_info(b.get("profile"), b.get("lid")) if b else power_info())
        if ep == "sounddev":
            return self.reply(sound_devices(b.get("sink"), b.get("source")) if b else sound_devices())
        if ep == "a11y":
            return self.reply(a11y(b.get("opt"), b.get("on")) if b else a11y())
        if ep == "users":
            if b:
                return self.reply({"ok": user_add(b.get("name"), b.get("full"), bool(b.get("admin")))})
            return self.reply(users())
        if ep == "defaults":
            return self.reply(default_apps(b.get("kind"), b.get("app")) if b else default_apps())
        if ep == "wallpapers":
            return self.reply(wallpapers())
        if ep == "backups":
            return self.reply(backups(b.get("action") if b else None))
        if ep == "weather":
            return self.reply(weather())
        if ep == "privacy":
            return self.reply(privacy_status())
        if ep == "components":
            return self.reply(components(bool(b.get("update")) if b else False))
        if ep == "findfiles":
            return self.reply(find_files(q.get("q", "")))
        if ep == "tiles":
            return self.reply(tiles(b.get("what"), b.get("on")) if b else tiles())
        if ep == "dnd":
            return self.reply(dnd(b.get("on") if b else None))
        if ep == "winapps":
            return self.reply(windows_apps(bool(b.get("install")) if b else False))
        if ep == "phonelink":
            return self.reply(phone_link(bool(b.get("install")) if b else False))
        if ep == "drivers":
            return self.reply(drivers())
        if ep == "drivers/install":
            return self.reply({"ok": drivers_install(b.get("pkg", ""))})
        if ep == "services":
            return self.reply(services(b.get("name"), b.get("on")) if b else services())
        if ep == "secstatus":
            return self.reply(security_status())
        if ep == "lab":
            return self.reply(lab_status())
        if ep == "lab/do":
            return self.reply({"ok": lab_action(b.get("what"), b.get("pkg"))})
        if ep == "arch":
            return self.reply(arch_status())
        if ep == "arch/do":
            return self.reply({"ok": arch_action(b.get("what"), b.get("pkg"))})
        if ep == "aur":
            return self.reply(aur_search(q.get("q") or b.get("q", "")))
        if ep == "snap":
            return self.reply(snap_search(q.get("q") or b.get("q", "")))
        if ep == "snap/install":
            return self.reply({"ok": snap_install(b.get("id", ""))})
        if ep == "device":
            tool = {"bluetooth": "blueman-manager", "printers": "system-config-printer", "displays": "arandr",
                    "screenshot": "xfce4-screenshooter", "recorder": "simplescreenrecorder",
                    "phone": "kdeconnect-app", "disks": "gnome-disks",
                    "clamtk": "clamtk", "bleachbit": "bleachbit", "gnome-system-monitor": "gnome-system-monitor"}.get(b.get("what"))
            if tool and have(tool):
                subprocess.Popen([tool], start_new_session=True)
            return self.reply({"ok": bool(tool and have(tool))})
        if ep == "password":
            in_terminal("passwd", "Change password")
            return self.reply({"ok": True})
        if ep == "power":
            return self.reply({"ok": power(b.get("op"))})
        if ep == "conf":
            c = load_conf()
            if b:
                c.update({k: v for k, v in b.items() if k in DEFAULTS})
                save_conf(c)
                if "bar" in b:
                    apply_bar(c["bar"])
                push_event("conf")
            return self.reply(c)
        if ep == "one":
            # is Tenketsu One running / installed?
            up = False
            try:
                socket.create_connection(("127.0.0.1", 18765), 0.5).close()
                up = True
            except OSError:
                pass
            installed = os.path.isdir(os.path.join(HOME, ".local/share/tenketsu")) or have("tenketsu-one")
            return self.reply({"up": up, "installed": installed})
        if ep == "one/install":
            subprocess.Popen([terminal(), "-e", "bash", "-c",
                              "curl -fsSL https://github.com/dattebayostorm-jpg/tenketsu-one/releases/latest/download/install.sh | bash; "
                              "echo; read -p 'Done. Press Enter to close.'"], start_new_session=True)
            return self.reply({"ok": True})
        return self.reply({"error": "unknown"}, 404)


def main():
    os.makedirs(CONF_DIR, exist_ok=True)
    tf = os.path.join(CONF_DIR, "token")
    with open(os.open(tf, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(TOKEN)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"tenketsu shell on http://127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
