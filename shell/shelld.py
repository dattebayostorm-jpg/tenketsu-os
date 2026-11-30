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
DEFAULTS = {"theme": "cyan", "wallpaper": "aurora", "name": "", "dock": ["tenketsu-one", "tk-search", "tk-files",
            "org.gnome.Terminal", "xfce4-terminal", "chromium", "firefox-esr", "tk-settings", "tk-store"],
            "search_url": "http://127.0.0.1:18790/", "clock24": False, "setup_done": False}


def run(cmd, timeout=6):
    try:
        r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip()
    except Exception:
        return ""


def have(x):
    return shutil.which(x) is not None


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
        wid, _, wmclass, _, title = p
        if "tenketsu-shell" in wmclass.lower() or title == "Tenketsu Shell":
            continue
        out.append({"id": wid, "cls": wmclass.split(".")[-1].lower(), "title": title,
                    "active": active[0] and int(wid, 16) == int(active[0], 16)})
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
            "os": osr.get("PRETTY_NAME", "Tenketsu OS"), "kernel": os.uname().release, "uptime": int(float(open("/proc/uptime").read().split()[0])),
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


def power(op):
    cmds = {"lock": "loginctl lock-session || xdg-screensaver lock", "logout": "openbox --exit",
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
    ("Office", "libreoffice", "LibreOffice", "Documents, spreadsheets and presentations, compatible with Microsoft Office."),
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
        if ep == "power":
            return self.reply({"ok": power(b.get("op"))})
        if ep == "conf":
            c = load_conf()
            if b:
                c.update({k: v for k, v in b.items() if k in DEFAULTS})
                save_conf(c)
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
