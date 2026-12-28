#!/usr/bin/env python3
# ws - a personal workshop for one dev server: every project gets its own folder, tmux session
# and Claude Code, and a web panel (English and Arabic, phone first) runs the whole thing.
#
# Python 3.8+, standard library only.  Run `ws help` for the commands.
#
#   ~/projects/<name>/        project folders, or links to folders elsewhere     (WS_ROOT)
#   ~/.ws/state.json          projects, tasks, servers and panel settings        (WS_HOME)
#   ~/.ws/accounts/<label>/   one Claude config folder per extra account
#   ~/.ws/runners/<name>/     GitHub Actions runner of a project
#   ~/.ws/run/                which conversation each Claude window is on
#   ~/.ws/events.log          what the watchdog saw and did
#   ~/.ws/chrome/             profile of the shared browser
#   ~/.ws/trash/              files deleted from the panel, for a month
#   ~/.ws/notify              optional executable, gets the alert text as $1
#
# tmux: the session of a project has windows `claude`, `shell`, extra ones you open, and `runner`.
# Session `ws-panel` runs the web panel and its helper terminals (sign-in, ssh, server shell).
# The panel only drives tmux. If it stops, or your phone goes away, the work carries on.

import sys

if sys.version_info < (3, 8):
    sys.exit("ws needs Python 3.8 or newer, and this is Python %d.%d." % sys.version_info[:2])

import argparse
import base64
import concurrent.futures
import contextlib
import datetime
import errno
import fcntl
import fnmatch
import getpass
import gzip
import hashlib
import hmac
import http.client
import http.cookies
import http.server
import ipaddress
import json
import os
import platform
import pwd
import re
import secrets
import select
import shlex
import shutil
import signal
import socket
import ssl
import stat
import struct
import subprocess
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import OrderedDict, namedtuple
from pathlib import Path

VERSION = "2.0.1"
HOME = Path(os.path.expanduser("~"))
WS_HOME = Path(os.environ.get("WS_HOME") or HOME / ".ws")
ROOT = Path(os.environ.get("WS_ROOT") or HOME / "projects")
SELF = Path(__file__).resolve()
STATE = WS_HOME / "state.json"
PANEL_CFG = WS_HOME / "panel.json"
WATCH = WS_HOME / "watch.json"
EVENTS = WS_HOME / "events.log"
METRICS = WS_HOME / "metrics.json"
STATS = WS_HOME / "stats.json"
DESK = WS_HOME / "desk.json"
RUN = WS_HOME / "run"
PANEL = "ws-panel"
PORT = 8787  # or WS_PORT, or what `ws setup` saved: see below
BIND = os.environ.get("WS_BIND") or "127.0.0.1"
TG_API = os.environ.get("WS_TG_API") or "https://api.telegram.org"

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,59}$")
LABEL_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,23}$")
WINDOW_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
EXTRA_RE = re.compile(r"^(claude|shell)-([2-9])$")
SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
URL_RE = re.compile(r"^(https://|ssh://|git@)[A-Za-z0-9@:/._~%+-]+$")
SPEC_RE = re.compile(r"^[A-Za-z0-9._-]+(@[A-Za-z0-9._/-]+)?$")
ALIAS_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")
HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,252}$")
USER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9._-]{0,31}$")
ASSETS = {}

_bin, LOGIN_PATH = str(HOME / ".local" / "bin"), os.environ.get("PATH", "")
if _bin not in os.environ.get("PATH", "").split(os.pathsep):
    os.environ["PATH"] = _bin + os.pathsep + os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin")

# cron and some server images start programs without a UTF-8 locale; Arabic needs one
if not re.search(r"utf-?8", os.environ.get("LC_ALL") or os.environ.get("LC_CTYPE") or os.environ.get("LANG") or "", re.I):
    os.environ.pop("LC_ALL", None)
    os.environ["LC_CTYPE"] = "C.UTF-8"


class T(str):
    """A message in two languages: English as it is, Arabic as .ar"""
    def __new__(cls, en, ar):
        s = str.__new__(cls, en)
        s.ar = ar
        return s


LANG = threading.local()  # the language of the page that asked; a terminal always gets English


def in_ar():
    return getattr(LANG, "ar", False)


def said(x):
    """A message (T, Err or plain text) in the language of whoever asked."""
    return (getattr(x, "ar", None) or str(x)) if in_ar() else str(x)


class Err(Exception):
    """A problem to show to the person as it is (no traceback)."""
    def __init__(self, en, ar=None, asks=""):
        super().__init__(en)
        self.ar = ar or getattr(en, "ar", None) or str(en)
        self.asks = asks  # for the page, when it has a question to ask about this problem


# ------------------------------------------------------------------ helpers

def sh(cmd, cwd=None, env=None, timeout=60, input=None):
    """Run a command (argv list, never a shell string). Returns (code, output)."""
    try:
        p = subprocess.run(
            [str(c) for c in cmd], cwd=str(cwd) if cwd else None, env=env, input=input,
            stdin=None if input is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=timeout, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout or ""
    except FileNotFoundError:
        return 127, "%s: command not found" % cmd[0]
    except subprocess.TimeoutExpired as e:
        o = e.stdout or ""
        if isinstance(o, bytes):
            o = o.decode("utf-8", "replace")
        return 124, o + "\n(timed out after %ss)" % timeout
    except OSError as e:
        return 126, "%s: %s" % (cmd[0], e)


def run_apart(cmd, timeout=60, input=None):
    """Run a command and keep its error output apart. Returns (code, output in bytes, error text).

    For a text that goes back into one of the owner's own files: sh() would mix a warning into it,
    and would change bytes that are not UTF-8."""
    try:
        p = subprocess.run(
            [str(c) for c in cmd], input=input, stdin=None if input is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, env=dict(os.environ, LC_ALL="C"))
        return p.returncode, p.stdout, p.stderr.decode("utf-8", "replace").strip()
    except FileNotFoundError:
        return 127, b"", "%s: command not found" % cmd[0]
    except subprocess.TimeoutExpired:
        return 124, b"", "no answer after %s seconds" % timeout
    except OSError as e:
        return 126, b"", "%s: %s" % (cmd[0], e)


def stream(cmd, out, cwd=None, env=None, timeout=900):
    """Run a command and pass its output to out(line) as it arrives."""
    try:
        p = subprocess.Popen(
            [str(c) for c in cmd], cwd=str(cwd) if cwd else None, env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            encoding="utf-8", errors="replace")
    except OSError as e:
        out("%s: %s" % (cmd[0], e.strerror))
        return 127
    killer = threading.Timer(timeout, p.kill)
    killer.daemon = True
    killer.start()
    try:
        for line in p.stdout:
            line = strip_ansi(line.rstrip("\n").split("\r")[-1])
            if line.strip():
                out(line)
        return p.wait()
    finally:
        killer.cancel()


RE_ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")


def strip_ansi(s):
    return RE_ANSI.sub("", s)


def read_json(path, default):
    try:
        with open(str(path), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, type(default)) else default
    except (OSError, ValueError):
        return default


def write_private(path, text, mode=0o600, sync=False):
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode("utf-8"))
            if sync:
                f.flush()
                os.fsync(f.fileno())
        os.replace(tmp, str(path))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def write_json(path, data, sync=False):
    write_private(path, json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False), sync=sync)


def save_panel(c):
    """panel.json holds the password, the address and the port: torn by a power cut, it would be read as empty."""
    write_json(PANEL_CFG, c, sync=True)


def home_dir():
    WS_HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    return WS_HOME


@contextlib.contextmanager
def locked(name="state", wait=True):
    """A lock shared by the panel, the CLI and cron. Yields False if wait=False and it is taken."""
    with open(str(home_dir() / (".%s.lock" % name)), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def event(text, project="", kind=""):
    """Append one line to the events log (kept small)."""
    try:
        home_dir()
        if EVENTS.exists() and EVENTS.stat().st_size > 200000:
            keep = EVENTS.read_text(encoding="utf-8", errors="replace").splitlines()[-400:]
            write_private(EVENTS, "\n".join(keep) + "\n")
        with open(str(EVENTS), "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": int(time.time()), "p": project, "t": getattr(text, "ar", str(text)), "en": str(text), "k": kind}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def as_int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


PORT = as_int(os.environ.get("WS_PORT")) or as_int(read_json(PANEL_CFG, {}).get("port")) or PORT


# ------------------------------------------------------------------- state

BASE = {"account": "default", "mode": "tui", "perm": "", "args": "", "off": True, "hidden": False,
        "ssh_ask": True, "extra": [], "title": "", "space": "", "client": "", "stage": "dev",
        "url": "", "servers": [], "notes": "", "brief": "", "tasks": [], "chrome": False, "live": False}
STAGES = ("plan", "dev", "live", "hold")
PERMS = ("", "default", "acceptEdits", "plan", "auto")


def load_state():
    return read_json(STATE, {})


def cfg(name, state=None):
    c = dict(BASE)
    c.update((load_state() if state is None else state).get("projects", {}).get(name, {}))
    return c


@contextlib.contextmanager
def edit_state():
    with locked():
        s = load_state()
        yield s
        write_json(STATE, s)


def set_cfg(name, **kw):
    with edit_state() as s:
        s.setdefault("projects", {}).setdefault(name, {}).update(kw)


def need_project(name):
    if not NAME_RE.match(name or "") or not (ROOT / name).is_dir():
        raise Err("No project named '%s' in %s" % (name, ROOT), "ما في مشروع اسمه %s" % name)
    return name


def new_name(name):
    if not NAME_RE.match(name or ""):
        raise Err("Project names use English letters, digits, dot, - and _, e.g. shop-api",
                  "اسم المجلد لازم يكون بالإنجليزي: حروف وأرقام ونقطة و - و _، مثل shop-api")
    if os.path.lexists(str(ROOT / name)):
        raise Err("There is already a project called %s. Pick another name, or open that one." % name,
                  "في مشروع اسمه %s من قبل. اختار اسم ثاني أو افتح الموجود." % name)
    return name


def need_account(label):
    if label != "default" and not (LABEL_RE.match(label or "") and acct_dir(label).is_dir()):
        raise Err("No account called %s" % label,
                  "ما في حساب اسمه %s" % label)
    return label


# --------------------------------------------------------------------- tmux

def tmux(*args, **kw):
    return sh(["tmux", "-u"] + list(args), timeout=kw.pop("timeout", 15), **kw)


def sess(name):
    """tmux does not allow dots in session names."""
    return name.replace(".", "_")


def win_map():
    """{session: {window: {"pane": "%1", "wid": "@1", "pid": 123}}} for everything running."""
    rc, out = tmux("list-windows", "-a", "-F",
                   "#{session_name}\t#{window_name}\t#{pane_id}\t#{window_id}\t#{pane_pid}")
    m = {}
    if rc != 0:
        return m
    for line in out.splitlines():
        p = line.split("\t")
        if len(p) == 5 and p[1] not in m.get(p[0], {}):
            m.setdefault(p[0], {})[p[1]] = {"pane": p[2], "wid": p[3], "pid": as_int(p[4])}
    return m


def login_shell():
    try:
        s = pwd.getpwuid(os.getuid()).pw_shell
    except KeyError:
        s = ""
    if os.path.basename(s) in ("bash", "zsh") and os.access(s, os.X_OK):
        return s
    return shutil.which("bash") or "/bin/sh"


def pane_argv(*run_args):
    """Command for a tmux window: the person's login shell (so PATH, nvm, etc. match an
    SSH login even when started from cron), which then becomes `ws _run ...`."""
    envs = ["WS_HOME=%s" % WS_HOME, "WS_ROOT=%s" % ROOT]
    for k in ("WS_CLAUDE_ARGS", "CLAUDE_BIN", "WS_PORT", "WS_BIND", "WS_TG_API", "WS_CHROME_PORT", "WS_CHROME_ARGS", "WS_CHROME_MCP"):
        if os.environ.get(k):
            envs.append("%s=%s" % (k, os.environ[k]))
    words = ["exec", "env"] + envs + [sys.executable or "python3", str(SELF), "_run"] + list(run_args)
    shell = login_shell()
    flag = "-lic" if os.path.basename(shell) in ("bash", "zsh") else "-lc"
    return [shell, flag, " ".join(shlex.quote(str(w)) for w in words)]


def ensure_window(session, window, cwd, argv, wm=None, size=(100, 40)):
    """Create the session and/or window if missing. Returns True if something was started."""
    if window in (win_map() if wm is None else wm).get(session, {}):
        return False
    with locked("tmux"):
        now = win_map()
        if window in now.get(session, {}):
            return False
        if session not in now:
            rc, out = tmux("new-session", "-d", "-s", session, "-n", window, "-c", str(cwd),
                           "-x", str(size[0]), "-y", str(size[1]), "--", *argv)
        else:
            rc, out = tmux("new-window", "-d", "-t", "=%s:" % session, "-n", window,
                           "-c", str(cwd), "--", *argv)
        if rc != 0:
            raise Err("tmux could not start %s:%s - %s" % (session, window, out.strip()),
                      "tmux ما قدر يفتح النافذة: %s" % out.strip())
    return True


def capture(pane, hist=0):
    args = ["capture-pane", "-p", "-t", pane]
    if hist:
        args += ["-S", "-%d" % hist]
    rc, out = tmux(*args)
    return out if rc == 0 else ""


def capture_many(panes):
    """{key: text} for {key: pane id}, with one tmux call."""
    if not panes:
        return {}
    keys, args, mark = list(panes), [], "@@%s@@" % secrets.token_hex(8)
    for i, k in enumerate(keys):
        if args:
            args.append(";")
        args += ["display-message", "-p", "%s%d" % (mark, i), ";", "capture-pane", "-p", "-t", panes[k]]
    rc, out = tmux(*args)
    res = {}
    for part in out.split(mark)[1:]:
        head, _, body = part.partition("\n")
        if head.isdigit() and int(head) < len(keys):
            res[keys[int(head)]] = body
    return res


KEYS = {"Enter", "Escape", "Tab", "BTab", "Up", "Down", "Left", "Right", "Space", "BSpace", "DC",
        "PPage", "NPage", "Home", "End"} | {"C-" + c for c in "abcdefghijklmnopqrstuvwxyz"}


def send_key(pane, key):
    if key not in KEYS:
        raise Err("Key not allowed: %s" % key, "هالزر مش مدعوم")
    rc, out = tmux("send-keys", "-t", pane, key)
    if rc != 0:
        raise Err(out.strip() or "tmux send-keys failed")


def send_type(pane, text):
    """Type characters one by one, as a keyboard would."""
    if text:
        if text.endswith(";"):  # tmux would take a final ; as the end of its own command
            text = text[:-1] + "\\;"
        rc, out = tmux("send-keys", "-t", pane, "-l", "--", text)
        if rc != 0:
            raise Err(out.strip() or "tmux send-keys failed")


def send_paste(pane, text):
    """Paste text (as a paste, so line breaks do not submit it)."""
    if text:
        buf = "ws-" + secrets.token_hex(4)
        rc, out = tmux("load-buffer", "-b", buf, "-", input=text)
        if rc == 0:
            rc, out = tmux("paste-buffer", "-d", "-p", "-b", buf, "-t", pane)
        if rc != 0:
            raise Err(out.strip() or "tmux paste failed")


# ------------------------------------------------- live work on this server

LIVE = (("nginx", "nginx"), ("apache2|httpd", "Apache"), ("caddy", "Caddy"), ("lshttpd|litespeed", "LiteSpeed"), ("haproxy", "HAProxy"), ("traefik", "Traefik"),
        ("postgres|postmaster", "PostgreSQL"), ("mysqld|mariadbd", "MySQL"), ("mongod", "MongoDB"), ("redis-server|valkey-server", "Redis"),
        ("php-fpm.*", "PHP-FPM"), ("dockerd|containerd", "Docker"), ("PM2 .*", "PM2"), ("gunicorn.*|uwsgi", "Python web app"), ("java", "Java"))
# what could reach those from a project: Claude asks before each of these, in automatic mode too
LIVE_ASK = [x + " *" for x in (
    "sudo", "su", "systemctl", "service", "nginx", "apache2ctl", "caddy", "certbot", "ufw", "iptables", "pm2", "supervisorctl", "crontab", "kill", "pkill", "killall",
    "psql", "pg_dump", "pg_restore", "createdb", "dropdb", "mysql", "mariadb", "mysqladmin", "mysqldump", "mongosh", "mongorestore", "redis-cli",
    "docker stop", "docker rm", "docker restart", "docker kill", "docker exec", "docker compose", "docker volume", "docker system", "docker network", "docker-compose",
    "npx prisma", "npx drizzle-kit", "npx sequelize", "npx sequelize-cli", "npx typeorm", "npx knex", "alembic", "python manage.py", "python3 manage.py")] + [
    "php artisan migrate*", "php artisan db*", "php artisan tinker*", "*rails db*", "*rake db*"]
_live = [0.0, []]


def live_services():
    """Web servers, databases and the like that run here for other people's use: not started by this user."""
    if time.time() - _live[0] < 600:
        return _live[1]
    found = []
    for d in os.listdir("/proc"):
        if d.isdigit():
            with contextlib.suppress(OSError):
                if os.stat("/proc/" + d).st_uid == os.getuid() and os.getuid() != 0:
                    continue
                with open("/proc/%s/comm" % d) as f:
                    name = f.read().strip()
                found += [t for p, t in LIVE if t not in found and re.match("^(%s)$" % p, name)]
    _live[:] = [time.time(), sorted(found)]
    return _live[1]


WEB_HOMES = ("/var/www/", "/srv/www/", "/srv/http/", "/usr/share/nginx/", "/usr/local/www/", "/www/wwwroot/", "/opt/lampp/htdocs/")
QUIET = {"bash", "sh", "dash", "zsh", "fish", "tmux", "tmux: server", "ssh", "sshd", "vim", "vi", "nano", "less", "git", "claude", "python3"}


def live_folder(src):
    """Is this folder part of something live here: in a web server's usual place, named in its settings, or with a program running from it?"""
    mine = str(src).rstrip("/") + "/"
    if mine.startswith(WEB_HOMES) or re.match(r"^/home/[^/]+/(public_html|htdocs|www|domains)/", mine):
        return True
    for top in ("/etc/nginx", "/etc/apache2", "/etc/httpd", "/etc/caddy"):
        for d, _, files in os.walk(top):
            for f in files:
                with contextlib.suppress(OSError):
                    with open(os.path.join(d, f), encoding="utf-8", errors="replace") as h:
                        text = h.read(300000)
                    for m in re.finditer(r"^\s*(?:root|alias|DocumentRoot)\s+(?:\*\s+)?[\"']?(/[^\s;\"'{}]+)", text, re.M | re.I):
                        p = m.group(1).rstrip("/") + "/"
                        if p != "/" and (p.startswith(mine) or mine.startswith(p)):
                            return True
    for d in os.listdir("/proc"):
        if d.isdigit():
            with contextlib.suppress(OSError):
                if (os.readlink("/proc/%s/cwd" % d) + "/").startswith(mine):
                    with open("/proc/%s/comm" % d) as h:
                        if h.read().strip() not in QUIET:
                            return True
    return False


def need_room(mb):
    """What is live on this server comes first: nothing big is opened when memory is nearly gone."""
    free, live = sys_info()["mem_free"], live_services()
    if live and 0 < free < mb << 20:
        raise Err("Only %d MB of memory is free, and this server also runs %s. Turn off another project first." % (free >> 20, ", ".join(live)),
                  "باقي %d ميجا ذاكرة بس، وهالسيرفر عليه كمان %s. طفّي مشروع ثاني أول." % (free >> 20, " و ".join(live)))


def step_back():
    """Claude, builds and the browser give way to the rest of the server: less processor time, and if memory
    ever runs out, Linux ends one of ours and not the site or its database."""
    with contextlib.suppress(OSError):
        os.nice(5)
    with contextlib.suppress(OSError):
        with open("/proc/self/oom_score_adj", "w") as f:
            f.write("600")


# apt, without surprises for what already runs: services are not restarted, and packages that are here stay as they are unless you agree
APT_SAFE = """apt_safe() {
  local s=sudo; [ "$(id -u)" = 0 ] && s=
  $s apt-get update || return 1
  local up; up=$(apt-get install -s "$@" 2>/dev/null | sed -n 's/^\\(Inst\\|Remv\\) \\([^ ]*\\) \\[.*/\\2/p' | sort -u | tr '\\n' ' ')
  if [ -n "$up" ]; then
    echo; echo "[ws] This would also change packages that are already on this server: $up"
    read -r -p "[ws] Go on? [y/N] " a; case "$a" in y|Y|yes) ;; *) return 1 ;; esac
  fi
  $s env NEEDRESTART_MODE=l NEEDRESTART_SUSPEND=1 DEBIAN_FRONTEND=noninteractive apt-get install -y --no-upgrade "$@"
}
"""


# ------------------------------------------------- reading Claude's screen

RE_RULE = re.compile(r"^\s*[\u2500\u2501]{8,}")
RE_BOX = re.compile(r"^\s*[\u276f!>#]")
RE_NUM = re.compile(r"^\s*(\u276f)?\s*(\d{1,2})\.\s+(\S.*?)\s*$")
RE_SPIN = re.compile(r"^\s*[\u00b7\u2722\u2733\u2736\u273b\u273d*]\s+(\S.*\u2026.*)$")
RE_FOOT = re.compile(r"esc to (cancel|close|exit|go back)|enter to (confirm|select|continue|save|submit)|"
                     r"press enter|paste code here|\(y/n\)|\[y/n\]", re.I)


def read_options(lines):
    """The choices of a menu on the screen: [{"t": label, "d": details, "cur": bool, "n": number}]."""
    run = []
    for i in range(max(0, len(lines) - 45), len(lines)):
        m = RE_NUM.match(lines[i])
        if not m:
            continue
        n = int(m.group(2))
        if n == 1:
            run = [(i, bool(m.group(1)), n, m.group(3))]
        elif run and n == run[-1][2] + 1:
            run.append((i, bool(m.group(1)), n, m.group(3)))
    if run and any(r[1] for r in run):
        res = []
        for k, (i, cur, n, label) in enumerate(run):
            label, _, more = label.partition("  ")
            end = run[k + 1][0] if k + 1 < len(run) else i + 1
            more = " ".join([more.strip()] + [l.strip() for l in lines[i + 1:end] if l.strip()]).strip()
            res.append({"t": label.strip(), "d": more[:300], "cur": cur, "n": n, "i": i})
        return res
    for i in range(len(lines) - 1, max(-1, len(lines) - 25), -1):  # a menu without numbers
        m = re.match(r"^(\s*\u276f\s+)(\S.*)$", lines[i])
        if m:
            col = len(m.group(1))

            def same(s):
                return len(s) > col and not s[:col].strip() and s[col] != " "
            a = b = i
            while a > 0 and same(lines[a - 1]):
                a -= 1
            while b + 1 < len(lines) and same(lines[b + 1]):
                b += 1
            if a == b:
                return []
            return [{"t": lines[j][col:].strip(), "d": "", "cur": j == i, "n": 0, "i": j} for j in range(a, b + 1)]
    return []


def read_screen(text):
    """What Claude's window is doing, read from the screen itself.
    state: busy | idle | ask (a question or menu is open) | boot | retry | on"""
    lines = [l.rstrip().replace("\u00a0", " ") for l in text.split("\n")]
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return {"state": "boot"}
    if lines[-1].lstrip().startswith("[ws]"):
        return {"state": "boot" if lines[-1].lstrip().startswith("[ws] starting") else "retry", "tail": [l for l in lines if l.strip()][-14:]}
    box, closed = -1, False  # the input box: a line, the prompt, a line (lists such as / commands open below it)
    for i in range(len(lines) - 1, 0, -1):
        if closed and RE_BOX.match(lines[i]) and RE_RULE.match(lines[i - 1]):
            box = i
            break
        closed = closed or bool(RE_RULE.match(lines[i]))
    foot = " ".join(l.strip() for l in lines[-4:])
    if box > 0:
        below = " ".join(lines[box:])
        spin = ""
        for l in lines[max(0, box - 14):box]:
            m = RE_SPIN.match(l)
            if m:
                spin = m.group(1).strip()
        if "esc to interrupt" in below or spin:
            return {"state": "busy", "spin": spin}
        return {"state": "idle", "typed": lines[box].strip()[1:].strip()}
    opts = read_options(lines)
    if opts or RE_FOOT.search(foot):
        first = opts[0]["i"] if opts else len(lines)
        top = max(0, first - 40)
        for i in range(first - 1, top - 1, -1):
            if RE_RULE.match(lines[i]):
                top = i + 1
                break
        tail = ["" if re.match(r"^[\s\u2500\u2501\u254c\u254d]+$", l) else l for l in lines[top:first]]
        tail = [l for i, l in enumerate(tail) if l.strip() or (i and tail[i - 1].strip())]
        while tail and not tail[0].strip():
            tail.pop(0)
        while tail and not tail[-1].strip():
            tail.pop()
        h = hashlib.blake2s(digest_size=8)
        h.update("\n".join(l.strip() for l in tail).encode("utf-8", "replace"))
        for o in opts:
            h.update(("\0" + o["t"]).encode("utf-8", "replace"))
        return {"state": "ask", "id": h.hexdigest(), "tail": tail[-40:], "enter": "enter to" in foot.lower(), "opts": [
            {k: o[k] for k in ("t", "d", "cur", "n")} for o in opts]}
    return {"state": "on", "tail": [l for l in lines if l.strip()][-14:]}


def choose(pane, ask_id, index):
    """Answer the open question, only if it is still the one the person saw."""
    scr = read_screen(capture(pane))
    opts = scr.get("opts") or []
    if scr["state"] != "ask" or scr.get("id") != ask_id or not 0 <= index < len(opts):
        raise Err("That question has changed. Look at the new one first.", "السؤال تغيّر، شوف الجديد قبل ما تجاوب.")
    o = opts[index]
    if 1 <= o["n"] <= 9:
        send_type(pane, str(o["n"]))  # a number picks its choice at once
        time.sleep(0.4)
        now = read_screen(capture(pane))
        if scr["enter"] and now.get("id") == ask_id and now["opts"][index]["cur"]:
            send_key(pane, "Enter")  # a menu where the number only moved the cursor
        return
    cur = [i for i, x in enumerate(opts) if x["cur"]]
    step = index - (cur[0] if cur else 0)
    for _ in range(abs(step)):
        send_key(pane, "Down" if step > 0 else "Up")
        time.sleep(0.06)
    send_key(pane, "Enter")


def say(pane, text):
    """Send a message to Claude through its own input box."""
    scr = read_screen(capture(pane))
    if scr["state"] == "ask":
        raise Err("Claude is waiting for an answer first.", "Claude مستني جوابك على السؤال اللي فوق. جاوبه أول.")
    if scr["state"] in ("boot", "retry"):
        raise Err("Claude is still starting.", "Claude لسا بيفتح، جرّب بعد ثواني.")
    if scr.get("typed"):  # leftovers, e.g. a prompt that came back after an interrupt
        for _ in range(4):
            send_key(pane, "C-u")
        time.sleep(0.15)
    text = text.replace("\r\n", "\n").strip("\n")
    if "\n" in text or len(text) > 400 or not re.match(r"^[/!]", text):
        send_paste(pane, text)
        time.sleep(0.35)
    else:
        send_type(pane, text)
        time.sleep(0.45)
    send_key(pane, "Enter")


# ----------------------------------------------------------------- accounts

AUTH_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR")
PARENT_VARS = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_CHILD_SESSION",
               "CLAUDE_CODE_SSE_PORT", "CLAUDE_PID")
SHARED = ("projects", "CLAUDE.md", "agents", "commands", "rules")


def acct_dir(label):
    return WS_HOME / "accounts" / label


def accounts():
    d = WS_HOME / "accounts"
    return sorted(p.name for p in d.iterdir() if p.is_dir() and LABEL_RE.match(p.name)) if d.is_dir() else []


def acct_token(label):
    """The pasted token of an account, or '' for a normal browser sign-in."""
    if label == "default":
        return ""
    try:
        for line in (acct_dir(label) / "ws.env").read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            if k == "CLAUDE_CODE_OAUTH_TOKEN":
                return v
    except OSError:
        pass
    return ""


def acct_env(label):
    """Environment for running `claude` as this account. `default` is your shell as it is."""
    env = {k: v for k, v in os.environ.items() if k not in PARENT_VARS}
    if label == "default":
        return env
    for k in AUTH_VARS:
        env.pop(k, None)
    env["CLAUDE_CONFIG_DIR"] = str(acct_dir(label))
    tok = acct_token(label)
    if tok:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = tok
    return env


def acct_link(label):
    """Share conversations, memory and personal instructions with the default account, so a project
    keeps its conversation when you move it to another account. Real files are left alone."""
    base = HOME / ".claude"
    (base / "projects").mkdir(mode=0o700, parents=True, exist_ok=True)
    for item in SHARED:
        src, dst = base / item, acct_dir(label) / item
        if dst.is_symlink() and not dst.exists():
            with contextlib.suppress(OSError):
                dst.unlink()
        if src.exists() and not os.path.lexists(str(dst)):
            with contextlib.suppress(OSError):
                os.symlink(str(src), str(dst))


def acct_add(label):
    if label == "default" or not LABEL_RE.match(label or ""):
        raise Err("Account labels use lowercase letters, digits, - and _ (max 24), e.g. work",
                  "اسم الحساب بالإنجليزي وبحروف صغيرة، مثل work")
    home_dir()
    (WS_HOME / "accounts").mkdir(mode=0o700, exist_ok=True)
    acct_dir(label).mkdir(mode=0o700, exist_ok=True)
    acct_link(label)
    skills_sync()
    return label


def acct_set_token(label, token):
    """Store a subscription token made with `claude setup-token`."""
    token = re.sub(r"\s+", "", token or "")
    if not re.match(r"^sk-ant-oat[A-Za-z0-9_-]{20,500}$", token):
        raise Err("That is not a token from `claude setup-token` (it starts with sk-ant-oat).",
                  "هاد مش توكن اشتراك. التوكن بيطلع من الأمر claude setup-token وبيبدأ بـ sk-ant-oat")
    acct_add(label)
    write_private(acct_dir(label) / "ws.env", "CLAUDE_CODE_OAUTH_TOKEN=%s\n" % token)


def claude_name():
    return os.environ.get("CLAUDE_BIN") or "claude"


def claude_bin():
    b = shutil.which(claude_name())
    if not b:
        raise Err("Claude Code is not on this server. Install it from Monitor, or run:  curl -fsSL https://claude.ai/install.sh | bash",
                  "Claude Code مش منزّل على السيرفر. نزّله من شاشة المراقبة.")
    return b


def acct_status(label):
    """What `claude auth status` says about an account."""
    r = {"label": label, "token": bool(acct_token(label)), "ok": False, "email": "", "plan": "",
         "expires": "", "key": False, "error": ""}
    try:
        rc, out = sh([claude_bin(), "auth", "status"], env=acct_env(label), timeout=30)
    except Err as e:
        r["error"] = said(e)
        return r
    r["ok"] = rc == 0
    try:
        j = json.loads(out[out.index("{"):out.rindex("}") + 1])
    except ValueError:
        j = {}
        if rc != 0:
            r["error"] = out.strip()[-200:]
    r["email"] = str(j.get("email") or "")
    r["plan"] = str(j.get("subscriptionType") or "")
    r["expires"] = str(j.get("loginExpiresAt") or "")
    r["key"] = j.get("authMethod") in ("api_key", "api_key_helper", "third_party")
    return r


def days_left(iso):
    try:
        d = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=datetime.timezone.utc)
        return (d - datetime.datetime.now(datetime.timezone.utc)).total_seconds() / 86400.0
    except (ValueError, AttributeError):
        return None


def acct_rm(label):
    need_account(label)
    if label == "default":
        raise Err("The default account cannot be removed", "الحساب الأساسي ما بينحذف")
    used = [n for n in projects() if cfg(n)["account"] == label]
    if used:
        raise Err("Still used by: %s. Move those projects to another account first." % ", ".join(used),
                  "في مشاريع لسا على هالحساب: %s. انقلها لحساب ثاني أول." % "، ".join(used))
    with contextlib.suppress(Err):
        sh([claude_bin(), "auth", "logout"], env=acct_env(label), timeout=25)
    d = acct_dir(label)
    for item in SHARED:  # never follow the links into ~/.claude
        if (d / item).is_symlink():
            (d / item).unlink()
    shutil.rmtree(str(d), ignore_errors=True)


# ------------------------------------------------------------------- skills

def skills_home():
    return HOME / ".claude" / "skills"


def skill_meta(folder):
    f = Path(folder) / "SKILL.md"
    name, desc = Path(folder).name, ""
    try:
        head = f.read_text(encoding="utf-8", errors="replace")[:6000]
        m = re.match(r"^---\s*\n(.*?)\n---", head, re.S)
        if m:
            key = ""
            for line in m.group(1).splitlines():
                k, sep, v = line.partition(":")
                if sep and re.match(r"^[A-Za-z_-]+$", k):
                    key, v = k, v.strip().strip("\"'")
                    if key == "name" and v:
                        name = v
                    elif key == "description":
                        desc = "" if v in ("|", ">", ">-", "|-") else v
                elif key == "description":
                    desc = (desc + " " + line.strip()).strip()
    except OSError:
        pass
    return {"dir": Path(folder).name, "name": name[:80], "description": desc[:400]}


def skills_list():
    """Personal skills in ~/.claude/skills (shared with every account by `skills_sync`)."""
    d = skills_home()
    if not d.is_dir():
        return []
    return [skill_meta(p) for p in sorted(d.iterdir())
            if not p.name.startswith(".") and p.name != "synced" and (p / "SKILL.md").is_file()]


def skills_sync():
    """Link every personal skill into every extra account, so a skill is installed once."""
    src, made = skills_home(), 0
    for label in accounts():
        dst = acct_dir(label) / "skills"
        dst.mkdir(parents=True, exist_ok=True)
        for link in list(dst.iterdir()):
            if link.is_symlink() and not link.exists():
                with contextlib.suppress(OSError):
                    link.unlink()
        for s in skills_list():
            link = dst / s["dir"]
            if not os.path.lexists(str(link)):
                with contextlib.suppress(OSError):
                    os.symlink(str(src / s["dir"]), str(link))
                    made += 1
    return made


def skill_find(folder):
    """Skills inside a downloaded folder: [{"path", "name", "description", "have"}]."""
    folder, res = Path(folder), []
    for cur, dirs, files in os.walk(str(folder)):
        rel = os.path.relpath(cur, str(folder))
        dirs[:] = sorted(d for d in dirs if d not in (".git", "node_modules"))
        if rel.count(os.sep) >= 6:
            dirs[:] = []
        if "SKILL.md" in files:
            m = skill_meta(cur)
            if rel == ".":
                m["dir"] = re.sub(r"[^A-Za-z0-9._-]+", "-", m["name"]).strip("-.") or folder.name
            res.append({"path": rel, "dir": m["dir"], "name": m["name"], "description": m["description"],
                        "have": (skills_home() / m["dir"]).exists()})
            dirs[:] = []
        if len(res) >= 200:
            break
    return res


def skill_src(key):
    if not re.match(r"^[a-f0-9]{12}$", key or ""):
        raise Err("Unknown download", "هالتنزيل مش موجود، نزّله من جديد")
    return WS_HOME / "skill-src" / key


def skill_fetch(repo, out):
    repo = (repo or "").strip()
    repo = re.sub(r"^https://github\.com/([^/\s]+/[^/\s]+?)(\.git)?(/.*)?$", r"\1", repo)
    if SLUG_RE.match(repo):
        url = "https://github.com/%s.git" % repo
    elif URL_RE.match(repo):
        url = repo
    else:
        raise Err("Give the repo as owner/name or a git URL", "اكتب الريبو هيك: owner/name، أو رابط git كامل")
    key = secrets.token_hex(6)
    dst = skill_src(key)
    dst.parent.mkdir(parents=True, exist_ok=True)
    out(T("Downloading %s ..." % url, "عم أنزّل %s" % url))
    if stream(["git", "clone", "--depth", "1", "--", url, str(dst)], out, env=GIT_ENV, timeout=300) != 0:
        raise Err("Download failed", "التنزيل ما زبط")
    found = skill_find(dst)
    if not found:
        shutil.rmtree(str(dst), ignore_errors=True)
        raise Err("No skills (SKILL.md files) in that repo", "ما لقيت سكيلز (ملفات SKILL.md) بهالريبو")
    return {"id": key, "skills": found}


def skill_unzip(path):
    key = secrets.token_hex(6)
    dst = skill_src(key)
    dst.mkdir(parents=True)
    try:
        with zipfile.ZipFile(str(path)) as z:
            infos = z.infolist()
            if len(infos) > 3000 or sum(i.file_size for i in infos) > 80 * 2 ** 20:
                raise Err("That archive is too big", "الملف كبير كثير")
            for i in infos:
                parts = Path(i.filename).parts
                if i.filename.startswith(("/", "\\")) or ".." in parts or (i.external_attr >> 28) == 0xA:
                    raise Err("That archive has unsafe paths", "الملف فيه مسارات مش آمنة")
            z.extractall(str(dst))
    except zipfile.BadZipFile:
        shutil.rmtree(str(dst), ignore_errors=True)
        raise Err("That is not a .zip or .skill file", "هاد مش ملف ‎.zip أو ‎.skill")
    except Err:
        shutil.rmtree(str(dst), ignore_errors=True)
        raise
    found = skill_find(dst)
    if not found:
        shutil.rmtree(str(dst), ignore_errors=True)
        raise Err("No SKILL.md in that file", "ما في SKILL.md جوّا الملف")
    return {"id": key, "skills": found}


def skill_install(key, paths):
    src = skill_src(key)
    found = {s["path"]: s for s in skill_find(src)} if src.is_dir() else {}
    done = []
    for p in paths:
        s = found.get(p)
        if not s or not NAME_RE.match(s["dir"]):
            raise Err("That skill is not in the download", "هالسكيل مش موجود بالتنزيل")
        dst = skills_home() / s["dir"]
        skills_home().mkdir(parents=True, exist_ok=True)
        tmp = skills_home() / (".new-" + secrets.token_hex(4))

        def skip(folder, names):
            return [n for n in names if n == ".git" or os.path.islink(os.path.join(folder, n))]
        shutil.copytree(str(src / p), str(tmp), ignore=skip)
        if dst.is_symlink():
            dst.unlink()
        elif dst.exists():
            shutil.rmtree(str(dst))
        os.replace(str(tmp), str(dst))
        done.append(s["name"])
    shutil.rmtree(str(src), ignore_errors=True)
    skills_sync()
    return done


def skill_dir(name):
    d = skills_home() / name
    if not NAME_RE.match(name or "") or not (d / "SKILL.md").is_file():
        raise Err("No such skill", "ما في سكيل بهالاسم")
    return d


def skill_rm(name):
    d = skill_dir(name)
    if d.is_symlink():
        d.unlink()
    else:
        shutil.rmtree(str(d))
    skills_sync()


def plugin_all(args, out):
    """Run `claude plugin <args>` for the default account and every extra one."""
    worst = 0
    for label in ["default"] + accounts():
        out(T("== account: %s" % label, "== حساب: %s" % ("الأساسي" if label == "default" else label)))
        rc = stream([claude_bin(), "plugin"] + list(args), out, env=acct_env(label), timeout=300)
        worst = worst or rc
    return worst


def plugin_list():
    try:
        rc, out = sh([claude_bin(), "plugin", "list", "--json"], env=acct_env("default"), timeout=30)
        rows = json.loads(out[out.index("["):out.rindex("]") + 1])
        return [{"id": str(r.get("id") or ""), "version": str(r.get("version") or ""), "on": bool(r.get("enabled"))}
                for r in rows if r.get("id")]
    except (Err, ValueError, AttributeError):
        return []


# --------------------------------------------------------------------- git

GIT_ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0",
               GIT_SSH_COMMAND=os.environ.get("GIT_SSH_COMMAND") or "ssh -o BatchMode=yes")
NO_GH = Err("GitHub is not connected. Connect it in Settings, or run: gh auth login",
            "حساب GitHub مش مربوط على السيرفر. اربطه من الإعدادات.")
NO_GH_TOOL = Err("GitHub's tool (gh) is not on this server. See Monitor.", "أداة GitHub (‏gh) مش منزّلة على السيرفر. شوف شاشة المراقبة.")


def git(path, *args, **kw):
    return sh(["git", "-C", str(path)] + list(args), env=GIT_ENV, timeout=kw.get("timeout", 20))


_git_cache = {}


def git_info(name, ttl=15.0):
    """Branch, changes and sync state from a single `git status` call."""
    now = time.time()
    hit = _git_cache.get(name)
    if hit and now - hit[0] < ttl:
        return hit[1]
    path = ROOT / name
    g = {"on": False, "repo": "", "remote": "", "branch": "", "up": False, "ahead": 0, "behind": 0, "dirty": 0, "files": []}
    if (path / ".git").exists():
        rc, out = git(path, "-c", "core.quotePath=false", "status", "--porcelain=v2", "--branch")
        if rc == 0:
            g["on"] = True
            oid = ""
            for l in out.splitlines():
                if l.startswith("# branch.oid "):
                    oid = l[13:20]
                elif l.startswith("# branch.head "):
                    g["branch"] = l[14:] if l[14:] != "(detached)" else "@" + oid
                elif l.startswith("# branch.ab "):
                    a, b = l[12:].split()
                    g["up"], g["ahead"], g["behind"] = True, abs(int(a)), abs(int(b))
                elif l[:2] in ("1 ", "2 "):
                    bits = l.split(" ", 8 if l[0] == "1" else 9)
                    g["files"].append([bits[1].replace(".", " "), bits[-1].split("\t")[0]])
                elif l[:2] == "u ":
                    g["files"].append(["UU", l.split(" ", 10)[-1]])
                elif l[:2] == "? ":
                    g["files"].append(["??", l[2:]])
            g["dirty"] = len(g["files"])
            g["files"] = g["files"][:120]
        rc, out = git(path, "config", "--get", "remote.origin.url")
        if rc == 0:
            g["remote"] = re.sub(r"://[^/@]*@", "://", out.strip())
            m = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(\.git)?/?$", out.strip())
            g["repo"] = m.group(1) if m else ""
    _git_cache[name] = (now, g)
    return g


def git_detail(name):
    path = ROOT / need_project(name)
    d = dict(git_info(name, ttl=0))
    d["commits"], d["branches"] = [], []
    if d["on"]:
        rc, out = git(path, "log", "-8", "--pretty=format:%h%x1f%s%x1f%an%x1f%ct")
        if rc == 0:
            d["commits"] = [dict(zip(("id", "msg", "by", "at"), l.split("\x1f"))) for l in out.splitlines() if l.count("\x1f") == 3]
        rc, out = git(path, "for-each-ref", "--sort=-committerdate", "--count=30", "--format=%(refname:short)", "refs/heads")
        if rc == 0:
            d["branches"] = out.split()
    return d


def git_diff(name, file):
    """The diff of one changed file (new files are shown whole)."""
    path = ROOT / need_project(name)
    row = [f for f in git_info(name, ttl=0)["files"] if f[1] == file]
    if not row:
        raise Err("That file has no changes any more", "هالملف ما عاد فيه تغييرات")
    if row[0][0] == "??":
        full = path / file
        if full.is_dir() or full.is_symlink():
            return "(%s)" % ("folder" if full.is_dir() else "link")
        with open(str(full), "rb") as f:
            raw = f.read(60000)
        if b"\0" in raw:
            return "(binary)"
        return "\n".join("+" + l for l in raw.decode("utf-8", "replace").splitlines())
    args = ["diff", "--no-color", "--no-ext-diff", "HEAD", "--", ":(top,literal)" + file]
    rc, out = git(path, *args)
    if rc != 0:  # no commit yet
        rc, out = git(path, "diff", "--no-color", "--no-ext-diff", "--cached", "--", ":(top,literal)" + file)
    return "\n".join(out.splitlines()[4:] if out.startswith("diff --git") else out.splitlines())[:120000]


RE_SECRET = re.compile(r"(^|/)(\.env(\.(?!example|sample|template|dist)[^/]*)?|id_(rsa|dsa|ecdsa|ed25519)|[^/]*\.(pem|key|p12|pfx|keystore|jks)|"
                       r"\.npmrc|\.netrc|\.credentials\.json|credentials\.json|service-?account[^/]*\.json)$", re.I)


def git_op(name, op, out, message=""):
    path = ROOT / need_project(name)
    base, rc = ["git", "-C", str(path)], 0
    message = (message or "").strip()
    if op == "fetch":
        rc = stream(base + ["fetch", "--prune"], out, env=GIT_ENV, timeout=300)
    elif op == "pull":
        rc = stream(base + ["pull", "--ff-only"], out, env=GIT_ENV, timeout=600)
        if rc != 0:
            out(T("Pull only fast-forwards. If the branches diverged, ask Claude to merge or rebase.",
                  "إذا الفرعين متفرقين، خلّي Claude يدمجهم إلك."))
    elif op == "push":
        info = git_info(name, ttl=0)
        rc = stream(base + (["push"] if info["up"] else ["push", "-u", "origin", "HEAD"]), out, env=GIT_ENV, timeout=600)
    elif op == "commit":
        if not message:
            raise Err("Write a commit message first", "اكتب رسالة الـ commit أول")
        new = git(path, "-c", "core.quotePath=false", "ls-files", "--others", "--exclude-standard")[1].splitlines()
        risky = [f for f in new if RE_SECRET.search(f)]
        if risky:
            raise Err("These look like secrets and are not in .gitignore: %s" % ", ".join(risky[:5]),
                      "ما عملت commit، لأن هالملفات شكلها أسرار ومش موجودة بـ ‎.gitignore: %s" % "، ".join(risky[:5]))
        rc = stream(base + ["add", "-A"], out, env=GIT_ENV, timeout=120)
        if rc == 0:
            rc = stream(base + ["commit", "-m", message], out, env=GIT_ENV, timeout=120)
    elif op == "branch":
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$", message):
            raise Err("Bad branch name", "اسم الفرع بالإنجليزي وبدون مسافات")
        have = git(path, "show-ref", "--verify", "--quiet", "refs/heads/" + message)[0] == 0
        rc = stream(base + (["switch", message] if have else ["switch", "-c", message]), out, env=GIT_ENV, timeout=60)
    elif op == "pr":
        rc = stream(["gh", "pr", "create", "--fill"], out, cwd=path, env=GIT_ENV, timeout=120)
    else:
        raise Err("Unknown git action")
    _git_cache.pop(name, None)
    if rc != 0:
        raise Err("git %s failed (exit code %d)" % (op, rc), "ما زبطت العملية (كود %d)" % rc)
    out(T("Done.", "تم."))


def gh_json(args, cwd=None, timeout=60):
    rc, out = sh(["gh"] + args, cwd=cwd, timeout=timeout, env=GIT_ENV)
    if rc != 0:
        if rc == 127:
            raise NO_GH_TOOL
        if "gh auth login" in out or rc == 4:
            raise NO_GH
        raise Err("gh %s failed: %s" % (" ".join(args[:2]), out.strip()[-300:]), out.strip()[-300:] or None)
    try:
        return json.loads(out)
    except ValueError:
        raise Err("Unexpected answer from gh %s" % " ".join(args[:2]))


def gh_repos():
    if not shutil.which("gh"):
        raise NO_GH_TOOL
    return gh_json(["repo", "list", "--limit", "200", "--json", "nameWithOwner,isPrivate,description,pushedAt"])


def gh_list(repo, what, pages):
    rows = []
    for page in range(1, pages + 1):
        got = gh_json(["api", "repos/%s/%s?state=open&per_page=100&page=%d" % (repo, what, page)], timeout=30)
        rows += got
        if len(got) < 100:
            break
    return rows


def gh_milestones(repo):
    rows = [{"n": m["number"], "title": m.get("title") or "", "open": m.get("open_issues") or 0, "closed": m.get("closed_issues") or 0,
             "due": m.get("due_on") or "", "url": m.get("html_url") or ""} for m in gh_list(repo, "milestones", 1)]
    return sorted(rows, key=lambda m: (not m["due"], m["due"], m["title"].lower()))


def gh_issues(repo, milestones):
    """Open issues. GitHub lists pull requests among them; one in a closed milestone counts as having none."""
    known = {m["n"] for m in milestones}

    def milestone(i):
        n = (i.get("milestone") or {}).get("number")
        return n if n in known else 0

    return [{"n": i["number"], "title": i.get("title") or "", "url": i.get("html_url") or "",
             "labels": [x["name"] for x in i.get("labels") or []], "milestone": milestone(i)}
            for i in gh_list(repo, "issues", 2) if "pull_request" not in i]


def issues(name):
    repo = git_info(need_project(name))["repo"]
    if not repo:
        return {"repo": ""}
    d = {"repo": repo, "connected": True, "milestones": [], "issues": [], "error": ""}
    try:
        d["milestones"] = gh_milestones(repo)
        d["issues"] = gh_issues(repo, d["milestones"])
    except Err as e:
        d["connected"] = e not in (NO_GH, NO_GH_TOOL)
        d["error"] = said(e)
    return d


def issue_repo(name):
    repo = git_info(need_project(name))["repo"]
    if not repo:
        raise Err("This project is not on GitHub", "هالمشروع مش على GitHub")
    return repo


def issue_number(x):
    if not re.match(r"^[1-9][0-9]{0,9}\Z", str(x)):
        raise Err("Bad issue or milestone number", "رقم الـ issue أو الـ milestone مش صح")
    return str(x)


def issue_new(repo, title, body="", milestone=0):
    title = " ".join(str(title or "").split())[:200]
    if not title:
        raise Err("Write a title first", "اكتب العنوان أول")
    args = ["api", "repos/%s/issues" % repo, "-X", "POST", "-f", "title=" + title, "-f", "body=" + str(body or "")[:20000]]
    if milestone:
        args += ["-F", "milestone=" + issue_number(milestone)]
    r = gh_json(args)
    return {"n": r["number"], "url": r.get("html_url") or ""}


def task_issue(name, d):
    """A note becomes an issue: it is removed only after GitHub has answered with the new number."""
    row = [r for r in cfg(need_project(name))["tasks"] if r["id"] == d.get("id")]
    if not row:
        raise Err("That task is gone", "هالمهمة مش موجودة")
    text = row[0]["t"]
    new = issue_new(issue_repo(name), text, text if len(text) > 200 else "", d.get("milestone"))
    with edit_state() as s:  # a note that was changed meanwhile stays: its new words are not in the issue
        rows = s.setdefault("projects", {}).setdefault(name, {}).setdefault("tasks", [])
        rows[:] = [r for r in rows if not (r["id"] == d.get("id") and r["t"] == text)]
    return new


def issue_op(name, op, d):
    if op == "task.issue":
        return task_issue(name, d)
    repo = issue_repo(name)
    if op == "issue.new":
        return issue_new(repo, d.get("title"), d.get("body"), d.get("milestone"))
    state = "state=" + ("closed" if op == "issue.close" else "open")
    gh_json(["api", "repos/%s/issues/%s" % (repo, issue_number(d.get("n"))), "-X", "PATCH", "-f", state])
    return {}


def ci_runs(name):
    path = ROOT / need_project(name)
    info = git_info(name)
    flows = path / ".github" / "workflows"
    d = {"repo": info["repo"], "runs": [], "error": "", "flows": sorted(
        f.name for f in flows.iterdir() if f.suffix in (".yml", ".yaml")) if flows.is_dir() else [],
        "runner": runner_state(name, win_map()), "root": os.geteuid() == 0}
    if info["repo"]:
        try:
            runs = gh_json(["api", "repos/%s/actions/runs?per_page=10" % info["repo"]], timeout=30)["workflow_runs"]
            d["runs"] = [{"databaseId": r["id"], "displayTitle": r.get("display_title") or r.get("name") or "",
                          "status": r.get("status") or "", "conclusion": r.get("conclusion") or "",
                          "workflowName": r.get("name") or "", "headBranch": r.get("head_branch") or "",
                          "createdAt": r.get("created_at") or "", "url": r.get("html_url") or ""} for r in runs]
        except Err as e:
            d["error"] = said(e)
    return d


def ci_op(name, op, run, out):
    path = ROOT / need_project(name)
    if not re.match(r"^\d{1,20}$", run or ""):
        raise Err("Bad run id")
    if op == "log":
        rc = stream(["gh", "run", "view", run, "--log-failed"], out, cwd=path, env=GIT_ENV, timeout=120)
    elif op == "rerun":
        rc = stream(["gh", "run", "rerun", run], out, cwd=path, env=GIT_ENV, timeout=60)
        if rc == 0:
            out(T("Started again.", "انطلق من جديد."))
    else:
        raise Err("Unknown action")
    if rc != 0:
        raise Err("gh failed (exit code %d)" % rc, "ما زبطت العملية (كود %d)" % rc)


# ----------------------------------------------------------------- projects

LOCAL_START, LOCAL_END = "<!-- ws:start - written by the ws panel, change it there -->", "<!-- ws:end -->"


def exclude_locally(path, *patterns):
    """Keep our helper files out of commits without touching the repo's .gitignore."""
    rc, out = git(path, "rev-parse", "--git-path", "info/exclude")
    if rc != 0:
        return
    f = Path(path) / out.strip()
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        have = f.read_text(encoding="utf-8").splitlines() if f.exists() else []
        add = [p for p in patterns if p not in have]
        if add:
            with open(str(f), "a", encoding="utf-8") as h:
                h.write("\n".join(add) + "\n")
    except OSError:
        pass


def linked(name):
    """A folder that was on the server before us. Nothing of ours is written in it: it may be a live site, open to anyone."""
    return (ROOT / name).is_symlink()


def uploads_dir(name):
    """Where the photos and files that you send to a project's Claude are kept."""
    path = ROOT / need_project(name)
    if linked(name):
        f = WS_HOME / "uploads" / name / ".ws-uploads"
        f.mkdir(mode=0o700, parents=True, exist_ok=True)
        return f
    f = path / ".ws-uploads"
    if not f.is_dir():
        f.mkdir(exist_ok=True)
        exclude_locally(path, ".ws-uploads/")
    return f


def brief_file(name):
    return WS_HOME / "briefs" / (name + ".md")


def write_brief(name, gone=False):
    """Tell Claude about the project's servers and rules: in our block of CLAUDE.local.md, or for a linked folder
    in a file of ours that is read to Claude when a conversation starts."""
    path, c = ROOT / name, cfg(name)
    f = path / "CLAUDE.local.md"
    if not linked(name) and git(path, "ls-files", "--error-unmatch", "CLAUDE.local.md")[0] == 0:
        return  # it belongs to the repo
    notes = {s["alias"]: s["note"] for s in servers()}
    rows = []
    if c["url"]:
        rows.append("- Production address: %s" % c["url"])
    if c["servers"]:
        rows.append("- Servers for this project (SSH aliases that work from this machine):")
        rows += ["  - `%s`%s" % (a, ": " + " ".join(notes[a].split()) if notes.get(a) else "") for a in c["servers"]]
        rows += ["", "On those servers:",
                 "- Look first: logs, service status and config. Report what you found before you change anything.",
                 "- Do not change, restart, deploy or delete anything there until I approve that exact step.",
                 "- Use short single commands: `ssh <alias> '<command>'`.",
                 "- Keep secrets (.env contents, keys, tokens) out of the chat."]
    if c["live"]:
        rows += ["", "This folder is live: what is saved here shows on the real site at once.",
                 "- Show me each change and wait for my yes before you save it. Keep a copy of a file before you change it.",
                 "- Do not install, build, delete or move anything here unless I ask for that exact step."]
    live = live_services()
    if live:
        rows += ["", "This machine also runs live services that belong to other work: %s." % ", ".join(live),
                 "- Do not stop, restart, reconfigure, update or delete any of them, or anything in their folders, unless I ask for that exact step.",
                 "- Do not connect to their databases, and do not run migrations, seeds or scripts against them. Use a separate test database."]
    if c["brief"].strip():
        rows += ["", c["brief"].strip().replace(LOCAL_END, "")]
    if gone:
        rows = []
    if linked(name):
        with contextlib.suppress(OSError):
            if rows:
                brief_file(name).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                write_private(brief_file(name), "\n".join(["# About this project", ""] + rows) + "\n")
            else:
                brief_file(name).unlink()
        return
    block = ""
    if rows:
        head = ["# About this project", ""]
        if (path / "AGENTS.md").is_file() and not (path / "CLAUDE.md").is_file():
            head = ["@AGENTS.md", ""] + head  # a CLAUDE.local.md stops Claude from reading AGENTS.md by itself
        block = "\n".join([LOCAL_START] + head + rows + [LOCAL_END]) + "\n"
    try:
        old = f.read_text(encoding="utf-8") if f.exists() else ""
        a, b = old.find(LOCAL_START), old.find(LOCAL_END)
        rest = old[:a] + old[b + len(LOCAL_END):].lstrip("\n") if 0 <= a < b else old
        new = block + ("\n" if block and rest.strip() else "") + rest
        if new.strip():
            if new != old:
                f.write_text(new, encoding="utf-8")
        elif f.exists():
            f.unlink()
    except OSError:
        pass
    exclude_locally(path, "CLAUDE.local.md", ".ws-uploads/")


def projects():
    if not ROOT.is_dir():
        return []
    return sorted((p.name for p in ROOT.iterdir() if NAME_RE.match(p.name) and p.is_dir()), key=str.lower)


def proj_new(name, repo="", create=False, link="", out=print, sure=False, **fields):
    """Create a project: clone owner/repo or a git URL, create a private GitHub repo, link a folder
    that is already on this server, or start an empty one. Then start its session."""
    repo, link, name = (repo or "").strip(), (link or "").strip(), (name or "").strip()
    if not name and (repo or link):
        name = re.sub(r"\.git$", "", (repo or link).rstrip("/").split("/")[-1].split(":")[-1])
    new_name(name)
    need_account(fields.get("account") or "default")
    path = ROOT / name
    ROOT.mkdir(mode=0o750, parents=True, exist_ok=True)  # not for the server's other users
    if link:
        src = Path(os.path.expanduser(link))
        if not src.is_absolute() or not os.path.isdir(str(src)):
            raise Err("Give the full path of a folder that %s can open" % getpass.getuser(),
                      "اكتب مسار مجلد كامل موجود على السيرفر، مثل ‎/home/me/shop، ويكون المستخدم %s بيقدر يفتحه" % getpass.getuser())
        if not os.access(str(src), os.R_OK | os.W_OK | os.X_OK):
            raise Err("%s cannot write in %s. If that is a live site, work on a copy from GitHub instead and deploy it." % (getpass.getuser(), src),
                      "المستخدم %s ما بيقدر يكتب بهالمجلد. إذا هاد موقع شغّال، الأسلم تشتغل على نسخة منه من GitHub وبعدها تنشر." % getpass.getuser())
        src = src.resolve()
        if src in (Path("/"), HOME.resolve(), ROOT.resolve()):
            raise Err("Pick a project folder, not %s" % src, "اختار مجلد مشروع محدد، مش %s" % src)
        live = live_folder(src)
        if live and not sure:
            raise Err("This folder belongs to something that is live on this server, so a change in it shows on the site at once. "
                      "Safer: get the project from GitHub, work on that copy, then deploy it.",
                      "هالمجلد تابع لإشي شغّال حي على السيرفر، فأي تعديل فيه بيبيّن عالموقع فوراً. "
                      "الأسلم تسحب المشروع من GitHub وتشتغل على هديك النسخة، وبعدين تنشرها.", "live")
        os.symlink(str(src), str(path))
        fields["live"] = live
        out(T("Linked %s" % src, "ربطت %s" % src))
    elif repo:
        if SLUG_RE.match(repo):
            out(T("Cloning %s from GitHub ..." % repo, "عم أسحب %s من GitHub" % repo))
            rc = stream(["gh", "repo", "clone", repo, str(path)], out, env=GIT_ENV, timeout=1800)
        elif URL_RE.match(repo):
            out(T("Cloning %s ..." % repo, "عم أسحب %s" % repo))
            rc = stream(["git", "clone", "--", repo, str(path)], out, env=GIT_ENV, timeout=1800)
        else:
            raise Err("Give the repo as owner/name or as an https:// or git@ URL", "اكتب الريبو هيك: owner/name، أو رابط git كامل")
        if rc != 0 or not path.is_dir():
            raise Err("The clone failed. Make sure GitHub is connected in Settings.",
                      "السحب ما زبط. تأكد إن حساب GitHub مربوط من الإعدادات.")
    elif create:
        out(T("Creating a private GitHub repo '%s' ..." % name, "عم أنشئ ريبو خاص على GitHub باسم %s" % name))
        rc = stream(["gh", "repo", "create", name, "--private", "--clone"], out, cwd=ROOT, env=GIT_ENV, timeout=300)
        if rc != 0 or not path.is_dir():
            raise Err("Could not create the repo. Make sure GitHub is connected in Settings.",
                      "ما قدرت أنشئ الريبو. تأكد إن حساب GitHub مربوط من الإعدادات.")
    else:
        path.mkdir()
        git(path, "init", "-q")
        git(path, "symbolic-ref", "HEAD", "refs/heads/main")
        out(T("Created an empty project (local git only).", "أنشأت مشروع فاضي (git محلي بس)."))
    keep = {k: str(fields[k])[:80] for k in ("title", "space", "client", "account") if fields.get(k)}
    set_cfg(name, off=False, live=bool(fields.get("live")), **keep)
    if not link:
        exclude_locally(path, "CLAUDE.local.md", ".ws-uploads/")
    event(T("New project", "انفتح مشروع جديد"), name, "new")
    try:
        proj_up(name)
        out(T("Project '%s' is running." % name, "المشروع شغّال."))
    except Err as e:
        out(e)
    return {"p": name}


def proj_up(name, wm=None):
    """Make sure the project's tmux session and its windows exist. Returns what it started."""
    need_project(name)
    wm = win_map() if wm is None else wm
    path, c, s, started, full = ROOT / name, cfg(name), sess(name), [], None
    if c["off"]:
        set_cfg(name, off=False)
    for w in ["claude", "shell"] + [x for x in c["extra"] if EXTRA_RE.match(x)]:
        if w.startswith("claude") and w not in wm.get(s, {}):
            try:
                need_room(500)
            except Err as e:  # the terminal still opens, to see what takes the memory
                full = e
                continue
        argv = pane_argv("claude", name, w) if w.startswith("claude") else \
            ["/bin/sh", "-c", 'echo 600 > /proc/self/oom_score_adj 2>/dev/null; exec nice -n 5 "$0" -l', login_shell()]
        if ensure_window(s, w, path, argv, wm):
            started.append(w)
    if runner_configured(name) and ensure_window(s, "runner", runner_dir(name), pane_argv("runner", name), wm):
        started.append("runner")
    if full:
        raise full
    return started


def proj_stop(name):
    need_project(name)
    set_cfg(name, off=True)
    tmux("kill-session", "-t", "=%s" % sess(name))
    event(T("Turned off", "وقّفت المشروع"), name)


def proj_restart(name, only=""):
    """Restart Claude (shell and runner keep running). It comes back to the same conversation."""
    need_project(name)
    for w, info in win_map().get(sess(name), {}).items():
        if w.startswith("claude") and only in ("", w):
            tmux("kill-window", "-t", info["wid"])
    time.sleep(0.3)
    proj_up(name)


def window_add(name, kind):
    need_project(name)
    extra = [x for x in cfg(name)["extra"] if EXTRA_RE.match(x)]
    for n in range(2, 10):
        w = "%s-%d" % (kind, n)
        if kind in ("claude", "shell") and w not in extra:
            with contextlib.suppress(OSError):
                run_file(name, w).unlink()
            set_cfg(name, extra=extra + [w], off=False)
            proj_up(name)
            return w
    raise Err("No more windows", "وصلت لأقصى عدد نوافذ")


def window_rm(name, w):
    need_project(name)
    if not EXTRA_RE.match(w or ""):
        raise Err("Only extra windows can be closed", "بس النوافذ الإضافية بتنسكّر")
    set_cfg(name, extra=[x for x in cfg(name)["extra"] if x != w])
    info = win_map().get(sess(name), {}).get(w)
    if info:
        tmux("kill-window", "-t", info["wid"])


def proj_set(name, d):
    """Change project fields. Fields that Claude starts with restart it."""
    need_project(name)
    old, kw = cfg(name), {}
    for k, v in d.items():
        if k == "account":
            kw[k] = need_account(str(v))
        elif k == "mode":
            if v not in ("tui", "server"):
                raise Err("Mode is 'tui' (terminal and Claude app) or 'server' (Claude app only)")
            kw[k] = v
        elif k == "perm":
            if v not in PERMS:
                raise Err("Permission mode is one of: default, acceptEdits, plan, auto")
            kw[k] = v
        elif k == "args":
            try:
                shlex.split(str(v))
            except ValueError as e:
                raise Err("Bad arguments: %s" % e, "الخيارات مكتوبة غلط")
            kw[k] = str(v)[:300]
        elif k == "stage":
            if v not in STAGES:
                raise Err("Unknown stage")
            kw[k] = v
        elif k == "url":
            v = str(v).strip()
            if v and not re.match(r"^https?://[^\s\"'<>]{3,300}$", v):
                v = "https://" + v
                if not re.match(r"^https://[^\s\"'<>/]+\.[^\s\"'<>]{2,300}$", v):
                    raise Err("That is not a web address", "هاد مش رابط موقع")
            kw[k] = v
        elif k == "servers":
            known = {s["alias"] for s in servers()}
            kw[k] = [a for a in v if a in known] if isinstance(v, list) else []
        elif k in ("title", "space", "client"):
            kw[k] = " ".join(str(v).split())[:80]
        elif k in ("notes", "brief"):
            kw[k] = str(v)[:20000]
        elif k in ("ssh_ask", "hidden", "chrome"):
            kw[k] = bool(v)
            if k == "chrome" and v and not shutil.which("npx"):
                raise Err("This needs Node.js. Install it from the Store, under Tools.", "هاي بدها Node.js. نزّله من المتجر، قسم الأدوات.")
        else:
            raise Err("Unknown setting: %s" % k)
    if kw.get("mode", old["mode"]) == "server" and acct_token(kw.get("account", old["account"])):
        raise Err("A token account cannot use the Claude app. Sign in to it in the browser instead.",
                  "حساب التوكن ما بيشتغل مع تطبيق Claude. سجّل دخوله بالمتصفح، أو خلّي الوضع عادي.")
    set_cfg(name, **kw)
    if {"url", "servers", "brief"} & set(kw):
        write_brief(name)
    if any(kw.get(k, old[k]) != old[k] for k in ("account", "mode", "perm", "args", "ssh_ask", "chrome")):
        if any(w.startswith("claude") for w in win_map().get(sess(name), {})):
            proj_restart(name)


def task_op(name, op, d):
    need_project(name)
    with edit_state() as s:
        p = s.setdefault("projects", {}).setdefault(name, {})
        rows = p.setdefault("tasks", [])
        if op == "add":
            t = " ".join(str(d.get("t") or "").split())[:500]
            if not t:
                raise Err("Write the task first", "اكتب المهمة أول")
            rows.insert(0, {"id": secrets.token_hex(4), "t": t, "done": 0, "hot": bool(d.get("hot")), "at": int(time.time())})
            del rows[400:]
            return
        row = [r for r in rows if r["id"] == d.get("id")]
        if not row:
            raise Err("That task is gone", "هالمهمة مش موجودة")
        if op == "rm":
            rows.remove(row[0])
        else:
            if "done" in d:
                row[0]["done"] = int(time.time()) if d["done"] else 0
            if "hot" in d:
                row[0]["hot"] = bool(d["hot"])
            if str(d.get("t") or "").strip():
                row[0]["t"] = " ".join(str(d["t"]).split())[:500]


# ------------------------------------------------------------- conversation

CHAT_TAIL = 1200 * 1024


def run_file(name, window):
    return RUN / ("%s.%s.json" % (name, window))


def tool_line(name, inp):
    """One short line on what a tool call does, and what to show when it is opened."""
    g = inp.get if isinstance(inp, dict) else (lambda *_: "")
    s = str(g("command") or g("file_path") or g("path") or g("pattern") or g("url") or g("query") or g("skill") or g("prompt") or "")
    more = {}
    if name == "Bash":
        more["d"] = str(g("description") or "")[:200]
    elif name == "Edit" or name == "Write":
        more["old"], more["new"] = str(g("old_string") or "")[:3000], str(g("new_string") or g("content") or "")[:3000]
    elif name == "AskUserQuestion":
        s = " / ".join(str(q.get("question") or "") for q in g("questions") or [] if isinstance(q, dict))
    elif name in ("Agent", "Task"):
        s = str(g("description") or s)
    elif not s:
        s = json.dumps(inp, ensure_ascii=False) if inp else ""
    more["s"] = s[:1500]
    return more


def block_text(c):
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(str(b.get("text") or "") if b.get("type") == "text" else "[%s]" % b.get("type")
                         for b in c if isinstance(b, dict))
    return ""


RE_TAGS = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)


def chat_items(d):
    """Turn one line of Claude's conversation file into items for the page."""
    if d.get("type") not in ("user", "assistant") or d.get("isSidechain") or d.get("isMeta"):
        return []
    msg = d.get("message") if isinstance(d.get("message"), dict) else {}
    c, at, uid = msg.get("content"), d.get("timestamp") or "", str(d.get("uuid") or "")
    if d.get("isCompactSummary"):
        return [{"id": uid, "k": "note", "t": "compact", "at": at}]
    blocks = [{"type": "text", "text": c}] if isinstance(c, str) else c if isinstance(c, list) else []
    res = []

    def add(**kw):
        res.append(dict(kw, id="%s.%d" % (uid, len(res)), at=at))
    for b in blocks:
        kind = b.get("type") if isinstance(b, dict) else ""
        if d["type"] == "assistant":
            if kind == "text" and b["text"].strip():
                add(k="ai", t=b["text"][:40000], err=bool(d.get("isApiErrorMessage")))
            elif kind == "tool_use":
                add(k="tool", c=str(b.get("id") or ""), n=str(b.get("name") or ""), **tool_line(b.get("name"), b.get("input")))
        elif kind == "tool_result":
            add(k="res", c=str(b.get("tool_use_id") or ""), err=bool(b.get("is_error")), t=strip_ansi(block_text(b.get("content")))[:4000])
        elif kind == "image":
            add(k="me", t="", img=True)
        elif kind == "text":
            t = RE_TAGS.sub("", b["text"]).strip()
            m = re.search(r"<command-name>(.*?)</command-name>", t, re.S)
            if m:
                a = re.search(r"<command-args>(.*?)</command-args>", t, re.S)
                add(k="cmd", t=(m.group(1).strip() + " " + (a.group(1).strip() if a else "")).strip()[:300])
            elif t.startswith("<local-command-") or t.startswith("<bash-"):
                o = strip_ansi(re.sub(r"</?[a-z-]+>", "", t)).strip()
                if o:
                    add(k="out", t=o[:4000])
            elif t.startswith("[Request interrupted"):
                add(k="note", t="stop")
            elif t:
                add(k="me", t=t[:20000])
    return res


def chat_read(name, window, sid, off, tail=CHAT_TAIL):
    """New conversation items since byte `off`. A new conversation (sid changed) starts over."""
    meta = read_json(run_file(name, window), {})
    cur, path = str(meta.get("session_id") or ""), str(meta.get("transcript_path") or "")
    res = {"sid": cur, "off": 0, "reset": sid != cur, "items": []}
    try:
        size = os.path.getsize(path) if path.endswith(".jsonl") else 0
    except OSError:
        size = 0
    if not size:
        return res
    if sid != cur or off > size:
        res["reset"], off = True, max(0, size - tail)
        skip = off > 0
    else:
        skip = False
    with open(path, "rb") as f:
        f.seek(off)
        data = f.read(8 * 2 ** 20)
    end = data.rfind(b"\n") + 1
    start = data.find(b"\n") + 1 if skip else 0
    for line in data[start:end].splitlines():
        if b'"user"' in line or b'"assistant"' in line:
            with contextlib.suppress(ValueError, KeyError, TypeError, AttributeError):
                res["items"] += chat_items(json.loads(line.decode("utf-8", "replace")))
    res["off"] = off + end
    if res["reset"]:
        res["items"] = res["items"][-400:]
    return res


def api_now(p):
    """What the project's Claude is doing: its question with the command behind it, or the last thing it said."""
    c = cfg(need_project(p))
    wins = {w: i["pane"] for w, i in win_map().get(sess(p), {}).items() if w.startswith("claude")}
    if not wins:
        return {"state": "off" if c["off"] else "down"}
    scr = {w: read_screen(t) for w, t in capture_many(wins).items()}
    w = next((w for w in sorted(scr) if scr[w]["state"] == "ask"), "claude" if "claude" in scr else min(scr or {"claude": 0}))
    res = dict(scr.get(w) or {"state": "boot"}, w=w)
    res.pop("typed", None)
    if c["mode"] == "server" and w == "claude" and res["state"] not in ("ask", "retry", "boot"):
        return {"state": "app", "w": w}
    path = str(read_json(run_file(p, w), {}).get("transcript_path") or "")
    items = []
    with contextlib.suppress(OSError):
        items = chat_read(p, w, "-", 0, tail=300 * 1024)["items"] if path else []
    said_last = [i["t"] for i in items if i["k"] == "ai"]
    res["last"] = said_last[-1][:600] if said_last else ""
    if res["state"] == "ask":  # the step it is asking about is written down before it asks
        done = {i["c"] for i in items if i["k"] == "res"}
        wait = [i for i in items if i["k"] == "tool" and i["c"] not in done]
        if wait and wait[-1]["n"] == "Bash" and any(l.strip() and l.strip() in wait[-1]["s"] for l in res.get("tail", [])[1:]):
            res["cmd"], res["d"] = wait[-1]["s"], wait[-1].get("d", "")
    return res


# ------------------------------------------------------------- statistics

STAT_DAYS = 15


def transcripts(name):
    """Claude's record files of a project."""
    slug = re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(str(ROOT / name)))
    dirs = {HOME / ".claude" / "projects" / slug}
    for f in RUN.glob("%s.claude*.json" % name) if RUN.is_dir() else []:
        t = str(read_json(f, {}).get("transcript_path") or "")
        if t.endswith(".jsonl"):
            dirs.add(Path(t).parent)
    return [f for d in dirs if d.is_dir() for f in d.glob("*.jsonl")]


def count_messages(path, rec):
    """Add your messages since the last look to rec["h"], per hour. Reads only what is new."""
    with open(str(path), "rb") as f:
        f.seek(rec["off"])
        rest = b""
        while True:
            data = f.read(4 * 2 ** 20)
            if not data:
                break
            data = rest + data
            end = data.rfind(b"\n") + 1
            rest = data[end:]
            for line in data[:end].splitlines():
                rec["off"] += len(line) + 1
                if b'"type":"user"' not in line or b'"tool_result"' in line:
                    continue
                with contextlib.suppress(ValueError, KeyError, TypeError, AttributeError):
                    d = json.loads(line.decode("utf-8", "replace"))
                    if any(i["k"] == "me" for i in chat_items(d)):
                        at = datetime.datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()
                        h = str(int(at // 3600))
                        rec["h"][h] = rec["h"].get(h, 0) + 1


def ci_look(repo):
    """The CI results of the last two weeks, and how the newest commit did."""
    since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - STAT_DAYS * 86400))
    runs = gh_json(["api", "repos/%s/actions/runs?per_page=100&created=%%3E%%3D%s" % (repo, since)], timeout=40)["workflow_runs"]
    bad, rows = ("failure", "timed_out", "startup_failure"), []
    for x in runs:
        at = datetime.datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")).timestamp()
        if x.get("conclusion") == "success" or x.get("conclusion") in bad:
            rows.append([int(at), x["conclusion"] == "success"])
    last = [x for x in runs if x.get("head_sha") == runs[0].get("head_sha")] if runs else []
    fail = [x for x in last if x.get("conclusion") in bad]
    state = "bad" if fail else "run" if any(x.get("status") != "completed" for x in last) else "ok" if any(x.get("conclusion") == "success" for x in last) else ""
    top = (fail or last or [{}])[0]
    return {"at": int(time.time()), "state": state, "title": str(top.get("display_title") or top.get("name") or "")[:120], "rows": rows,
            "when": int(datetime.datetime.fromisoformat(top["created_at"].replace("Z", "+00:00")).timestamp()) if top.get("created_at") else 0}


def stats_update():
    """Work per hour, from Claude's own records, git and GitHub. The panel does this once a minute, in the background."""
    with locked("stats", wait=False) as got:
        if not got:
            return
        st, now, names = read_json(STATS, {}), time.time(), projects()
        old, files, last, commits, ci = st.get("files", {}), {}, {}, [], st.get("ci", {})
        oldest = now - STAT_DAYS * 86400
        for n in names:
            for f in transcripts(n):
                with contextlib.suppress(OSError):
                    x = f.stat()
                    last[n] = max(last.get(n, 0), int(x.st_mtime))
                    if x.st_mtime < oldest:
                        continue
                    rec = old.get(str(f)) or {"off": 0, "h": {}}
                    if x.st_size < rec["off"]:
                        rec = {"off": 0, "h": {}}
                    if x.st_size > rec["off"]:
                        count_messages(f, rec)
                    rec["h"] = {h: c for h, c in rec["h"].items() if int(h) * 3600 > oldest}
                    files[str(f)] = rec
            if (ROOT / n / ".git").exists():
                rc, out = git(ROOT / n, "log", "--branches", "--no-merges", "--since=%d.days" % STAT_DAYS, "--max-count=1500", "--pretty=format:%ct%x1f%s")
                rows = [l.split("\x1f", 1) for l in out.splitlines() if "\x1f" in l] if rc == 0 else []
                commits += [[int(a), n, b[:140]] for a, b in rows]
                last[n] = max([last.get(n, 0)] + [int(a) for a, _ in rows])
            repo = git_info(n, ttl=60)["repo"]
            if repo and (ROOT / n / ".github" / "workflows").is_dir() and shutil.which("gh") and not cfg(n)["hidden"]:
                if now - ci.get(n, {}).get("at", 0) > (90 if ci.get(n, {}).get("state") == "run" else 600):
                    try:
                        ci[n] = ci_look(repo)
                    except (Err, KeyError, ValueError, IndexError):
                        ci[n] = dict(ci.get(n, {"state": "", "title": "", "rows": [], "when": 0}), at=int(now))
        commits.sort(reverse=True)
        write_json(STATS, {"at": int(now), "files": files, "last": last, "commits": commits[:4000], "ci": {n: c for n, c in ci.items() if n in names}})


def usage_all():
    """How much of each subscription is used, as Claude Code itself last reported it."""
    res = []
    for label in ["default"] + accounts():
        x = read_json(WS_HOME / "usage" / (label + ".json"), {}).get("rate_limits")
        row = {"label": label}
        for k, name in (("five", "five_hour"), ("week", "seven_day")):
            w = x.get(name) if isinstance(x, dict) else None
            if isinstance(w, dict) and isinstance(w.get("used_percentage"), (int, float)):
                over = (w.get("resets_at") or 0) < time.time()  # that window has ended since
                row[k] = {"pct": 0 if over else round(w["used_percentage"], 1), "reset": 0 if over else int(w["resets_at"])}
        res.append(row)
    return res


def events_read(n):
    res = []
    with contextlib.suppress(OSError):
        for l in EVENTS.read_text(encoding="utf-8", errors="replace").splitlines()[-n:]:
            with contextlib.suppress(ValueError):
                res.append(json.loads(l))
    return res[::-1]


def api_stats(q):
    st, now, off = read_json(STATS, {}), time.time(), max(-14 * 60, min(as_int(q.get("tz")), 14 * 60)) * 60
    today = int((now + off) // 86400)
    days = [{"d": time.strftime("%Y-%m-%d", time.gmtime((today - i) * 86400)), "msgs": 0, "commits": 0, "ok": 0, "fail": 0} for i in range(13, -1, -1)]

    def add(at, k, n=1):
        i = int((at + off) // 86400) - today + 13
        if 0 <= i < 14:
            days[i][k] += n
    for rec in st.get("files", {}).values():
        for h, c in rec["h"].items():
            add(int(h) * 3600, "msgs", c)
    for at, _, _ in st.get("commits", []):
        add(at, "commits")
    feed = [{"at": e["at"], "k": e.get("k", ""), "t": e["t"], "en": e.get("en") or e["t"], "p": e.get("p", "")} for e in events_read(30)]
    feed += [{"at": a, "k": "commit", "t": t, "en": t, "p": n} for a, n, t in st.get("commits", [])[:20]]
    for n, c in st.get("ci", {}).items():
        for at, ok in c["rows"]:
            add(at, "ok" if ok else "fail")
        if c.get("state") in ("ok", "bad") and c.get("when"):
            word = ("CI passed: %s", "الـ CI نجح: %s") if c["state"] == "ok" else ("CI failed: %s", "الـ CI فشل: %s")
            feed.append({"at": c["when"], "k": "ci", "en": word[0] % c["title"], "t": word[1] % c["title"], "p": n})
    feed.sort(key=lambda e: -e["at"])
    return {"days": days, "usage": usage_all(), "last": st.get("last", {}), "ci": {n: c["state"] for n, c in st.get("ci", {}).items() if c["state"]}, "feed": feed[:14]}


# ----------------------------------------------------------------- servers

SSH_DIR = HOME / ".ssh"
WS_HOSTS = SSH_DIR / "ws_hosts"
SSH_OPTS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2"]
PROBE = ("cat /proc/loadavg; echo @@; nproc; echo @@; head -3 /proc/meminfo; echo @@; df -Pk / | tail -1; echo @@; "
         "cat /proc/uptime; echo @@; (systemctl --failed --no-legend --plain 2>/dev/null | head -8); echo @@; "
         "(docker ps -a --format '{{.Names}}|{{.Status}}' 2>/dev/null | head -30)")


SSH_ERRORS = (
    ("permission denied", "The server refused your key. Put your key on it first.", "السيرفر رفض المفتاح. انسخ مفتاحك عليه أول."),
    ("host key verification failed|no matching host key|identification has changed", "The server's fingerprint is new or has changed. Open its terminal and check it.",
     "بصمة السيرفر مش معروفة أو تغيّرت. افتح طرفيته وتأكد منها."),
    ("timed out|no route", "The server does not answer.", "السيرفر ما عم يرد."),
    ("refused", "The server is up, but its SSH port is closed.", "السيرفر شغّال بس بورت SSH مسكّر."),
    ("could not resolve", "That address does not exist.", "العنوان مش معروف."))


def ssh_hosts(path):
    """Aliases in an ssh config file: [{"alias", "host", "user", "port"}]."""
    res, cur = [], []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return res
    for line in text.splitlines():
        m = re.match(r"^\s*([A-Za-z]+)(?:\s+|\s*=\s*)(.+?)\s*$", line)
        if not m or line.lstrip().startswith("#"):
            continue
        k, v = m.group(1).lower(), m.group(2).strip('"')
        if k in ("host", "match"):
            cur = [{"alias": a, "host": "", "user": "", "port": ""} for a in v.split() if k == "host" and ALIAS_RE.match(a)]
            res += cur
        elif k in ("hostname", "user", "port"):
            for h in cur:
                f = "host" if k == "hostname" else k
                h[f] = h[f] or v
    return res


def servers():
    meta = load_state().get("servers", {})
    ours = ssh_hosts(WS_HOSTS)
    seen, res = set(), []
    for h, mine in [(h, True) for h in ours] + [(h, False) for h in ssh_hosts(SSH_DIR / "config")]:
        if h["alias"] in seen:
            continue
        seen.add(h["alias"])
        m = meta.get(h["alias"], {})
        res.append(dict(h, mine=mine, note=m.get("note", ""), watch=bool(m.get("watch"))))
    return res


def need_server(alias):
    for s in servers():
        if s["alias"] == alias:
            return s
    raise Err("No server named '%s'" % alias, "ما في سيرفر اسمه %s" % alias)


def server_save(d):
    alias, host = str(d.get("alias") or "").strip(), str(d.get("host") or "").strip()
    user, port = str(d.get("user") or "").strip(), str(d.get("port") or "22").strip()
    note = " ".join(str(d.get("note") or "").split())[:300]
    known = {s["alias"]: s for s in servers()}
    if alias in known and not known[alias]["mine"]:
        with edit_state() as s:  # from the person's own ~/.ssh/config: only our note changes
            s.setdefault("servers", {}).setdefault(alias, {})["note"] = note
    else:
        if not ALIAS_RE.match(alias):
            raise Err("Bad server name", "اسم السيرفر بالإنجليزي وبدون مسافات، مثل prod-1")
        if not HOST_RE.match(host):
            raise Err("Bad address", "العنوان لازم يكون IP أو دومين")
        if user and not USER_RE.match(user):
            raise Err("Bad user name", "اسم المستخدم مش مزبوط")
        if not port.isdigit() or not 1 <= int(port) <= 65535:
            raise Err("Bad port", "رقم البورت مش مزبوط")
        rows = [h for h in ssh_hosts(WS_HOSTS) if h["alias"] != alias]
        rows.append({"alias": alias, "host": host, "user": user, "port": port})
        write_hosts(rows)
        with edit_state() as s:
            s.setdefault("servers", {}).setdefault(alias, {})["note"] = note
    for n in projects():
        if alias in cfg(n)["servers"]:
            write_brief(n)


def write_hosts(rows):
    SSH_DIR.mkdir(mode=0o700, exist_ok=True)
    text = ["# Written by ws. Add and remove these servers from the panel."]
    for h in rows:
        text += ["", "Host %s" % h["alias"], "  HostName %s" % h["host"]]
        text += ["  User %s" % h["user"]] if h["user"] else []
        text += ["  Port %s" % h["port"]] if h["port"] not in ("", "22") else []
    write_private(WS_HOSTS, "\n".join(text) + "\n")
    conf = SSH_DIR / "config"
    old = conf.read_text(encoding="utf-8") if conf.exists() else ""
    if not re.search(r"^\s*Include\s+.*ws_hosts", old, re.M):  # must come before the first Host block
        target = conf.resolve() if conf.is_symlink() else conf
        write_private(target, "Include ws_hosts\n" + ("\n" + old if old else ""))


def server_rm(alias):
    s = need_server(alias)
    if not s["mine"]:
        raise Err("That one is in your own ~/.ssh/config. Remove it there.", "هاد من ملف ‎~/.ssh/config تبعك، احذفه من هناك.")
    write_hosts([h for h in ssh_hosts(WS_HOSTS) if h["alias"] != alias])
    with edit_state() as st:
        st.get("servers", {}).pop(alias, None)
    for n in projects():
        c = cfg(n)
        if alias in c["servers"]:
            set_cfg(n, servers=[a for a in c["servers"] if a != alias])
            write_brief(n)


def server_probe(alias, trust_new=False):
    """A read-only look at a server: load, memory, disk, failed services, containers."""
    need_server(alias)
    key = "accept-new" if trust_new else "yes"
    t0 = time.time()
    rc, out = sh(["ssh"] + SSH_OPTS + ["-o", "StrictHostKeyChecking=%s" % key, alias, PROBE], timeout=30)
    r = {"at": int(time.time()), "ms": int((time.time() - t0) * 1000), "ok": False, "error": "", "error_en": ""}
    parts = [p.strip() for p in out.split("@@")]
    if len(parts) < 7:
        low = out.lower()
        for pat, en, ar in SSH_ERRORS:
            if re.search(pat, low):
                r.update(error=ar, error_en=en)
                break
        else:
            r["error"] = r["error_en"] = " ".join(out.split())[-200:] or "ssh: %d" % rc
        return r
    with contextlib.suppress(ValueError, IndexError):
        mem = {l.split(":")[0]: int(l.split()[1]) for l in parts[2].splitlines()}
        disk = parts[3].splitlines()[-1].split()
        r.update(ok=True, load=float(parts[0].splitlines()[-1].split()[0]), cpus=int(parts[1]),
                 mem=round(100 - 100.0 * mem.get("MemAvailable", mem.get("MemFree", 0)) / max(1, mem["MemTotal"])),
                 disk=int(disk[4].rstrip("%")), up=int(float(parts[4].split()[0])),
                 failed=[l.split()[0] for l in parts[5].splitlines() if l.strip()],
                 docker=[dict(zip(("n", "s"), l.split("|", 1))) for l in parts[6].splitlines() if "|" in l])
    if not r["ok"]:
        r.update(ok=True, error="دخلت، بس النظام هناك مش Linux عادي.", error_en="Signed in, but that system is not a usual Linux.")
    return r


def ssh_key(create=False):
    """The public key other servers should trust."""
    for n in ("id_ed25519", "id_ecdsa", "id_rsa"):
        with contextlib.suppress(OSError):
            return (SSH_DIR / (n + ".pub")).read_text(encoding="utf-8").strip()
    if not create:
        return ""
    SSH_DIR.mkdir(mode=0o700, exist_ok=True)
    rc, out = sh(["ssh-keygen", "-t", "ed25519", "-N", "", "-C", "ws@%s" % socket.gethostname(), "-f", str(SSH_DIR / "id_ed25519")])
    if rc != 0:
        raise Err("ssh-keygen failed: %s" % out.strip(), "ما قدرت أنشئ المفتاح: %s" % out.strip())
    return ssh_key()


# ------------------------------------------------------------------ runners

def runner_dir(name):
    return WS_HOME / "runners" / name


def runner_configured(name):
    return (runner_dir(name) / ".runner").is_file()


def runner_state(name, wm):
    if not runner_configured(name):
        return ""
    w = wm.get(sess(name), {}).get("runner")
    if not w:
        return "down"
    tail = capture(w["pane"], hist=40)
    return "busy" if tail.rfind("Running job") > tail.rfind("completed with result") else "on"


def runner_add(name, labels="", allow_public=False, out=print):
    """Register a GitHub Actions self-hosted runner for the project's repo and run it
    in the project's tmux session."""
    need_project(name)
    if os.geteuid() == 0:
        raise Err("GitHub's runner refuses to run as root. Use ws from a normal user account.",
                  "الـ runner تبع GitHub ما بيشتغل بحساب root. لازم ws يشتغل من مستخدم عادي.")
    if runner_configured(name):
        raise Err("This project already has a runner.", "المشروع إله runner من قبل.")
    if labels and not re.match(r"^[A-Za-z0-9_.,-]{1,100}$", labels):
        raise Err("Labels are comma-separated words, e.g. deploy,docker")
    repo = gh_json(["repo", "view", "--json", "nameWithOwner,isPrivate,viewerPermission"], cwd=ROOT / name)
    slug = repo["nameWithOwner"]
    if not repo.get("isPrivate") and not allow_public:
        raise Err("%s is public. Anyone who opens a pull request could run code on this server, "
                  "so GitHub recommends self-hosted runners for private repos only." % slug,
                  "الريبو %s عام. أي حدا بيفتح pull request ممكن يشغّل كود على سيرفرك، "
                  "عشان هيك GitHub بينصح بالـ runner للريبوهات الخاصة بس." % slug)
    if repo.get("viewerPermission") != "ADMIN":
        raise Err("Adding a runner needs admin access to %s" % slug, "لازم تكون admin على %s عشان تضيف runner" % slug)
    arch = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64", "arm64": "arm64", "armv7l": "arm"}.get(platform.machine())
    if not arch:
        raise Err("No runner build for this CPU (%s)" % platform.machine())
    rel = gh_json(["api", "repos/actions/runner/releases/latest"])
    ver = rel["tag_name"].lstrip("v")
    asset = "actions-runner-linux-%s-%s.tar.gz" % (arch, ver)
    want = ""
    for a in rel.get("assets", []):
        if a.get("name") == asset and str(a.get("digest") or "").startswith("sha256:"):
            want = a["digest"][7:]
    if not want:
        m = re.search(re.escape(asset) + r".{0,200}?\b([0-9a-f]{64})\b", rel.get("body") or "", re.S)
        want = m.group(1) if m else ""
    if not want:
        raise Err("GitHub published no checksum for %s, so it was not installed" % asset,
                  "ما لقيت بصمة تحقق لملف الـ runner على GitHub، فما نزّلته.")
    rdir = runner_dir(name)
    rdir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="ws-runner-"))
    try:
        out(T("Downloading GitHub Actions runner %s (%s) ..." % (ver, arch), "عم أنزّل الـ runner الرسمي %s" % ver))
        rc = stream(["gh", "release", "download", rel["tag_name"], "-R", "actions/runner",
                     "-p", asset, "-D", str(tmp)], out, timeout=1200)
        tarball = tmp / asset
        if rc != 0 or not tarball.is_file():
            raise Err("Download failed", "التنزيل ما زبط")
        h = hashlib.sha256()
        with open(str(tarball), "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() != want:
            raise Err("Checksum mismatch for %s - not installing it" % asset, "بصمة الملف مش مطابقة، ما نزّلته.")
        out(T("Checksum verified.", "البصمة مطابقة."))
        if stream(["tar", "-xzf", str(tarball), "-C", str(rdir)], out, timeout=600) != 0:
            raise Err("Could not unpack the runner", "ما قدرت أفك الملف")
    except Err:
        shutil.rmtree(str(rdir), ignore_errors=True)
        raise
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)
    token = gh_json(["api", "-X", "POST", "repos/%s/actions/runners/registration-token" % slug])["token"]
    all_labels = ",".join(x for x in ["ws", name] + labels.split(",") if x)
    out(T("Registering the runner with %s ..." % slug, "عم أسجّله على %s" % slug))
    rc = stream(["./config.sh", "--unattended", "--url", "https://github.com/%s" % slug, "--token", token,
                 "--name", ("%s-%s" % (socket.gethostname(), name))[:60], "--labels", all_labels,
                 "--work", "_work", "--replace"], out, cwd=rdir, timeout=300)
    if rc != 0 or not runner_configured(name):
        raise Err("The runner did not register. If it listed missing libraries, run: "
                  "sudo %s/bin/installdependencies.sh" % rdir,
                  "الـ runner ما تسجّل. إذا كتب فوق إنه ناقص مكتبات، شغّل على السيرفر: sudo %s/bin/installdependencies.sh" % rdir)
    proj_up(name)
    event(T("Added a GitHub Actions runner", "انضاف runner لـ GitHub Actions"), name)
    out(T("Runner is listening. Use it in a workflow with:  runs-on: [self-hosted, %s]" % name,
          "الـ runner جاهز. بالـ workflow استخدم: runs-on: [self-hosted, %s]" % name))


def runner_rm(name, out=print):
    need_project(name)
    rdir = runner_dir(name)
    if not rdir.is_dir():
        raise Err("This project has no runner", "المشروع ما إله runner")
    w = win_map().get(sess(name), {}).get("runner")
    if w:
        tmux("kill-window", "-t", w["wid"])
        time.sleep(1)
    if runner_configured(name):
        try:
            slug = gh_json(["repo", "view", "--json", "nameWithOwner"], cwd=ROOT / name)["nameWithOwner"]
            token = gh_json(["api", "-X", "POST", "repos/%s/actions/runners/remove-token" % slug])["token"]
            stream(["./config.sh", "remove", "--token", token], out, cwd=rdir, timeout=120)
        except Err as e:
            out(T("Could not unregister on GitHub (%s). Remove it under the repo's Settings > Actions > Runners." % e,
                  "ما قدرت أشيله من GitHub. احذفه من إعدادات الريبو: Settings > Actions > Runners."))
    shutil.rmtree(str(rdir), ignore_errors=True)
    event(T("Removed the runner", "انشال الـ runner"), name)
    out(T("Runner removed.", "انشال الـ runner."))


# --------------------------------------------------- supervisor (`ws _run`)

HOOK = """#!/bin/sh
# Written by ws. Claude Code runs this when a conversation starts, so ws can bring the same one back.
[ -n "$WS_RUN" ] && cat > "$WS_RUN.tmp" && mv -f "$WS_RUN.tmp" "$WS_RUN"
[ -n "$WS_BRIEF" ] && [ -f "$WS_BRIEF" ] && cat "$WS_BRIEF"
exit 0
"""


LINE = """#!/bin/sh
# Written by ws. Claude Code sends its status here after every answer, with how much of the subscription is used.
x=$(cat)
case "$x" in *'"rate_limits"'*) [ -n "$WS_USAGE" ] && printf '%s' "$x" > "$WS_USAGE.$$" && mv -f "$WS_USAGE.$$" "$WS_USAGE" ;; esac
[ -n "$WS_LINE" ] && printf '%s' "$x" | sh -c "$WS_LINE"
exit 0
"""


def own_line(name, label):
    """The status line the person set up for themselves, if any. It keeps working."""
    base = HOME / ".claude" if label == "default" else acct_dir(label)
    for f in (ROOT / name / ".claude" / "settings.local.json", ROOT / name / ".claude" / "settings.json", base / "settings.json"):
        x = read_json(f, {}).get("statusLine")
        if isinstance(x, dict) and x.get("command"):
            return str(x["command"])
    return ""


def claude_settings(name, c):
    """Settings file for the project's Claude: remember the conversation, report usage, and ask before remote commands."""
    RUN.mkdir(mode=0o700, parents=True, exist_ok=True)
    hook = WS_HOME / "hook.sh"
    write_private(hook, HOOK, 0o700)
    line = WS_HOME / "line.sh"
    write_private(line, LINE, 0o700)
    s = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": shlex.quote(str(hook)), "timeout": 10}]}]},
         "statusLine": {"type": "command", "command": shlex.quote(str(line))}}
    if c["ssh_ask"]:
        ask = [x + " *" for x in ("ssh", "scp", "sftp", "rsync", "sshpass")]
        if live_services():
            ask += LIVE_ASK
        s["permissions"] = {"ask": ["Bash(%s)" % x for x in ask]}
    if c["live"]:  # a linked folder that is live: every change to a file is shown first, even in automatic mode
        s.setdefault("permissions", {}).setdefault("ask", []).extend(["Edit", "Write", "NotebookEdit"])
    if linked(name):
        s.setdefault("permissions", {})["additionalDirectories"] = [str(uploads_dir(name))]
    f = RUN / ("%s.settings.json" % name)
    write_json(f, s)
    return f


def run_plan(kind, name, window, fresh):
    """What to execute inside a tmux window: (argv, cwd, env, note, resuming)."""
    if kind == "runner":
        return ["./run.sh"], runner_dir(name), dict(os.environ), "runner", False
    if kind == "web":
        return [sys.executable or "python3", str(SELF), "web"], HOME, dict(os.environ), "web panel", False
    if kind == "chrome":
        return chrome_plan(), HOME, dict(os.environ), "Chrome", False
    need_project(name)
    c = cfg(name)
    extra = shlex.split(os.environ.get("WS_CLAUDE_ARGS") or "") + shlex.split(c["args"])
    label = c["account"] if c["account"] == "default" or acct_dir(c["account"]).is_dir() else "default"
    if label != "default":
        acct_link(label)
    write_brief(name)
    env = acct_env(label)
    env["WS_RUN"], env["WS_BRIEF"] = str(run_file(name, window)), str(brief_file(name)) if linked(name) else ""
    (WS_HOME / "usage").mkdir(mode=0o700, exist_ok=True)
    env["WS_USAGE"], env["WS_LINE"] = str(WS_HOME / "usage" / (label + ".json")), own_line(name, label)
    # The classic screen keeps the conversation in tmux's scrollback, where the panel can show it.
    env.setdefault("CLAUDE_CODE_DISABLE_ALTERNATE_SCREEN", "1")
    title = (c["title"] or name) + ("" if window == "claude" else " (%s)" % window.split("-")[-1])
    argv, resuming = [claude_bin()], False
    if c["mode"] == "server" and window == "claude" and not acct_token(label):
        argv += ["remote-control", "--name", title]
        if "--spawn" not in extra:
            argv += ["--spawn", "same-dir"]
    else:
        if not acct_token(label):
            argv += ["--remote-control", title]
        last = read_json(run_file(name, window), {})
        if not fresh and re.match(r"^[0-9a-f-]{36}$", str(last.get("session_id") or "")) \
                and os.path.isfile(str(last.get("transcript_path") or "")):
            argv += ["--resume", last["session_id"]]
            resuming = True
    if c["perm"] and "--permission-mode" not in extra:
        argv += ["--permission-mode", c["perm"]]
    if c["chrome"] and shutil.which("npx"):
        f = RUN / "chrome.mcp.json"
        write_json(f, {"mcpServers": {"chrome": {"command": sys.executable or "python3", "args": [str(SELF), "_mcp"]}}})
        argv += ["--mcp-config", str(f)]
    argv += ["--settings", str(claude_settings(name, c))] + extra
    return argv, ROOT / name, env, "Claude (account: %s)" % label, resuming


SUPERVISOR = r"""
# Keeps one program alive in a tmux window, restarting it with a growing pause. It is a small process
# of its own because one of these stays in memory for every open project.
import os, signal, sys, time
kind, name, me = sys.argv[1], sys.argv[2], sys.argv[3:]
hit = [0.0]
signal.signal(signal.SIGINT, lambda *_: hit.__setitem__(0, time.time()))
delays, fails, fresh = [5, 15, 30, 60, 120, 300], 0, False
while True:
    t0, (r, w) = time.time(), os.pipe()
    pid = os.fork()
    if pid == 0:
        os.set_inheritable(w, True)
        os.execv(me[0], me + [str(w), "fresh" if fresh else ""])
    os.close(w)
    st = os.waitpid(pid, 0)[1]
    rc = -(st & 127) if st & 127 else st >> 8
    os.set_blocking(r, False)
    try:
        resumed = os.read(r, 1) == b"r"
    except BlockingIOError:
        resumed = False
    os.close(r)
    ran = time.time() - t0
    fresh = resumed and rc != 0 and ran < 20  # that conversation would not open: start a new one
    fails = 0 if ran >= 60 else fails + 1
    pause = 1 if fresh else 5 if fails == 0 else delays[min(fails - 1, len(delays) - 1)]
    print("\n[ws] %s exited (code %s) - restarting in %ds. Press Ctrl-C now to stop." % (kind, rc, pause), flush=True)
    mark = time.time()
    while time.time() - mark < pause:
        time.sleep(0.2)
        if hit[0] > mark:
            print("[ws] stopped. Start it again with: ws up %s" % name, flush=True)
            sys.exit(0)
"""


def cmd_run(kind, name="", window="claude"):
    """What a tmux window runs: a sign-in, or a program that has to stay up."""
    if kind in ("login", "ghlogin"):
        return run_login(name) if kind == "login" else run_gh_login()
    py = sys.executable or shutil.which("python3")
    os.execv(py, [py, "-I", "-S", "-c", SUPERVISOR, kind, name, py, str(SELF), "_exec", kind, name, window])


def cmd_exec(kind, name, window, fd, fresh=""):
    """Turn into the program that a window should run; the supervisor waits for it."""
    if kind != "web":
        step_back()
    try:
        argv, cwd, env, note, resuming = run_plan(kind, name, window, bool(fresh))
        if resuming:
            os.write(int(fd), b"r")
        os.close(int(fd))
        print("[ws] starting %s" % note, flush=True)
        for sig in (signal.SIGINT, signal.SIGPIPE, signal.SIGXFSZ):  # Python changes these; programs expect the defaults
            signal.signal(sig, signal.SIG_DFL)
        os.chdir(str(cwd))
        os.execvpe(argv[0], argv, env)
    except (Err, OSError) as e:
        print("[ws] could not start: %s" % e, flush=True)
        return 1


def wait_enter():
    try:
        input("[ws] Press Enter to close this terminal.")
    except (EOFError, KeyboardInterrupt):
        pass
    return 0


def run_login(label):
    """Sign an account in, inside a terminal the panel can show."""
    try:
        if label != "default":
            acct_add(label)
        print("[ws] Signing in account '%s'. Open the link, approve, then paste the code here.\n" % label, flush=True)
        subprocess.call([claude_bin(), "auth", "login"], env=acct_env(label))
        st = acct_status(label)
        print("\n[ws] %s" % ("Signed in%s." % (" as " + st["email"] if st["email"] else "") if st["ok"]
                             else "Not signed in yet. Close this and try again."), flush=True)
    except Err as e:
        print("[ws] %s" % e, flush=True)
    return wait_enter()


def git_identity(out=print):
    """Commits need a name and an email. If none are set, use GitHub's private no-reply address."""
    if sh(["git", "config", "--global", "user.email"])[0] == 0:
        return
    with contextlib.suppress(Err, KeyError):
        u = gh_json(["api", "user"])
        mail = "%s+%s@users.noreply.github.com" % (u["id"], u["login"])
        sh(["git", "config", "--global", "user.name", u.get("name") or u["login"]])
        sh(["git", "config", "--global", "user.email", mail])
        out("[ws] Commits from this server will be signed as %s <%s>" % (u.get("name") or u["login"], mail))


def run_gh_login():
    print("[ws] Connecting GitHub. Copy the code below, open the link, and enter the code there.\n", flush=True)
    cmd = ["gh", "auth", "login", "--hostname", "github.com", "--web", "--scopes", "repo,workflow"]
    if "--git-protocol" in sh(["gh", "auth", "login", "--help"])[1]:  # missing in Ubuntu 22.04's gh, which uses https anyway
        cmd += ["--git-protocol", "https"]
    rc = subprocess.call(cmd, stdin=subprocess.DEVNULL)  # nothing to type: it shows the code and waits for the approval
    if rc == 0:
        sh(["gh", "auth", "setup-git"])
        git_identity()
        print("\n[ws] GitHub is connected.", flush=True)
    else:
        print("\n[ws] Not connected yet. Close this and try again.", flush=True)
    return wait_enter()


# ------------------------------------------------------------------ monitor

def sys_info():
    s = {"host": socket.gethostname(), "cpus": os.cpu_count() or 1, "load": 0.0,
         "mem_total": 0, "mem_free": 0, "disk_total": 0, "disk_free": 0, "up": 0}
    with contextlib.suppress(OSError):
        s["load"] = round(os.getloadavg()[0], 2)
    with contextlib.suppress(OSError, ValueError, IndexError):
        with open("/proc/meminfo") as f:
            mem = {l.split(":")[0]: int(l.split()[1]) * 1024 for l in f if ":" in l}
        s["mem_total"], s["mem_free"] = mem.get("MemTotal", 0), mem.get("MemAvailable", 0)
    with contextlib.suppress(OSError):
        d = shutil.disk_usage(str(ROOT if ROOT.is_dir() else HOME))
        s["disk_total"], s["disk_free"] = d.total, d.free
    with contextlib.suppress(OSError, ValueError):
        with open("/proc/uptime") as f:
            s["up"] = int(float(f.read().split()[0]))
    return s


def pct(free, total):
    return round(100 - 100.0 * free / total) if total else 0


def proc_mem():
    """{pid: resident bytes of it and all its children}"""
    page, rss, kids = os.sysconf("SC_PAGE_SIZE"), {}, {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            with contextlib.suppress(OSError, ValueError, IndexError):
                with open("/proc/%s/stat" % d) as f:
                    b = f.read().rpartition(")")[2].split()
                rss[int(d)] = int(b[21]) * page
                kids.setdefault(int(b[1]), []).append(int(d))

    def total(pid, depth=0):
        return rss.get(pid, 0) + (sum(total(k, depth + 1) for k in kids.get(pid, [])) if depth < 40 else 0)
    return total


SITE_ERRORS = ((r"refused", "connection refused", "السيرفر رافض الاتصال"), (r"timed out", "no answer", "ما عم يرد"),
               (r"name or service|resolution|getaddrinfo", "the domain does not exist", "الدومين مش معروف"),
               (r"certificate|ssl", "a problem with the certificate", "في مشكلة بشهادة الأمان"),
               (r"unreachable|no route", "the server is not reachable", "السيرفر مش موصول"), (r"reset|disconnected", "the connection dropped", "الاتصال انقطع"))


def check_site(url):
    """Is a site up? Anything below a 500 counts as up."""
    t0, why, en, code = time.time(), "", "", 0
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ws-monitor"})
        with urllib.request.urlopen(req, timeout=12) as r:
            r.read(2048)
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    except (OSError, ValueError, http.client.HTTPException) as e:
        why = en = str(getattr(e, "reason", "") or e) or type(e).__name__
        for pat, x, ar in SITE_ERRORS:
            if re.search(pat, why, re.I):
                why, en = ar, x
                break
    return {"ok": 0 < code < 500, "code": code, "ms": int((time.time() - t0) * 1000), "why": why[:160], "why_en": en[:160]}


def cert_days(url):
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https":
        return None
    try:
        with socket.create_connection((u.hostname, u.port or 443), timeout=8) as s:
            with ssl.create_default_context().wrap_socket(s, server_hostname=u.hostname) as t:
                return round((ssl.cert_time_to_seconds(t.getpeercert()["notAfter"]) - time.time()) / 86400)
    except (OSError, ValueError, KeyError):
        return None


def tg_call(token, method, **params):
    data = urllib.parse.urlencode(params).encode()
    try:
        with urllib.request.urlopen("%s/bot%s/%s" % (TG_API, token, method), data=data, timeout=15) as r:
            return json.loads(r.read()).get("result")
    except urllib.error.HTTPError as e:
        raise Err("Telegram refused the request (%s)" % e.code,
                  "التوكن مش مزبوط" if e.code in (401, 404) else "تيليجرام رفض الطلب (%s)" % e.code)
    except (OSError, ValueError):
        raise Err("Could not reach Telegram", "ما قدرت أوصل لتيليجرام")


def tg_setup(token):
    token = (token or "").strip()
    if not re.match(r"^\d{5,15}:[A-Za-z0-9_-]{30,60}$", token):
        raise Err("That is not a Telegram bot token", "هاد مش توكن بوت. خذه من BotFather بعد ‎/newbot")
    bot = tg_call(token, "getMe")
    chats = [m["message"]["chat"] for m in tg_call(token, "getUpdates") or []
             if m.get("message", {}).get("chat", {}).get("type") == "private"]
    if not chats:
        raise Err("Send any message to @%s in Telegram, then try again" % bot.get("username"),
                  "ابعث أي رسالة للبوت ‎@%s بتيليجرام، وارجع اضغط «اربط»" % bot.get("username"))
    old = alert_plan()
    if old.token and (old.token, old.chat) != (token, chats[-1]["id"]):  # the chat that is left hears of it
        way_alert(old, "telegram")
    write_json(home_dir() / "telegram.json", {"token": token, "chat": chats[-1]["id"], "bot": bot.get("username"),
                                             "to": chats[-1].get("first_name") or ""})
    notify(T("Connected. Alerts will arrive here.", "تم الربط. التنبيهات رح توصلك هون."))


def saved_ar():
    """Alerts go out in the language the panel was last used in."""
    return load_state().get("lang") == "ar"


def alert_hook():
    """The owner's own command for alerts, when it can be run."""
    hook = WS_HOME / "notify"
    return hook if hook.is_file() and os.access(str(hook), os.X_OK) else None


def can_alert():
    return bool(alert_hook() or read_json(WS_HOME / "telegram.json", {}).get("token"))


def notify(text):
    text = text.ar if saved_ar() and isinstance(text, T) else str(text)
    sent = False
    hook = alert_hook()
    if hook:
        sent = sh([str(hook), text], timeout=30)[0] == 0
    tg = read_json(WS_HOME / "telegram.json", {})
    if tg.get("token"):
        with contextlib.suppress(Err):
            tg_call(tg["token"], "sendMessage", chat_id=tg["chat"], text=text)
            sent = True
    return sent


# `notify` runs the program first and reads telegram.json after it: whoever just got in could remove the file meanwhile.
# An alert about the way in is therefore sent with what was read beforehand, to both channels at the same moment.
Plan = namedtuple("Plan", "ar program token chat")
Sending = namedtuple("Sending", "telegram program")  # the thread of each channel, or None


def alert_plan():
    tg = read_json(WS_HOME / "telegram.json", {})
    return Plan(saved_ar(), alert_hook(), tg.get("token"), tg.get("chat"))


def in_thread(fn, *args):
    thread = threading.Thread(target=fn, args=args)
    thread.start()
    return thread


def send_telegram(token, chat, text):
    with contextlib.suppress(Exception):  # nothing is printed from this thread, and the log line is the trace
        tg_call(token, "sendMessage", chat_id=chat, text=text)


def run_program(program, text):
    with contextlib.suppress(OSError):
        sh([str(program), text], timeout=30)


def alert_send(plan, text):
    """Start the sends and return at once. A command has to wait for them: see `wait_sent`."""
    text = text.ar if plan.ar and isinstance(text, T) else str(text)
    return Sending(in_thread(send_telegram, plan.token, plan.chat, text) if plan.token else None,
                   in_thread(run_program, plan.program, text) if plan.program else None)


def wait_sent(sending):
    for thread in filter(None, sending):
        thread.join()


WAY_CHANGES = {
    "passkey.add": T("Face ID or fingerprint added.", "انضافت بصمة أو Face ID."),
    "passkey.rm": T("Face ID or fingerprint removed.", "انشالت بصمة أو Face ID."),
    "totp.on": T("the code from an app was turned on.", "اشتغل كود من تطبيق."),
    "totp.off": T("the code from an app was turned off.", "انطفى كود من تطبيق."),
    "password": T("the password was changed.", "تغيّرت كلمة السر."),
    "telegram": T("Telegram was disconnected.", "انفك ربط تيليجرام."),
    "reset": T("everything was reset over SSH. Only the new password opens it now.",
               "انمسح كل إشي من SSH. هلأ بتفتح بكلمة السر الجديدة بس."),
}


def way_alert(plan, what):
    """A way in changed. `plan` is read before the change."""
    end = WAY_CHANGES[what]
    text = T("The way into your panel changed: " + end, "تغيّرت طريقة الدخول للوحتك: " + end.ar)
    event(text)
    return alert_send(plan, text)


def many_wrong_alert(count):
    text = T("Many wrong sign-ins on your panel in the last hour: %d." % count,
             "محاولات دخول غلط كثير على لوحتك بآخر ساعة: %d." % count)
    event(text, kind="warn")
    alert_send(alert_plan(), text)


def panel_ready():
    return bool(read_json(PANEL_CFG, {}).get("hash"))


def panel_up(wm=None):
    return panel_ready() and ensure_window(PANEL, "web", HOME, pane_argv("web"), wm)


RE_CRASHED = re.compile(r"^(Restarting|Dead|Exited \((?!0\)))")
RE_IDLE_UNIT = re.compile(r"^(fwupd|motd|apport|snap|ua-|esm-|apt-|man-db|unattended|e2scrub|.*wait-online)")
# How long a problem has to last before it is worth a message, in seconds.
GRACE = {"ask": 90, "retry": 60, "mem": 150}


def watch_pass():
    """Bring back what should be running, look for trouble, send alerts about what changed.
    Returns (started, problems), or None if another pass is running."""
    with locked("watch", wait=False) as got:
        if not got:
            return None
        prev, now = read_json(WATCH, {}), time.time()
        state, wm, started, probs = load_state(), win_map(), [], []

        def prob(kind, key, en, ar, p="", short=""):
            probs.append({"id": "%s:%s" % (kind, key), "kind": kind, "en": en, "ar": ar, "p": p, "key": key, "short": short})

        with contextlib.suppress(Err):
            if panel_up(wm):
                started.append(("web panel", T("Brought the panel back", "رجّعت اللوحة"), ""))
        live = [n for n in projects() if not cfg(n, state)["off"]]
        for name in live:
            try:
                new = proj_up(name, wm)
                started += [("%s (%s)" % (name, w), T("Brought back the %s window" % w, "رجّعت نافذة %s" % w), name) for w in new]
                if new and live_services():
                    time.sleep(4)  # one after another, so that each sees how much memory the last one took
            except Err as e:
                prob("retry", name, "This project does not start: %s" % e, "ما قدرت أشغّل المشروع: %s" % e.ar, name)
        if started:
            time.sleep(1.5)
            wm = win_map()
        panes = {(n, w): i["pane"] for n in live for w, i in wm.get(sess(n), {}).items() if w.startswith("claude")}
        for (name, w), text in capture_many(panes).items():
            st = read_screen(text)["state"]
            if st == "ask":
                prob("ask", name, "Claude is waiting for your answer", "Claude مستني جوابك", name)
            elif st == "retry":
                prob("retry", name, "Claude keeps stopping", "Claude عم يوقف كل ما يشتغل", name)

        s = sys_info()
        full = pct(s["disk_free"], s["disk_total"])
        if full >= 90:
            prob("disk", "disk", "The disk is %d%% full" % full, "التخزين على السيرفر وصل %d%%" % full)
        if pct(s["mem_free"], s["mem_total"]) >= 92:
            left = s["mem_free"] >> 20
            prob("mem", "mem", "Memory is almost full (%d MB left)" % left, "الذاكرة على السيرفر رح تخلص (باقي %d ميجا)" % left)

        # Sites of the projects
        up, sites = prev.get("up", {}), {n: cfg(n, state)["url"] for n in projects() if cfg(n, state)["url"]}
        with concurrent.futures.ThreadPoolExecutor(8) as ex:
            res = dict(zip(sites, ex.map(check_site, sites.values())))
            fresh = [n for n in sites if now - up.get(n, {}).get("cert_at", 0) > 6 * 3600 or up[n].get("url") != sites[n]]
            certs = dict(zip(fresh, ex.map(cert_days, [sites[n] for n in fresh])))
        new_up = {}
        for n, r in res.items():
            o = up.get(n, {}) if up.get(n, {}).get("url") == sites[n] else {}
            u = dict(r, url=sites[n], fails=0 if r["ok"] else o.get("fails", 0) + 1,
                     hist=(o.get("hist", "") + ("1" if r["ok"] else "0"))[-90:], cert=o.get("cert"), cert_at=o.get("cert_at", 0))
            if n in certs:
                u["cert"], u["cert_at"] = certs[n], now
            new_up[n] = u
            if u["fails"] >= 2:
                prob("site", n, "The site is down: %s" % ("error %d" % r["code"] if r["code"] else r["why_en"]),
                     "الموقع واقع: %s" % ("خطأ %d" % r["code"] if r["code"] else r["why"]), n)
            if u["cert"] is not None and u["cert"] < 10:
                prob("cert", n, "The site's certificate ends in %d days" % u["cert"], "شهادة الموقع بتخلص خلال %d يوم" % u["cert"], n)

        # Servers you asked to watch, every 5 minutes
        srv = prev.get("servers", {})
        for h in [h for h in servers() if h["watch"]]:
            a, o = h["alias"], srv.get(h["alias"], {})
            if now - o.get("at", 0) > 290:
                o = dict(server_probe(a), fails=o.get("fails", 0))
                o["fails"] = 0 if o["ok"] else o["fails"] + 1
                srv[a] = o
            down = [c["n"] for c in o.get("docker") or [] if RE_CRASHED.match(c["s"])] + \
                   [x[:-8] if x.endswith(".service") else x for x in o.get("failed") or [] if not RE_IDLE_UNIT.match(x)]
            if o.get("fails", 0) >= 2:
                prob("server", a, o.get("error_en") or o["error"], o["error"])
            elif o.get("disk", 0) >= 90:
                prob("server", a + ".disk", "The disk of %s is %d%% full" % (a, o["disk"]), "التخزين على %s وصل %d%%" % (a, o["disk"]))
            elif down:
                prob("server", a + ".svc", "%s stopped on %s" % (", ".join(down[:3]), a), "%s واقف على %s" % ("، ".join(down[:3]), a), short=down[0])

        # The last CI run of each project (see stats_update)
        for n, c in read_json(STATS, {}).get("ci", {}).items():
            if n in sites or (ROOT / n).is_dir():
                if c.get("state") == "bad":
                    prob("ci", n, "The last CI run failed: %s" % c["title"], "آخر فحص CI فشل: %s" % c["title"], n)

        # Claude sign-ins, once an hour
        auth, auth_at = [a for a in prev.get("auth", []) if len(a) == 3], prev.get("auth_at", 0)
        if now - auth_at > 3600 and shutil.which(claude_name()):
            auth, auth_at = [], now
            for label in sorted({cfg(n, state)["account"] for n in live}):
                if label != "default" and not acct_dir(label).is_dir():
                    continue
                st = acct_status(label)
                en, ar = ("Main", "الأساسي") if label == "default" else (label, label)
                left = days_left(st["expires"]) if st["expires"] else None
                if not st["ok"]:
                    auth.append([label, "The Claude account “%s” is signed out" % en, "حساب Claude «%s» مش مسجّل دخول" % ar])
                elif left is not None and left < 5:
                    auth.append([label, "The Claude account “%s” needs a new sign-in within %d days" % (en, max(1, left)),
                                 "تسجيل دخول حساب «%s» بيخلص خلال %d يوم" % (ar, max(1, left))])
        for a in auth:
            prob("auth", a[0], a[1], a[2])

        # Open to the internet, and the password alone gets in: a passkey does not close that door, the code from an app does
        door = read_json(PANEL_CFG, {})
        if door.get("url") and not door.get("totp"):
            prob("door", "door", "The password alone still opens your panel. Turn on the code from an app.",
                 "كلمة السر لحالها لسا بتفتح لوحتك. شغّل «كود من تطبيق».")

        for _, text, p in started:
            event(text, p, "back")
        old, cur, news, over = {x["id"]: x for x in prev.get("problems", [])}, [], [], []
        for x in {x["id"]: x for x in probs}.values():
            o = old.get(x["id"], {})
            x.update(first=o.get("first", int(now)), sent=o.get("sent", False))
            if not x["sent"] and now - x["first"] >= GRACE.get(x["kind"], 0):
                x["sent"] = True
                if x["kind"] != "door":
                    news.append(x)
                    event(T(x["en"], x["ar"]), x["p"], "claude" if x["kind"] == "ask" else "warn")
            cur.append(x)
        for o in old.values():
            if o.get("sent") and o["id"] not in {x["id"] for x in cur} and o["kind"] != "door":
                over.append(o)
                if o["kind"] != "ask":
                    event(T("Fixed: %s" % o["en"], "انحلّت: %s" % o["ar"]), o["p"], "ok")

        def line(x):
            p = x["p"] and (cfg(x["p"], state)["title"] or x["p"])
            t = x["ar"] if saved_ar() else x["en"]
            return "%s: %s" % (p, t) if p else t
        text = ["⚠️ " + line(x) for x in news] + ["✅ %s: %s" % ("رجع طبيعي" if saved_ar() else "Back to normal", line(x)) for x in over if x["kind"] != "ask"]
        if text:
            notify("\n".join(text))
        write_json(WATCH, {"at": int(now), "problems": cur, "up": new_up, "servers": srv, "auth": auth, "auth_at": auth_at})
        return [x[0] for x in started], cur


def metrics_add():
    s = sys_info()
    rows = read_json(METRICS, [])
    rows.append([int(time.time()), round(100.0 * s["load"] / s["cpus"]), pct(s["mem_free"], s["mem_total"])])
    write_json(METRICS, rows[-1440:])


# ---------------------------------------------------------------- autostart

CRON_TAG = "# ws-managed"


CRON_BEFORE = WS_HOME / "crontab.before"


def cron_table():
    """The user's cron table in bytes, empty when there is none.

    Raises when it could not be read: a table that was not read must never be written back,
    or the owner's other jobs are gone."""
    rc, out, err = run_apart(["crontab", "-l"], timeout=10)
    if rc == 0:
        return out
    if rc == 1 and "no crontab for" in err:
        return b""
    why = err or "exit %d" % rc
    raise Err("Could not read the cron table, so nothing was changed: %s" % why,
              "ما قدرت أقرأ جدول cron، فما غيّرت إشي: %s" % why)


def autostart_on():
    try:
        return CRON_TAG.encode() in cron_table()
    except Err:
        return False  # shown as off; turning it on or off says why


def autostart_set(on):
    if not shutil.which("crontab"):
        raise Err("cron is not installed (sudo apt install -y cron)", "cron مش منزّل على السيرفر: sudo apt install -y cron")
    was = cron_table()
    keep = [l for l in was.split(b"\n") if CRON_TAG.encode() not in l]
    if keep and not keep[-1]:
        keep.pop()  # what follows the last line break is not a line
    if on:
        pre = "".join("%s=%s " % (k, shlex.quote(os.environ[k])) for k in ("WS_HOME", "WS_ROOT", "WS_BIND")
                      if os.environ.get(k))
        me = "%s%s %s" % (pre, shlex.quote(sys.executable or "python3"), shlex.quote(str(SELF)))
        keep.append(os.fsencode("@reboot sleep 20; %s up >/dev/null 2>&1 %s" % (me, CRON_TAG)))
        keep.append(os.fsencode("*/5 * * * * %s watch >/dev/null 2>&1 %s" % (me, CRON_TAG)))
    new = b"".join(l + b"\n" for l in keep)
    if new == was:
        return
    if was:
        WS_HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
        write_private(CRON_BEFORE, was)
    rc, out, err = run_apart(["crontab", "-"], timeout=10, input=new)
    if rc != 0:
        why = err or "exit %d" % rc
        en, ar = "Could not update the cron table: %s" % why, "ما قدرت أعدّل جدول cron: %s" % why
        if was:
            en += ". The table as it was is kept in %s" % CRON_BEFORE
            ar += ". الجدول زي ما كان محفوظ في %s" % CRON_BEFORE
        raise Err(en, ar)


# ------------------------------------------------------------------- doctor

APT = "sudo apt-get update && sudo env NEEDRESTART_SUSPEND=1 apt-get install -y "


def doctor():
    """What this server needs: [{"ok", "en", "ar" (when fine), "do_en", "todo" (when not), "fix" (a command), "do" (a button)}]"""
    res = []

    def add(ok, en, ar, do_en, todo, fix="", do=""):
        res.append({"ok": bool(ok), "en": en, "ar": ar, "do_en": "" if ok else do_en, "todo": "" if ok else todo, "fix": "" if ok else fix, "do": "" if ok else do})

    m = re.search(r"(\d+)\.(\d+)", tmux("-V")[1])
    add(m and (int(m.group(1)), int(m.group(2))) >= (2, 9), "tmux 2.9 or newer", "برنامج tmux", "Install tmux", "نزّل برنامج tmux", APT + "tmux")
    add(shutil.which("git"), "git", "برنامج git", "Install git", "نزّل برنامج git", APT + "git")
    has_gh = bool(shutil.which("gh"))
    add(has_gh, "GitHub CLI (gh)", "أداة GitHub (‏gh)", "Install GitHub's tool (gh)", "نزّل أداة GitHub (‏gh)", APT + "gh")
    gh_in = has_gh and sh(["gh", "auth", "status"], timeout=20)[0] == 0
    named = sh(["git", "config", "--global", "user.email"])[0] == 0
    if has_gh:
        add(gh_in, "GitHub connected", "حساب GitHub مربوط", "Connect GitHub", "اربط حساب GitHub", "gh auth login", "gh")
    if gh_in or named:  # connecting GitHub sets the name too, so do not ask for both
        add(named, "git knows your name and email", "اسمك وإيميلك بـ git", "Put your name and email on your commits", "حط اسمك وإيميلك على الـ commits",
            "git config --global user.name NAME; git config --global user.email EMAIL", "identity")
    has_claude = bool(shutil.which(claude_name()))
    add(has_claude, "Claude Code", "برنامج Claude Code", "Install Claude Code", "نزّل Claude Code", "curl -fsSL https://claude.ai/install.sh | bash")
    if has_claude:
        st = acct_status("default")
        add(st["ok"], "Claude signed in (main account)", "حساب Claude الأساسي مسجّل دخول", "Sign in to Claude", "سجّل دخول حساب Claude", "claude auth login", "claude")
        if st["key"]:
            add(False, "Claude uses an API key", "", "Claude runs on an API key, not on your subscription, and the Claude app will not see it",
                "Claude شغّال على API key مش على اشتراكك، وتطبيق الهاتف ما رح يشوفه", "Remove ANTHROPIC_API_KEY from ~/.bashrc or ~/.profile")
    add(os.geteuid() != 0, "Not running as root", "مستخدم عادي مش root", "Run it from a normal user, not root", "شغّله من مستخدم عادي مش root",
        "adduser dev && usermod -aG sudo dev && su - dev")
    s = sys_info()
    add(s["mem_total"] >= 3.5 * 2 ** 30 or not s["mem_total"], "4 GB of memory (Claude Code's requirement)", "ذاكرة 4 جيجا، هاد اللي بيطلبه Claude Code",
        "Give the server more memory: Claude Code needs 4 GB", "كبّر ذاكرة السيرفر: Claude Code بده 4 جيجا", "This server has %.1f GB" % (s["mem_total"] / 2.0 ** 30))
    add(shutil.which("crontab") and autostart_on(), "Starts by itself after a reboot", "بيرجع يشتغل لحاله بعد الريستارت", "Start by itself after a reboot",
        "خلّيه يرجع يشتغل لحاله بعد الريستارت", "ws autostart on" if shutil.which("crontab") else APT + "cron", "autostart" if shutil.which("crontab") else "")
    return res


# ------------------------------------------------------- the shared browser
#
# One real Chrome on the server, in the tmux session of the panel. The page shows its picture and passes on
# taps and typing, over Chrome's own DevTools protocol. It listens on this machine only.

CHROME_DIR = WS_HOME / "chrome"
CHROME_AT = WS_HOME / "chrome.port"  # chosen when it starts: somebody else on this server may use the usual one
DOWNLOADS = HOME / "Downloads"
NO_CHROME = Err("Chrome is not on the server yet. Install it from the Store, under Tools.", "كروم لسا مش على السيرفر. نزّله من المتجر، قسم الأدوات.")


def chrome_bin():
    for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        b = shutil.which(n)
        if b and "/snap/" not in os.path.realpath(b):  # the snap package cannot use a folder of ours
            return b
    return ""


def chrome_port():
    try:
        return as_int(CHROME_AT.read_text())
    except OSError:
        return 0


def port_busy(n):
    with socket.socket() as t:
        t.settimeout(1)
        return t.connect_ex(("127.0.0.1", n)) == 0


def chrome_dial(port, timeout=2):
    """A connection to the browser's port, handed out only when a program of ours holds the other end. Nothing is sent before that."""
    s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    end = time.monotonic() + timeout
    who = peer_uid(s)
    while who is None and time.monotonic() < end:  # the list names no owner until the other side has accepted
        time.sleep(0.02)
        who = peer_uid(s)
    if who == os.getuid():
        return s
    s.close()
    raise OSError("no program of ours answers on port %d" % port)


def chrome_json(path, timeout=2):
    port = chrome_port()
    if not port:
        raise OSError("not started")
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        c.sock = chrome_dial(port, timeout)
        c.request("GET", path)
        r = c.getresponse()
        if r.status != 200:
            raise OSError("the browser said %d" % r.status)
        return json.loads(r.read())
    finally:
        c.close()


def chrome_on():
    try:
        return bool(chrome_json("/json/version").get("webSocketDebuggerUrl"))
    except (OSError, ValueError, http.client.HTTPException):
        return False


CHROME_RUN = """d=$1; shift
if [ -n "$d" ]; then
  Xvfb ":$d" -screen 0 1920x1200x24 -nolisten tcp -auth "$XAUTHORITY" >/dev/null 2>&1 3<&- 4>&- & x=$!
  i=0; while [ ! -e "/tmp/.X11-unix/X$d" ] && [ $i -lt 60 ]; do sleep 0.1; i=$((i + 1)); done
  DISPLAY=":$d"; export DISPLAY
fi
"$@" & c=$!
trap 'kill $c 2>/dev/null; sleep 1; kill $x 2>/dev/null; exit 0' HUP INT TERM
wait $c; r=$?
[ -n "$x" ] && kill $x 2>/dev/null
exit $r
"""


def chrome_plan():
    """What the browser's tmux window runs."""
    b = chrome_bin()
    if not b:
        raise NO_CHROME
    CHROME_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    DOWNLOADS.mkdir(exist_ok=True)
    prefs = CHROME_DIR / "Default" / "Preferences"
    if not prefs.exists():
        prefs.parent.mkdir(mode=0o700, exist_ok=True)
        write_json(prefs, {"download": {"default_directory": str(DOWNLOADS), "prompt_for_download": False}, "browser": {"has_seen_welcome_page": True}})
    port = as_int(os.environ.get("WS_CHROME_PORT"), 9333)
    while port_busy(port):
        port += 1
    write_private(CHROME_AT, str(port))
    args = [b, "--remote-debugging-pipe", "--user-data-dir=%s" % CHROME_DIR, "--no-first-run",
            "--no-default-browser-check", "--hide-crash-restore-bubble", "--restore-last-session", "--password-store=basic", "--mute-audio",
            "--disable-dev-shm-usage", "--disable-extensions", "--disable-component-extensions-with-background-pages", "--disable-component-update", "--disable-sync",
            "--no-pings", "--renderer-process-limit=4", "--process-per-site", "--disable-background-networking", "--disable-search-engine-choice-screen", "--window-position=0,0", "--window-size=1440,1000"]
    if not (CHROME_DIR / "Default" / "Sessions").is_dir():
        args.append("about:blank")
    display = ""
    if shutil.which("Xvfb"):  # a real window on a screen that nobody sees; without it, Chrome's headless mode
        display = str(next(n for n in range(90, 200) if not os.path.exists("/tmp/.X11-unix/X%d" % n) and not os.path.exists("/tmp/.X%d-lock" % n)))
    else:
        args.append("--headless=new")
    if os.geteuid() == 0:
        args.append("--no-sandbox")
    return [sys.executable or "python3", str(SELF), "_relay", str(port), "/bin/sh", "-c", CHROME_RUN, "sh", display] + args + shlex.split(os.environ.get("WS_CHROME_ARGS") or "")


def peer_uid(sock):
    """The user of the program at the other end of a local connection, or None while there is none to name. Linux keeps a list."""
    try:
        far, near = "%04X" % sock.getpeername()[1], "%04X" % sock.getsockname()[1]
        for f, ip in (("/proc/net/tcp", "0100007F"), ("/proc/net/tcp6", "0000000000000000FFFF00000100007F")):
            with contextlib.suppress(OSError):
                with open(f) as h:
                    for l in h:
                        b = l.split()
                        if b[1:3] == ["%s:%s" % (ip, far), "%s:%s" % (ip, near)]:
                            return int(b[7]) if b[9] != "0" else None  # no inode: no program holds it, and the owner in the list means nothing
    except (OSError, ValueError, IndexError):
        pass
    return None


def same_user(sock):
    """Is the program at the other end of a local connection one of ours?"""
    return peer_uid(sock) == os.getuid()


def upgrade(h):
    """Turn a request into a WebSocket."""
    h.close_connection = True
    h.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n" % base64.b64encode(
        hashlib.sha1((h.headers["Sec-WebSocket-Key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()).encode())
    h.connection.settimeout(None)
    h.connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack("ll", 25, 0))  # one that went away must not hold us up
    h.connection.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    h.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)


class Relay(http.server.BaseHTTPRequestHandler):
    """What answers on the browser's port. Chrome's own port would let every program on this server, of any user, into the
    browser, and through it into our files. So Chrome talks to this process alone, over a pipe, and only our own user gets in.
    Each visitor gets a session of its own on that one line: `root` for its orders to the browser, and one more for each tab."""
    protocol_version = "HTTP/1.1"
    timeout = 75
    out, lock, n = None, threading.Lock(), 0
    waits, owner = {}, {}  # order number -> (who, their number, a tab's?), and session -> who

    def log_message(self, fmt, *args):
        pass

    @classmethod
    def order(cls, who, m):
        """Pass an order on to Chrome."""
        with cls.lock:
            cls.n += 1
            cls.waits[cls.n] = (who, m.get("id"), "sessionId" in m)
            if isinstance(who, Relay) and "sessionId" not in m:
                m["sessionId"] = who.root
            cls.out.write(json.dumps(dict(m, id=cls.n)).encode() + b"\0")
            cls.out.flush()

    @classmethod
    def ask(cls, method, params=None):
        """An order of our own."""
        w = [threading.Event()]
        with contextlib.suppress(OSError):
            cls.order(w, {"method": method, "params": params or {}})
            w[0].wait(5)
        return w[1].get("result") if len(w) > 1 else None

    @classmethod
    def listen(cls, fd):
        """Hand Chrome's messages to whom they belong, until it closes."""
        parts = []
        while True:
            chunk = os.read(fd, 1 << 20)
            if not chunk:
                return
            done = chunk.split(b"\0")
            parts.append(done.pop(0))
            for more in done:
                with contextlib.suppress(ValueError, KeyError):
                    cls.got(b"".join(parts))
                parts = [more]

    @classmethod
    def got(cls, raw):
        if raw.startswith(b'{"method":"Page.screencastFrame"'):  # the picture, many times a second: passed on unread
            t = re.search(rb'"sessionId":"(\w+)"\}$', raw[-90:])
            who = cls.owner.get(t.group(1).decode()) if t else None
            return who and who.put(raw)
        m = json.loads(raw)
        if "id" in m:
            who, m["id"], tab = cls.waits.pop(m["id"], (None, 0, False))
            if isinstance(who, list):
                who.append(m)
                who[0].set()
            elif who:
                new = (m.get("result") or {}).get("sessionId")
                if new:
                    cls.owner.setdefault(new, who)
                if not tab:
                    m.pop("sessionId", None)
                who.put(json.dumps(m).encode())
            return None
        ses, p = m.get("sessionId"), m.get("params") or {}
        who = cls.owner.get(ses)
        if not who:
            return None
        if m["method"] == "Target.attachedToTarget":
            cls.owner[p["sessionId"]] = who
        elif m["method"] == "Target.detachedFromTarget":
            cls.owner.pop(p.get("sessionId"), None)
        if ses == who.root:
            del m["sessionId"]
            raw = json.dumps(m).encode()
        return who.put(raw)

    def put(self, raw):
        try:
            self.wire.send(raw, 1)
        except OSError:
            self.wire.close()

    def say(self, code, d):
        b = json.dumps(d).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=UTF-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        path, at = self.path.split("?")[0].rstrip("/"), "127.0.0.1:%d" % self.server.server_port
        if not same_user(self.connection) or self.headers.get("Origin") or (self.headers.get("Host") or "") not in (at, at.replace("127.0.0.1", "localhost")):
            self.close_connection = True
            return self.say(403, {"error": "This browser belongs to another user"})
        if (self.headers.get("Upgrade") or "").lower() == "websocket" and self.headers.get("Sec-WebSocket-Key"):
            return self.talk(path)
        if path == "/json/version":
            v = self.ask("Browser.getVersion")
            return self.say(200 if v else 503, v and {
                "Browser": v["product"], "Protocol-Version": v["protocolVersion"], "User-Agent": v["userAgent"], "V8-Version": v["jsVersion"],
                "webSocketDebuggerUrl": "ws://%s/devtools/browser/shared" % at})
        if path in ("/json", "/json/list"):
            v = self.ask("Target.getTargets") or {}
            return self.say(200, [{"id": t["targetId"], "type": t["type"], "title": t["title"], "url": t["url"], "webSocketDebuggerUrl": "ws://%s/devtools/page/%s" % (at, t["targetId"])}
                                  for t in v.get("targetInfos", [])])
        return self.say(404, {"error": "not found"})

    def talk(self, path):
        page = re.match(r"^/devtools/page/(\w+)$", path)
        v = self.ask("Target.attachToTarget", {"targetId": page.group(1), "flatten": True}) if page else self.ask("Target.attachToBrowserTarget")
        if not v:
            self.close_connection = True
            return self.say(503, {"error": "no answer from Chrome"})
        self.wire, self.root = Wire(self.connection, self.rfile, False, 1 << 27), v["sessionId"]
        self.owner[self.root] = self
        upgrade(self)
        try:
            while True:
                m = json.loads(self.wire.recv())
                if isinstance(m, dict):
                    self.order(self, m)
        except (OSError, ValueError, EOFError):
            pass
        finally:
            for k in [k for k, who in list(self.owner.items()) if who is self]:
                self.owner.pop(k, None)
            with contextlib.suppress(OSError):
                self.order(None, {"method": "Target.detachFromTarget", "params": {"sessionId": self.root}})


def run_relay(port, argv):
    """Start Chrome with a pipe to it, and answer on the port for as long as it runs."""
    pass_ = WS_HOME / "chrome.xauth"  # without this, every user of the server could look at the browser's screen, and type into it
    word = lambda b: struct.pack(">H", len(b)) + b
    fd = os.open(str(pass_), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.write(fd, struct.pack(">H", 65535) + word(b"") + word(b"") + word(b"MIT-MAGIC-COOKIE-1") + word(secrets.token_bytes(16)))
    os.close(fd)
    os.environ["XAUTHORITY"] = str(pass_)
    (to_r, to_w), (from_r, from_w) = os.pipe(), os.pipe()
    pid = os.fork()
    if pid == 0:
        os.dup2(to_r, 20), os.dup2(from_w, 21)
        os.dup2(20, 3), os.dup2(21, 4)  # Chrome reads from 3 and writes to 4
        os.closerange(5, 64)
        os.execv(argv[0], argv)
    os.close(to_r), os.close(from_w)
    ASSETS.clear()  # the page is not served from here
    with contextlib.suppress(OSError):
        fcntl.fcntl(from_r, 1031, 1 << 20)  # F_SETPIPE_SZ: room for a whole picture
    Relay.out = os.fdopen(to_w, "wb")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Relay)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    Relay.listen(from_r)
    for who in set(Relay.owner.values()):
        who.wire.close()
    st = os.waitpid(pid, 0)[1]
    sys.stdout.flush()
    os._exit(1 if st & 127 else st >> 8)


def chrome_rank():
    """Chrome gives itself an ordinary rank as it starts. Put it back behind the site and its database (see step_back)."""
    for d in os.listdir("/proc"):
        if d.isdigit():
            with contextlib.suppress(OSError, ValueError):
                with open("/proc/%s/cmdline" % d, "rb") as f:
                    if str(CHROME_DIR).encode() not in f.read():
                        continue
                with open("/proc/%s/oom_score_adj" % d, "r+") as f:
                    if int(f.read()) < 600:
                        f.seek(0)
                        f.write("600")


def chrome_gone():
    """True only when tmux itself answered that there is no browser window. A tmux that failed says nothing."""
    rc, out = tmux("list-windows", "-a", "-F", "#{session_name}\t#{window_name}")
    if rc == 0:
        return "%s\tchrome" % PANEL not in out.splitlines()
    return "no server running" in out or "error connecting to" in out and "No such file" in out


def chrome_forget_gone():
    """A port file without a browser window is a leftover: its number says nothing about who answers there."""
    if chrome_gone():
        with contextlib.suppress(OSError):
            CHROME_AT.unlink()


def chrome_up(wait=25):
    """Make sure the browser runs. Returns True once it answers."""
    if chrome_on():
        return True
    if not chrome_bin():
        raise NO_CHROME
    need_room(700)
    CHROME_USED.touch()
    chrome_forget_gone()
    ensure_window(PANEL, "chrome", HOME, pane_argv("chrome"))
    end = time.time() + wait
    while time.time() < end:
        if chrome_on():
            chrome_rank()
            return True
        time.sleep(0.25)
    raise Err("Chrome did not start. Its window in the tmux session ws-panel says why.", "كروم ما اشتغل. السبب مكتوب بنافذته بجلسة ws-panel.")


def chrome_stop():
    """Close the browser properly, so that it writes down its tabs and sign-ins first."""
    with contextlib.suppress(OSError, ValueError, Err, http.client.HTTPException):
        c = Cdp(lambda m: None)
        c.post("Browser.close")
        for _ in range(30):
            if not chrome_on():
                break
            time.sleep(0.2)
    w = win_map().get(PANEL, {}).get("chrome")
    if w:
        tmux("kill-window", "-t", w["wid"])
    with contextlib.suppress(OSError):
        CHROME_AT.unlink()


class Wire:
    """A WebSocket, from either side."""
    def __init__(self, sock, rfile, client, limit=1 << 20):
        self.s, self.r, self.client, self.limit, self.lock = sock, rfile, client, limit, threading.Lock()

    @staticmethod
    def mask(raw, key):
        n = len(raw)
        return (int.from_bytes(raw, "little") ^ int.from_bytes((key * (n // 4 + 1))[:n], "little")).to_bytes(n, "little") if n else raw

    def send(self, data, op=0):
        raw = data.encode("utf-8", "replace") if isinstance(data, str) else data
        n, m = len(raw), 0x80 if self.client else 0
        head = bytes([0x80 | (op or (1 if isinstance(data, str) else 2))])
        head += bytes([m | n]) if n < 126 else bytes([m | 126]) + struct.pack(">H", n) if n < 65536 else bytes([m | 127]) + struct.pack(">Q", n)
        if self.client:
            key = os.urandom(4)
            head, raw = head + key, self.mask(raw, key)
        with self.lock:
            self.s.sendall(head + raw)

    def take(self, n):
        b = self.r.read(n)
        if len(b) < n:
            raise EOFError
        return b

    def recv(self):
        """The next message, as text or bytes. Answers pings by itself."""
        parts, kind = [], 0
        while True:
            a, b = self.take(2)
            n = b & 0x7f
            n = struct.unpack(">H", self.take(2))[0] if n == 126 else struct.unpack(">Q", self.take(8))[0] if n == 127 else n
            if n > self.limit:
                raise EOFError
            key = self.take(4) if b & 0x80 else b""
            raw = self.take(n)
            raw = self.mask(raw, key) if key else raw
            op = a & 15
            if op == 8:
                with contextlib.suppress(OSError):
                    self.send(raw[:2], 8)
                raise EOFError
            if op == 9:
                self.send(raw, 10)
            elif op in (0, 1, 2):
                kind = op or kind
                parts.append(raw)
                if sum(map(len, parts)) > self.limit:
                    raise EOFError
                if a & 0x80:
                    raw = b"".join(parts)
                    return raw.decode("utf-8", "replace") if kind == 1 else raw

    def close(self):
        with contextlib.suppress(OSError):
            self.s.shutdown(socket.SHUT_RDWR)
        with contextlib.suppress(OSError):
            self.s.close()


class Cdp:
    """A line to Chrome. `on(message)` gets its events, on a thread that must not wait for Chrome itself."""
    def __init__(self, on):
        path = urllib.parse.urlsplit(chrome_json("/json/version")["webSocketDebuggerUrl"]).path
        port = chrome_port()
        s = chrome_dial(port, 8)
        s.sendall(("GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
                   "Sec-WebSocket-Version: 13\r\n\r\n" % (path, port, base64.b64encode(os.urandom(16)).decode())).encode())
        f = s.makefile("rb")
        ok = b" 101 " in f.readline()
        while f.readline().strip():
            pass
        if not ok:
            raise OSError("Chrome refused the connection")
        s.settimeout(None)
        self.wire, self.on, self.n, self.waits, self.lock, self.dead = Wire(s, f, True, 1 << 27), on, 0, {}, threading.Lock(), False
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        try:
            while True:
                m = json.loads(self.wire.recv())
                if "id" in m:
                    w = self.waits.pop(m["id"], None)
                    if w:
                        w.append(m)
                        w[0].set()
                else:
                    self.on(m)
        except (OSError, ValueError, EOFError):
            pass
        finally:
            self.dead = True
            for w in list(self.waits.values()):
                w[0].set()
            self.on({"method": "gone"})

    def post(self, method, params=None, session=None, wait=None):
        with self.lock:
            self.n += 1
            n = self.n
        if wait:
            self.waits[n] = wait
        m = {"id": n, "method": method, "params": params or {}}
        if session:
            m["sessionId"] = session
        self.wire.send(json.dumps(m))

    def call(self, method, params=None, session=None, timeout=12):
        w = [threading.Event()]
        if self.dead:
            raise OSError("closed")
        self.post(method, params, session, w)
        w[0].wait(timeout)
        if len(w) < 2:
            raise OSError("no answer from Chrome to " + method)
        if "error" in w[1]:
            raise Err(str(w[1]["error"].get("message") or method))
        return w[1].get("result", {})

    def close(self):
        self.dead = True
        self.wire.close()


KEY_NUM = dict({"Enter": 13, "Backspace": 8, "Tab": 9, "Escape": 27, "ArrowLeft": 37, "ArrowUp": 38, "ArrowRight": 39, "ArrowDown": 40, "Home": 36,
                "End": 35, "PageUp": 33, "PageDown": 34, "Delete": 46, "Insert": 45, " ": 32, "Shift": 16, "Control": 17, "Alt": 18, "Meta": 91},
               **{"F%d" % i: 111 + i for i in range(1, 13)})
CODE_NUM = {"Semicolon": 186, "Equal": 187, "Comma": 188, "Minus": 189, "Period": 190, "Slash": 191, "Backquote": 192, "BracketLeft": 219,
            "Backslash": 220, "BracketRight": 221, "Quote": 222}
EDIT_KEYS = {"a": "selectAll", "c": "copy", "x": "cut", "v": "paste", "z": "undo", "y": "redo"}
IS_FIELD = ("(()=>{let e=document.activeElement;while(e&&e.shadowRoot&&e.shadowRoot.activeElement)e=e.shadowRoot.activeElement;return !!e&&(e.isContentEditable||"
            "e.tagName==='TEXTAREA'||e.tagName==='INPUT'&&!/^(button|submit|checkbox|radio|range|color|file|image|reset)$/.test(e.type))})()")


def is_mcp(pid):
    """Is it `ws _mcp`, whose port belongs to Claude's browser tool and is no site to open?"""
    with contextlib.suppress(OSError), open("/proc/%s/cmdline" % pid, "rb") as f:
        return b"\0_mcp\0" in f.read()
    return False


def dev_ports():
    """Programs of yours that listen on this server: [{"port", "what"}], for opening localhost sites."""
    mine, res = {}, []
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        with contextlib.suppress(OSError, ValueError, IndexError):
            with open(f) as h:
                for l in h.readlines()[1:]:
                    b = l.split()
                    if b[3] == "0A" and as_int(b[7], -1) == os.getuid():
                        mine[b[9]] = int(b[1].rsplit(":", 1)[1], 16)
    if not mine:
        return res
    roots = {os.path.realpath(str(ROOT / n)): n for n in projects()}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        with contextlib.suppress(OSError):
            for fd in os.listdir("/proc/%s/fd" % d):
                t = os.readlink("/proc/%s/fd/%s" % (d, fd))
                port = mine.pop(t[8:-1], 0) if t.startswith("socket:[") else 0
                if port and port not in (PORT, chrome_port()) and not is_mcp(d):
                    cwd = os.path.realpath(os.readlink("/proc/%s/cwd" % d))
                    name = next((n for r, n in roots.items() if cwd == r or cwd.startswith(r + "/")), "")
                    with open("/proc/%s/comm" % d) as h:
                        prog = h.read().strip()
                    res.append({"port": port, "what": (cfg(name)["title"] or name) if name else prog, "mine": bool(name)})
    return sorted(res, key=lambda x: (not x["mine"], x["port"]))[:12]


CHROME_USED = WS_HOME / "chrome.used"  # touched whenever you or Claude use the browser


def chrome_rest():
    """Close the browser after 30 minutes without use, for its memory. Tabs and sign-ins come back with it."""
    if Viewer.open or "chrome" not in win_map().get(PANEL, {}):
        return
    with contextlib.suppress(OSError):
        if time.time() - max(CHROME_USED.stat().st_mtime, Viewer.left) > 1800:
            chrome_stop()


class Viewer:
    """One open Browser page: the picture goes out, taps and keys come in."""
    last = ""  # the tab that was looked at last, on any device
    open = 0  # how many are looking right now
    left = 0.0  # when the last one went away

    def __init__(self, wire, sid):
        self.sid, self.ended = sid, threading.Event()
        self.wire, self.cdp, self.cur, self.ses, self.tabs = wire, None, "", "", OrderedDict()
        self.size, self.scale, self.wide, self.loading, self.dialog, self.file, self.edit = None, 1.0, False, False, None, 0, False
        self.wake, self.sent, self.ports, self.over, self.names, self.steer, self.nav = threading.Event(), None, [], False, {}, threading.RLock(), {}

    def tell(self, **m):
        self.wire.send(json.dumps(m, ensure_ascii=False))

    def note(self, en, ar, bad=False):
        with contextlib.suppress(OSError):
            self.tell(t="note", text=ar if self.ar else en, bad=bad)

    # ---- from Chrome
    def heard(self, m):
        k, p = m.get("method"), m.get("params") or {}
        try:
            if k == "Page.screencastFrame" and m.get("sessionId") == self.ses:
                self.wire.send(struct.pack(">I", p["sessionId"]) + base64.b64decode(p["data"]))
                return
            if k in ("Target.targetCreated", "Target.targetInfoChanged"):
                i = p["targetInfo"]
                if i["type"] == "page" and not i["url"].startswith("devtools://"):
                    new = i["targetId"] not in self.tabs
                    self.tabs[i["targetId"]] = {"id": i["targetId"], "title": i["title"], "url": i["url"]}
                    if new and i.get("openerId") == self.cur and self.cur:  # a link that opens a new tab
                        self.want = i["targetId"]
            elif k == "Target.targetDestroyed":
                self.tabs.pop(p["targetId"], None)
            elif k == "Page.frameStartedLoading" and m.get("sessionId") == self.ses:
                self.loading = True
            elif k in ("Page.frameStoppedLoading", "Page.loadEventFired") and m.get("sessionId") == self.ses:
                self.loading = False
            elif k == "Page.javascriptDialogOpening" and m.get("sessionId") == self.ses:
                self.dialog = {"text": p.get("message", "")[:2000], "kind": p.get("type", "alert")}
            elif k == "Page.javascriptDialogClosed":
                self.dialog = None
            elif k == "Page.fileChooserOpened" and m.get("sessionId") == self.ses:
                self.file = p.get("backendNodeId", 0)
                self.tell(t="file", many=p.get("mode") == "selectMultiple")
            elif k == "Browser.downloadWillBegin":
                self.names[p["guid"]] = p.get("suggestedFilename", "")
                self.note("Downloading %s" % p.get("suggestedFilename", ""), "عم ينزّل %s" % p.get("suggestedFilename", ""))
            elif k == "Browser.downloadProgress" and p.get("state") == "completed" and p["guid"] in self.names:
                n = self.names.pop(p["guid"])
                self.note("%s is in Files, under Browser downloads" % n, "%s صار بالملفات، بتنزيلات المتصفح" % n)
            elif k not in ("gone", "Page.frameNavigated", "Page.navigatedWithinDocument"):
                return
        except OSError:
            self.over = True
        self.wake.set()

    # ---- a tab
    def look(self, tid):
        with self.steer:
            if self.ses:
                with contextlib.suppress(OSError, Err):
                    self.cdp.post("Page.stopScreencast", session=self.ses)
                    self.cdp.post("Target.detachFromTarget", {"sessionId": self.ses})
            self.ses, self.dialog, self.loading, self.edit = "", None, False, False
            ses = self.cdp.call("Target.attachToTarget", {"targetId": tid, "flatten": True})["sessionId"]
            self.cur = Viewer.last = tid
            self.ses = ses
            self.cdp.post("Target.activateTarget", {"targetId": tid})
            self.cdp.post("Page.enable", session=ses)
            self.cdp.post("Page.setInterceptFileChooserDialog", {"enabled": True}, ses)
            self.fit()
        self.wake.set()

    def fit(self):
        """Make the page as large as the view that shows it, and send its picture."""
        if not (self.size and self.ses):
            return
        w, h, dpr, mobile = self.size
        vw, vh = w, h
        if mobile and self.wide:  # a computer's layout, made to fit a phone
            vw, vh, mobile = 1180, round(1180.0 * h / w), False
            dpr = min(2.0, max(1.0, w * dpr / 1180.0))
        self.scale = float(vw) / w
        self.cdp.post("Emulation.setDeviceMetricsOverride", {"width": vw, "height": vh, "deviceScaleFactor": dpr, "mobile": mobile, "screenWidth": vw, "screenHeight": vh}, self.ses)
        self.cdp.post("Emulation.setTouchEmulationEnabled", {"enabled": mobile}, self.ses)
        self.cdp.post("Emulation.setUserAgentOverride", {"userAgent": self.phone_ua if mobile else self.ua}, self.ses)
        self.cdp.post("Page.startScreencast", {"format": "jpeg", "quality": 62, "maxWidth": round(vw * dpr), "maxHeight": round(vh * dpr), "everyNthFrame": 1}, self.ses)

    def connect(self):
        self.cdp = Cdp(self.heard)
        v = self.cdp.call("Browser.getVersion")
        self.ua = v["userAgent"].replace("HeadlessChrome", "Chrome")
        num = re.search(r"Chrome/(\d+)", self.ua)
        self.phone_ua = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/%s.0.0.0 Mobile Safari/537.36" % (num.group(1) if num else "140")
        self.cdp.post("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(DOWNLOADS), "eventsEnabled": True})
        self.tabs, self.want = OrderedDict(), ""
        self.cdp.call("Target.setDiscoverTargets", {"discover": True})
        time.sleep(0.15)
        if not self.tabs:
            self.cdp.call("Target.createTarget", {"url": "about:blank"})
            time.sleep(0.15)
        self.look(Viewer.last if Viewer.last in self.tabs else next(iter(self.tabs)))

    # ---- what the page needs to know, sent when it changes
    def watch(self):
        n, again = 0, False
        while not self.over:
            try:
                if self.cdp and self.cdp.dead:
                    self.cdp, self.ses, self.cur = None, "", ""
                if not self.cdp:
                    if chrome_on():
                        self.connect()
                    else:
                        self.state({"t": "st", "state": "off" if chrome_bin() else "missing", "tabs": [], "cur": "", "nav": {}, "dialog": None})
                if self.cdp and not self.cdp.dead:
                    now = OrderedDict((i["targetId"], {"id": i["targetId"], "title": i["title"], "url": i["url"]})  # Chrome does not announce new titles
                                      for i in self.cdp.call("Target.getTargets", timeout=4)["targetInfos"] if i["type"] == "page" and not i["url"].startswith("devtools://"))
                    self.tabs = OrderedDict([(k, now[k]) for k in self.tabs if k in now] + [(k, x) for k, x in now.items() if k not in self.tabs])
                    if self.want:
                        t, self.want = self.want, ""
                        self.look(t)
                    elif self.cur not in self.tabs:
                        if not self.tabs:
                            self.cdp.call("Target.createTarget", {"url": "about:blank"})
                            time.sleep(0.2)
                        self.look(next(iter(self.tabs)))
                    if not self.dialog:  # an open dialog holds up the page
                        h = self.cdp.call("Page.getNavigationHistory", session=self.ses, timeout=4)
                        i = h["currentIndex"]
                        self.nav = {"url": h["entries"][i]["url"], "back": i > 0, "fwd": i + 1 < len(h["entries"])}
                        self.edit = bool(self.cdp.call("Runtime.evaluate", {"expression": IS_FIELD, "returnByValue": True}, self.ses, 4).get("result", {}).get("value"))
                    if n % 4 == 0:
                        self.ports = [{"port": x["port"], "what": x["what"]} for x in dev_ports()]
                    self.state({"t": "st", "state": "on", "tabs": list(self.tabs.values())[:40], "cur": self.cur, "nav": dict(self.nav, loading=self.loading),
                                "dialog": self.dialog, "edit": self.edit, "ports": self.ports})
            except (OSError, Err, KeyError, ValueError, StopIteration, http.client.HTTPException):
                if self.cdp and not self.cdp.dead and self.ses and self.cur in self.tabs:
                    pass  # a slow page: try again on the next round
            n += 1
            again = self.wake.wait(0.6 if again else 3)  # after something happened, look once more: titles and fields settle late
            self.wake.clear()
            time.sleep(0.1)

    def state(self, st):
        if st != self.sent:
            self.sent = st
            try:
                self.wire.send(json.dumps(st, ensure_ascii=False))
            except OSError:
                self.over = True

    # ---- from the page
    def do(self, d):
        t, n = d.get("t"), lambda k: float(d.get(k) or 0)
        if t == "start":
            self.state({"t": "st", "state": "wait"})
            try:
                chrome_up()
            except Err as e:
                self.note(str(e), e.ar, True)
            return self.wake.set()
        if t == "size":
            w, h = max(200, min(n("w"), 3000)), max(150, min(n("h"), 3000))
            self.size = (round(w), round(h), max(1.0, min(n("dpr") or 1, 2.0)), bool(d.get("mobile")))
            with self.steer:
                self.fit() if self.cdp and self.ses else None
            return self.wake.set()
        if not (self.cdp and self.ses) or self.cdp.dead:
            return
        x, y = n("x") * self.scale, n("y") * self.scale

        def mouse(kind, button="none", held=0, count=0, **kw):
            self.cdp.post("Input.dispatchMouseEvent", dict({"type": kind, "x": x, "y": y, "button": button, "buttons": held, "clickCount": count,
                                                            "modifiers": as_int(d.get("m"))}, **kw), self.ses)
        if t == "ack":
            return self.cdp.post("Page.screencastFrameAck", {"sessionId": as_int(d.get("seq"))}, self.ses)
        if t == "mouse":
            kind = {"down": "mousePressed", "up": "mouseReleased", "move": "mouseMoved"}[d["k"]]
            b = d.get("b") if d.get("b") in ("left", "right", "middle") and d["k"] != "move" else "none"
            mouse(kind, b, as_int(d.get("bs")), max(1, min(as_int(d.get("n"), 1), 3)) if d["k"] != "move" else 0)
            if d["k"] != "up":
                return
        elif t == "tap":
            b = "right" if d.get("hold") else "left"
            mouse("mouseMoved")
            mouse("mousePressed", b, 2 if d.get("hold") else 1, 1)
            mouse("mouseReleased", b, 0, 1)
        elif t == "wheel":
            return mouse("mouseWheel", deltaX=n("dx") * self.scale, deltaY=n("dy") * self.scale)
        elif t == "key":
            self.key(d)
        elif t == "text":
            self.cdp.post("Input.insertText", {"text": str(d.get("s") or "")[:20000]}, self.ses)
        elif t == "go":
            u = str(d.get("url") or "")[:8000]
            if not re.match(r"^(https?|about|chrome|file|data|view-source):", u):
                return
            self.loading = True
            r = self.cdp.call("Page.navigate", {"url": u}, self.ses, 30)
            if r.get("errorText") and r["errorText"] != "net::ERR_ABORTED":
                self.note("The page did not open: " + r["errorText"].replace("net::", ""), "الصفحة ما فتحت: " + r["errorText"].replace("net::", ""), True)
        elif t in ("back", "fwd"):
            h = self.cdp.call("Page.getNavigationHistory", session=self.ses)
            i = h["currentIndex"] + (1 if t == "fwd" else -1)
            if 0 <= i < len(h["entries"]):
                self.cdp.post("Page.navigateToHistoryEntry", {"entryId": h["entries"][i]["id"]}, self.ses)
        elif t == "reload":
            self.cdp.post("Page.reload", session=self.ses)
        elif t == "stop":
            self.cdp.post("Page.stopLoading", session=self.ses)
        elif t == "tab" and d.get("id") in self.tabs:
            self.look(d["id"])
        elif t == "new":
            tid = self.cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            self.tabs.setdefault(tid, {"id": tid, "title": "", "url": "about:blank"})
            self.look(tid)
        elif t == "close" and d.get("id") in self.tabs:
            self.cdp.post("Target.closeTarget", {"targetId": d["id"]})
        elif t == "dialog":
            self.cdp.post("Page.handleJavaScriptDialog", {"accept": bool(d.get("ok")), "promptText": str(d.get("text") or "")}, self.ses)
            self.dialog = None
        elif t == "files" and self.file:
            good = [str(fs_path(f)) for f in d.get("paths") or [] if fs_path(f).is_file()][:50]
            if good:
                self.cdp.call("DOM.setFileInputFiles", {"files": good, "backendNodeId": self.file}, self.ses)
            self.file = 0
        elif t == "wide":
            self.wide = bool(d.get("on"))
            with self.steer:
                self.fit()
            self.cdp.post("Page.reload", session=self.ses)
        self.wake.set()

    def key(self, d):
        key, code, m = str(d.get("key") or "")[:20], str(d.get("code") or "")[:20], as_int(d.get("m"))
        if m & 4:  # a Mac's Command key does what Ctrl does on this Linux browser
            m = m & ~4 | 2
        num = KEY_NUM.get(key) or CODE_NUM.get(code) or (ord(key.upper()) if len(key) == 1 and key.isascii() and key.isalnum() else 0)
        text = "\r" if key == "Enter" else "\t" if key == "Tab" else key if len(key) == 1 and not m & 3 else ""
        base = {"key": key, "code": code, "modifiers": m, "windowsVirtualKeyCode": num, "nativeVirtualKeyCode": num}
        if d.get("k") in ("down", "press"):
            p = dict(base, type="keyDown" if text else "rawKeyDown", text=text, unmodifiedText=text)
            if m & 2 and key.lower() in EDIT_KEYS:
                p["commands"] = [EDIT_KEYS[key.lower()]]
            self.cdp.post("Input.dispatchKeyEvent", p, self.ses)
            if m & 2 and key.lower() in ("c", "x"):
                r = self.cdp.call("Runtime.evaluate", {"expression": "String(getSelection())||(e=>e&&e.value?e.value.slice(e.selectionStart,e.selectionEnd):'')(document.activeElement)", "returnByValue": True}, self.ses)
                if r.get("result", {}).get("value"):
                    self.tell(t="clip", text=str(r["result"]["value"])[:200000])
        if d.get("k") in ("up", "press"):
            self.cdp.post("Input.dispatchKeyEvent", dict(base, type="keyUp"), self.ses)

    def follow_session(self):
        """Signing out may happen in a terminal, another process, so the file says whether this screen may stay."""
        while not self.ended.wait(SESSION_CHECK):
            if not session_live(self.sid):
                self.over = True
                return self.wire.close()

    def serve(self, ar):
        self.ar, self.want = ar, ""
        Viewer.open += 1
        for work in (self.watch, self.follow_session):
            threading.Thread(target=work, daemon=True).start()
        try:
            while not self.over:
                d = json.loads(self.wire.recv())
                try:
                    if isinstance(d, dict):
                        self.do(d)
                except (Err, KeyError, ValueError, TypeError) as e:
                    if isinstance(e, Err):
                        self.note(str(e), e.ar, True)
        except (OSError, EOFError, ValueError):
            pass
        finally:
            self.over = True
            self.ended.set()
            Viewer.open, Viewer.left = Viewer.open - 1, time.time()
            self.wake.set()
            if self.cdp:
                self.cdp.close()


def chrome_shot(project):
    """A picture of the page that is open, saved where the project's Claude can see it."""
    if not chrome_on():
        raise Err("The browser is closed", "المتصفح مسكّر")
    c = Cdp(lambda m: None)
    try:
        pages = [t for t in c.call("Target.getTargets")["targetInfos"] if t["type"] == "page"]
        t = next((t for t in pages if t["targetId"] == Viewer.last), pages[0] if pages else None)
        if not t:
            raise Err("No page is open", "ما في صفحة مفتوحة")
        ses = c.call("Target.attachToTarget", {"targetId": t["targetId"], "flatten": True})["sessionId"]
        data = base64.b64decode(c.call("Page.captureScreenshot", {"format": "jpeg", "quality": 82}, ses, 20)["data"])
    except OSError as e:
        raise Err("Chrome did not answer: %s" % e, "كروم ما ردّ")
    finally:
        c.close()
    f = uploads_dir(project) / ("%s-%s-page.jpg" % (time.strftime("%m%d-%H%M%S"), secrets.token_hex(2)))
    f.write_bytes(data)
    return {"path": str(f.resolve()), "url": t["url"]}


def read_head(c):
    """The first request of a connection, up to the end of its headers."""
    head = b""
    while b"\r\n\r\n" not in head and len(head) < 65536:
        more = c.recv(4096)
        if not more:
            break
        head += more
    return head


def pipe_on(a, b):
    """Bytes from one to the other until either side ends, and then both are done."""
    with contextlib.suppress(OSError):
        for data in iter(lambda: a.recv(65536), b""):
            b.sendall(data)
    for s in (a, b):
        with contextlib.suppress(OSError):
            s.shutdown(socket.SHUT_RDWR)


def renamed(reply, real, own):
    """The browser's answer with the addresses in it pointing back at the tool's own port."""
    head, _, body = reply.partition(b"\r\n\r\n")
    if not head:
        return b""
    body = body.replace(b"127.0.0.1:%d" % real, b"127.0.0.1:%d" % own)
    head = re.sub(br"(?i)Content-Length: *\d+", b"Content-Length: %d" % len(body), head)
    return head + b"\r\nConnection: close\r\n\r\n" + body


class ToolDoor(http.server.BaseHTTPRequestHandler):
    """The port that Claude's browser tool is given. It stays ours for as long as the tool runs, lets in our own user only,
    and passes each connection on to the browser through chrome_dial. A Host that is not this port is left as it came,
    so the relay still refuses it."""

    def handle(self):
        if same_user(self.connection):
            with contextlib.suppress(OSError):
                self.pass_on(self.connection, self.server.server_port)

    def pass_on(self, c, own):
        real = chrome_port()
        with chrome_dial(real) as b:
            b.settimeout(None)
            head = read_head(c).replace(b"127.0.0.1:%d" % own, b"127.0.0.1:%d" % real)
            if b"\r\n\r\n" not in head:  # nothing whole was asked
                return
            if b"\r\nupgrade: websocket" in head.lower():
                b.sendall(head)
                back = threading.Thread(target=pipe_on, args=(b, c), daemon=True)
                back.start()
                pipe_on(c, b)
                back.join()
            else:  # one question to a connection, so that each answer is read whole
                b.sendall(head.replace(b"\r\n", b"\r\nConnection: close\r\n", 1))
                c.sendall(renamed(b"".join(iter(lambda: b.recv(65536), b"")), real, own))


def run_mcp():
    """Claude's own way into the shared browser: Google's chrome-devtools-mcp, with the browser started when it is first used."""
    argv = shlex.split(os.environ.get("WS_CHROME_MCP") or "npx -y chrome-devtools-mcp@1")
    door = http.server.ThreadingHTTPServer(("127.0.0.1", 0), ToolDoor)
    door.daemon_threads = True
    threading.Thread(target=door.serve_forever, daemon=True).start()
    p = subprocess.Popen(argv + ["--browserUrl", "http://127.0.0.1:%d" % door.server_port, "--no-usage-statistics", "--no-performance-crux"], stdin=subprocess.PIPE)
    try:
        for line in sys.stdin.buffer:
            if b'"tools/call"' in line:
                with contextlib.suppress(Err, OSError):
                    chrome_up()
                    CHROME_USED.touch()
            p.stdin.write(line)
            p.stdin.flush()
        p.stdin.close()
    except (OSError, KeyboardInterrupt):
        p.terminate()
    return p.wait()


# ------------------------------------------------------------------- files

MAX_TEXT = 3 * 2 ** 20
MAX_ZIP = 2 ** 30  # what one "Download as zip" may hold, before it is compressed
ZIP_MARGIN = 2 ** 29  # room that a zip leaves free in the temp folder
ZIP_PREFIX = "ws-zip-"
NO_ROOM = (errno.ENOSPC, errno.EDQUOT)
TRASH = WS_HOME / "trash"
SKIP_DIRS = {"node_modules", ".git", ".ws-uploads", "vendor", ".next", ".nuxt", "dist", "build", "__pycache__", ".venv", "venv", ".cache", "target"}


class Clash(Err):
    """The file changed on disk since the editor read it."""
    code = 409

    def __init__(self, v):
        super().__init__("This file changed on the server", "الملف تغيّر على السيرفر")
        self.data = {"v": v}


def fs_path(s):
    """An absolute path. The panel has a whole terminal, so this guards against mistakes, not against its owner."""
    s = str(s or "")
    if s.startswith("~"):
        s = str(HOME) + s[1:]
    if "\0" in s or not s.startswith("/"):
        raise Err("Bad path", "المسار مش مزبوط")
    return Path(os.path.normpath(s))


def fs_fail(e):
    en = e.strerror or str(e)
    ar = {2: "ما في إشي بهالمسار", 13: "ما في صلاحية على هالملف", 17: "في إشي بنفس الاسم", 28: "التخزين مليان", 39: "المجلد مش فاضي"}.get(e.errno)
    raise Err(en, ar or en)


def fs_ver(st):
    return "%x-%x" % (st.st_mtime_ns, st.st_size)


def repo_of(path):
    """The git folder a path is in, or None."""
    for p in [path] + list(path.parents):
        if (p / ".git").exists():
            return p
        if p == HOME or p == ROOT:
            break
    return None


def git_marks(root):
    """{path: "M" changed | "A" new} for a repo, folders included."""
    rc, out = sh(["git", "-C", str(root), "status", "--porcelain=v1", "-z", "-unormal"], timeout=8, env=GIT_ENV)
    marks, parts = {}, out.split("\0") if rc == 0 else []
    i = 0
    while i < len(parts):
        x = parts[i]
        i += 1
        if len(x) < 4:
            continue
        st, f = x[:2], x[3:].rstrip("/")
        if st[0] in "RC":
            i += 1
        k = "A" if st in ("??", "A ") else "M"
        marks[f] = k
        while "/" in f:
            f = f.rsplit("/", 1)[0]
            if marks.get(f) == "M":
                break
            marks[f] = "M"
    return marks


def fs_list(path):
    p = fs_path(path)
    if p == HOME / "Downloads":
        p.mkdir(exist_ok=True)
    try:
        entries = list(os.scandir(str(p)))[:4000]
    except OSError as e:
        fs_fail(e)
    real = Path(os.path.realpath(str(p)))
    root = repo_of(real)
    marks = P.cached("marks:%s" % root, 4, lambda: git_marks(root)) if root else {}
    pre = "" if not root or real == root else str(real.relative_to(root)) + "/"
    items = []
    for e in entries:
        try:
            e.name.encode("utf-8")
            st, d = e.stat(), e.is_dir()
        except (OSError, UnicodeEncodeError):
            continue
        it = {"n": e.name, "d": d, "s": st.st_size, "m": int(st.st_mtime)}
        if e.is_symlink():
            it["l"] = True
        g = marks.get(pre + e.name)
        if g:
            it["g"] = g
        items.append(it)
    items.sort(key=lambda x: (not x["d"], x["n"].lower()))
    return {"path": str(p), "home": str(HOME), "items": items}


def fs_read(path, v=""):
    p = fs_path(path)
    try:
        st = os.stat(str(p))
        if v and v == fs_ver(st):
            return {"same": True, "v": v}
        if not os.path.isfile(str(p)):
            raise Err("That is a folder", "هاد مجلد")
        if st.st_size > MAX_TEXT:
            raise Err("Too large for the editor (over 3 MB)", "الملف أكبر من 3 ميجا، كبير على المحرر")
        with open(str(p), "rb") as f:
            raw = f.read()
    except OSError as e:
        fs_fail(e)
    res = {"v": fs_ver(st), "size": len(raw), "ro": not os.access(str(p), os.W_OK)}
    if b"\0" in raw[:8000]:
        return dict(res, bin=True)
    try:
        return dict(res, text=raw.decode("utf-8").replace("\r\n", "\n"))
    except UnicodeDecodeError:
        return dict(res, bin=True)


def keep_owner(path, st):
    """Give `path` the owner and group of `st`. False when the panel may not."""
    now = os.stat(path)
    if (now.st_uid, now.st_gid) == (st.st_uid, st.st_gid):
        return True
    try:
        os.chown(path, st.st_uid, st.st_gid)
    except OSError:
        return False
    return True


def write_new(p, raw, st):
    """A new file next to the old one, then in its place. Nothing of it stays behind when that fails."""
    tmp = p.with_name(".%s.%s.tmp" % (p.name[:80], secrets.token_hex(3)))
    try:
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600 if st else 0o644)
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
        if st:
            if not keep_owner(str(tmp), st):
                raise PermissionError
            os.chmod(str(tmp), st.st_mode & 0o7777)  # after the owner: a change of owner clears set-id bits
        os.replace(str(tmp), str(p))
    finally:
        with contextlib.suppress(OSError):
            os.unlink(str(tmp))


def reserve(fd, size):
    """Take the room for a longer text before a byte of the old one changes."""
    if hasattr(os, "posix_fallocate"):
        try:
            os.posix_fallocate(fd, 0, size)
        except OSError as e:
            if e.errno in NO_ROOM:  # anything else: this filesystem cannot reserve
                raise


def write_over(p, raw, st):
    """Write into the file itself, which stays whose it was."""
    try:
        f = open(str(p), "r+b", buffering=0)
    except PermissionError:
        if st.st_uid == os.geteuid():
            raise
        raise Err("This file belongs to another user, so it cannot be saved from here", "هالملف لمستخدم ثاني، عشان هيك ما بنقدر نحفظه من هون")
    with f:
        done = 0
        try:
            if len(raw) > st.st_size:
                reserve(f.fileno(), len(raw))
            while done < len(raw):
                done += f.write(raw[done:])
            f.truncate()
        except OSError:
            if not done:  # nothing of the old text is gone yet: give it its length back
                f.truncate(st.st_size)
            raise


def fs_write(path, text, v):
    """Save a text file. `v` is the version the editor read; "" saves over whatever is there."""
    p = Path(os.path.realpath(str(fs_path(path))))
    raw = text.encode("utf-8", "replace")
    if len(raw) > MAX_TEXT:
        raise Err("Too large", "الملف كبير كثير")
    try:
        st = os.stat(str(p)) if p.exists() else None
        if st and v and v != fs_ver(st):
            raise Clash(fs_ver(st))
        if v and not st:
            raise Clash("")
        if st:
            with open(str(p), "rb") as f:
                head = f.read(65536)
            if head.count(b"\r\n") > head.count(b"\n") / 2:  # keep the file's own line ends
                raw = raw.replace(b"\n", b"\r\n")
        try:
            write_new(p, raw, st)
        except PermissionError:  # the folder is read-only, or a new file cannot have the old one's owner: write in place
            if not st:
                raise
            write_over(p, raw, st)
        return {"v": fs_ver(os.stat(str(p)))}
    except OSError as e:
        fs_fail(e)


def fs_guard(p):
    """Folders that must not vanish by a slip of the finger."""
    real = os.path.realpath(str(p))
    if p in (Path("/"), HOME, ROOT, WS_HOME) or real in {os.path.realpath(str(x)) for x in (HOME, ROOT, WS_HOME)} \
            or str(HOME).startswith(real.rstrip("/") + "/"):
        raise Err("This folder has to stay where it is", "هالمجلد لازم يضل مكانه")
    if p.parent == ROOT or any(os.path.realpath(str(ROOT / n)) == real for n in projects()):
        raise Err("This is a project. Archive it from the Project app instead.", "هاد مشروع. أرشفه من تطبيق المشروع.")


def fs_op(op, d):
    try:
        if op == "empty":
            if TRASH.is_dir():
                shutil.rmtree(str(TRASH))
            return {}
        if op == "restore":
            box = TRASH / re.sub(r"[^0-9a-f-]", "", str(d.get("id") or "x"))
            meta = read_json(box / "meta.json", {})
            if not meta:
                raise Err("Not in the trash", "مش موجود بالسلة")
            dst = Path(meta["from"])
            if os.path.lexists(str(dst)):
                raise Err("Something else has that name now", "في إشي ثاني بنفس الاسم هلأ")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(box / "item"), str(dst))
            shutil.rmtree(str(box), ignore_errors=True)
            return {"path": str(dst)}
        p = fs_path(d.get("path"))
        if op == "mkdir":
            p.mkdir()
        elif op == "new":
            os.close(os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))
        elif op == "trash":
            fs_guard(p)
            st = os.lstat(str(p))
            box = TRASH / ("%s-%s" % (time.strftime("%Y%m%d-%H%M%S"), secrets.token_hex(2)))
            box.mkdir(parents=True, mode=0o700)
            shutil.move(str(p), str(box / "item"))
            write_json(box / "meta.json", {"from": str(p), "at": int(time.time()), "d": (st.st_mode & 0o170000) == 0o040000})
        else:
            to = fs_path(d.get("to"))
            if op == "copy" and to == p:
                stem, dot, ext = p.name.partition(".") if not p.name.startswith(".") else (p.name, "", "")
                n = 2
                while os.path.lexists(str(to)):
                    to = p.with_name("%s %d%s%s" % (stem, n, dot, ext))
                    n += 1
            if os.path.lexists(str(to)):
                raise Err("Something there already has that name", "في إشي هناك بنفس الاسم")
            if str(to).startswith(str(p) + "/"):
                raise Err("A folder cannot go inside itself", "المجلد ما بيصير يدخل جوّا حاله")
            if op == "move":
                fs_guard(p)
                shutil.move(str(p), str(to))
            elif op == "copy":
                shutil.copytree(str(p), str(to), symlinks=True) if p.is_dir() else shutil.copy2(str(p), str(to))
            else:
                raise Err("Unknown action")
        for k in [k for k in P.cache if k.startswith(("marks:", "names:"))]:
            P.cache.pop(k, None)
        return {}
    except shutil.Error as e:
        raise Err(str(e)[:300])
    except OSError as e:
        fs_fail(e)


def fs_trash():
    items = []
    for box in sorted(TRASH.iterdir(), reverse=True) if TRASH.is_dir() else []:
        m = read_json(box / "meta.json", {})
        if m:
            items.append({"id": box.name, "n": os.path.basename(m["from"]), "from": m["from"], "at": m["at"], "d": m.get("d", False)})
    return {"items": items[:300]}


def trash_old():
    """What was deleted a month ago goes for good."""
    for box in list(TRASH.iterdir()) if TRASH.is_dir() else []:
        if read_json(box / "meta.json", {}).get("at", 0) < time.time() - 30 * 86400:
            shutil.rmtree(str(box), ignore_errors=True)


def fs_names(p):
    """Every file below a folder that a person would look for."""
    root = repo_of(Path(os.path.realpath(str(p))))
    if root:
        rc, out = sh(["git", "-C", str(p), "ls-files", "-co", "--exclude-standard", "-z"], timeout=15, env=GIT_ENV)
        if rc == 0:
            return [f for f in dict.fromkeys(out.split("\0")) if f][:40000]
    res = []
    for d, dirs, files in os.walk(str(p)):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        rel = os.path.relpath(d, str(p))
        res += [f if rel == "." else rel + "/" + f for f in files]
        if len(res) > 40000:
            break
    return res


def fs_find(path, q):
    p, q = fs_path(path), (q or "").lower().replace(" ", "")
    hits = []
    for f in P.cached("names:%s" % p, 8, lambda: fs_names(p)):
        low, name = f.lower(), f.rsplit("/", 1)[-1].lower()
        if not q:
            score = len(f)
        elif q in name:
            score = (0 if name.startswith(q) else 40) + len(f) * 0.2
        elif q in low:
            score = 80 + len(f) * 0.2
        else:  # letters in order: "upyts" finds src/users/pay.ts
            at, gaps, last = -1, 0, -1
            for ch in q:
                at = low.find(ch, at + 1)
                if at < 0:
                    break
                gaps += at - last - 1 if last >= 0 else 0
                last = at
            if at < 0:
                continue
            score = 160 + gaps + len(f) * 0.2
        hits.append((score, f))
    hits.sort()
    return {"hits": [{"f": f} for _, f in hits[:40]]}


def fs_grep(path, q):
    p = fs_path(path)
    if len(q or "") < 2:
        return {"hits": []}
    if repo_of(Path(os.path.realpath(str(p)))):
        rc, out = sh(["git", "-C", str(p), "grep", "-nIiF", "--untracked", "-z", "-e", q], timeout=15, env=GIT_ENV)
    else:
        rc, out = sh(["grep", "-rnIiF", "-Z"] + ["--exclude-dir=" + d for d in sorted(SKIP_DIRS)] + ["-e", q, "."], cwd=p, timeout=15)
    hits = []
    for line in out.split("\n")[:400]:
        m = re.match(r"^(.*?)\0(\d+)[\0:](.*)$", line)
        if m:
            f = m.group(1)[2:] if m.group(1).startswith("./") else m.group(1)
            t = m.group(3).strip()
            at = max(0, t.lower().find(q.lower()) - 30)
            hits.append({"f": f, "l": int(m.group(2)), "t": ("…" if at else "") + t[at:at + 160]})
    return {"hits": hits[:200]}


def zip_plan(p):
    """The files that go into a zip of this folder, as (path, name inside), and their size together."""
    temp, files, total = os.path.realpath(tempfile.gettempdir()), [], 0
    for d, dirs, names in os.walk(str(p)):
        dirs[:] = [x for x in dirs if x not in ("node_modules", ".git")]
        if os.path.realpath(d) == temp:  # an archive that is being made must not go into one
            names = [x for x in names if not x.startswith(ZIP_PREFIX)]
        for f in names:
            full = os.path.join(d, f)
            with contextlib.suppress(OSError):
                st = os.lstat(full)
                if stat.S_ISREG(st.st_mode):
                    files.append((full, os.path.join(p.name, os.path.relpath(full, str(p))), st.st_size))
                    total += st.st_size
    return files, total


def zip_fits(total):
    """Refuse before anything is written: the temp folder shares its room with what is live on this server."""
    mb = (total + (1 << 20) - 1) >> 20
    if total > MAX_ZIP:
        raise Err("This folder is %d MB, and a zip download stops at %d MB. Download the folders inside it one by one." % (mb, MAX_ZIP >> 20),
                  "حجم هالمجلد %d ميجا، والتنزيل المضغوط آخره %d ميجا. نزّل المجلدات اللي جواه واحد واحد." % (mb, MAX_ZIP >> 20))
    disk = shutil.disk_usage(tempfile.gettempdir())
    room = max(0, disk.free - min(ZIP_MARGIN, disk.total // 4))  # a small temp folder keeps a quarter free
    if total > room:
        raise Err("This folder is %d MB, and the temp folder has room for only %d MB." % (mb, room >> 20),
                  "حجم هالمجلد %d ميجا، ومجلد الملفات المؤقتة ما بوسع غير %d ميجا." % (mb, room >> 20))


def zip_add(z, full, name, size):
    """One file, no further than the size it had when the sizes were added up."""
    info = zipfile.ZipInfo.from_file(full, name)
    info.compress_type, info._compresslevel = z.compression, z.compresslevel  # as z.write sets them
    with open(full, "rb") as src, z.open(info, "w") as dst:
        while size > 0:
            chunk = src.read(min(size, 1 << 18))
            if not chunk:
                break
            dst.write(chunk)
            size -= len(chunk)


def fs_zip(files, out):
    failed = False  # a flag, not the error: a kept error would keep the half-written archive open
    try:
        # our own file object: it is closed even when the zip cannot be
        with open(out, "wb") as f, zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED, compresslevel=4) as z:
            for item in files:
                try:
                    zip_add(z, *item)
                except ValueError:  # a date that a zip cannot hold
                    pass
                except OSError as e:  # a file that cannot be read is left out
                    if e.errno in NO_ROOM:
                        failed = True
                        break
    except (OSError, ValueError):  # closing a zip that could not be written raises either
        failed = True
    if failed:
        raise Err("Could not write the zip file. The temp folder may be full.", "ما قدرت أكتب الملف المضغوط. يمكن مجلد الملفات المؤقتة مليان.")


def fs_pack(p):
    """A zip of the folder in the temp folder. One at a time, so that each sees the room the last one left."""
    with locked("zip"):
        files, total = zip_plan(p)
        zip_fits(total)
        fd, tmp = tempfile.mkstemp(prefix=ZIP_PREFIX, suffix=".zip")
        os.close(fd)
        try:
            fs_zip(files, tmp)
        except BaseException:
            os.unlink(tmp)
            raise
    return tmp


# ------------------------------------------------------------------ memory

def memory_dir(path, label="default"):
    """Where Claude Code keeps its own notes about a project (its docs: ~/.claude/projects/<project>/memory)."""
    real = Path(os.path.realpath(str(path)))
    rc, out = sh(["git", "-C", str(real), "rev-parse", "--path-format=absolute", "--git-common-dir"], timeout=5, env=GIT_ENV)
    root = Path(out.strip()).parent if rc == 0 and out.strip().endswith("/.git") else real
    base = HOME / ".claude" if label == "default" else acct_dir(label)
    return base / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(root)) / "memory"


def api_memory(p):
    def doc(path):
        r = {"path": str(path), "text": "", "v": ""}
        if path.is_file():
            with contextlib.suppress(Err):
                x = fs_read(str(path))
                r.update(text=x.get("text", ""), v=x["v"])
        return r
    res = {"all": doc(HOME / ".claude" / "CLAUDE.md"), "project": None, "own": [], "brief": ""}
    if p:
        c, folder = cfg(need_project(p)), ROOT / p
        name = "CLAUDE.md" if (folder / "CLAUDE.md").is_file() or not (folder / "AGENTS.md").is_file() else "AGENTS.md"
        res["project"] = dict(doc(folder / name), name=name)
        res["brief"] = c["brief"]
        d = memory_dir(folder, c["account"])
        if d.is_dir():
            for f in sorted(d.glob("*.md"), key=lambda f: (f.name != "MEMORY.md", -f.stat().st_mtime))[:100]:
                x = doc(f)
                res["own"].append(dict(x, n=f.name, m=int(f.stat().st_mtime)))
    return res


# ------------------------------------------------------------------- tools

DEB = "$(dpkg --print-architecture)"
TOOLS = [  # id, name, what it is (two languages), command that proves it is there, how to install it
    ("chrome", "Google Chrome", "The shared browser, for you and Claude", "المتصفح المشترك، إلك ولـ Claude", "",
     "d=$(mktemp -d) && curl -fsSLo $d/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_%s.deb && apt_safe $d/chrome.deb xvfb fonts-noto-core" % DEB),
    ("node", "Node.js", "JavaScript, npm and npx", "جافاسكربت و npm و npx", "node --version",
     "curl -fsSL https://deb.nodesource.com/setup_lts.x | sudo env NEEDRESTART_SUSPEND=1 bash - && apt_safe nodejs"),
    ("docker", "Docker", "Containers and docker compose", "كونتينرات و docker compose", "docker --version",
     "curl -fsSL https://get.docker.com | sudo env NEEDRESTART_SUSPEND=1 sh && sudo usermod -aG docker $USER"),
    ("php", "PHP and Composer", "With the extensions Laravel needs", "مع الإضافات اللي بدها ياها Laravel", "php --version",
     "apt_safe php-cli php-mbstring php-xml php-curl php-zip php-sqlite3 php-mysql php-pgsql composer"),
    ("uv", "Python with uv", "Python versions and packages, fast", "نسخ بايثون وحزمه بسرعة", "uv --version", "curl -LsSf https://astral.sh/uv/install.sh | sh"),
    ("bun", "Bun", "A fast JavaScript runtime", "مشغّل جافاسكربت سريع", "bun --version", "curl -fsSL https://bun.sh/install | bash"),
    ("pnpm", "pnpm", "Saves disk when you have many projects", "بيوفّر تخزين لما تكثر المشاريع", "pnpm --version", "sudo npm install -g pnpm"),
    ("go", "Go", "The Go language", "لغة Go", "go version", "apt_safe golang-go"),
    ("psql", "PostgreSQL client", "Talk to Postgres databases", "للاتصال بقواعد Postgres", "psql --version", "apt_safe postgresql-client"),
    ("mysql", "MySQL client", "Talk to MySQL and MariaDB", "للاتصال بقواعد MySQL و MariaDB", "mysql --version", "apt_safe default-mysql-client"),
    ("redis", "Redis tools", "redis-cli", "أداة redis-cli", "redis-cli --version", "apt_safe redis-tools"),
    ("sqlite", "SQLite", "Open .db files", "بيفتح ملفات ‎.db", "sqlite3 --version", "apt_safe sqlite3"),
    ("rg", "Everyday tools", "ripgrep, jq, htop, zip and a compiler", "ripgrep و jq و htop و zip ومترجم", "rg --version",
     "apt_safe ripgrep jq htop zip unzip tree build-essential"),
    ("ffmpeg", "Photos and video", "ffmpeg and ImageMagick", "ffmpeg و ImageMagick", "ffmpeg -version", "apt_safe ffmpeg imagemagick"),
    ("vercel", "Vercel", "Deploy to Vercel", "نشر على Vercel", "vercel --version", "sudo npm install -g vercel"),
    ("wrangler", "Cloudflare Wrangler", "Deploy to Cloudflare", "نشر على Cloudflare", "wrangler --version", "sudo npm install -g wrangler"),
]


def tools_list():
    def look(t):
        t = t[:5] + (t[5].replace("apt_safe ", "sudo apt install "),)  # what the person reads before saying yes
        if t[0] == "chrome":
            b = chrome_bin()
            v = sh([b, "--version"], timeout=20)[1].strip() if b else ""
        else:
            argv = t[4].split()
            if not shutil.which(argv[0]):
                return dict(id=t[0], name=t[1], en=t[2], ar=t[3], v="", cmd=t[5])
            v = sh(argv, timeout=20)[1].strip()
        m = re.search(r"\d+(?:\.\d+)+", v)
        return dict(id=t[0], name=t[1], en=t[2], ar=t[3], v=m.group(0) if m else "yes" if v else "", cmd=t[5])
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        return list(ex.map(look, TOOLS))


def tool_install(tid):
    t = next((t for t in TOOLS if t[0] == tid), None)
    if not t:
        raise Err("No such tool", "ما في أداة بهالاسم")
    script = APT_SAFE + ("echo '[ws] Installing %s. It may ask for your server password.'; echo; if %s; then echo; echo '[ws] Done.'; "
              "else echo; echo '[ws] This did not finish. The reason is above.'; fi; read -r -p '[ws] Press Enter to close. ' _" % (t[1], t[5]))
    return open_window("tool-" + tid, [shutil.which("bash") or "/bin/bash", "-lic", script])


# ------------------------------------------- your own address (`ws domain`)
#
# The panel itself listens on this machine only. A web server in front of it holds the certificate: Caddy when
# the server is empty, or the nginx, Apache or Caddy that already runs your sites.

DOMAIN_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]$")
CADDY = """apt_safe debian-keyring debian-archive-keyring apt-transport-https curl gnupg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list >/dev/null
sudo chmod o+r /usr/share/keyrings/caddy-stable-archive-keyring.gpg /etc/apt/sources.list.d/caddy-stable.list
apt_safe caddy"""
ACME = "/var/www/ws-acme"  # Let's Encrypt looks here to see that the name is yours
NGINX_80 = """# Written by ws: the workspace panel. Nothing else in nginx was changed.
server {
%s    server_name %s;
    location ^~ /.well-known/acme-challenge/ { root %s; }
    location / { return 301 https://$host$request_uri; }
}
"""
NGINX_443 = """
map $http_upgrade $ws_panel_connection { default upgrade; '' close; }
server {
%s    server_name %s;
    ssl_certificate %s/fullchain.pem;
    ssl_certificate_key %s/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    location / {
        proxy_pass http://127.0.0.1:%d;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $ws_panel_connection;
        proxy_read_timeout 1h;
        proxy_send_timeout 1h;
        proxy_buffering off;
        proxy_request_buffering off;
        client_max_body_size 4g;
    }
}
"""
APACHE_80 = """# Written by ws: the workspace panel. No other site was changed.
<VirtualHost %s>
    ServerName %s
    Alias /.well-known/acme-challenge/ %s/.well-known/acme-challenge/
    <Directory %s>
        Require all granted
    </Directory>
    RedirectMatch 301 ^/(?!\\.well-known/acme-challenge/)(.*)$ https://%s/$1
</VirtualHost>
"""
APACHE_443 = """<VirtualHost %s>
    ServerName %s
    SSLEngine on
    SSLCertificateFile %s/fullchain.pem
    SSLCertificateKeyFile %s/privkey.pem
    ProxyPreserveHost On
    ProxyTimeout 3600
    ProxyPass /api/chrome/ws ws://127.0.0.1:%d/api/chrome/ws
    ProxyPass / http://127.0.0.1:%d/
    ProxyPassReverse / http://127.0.0.1:%d/
</VirtualHost>
"""


def domain_name(x):
    """panel.example.com out of whatever was typed. "auto" stands for the free address."""
    x = re.sub(r"^[a-z]+://", "", (x or "").strip().lower()).split("/")[0].rstrip(".")
    if x in ("", "auto"):
        return "auto"
    with contextlib.suppress(UnicodeError):
        x = x.encode("idna").decode()
    if not DOMAIN_RE.match(x):
        raise Err("That is not a domain. Write it like panel.example.com", "هاد مش دومين. اكتبه هيك: panel.example.com")
    return x


def lookup(name):
    """The addresses a name points to, asked past this server's own memory of it."""
    with contextlib.suppress(OSError, ValueError, http.client.HTTPException):
        with urllib.request.urlopen("https://dns.google/resolve?type=A&name=" + urllib.parse.quote(name), timeout=6) as r:
            return [a["data"] for a in json.loads(r.read()).get("Answer", []) if a.get("type") == 1]
    with contextlib.suppress(OSError):
        return sorted({a[4][0] for a in socket.getaddrinfo(name, 443, socket.AF_INET, socket.SOCK_STREAM)})
    return []


def as_root(cmd, text=None):
    """Run something as root in this terminal. `cmd` is a list, or lines for bash."""
    root = os.geteuid() == 0
    if isinstance(cmd, str):
        argv = ["bash", "-c", "set -o pipefail\n" + ("sudo() { \"$@\"; }\n" if root else "") + APT_SAFE + cmd]
    else:
        argv = ([] if root else ["sudo"]) + cmd
    return subprocess.run(argv, input=(text if isinstance(text, bytes) else text.encode()) if text is not None else None, stdout=subprocess.DEVNULL if text is not None else None).returncode == 0


def root_out(cmd):
    return sh(([] if os.geteuid() == 0 else ["sudo"]) + cmd)


def web_reload(prog):
    """Make a web server read its settings again. The sites it serves stay up meanwhile."""
    if os.path.isdir("/run/systemd/system"):
        return as_root(["systemctl", "reload", prog])
    return as_root({"nginx": ["nginx", "-s", "reload"], "apache2": ["apache2ctl", "graceful"]}.get(prog) or ["caddy", "reload", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile"])


def root_file(path, text):
    if not as_root(["tee", path], text):
        raise Err("Could not write %s" % path)


def root_read(path):
    """The bytes of a file that may need root to read, and nothing else: no warning of sudo can get into them."""
    rc, out, err = run_apart(([] if os.geteuid() == 0 else ["sudo"]) + ["cat", path])
    if rc:
        raise Err("Could not read %s, so nothing was changed: %s" % (path, err or "exit %d" % rc))
    return out


def root_copy(src, dst):
    """A copy made by the system, with owner, mode and times. What is in the file never passes through this program."""
    if not as_root(["cp", "-p", src, dst]):
        raise Err("Could not copy %s to %s" % (src, dst))


CADDY_MAIN, CADDY_OURS = "/etc/caddy/Caddyfile", "/etc/caddy/ws.caddy"
CADDY_OFF = "# Written by ws: the panel is off the internet.\n"


def caddy_line():
    """The one line of ours in the owner's Caddyfile."""
    return b"import " + CADDY_OURS.encode()


def caddy_check():
    return as_root(["caddy", "validate", "--config", CADDY_MAIN, "--adapter", "caddyfile"])


def caddy_on(name, owner):
    """Give the panel its own file and one line in the Caddyfile to read it. When a write fails or Caddy refuses the result, both go back."""
    old = root_read(CADDY_MAIN) if os.path.exists(CADDY_MAIN) else None
    ours = root_read(CADDY_OURS) if os.path.exists(CADDY_OURS) else None
    if owner:
        print("\nCaddy already serves your sites here. The panel gets its own file, %s, and one line at the end of your Caddyfile "
              "to read it.\nYour Caddyfile as it is now is kept as Caddyfile.before-ws.\n" % CADDY_OURS, flush=True)
        if not caddy_check():
            raise Err("Caddy already has a problem in its own settings (see above), so nothing was changed. Fix that first.")
    text, copy = old or b"", CADDY_MAIN + ".before-ws"
    example = not owner and b"The Caddyfile is an easy way" in text  # the file that comes with the package
    change = example or caddy_line() not in text
    # An empty Caddyfile next to an older copy is what a failed write leaves behind: that copy is the one to keep.
    copied = change and old is not None and bool(text.strip() or not os.path.exists(copy))
    if copied:
        root_copy(CADDY_MAIN, copy)
    try:
        root_file(CADDY_OURS, "# Written by ws: the workspace panel.\n%s {\n\treverse_proxy 127.0.0.1:%d\n}\n" % (name, PORT))
        if example:
            root_file(CADDY_MAIN, b"# Your own sites can go in this file too: https://caddyserver.com/docs/caddyfile\n" + caddy_line() + b"\n")
        elif change:
            root_file(CADDY_MAIN, text + (b"" if text.endswith(b"\n") or not text else b"\n") + b"\n" + caddy_line() + b"\n")
        if caddy_check():
            return
        why = "Caddy does not accept its settings (see above)"
    except Err as e:
        why = str(e)
    if copied:
        root_copy(copy, CADDY_MAIN)
    elif change and old is not None:
        root_file(CADDY_MAIN, old)
    elif change:
        as_root(["rm", "-f", CADDY_MAIN])
    if ours is not None:
        root_file(CADDY_OURS, ours)
    else:
        as_root(["rm", "-f", CADDY_OURS])
    raise Err("%s. Your Caddyfile is back as it was." % why)


def caddy_without(text):
    """The Caddyfile without our line. Everything else stays byte for byte."""
    added = b"\n" + caddy_line() + b"\n"  # as caddy_on puts it after the owner's last line
    if text.endswith(b"\n" + added):
        return text[:-len(added)]
    return b"\n".join(l for l in text.split(b"\n") if l.strip() != caddy_line())


def caddy_off():
    """Take the panel out of Caddy. Our file says nothing from the first step on, so Caddy only ever checks and reads
    the state that stays. Our line leaves the Caddyfile when Caddy accepts the file without it."""
    root_file(CADDY_OURS, CADDY_OFF)
    if not shutil.which("caddy"):
        return  # nothing serves it, and nothing could check a change to the Caddyfile
    rest = caddy_cut()
    if rest is None and not caddy_check():
        print("Caddy does not accept its settings (see above), so it was not asked to read them again. Your Caddyfile is as it was.")
        return
    if not web_reload("caddy"):
        print("Caddy did not read its settings again (see above). %s" % (
            "The panel's file says nothing now." if rest is None else
            "Your Caddyfile no longer names the panel. Two copies of it are kept: Caddyfile.ws-off and Caddyfile.before-ws"))
        return
    if rest is not None:  # a line of yours that reads *.caddy may still look for our file: then it stays, and says nothing
        as_root(["rm", "-f", CADDY_MAIN + ".before-ws", CADDY_MAIN + ".ws-off"] + ([] if b".caddy" in rest else [CADDY_OURS]))


def caddy_cut():
    """Write the Caddyfile without our line. Returns what was written, or None with the file as it was."""
    try:
        text = root_read(CADDY_MAIN)
    except Err:
        return None
    rest = caddy_without(text)
    if rest == text or not any(l.strip() and not l.lstrip().startswith(b"#") for l in rest.split(b"\n")):  # no sites of yours in it
        return None
    keep = CADDY_MAIN + ".ws-off"  # the file as it is now: Caddyfile.before-ws may be older than the owner's last change
    root_copy(CADDY_MAIN, keep)
    try:
        root_file(CADDY_MAIN, rest)
        if caddy_check():
            return rest
        why = "Caddy does not accept your Caddyfile without the panel's line (see above)"
    except Err as e:
        why = str(e)
    root_copy(keep, CADDY_MAIN)
    as_root(["rm", "-f", keep])
    print("%s, so the file is back as it was." % why)
    return None


def web_owner():
    """The program that answers on ports 80 and 443: "", "nginx", "apache2", "caddy", "docker-proxy"..."""
    held = {}
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        with contextlib.suppress(OSError, IndexError, ValueError):
            with open(f) as h:
                for l in h.readlines()[1:]:
                    b = l.split()
                    if b[3] == "0A" and int(b[1].rsplit(":", 1)[1], 16) in (80, 443):
                        held["socket:[%s]" % b[9]] = 1
    if not held:
        return ""
    out = root_out(["find", "/proc", "-maxdepth", "4", "-path", "/proc/[0-9]*/fd/*", "-type", "l", "-printf", "%p %l\\n"])[1]
    pids = {m.group(1) for m in re.finditer(r"^/proc/(\d+)/fd/\d+ (socket:\[\d+\])$", out, re.M) if m.group(2) in held}
    names = []
    for p in sorted(pids, key=int):
        with contextlib.suppress(OSError):
            with open("/proc/%s/comm" % p) as f:
                names.append(f.read().strip())
    return " and ".join(OrderedDict.fromkeys(names)) or "?"


def wait_dns(name, ip):
    """Wait until the name points here. False when the person chooses to go on without it."""
    told = ""
    while True:
        got = lookup(name)
        if ip and ip in got:
            print("  ok  %s points to this server" % name, flush=True)
            return True
        if ",".join(got) + "?" != told:
            told = ",".join(got) + "?"
            print("\n%s %s\n" % (name, "points to %s, not to this server." % ", ".join(got) if got else "does not point anywhere yet."))
            print("Where you bought the domain, open its DNS settings and add this one record. Leave the records that are there as they are:\n")
            first = name.split(".")[0] if name.count(".") > 1 else "@"
            print("    Type   A\n    Name   %s        (or the whole name, if it asks for that: %s)\n    Value  %s\n" % (first, name, ip or "the address of this server"))
            if got and got[0].startswith(("104.", "172.6", "188.114.")):
                print("It looks like Cloudflare's proxy is on for this name. Switch it to “DNS only” (the grey cloud).\n")
            print("Checking every 10 seconds. Press Enter to check now, or type s and Enter to go on without it.", flush=True)
        if select.select([sys.stdin], [], [], 10)[0]:
            line = sys.stdin.readline()
            if not line or line.strip().lower() == "s":
                return False


def conf_words(text):
    return [w for w in re.findall(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|#[^\n]*|[{};]|(?:\\.|\$\{\w+\}|[^\s{};\\])+', text) if not w.startswith("#")]


def nginx_sites(dump):
    """The sites of nginx in the order that it reads them, and the folders it reads them from. `dump` is what `nginx -T` prints:
    all the files, one after another. A site: {"file", "names", "listen": {socket: its words}}."""
    parts = re.split(r"^# configuration file (\S+):\n", dump, flags=re.M)
    files, sites, globs, ctx = OrderedDict(), [], [], []
    for path, text in zip(parts[1::2], parts[2::2]):
        files.setdefault(path, text)
    top = next(iter(files), "")

    def socket_name(a):
        if a.isdigit():
            a = "*:" + a
        elif not a.startswith("unix:") and (a.endswith("]") or ":" not in a):
            a += ":80"
        return re.sub(r"^0\.0\.0\.0:", "*:", a)

    def walk(path, depth):
        said = []
        for w in conf_words(files[path]):
            if w == "{":
                ctx.append(said[0] if said else "")
                if ctx == ["http", "server"]:
                    sites.append({"file": path, "names": [], "listen": {}})
            elif w == "}":
                ctx[-1:] = []
            elif w != ";":
                said.append(w.strip("\"'"))
                continue
            elif said and said[0] == "include" and len(said) > 1 and depth < 12:
                pat = os.path.join(os.path.dirname(top), said[1])
                if ctx == ["http"]:
                    globs.append(pat)
                for x in sorted(x for x in files if fnmatch.fnmatchcase(x, pat) and x.count("/") == pat.count("/") and x != path):
                    walk(x, depth + 1)
            elif ctx == ["http", "server"] and len(said) > 1:
                if said[0] == "listen":
                    sites[-1]["listen"][socket_name(said[1])] = said[2:]
                elif said[0] == "server_name":
                    sites[-1]["names"] += said[1:]
            said = []
    if top:
        walk(top, 0)
    for x in sites:
        x["listen"] = x["listen"] or {"*:80": []}
    return sites, globs


def nginx_robbed(sites, path, sockets):
    """The sockets where the panel's block, by its place in the order, would get every visitor whose address names no site of yours.
    nginx gives those to the site that is marked default_server, or else to the first one that it reads."""
    at = next((i for i, x in enumerate(sites) if x["file"] == path), 0)
    res = []
    for k in sockets:
        others = [(i, x["listen"][k]) for i, x in enumerate(sites) if x["file"] != path and k in x["listen"]]
        if others and at < others[0][0] and not any("default_server" in o or "default" in o for _, o in others):
            res.append(k)
    return res


def apache_hosts(dump):
    """{"*:80": the file that answers for unknown names there} out of `apache2ctl -S`. "" when there is one site only."""
    res, cur = {}, ""
    for l in dump.splitlines():
        m = re.match(r"^(\S+:\d+)\s+(.*)$", l)
        if m:
            cur = m.group(1)
            res[cur] = "" if "is a NameVirtualHost" in m.group(2) else (re.search(r"\((/[^:]+):\d+\)", l) or [0, ""])[1]
        elif "default server" in l and cur:
            res[cur] = (re.search(r"\((/[^:]+):\d+\)", l) or [0, ""])[1]
    return res


NGINX_SPOTS = ("/etc/nginx/sites-enabled/zz-ws-panel.conf", "/etc/nginx/conf.d/zz-ws-panel.conf")  # zz: read last, so that your sites come first
APACHE_SPOT = "/etc/apache2/sites-available/zz-ws-panel.conf"
BY_HAND = "Add the panel there by hand: %s -> http://127.0.0.1:%d, with WebSockets on."


def answers(port):
    """Is there a site on this port of ours: plainly on 80, over TLS on 443?"""
    try:
        with socket.create_connection(("127.0.0.1", port), 3) as t:
            if port == 443:
                ssl._create_unverified_context().wrap_socket(t, server_hostname="ws-check.invalid").close()
        return True
    except ssl.SSLError as e:
        return "WRONG_VERSION" not in str(e).upper()  # that is a port with nothing but plain http on it: no site that anyone could open
    except OSError:
        return False


def web_out():
    """Take the panel's file out of nginx and Apache again."""
    spots = [x for x in NGINX_SPOTS if os.path.exists(x)]
    if spots:
        as_root(["rm", "-f"] + spots)
        web_reload("nginx")
    if os.path.exists(APACHE_SPOT):
        root_out(["a2dissite", "-q", "zz-ws-panel"])
        as_root(["rm", "-f", APACHE_SPOT])
        web_reload("apache2")


def web_site(owner, name):
    """Add the panel to the nginx or Apache that already serves your sites: one new file, checked before it counts."""
    print("\n%s already serves your sites here. The panel gets one new file, and none of your files is changed.\n" % ("nginx" if owner == "nginx" else "Apache"), flush=True)
    had = any(os.path.exists(x) for x in NGINX_SPOTS + (APACHE_SPOT,))
    try:
        web_add(owner, name)
    except (Err, KeyboardInterrupt):
        if not had:
            print("\nTaking the panel out again ...", flush=True)
            web_out()
        raise


def web_add(owner, name):
    nginx, title = owner == "nginx", "nginx" if owner == "nginx" else "Apache"
    test, cert = ["nginx", "-t"] if nginx else ["apache2ctl", "configtest"], "/etc/letsencrypt/live/" + name
    rc, out = root_out(test)
    if "command not found" in out or rc == 127:  # a hosting panel's own nginx or Apache: aaPanel, Plesk and the like
        raise Err("This %s is not in the usual place, so its settings are left alone. " % title + BY_HAND % (name, PORT))
    if rc:
        raise Err("%s already has a problem in its own settings, so nothing was changed. Fix that first:\n%s" % (title, out.strip()))
    robs = "%s would send the panel every visitor whose address none of your sites lists, so nothing was changed.\n%%s\n%s" % (title, BY_HAND % (name, PORT))

    def put(text):
        """Write our file and let it count, or put things back as they were."""
        old = root_out(["cat", path])[1] if os.path.exists(path) else None
        root_file(path, text)
        rc, out = root_out(test)
        if rc:
            root_file(path, old) if old is not None else as_root(["rm", "-f", path])
            raise Err("%s does not accept the new file. It was taken out again, and your sites were not touched:\n%s" % (title, out.strip()))
        if not web_reload(owner):
            raise Err("%s did not reload. Your sites go on as before." % title)
        time.sleep(1.5)  # the new settings take over while the old ones finish what they were doing

    def reachable():
        """Does our file answer for this name? Better to know before Let's Encrypt is asked, which allows few mistakes."""
        word = secrets.token_hex(8)
        spot = ACME + "/.well-known/acme-challenge/ws-" + word
        as_root(["mkdir", "-p", os.path.dirname(spot)])
        root_file(spot, word)
        try:
            for _ in range(12):
                for ip in ["127.0.0.1"] + [x[:-3] for x in socks80 if x[0].isdigit()]:
                    with contextlib.suppress(OSError, http.client.HTTPException):
                        c = http.client.HTTPConnection(ip, 80, timeout=4)
                        c.request("GET", "/.well-known/acme-challenge/ws-" + word, headers={"Host": name})
                        if c.getresponse().read(200).decode("utf-8", "replace").strip() == word:
                            return True
                time.sleep(0.5)
        finally:
            as_root(["rm", "-f", spot])
        return False

    as_root(["mkdir", "-p", ACME])
    if nginx:
        sites, globs = nginx_sites(root_out(["nginx", "-T"])[1])
        theirs = [x for x in sites if x["file"] not in NGINX_SPOTS]

        def sockets(port):
            """Where the panel listens: on every address, and where your sites listen on one address of their own, there too.
            On IPv6 only where a site of yours already does: a new door there would catch visitors who now come by IPv4."""
            have = {k: o for x in theirs for k, o in x["listen"].items() if k.endswith(":" + port) and not k.startswith("unix:")}
            every, six = "*:" + port, "[::]:" + port
            own = sorted(k for k in have if k not in (every, six) and not re.match(r"^(127\.|\[::1\])", k))
            if every not in have and "ipv6only=off" not in have.get(six, []):
                if any(k[0].isdigit() for k in own):  # nginx cannot go from one address to all of them without a restart
                    return ([six] if six in have else []) + own
                if any(k[0].isdigit() for k in have):
                    raise Err("Your sites on port %s listen on this machine only, so something else stands in front of them. " % port + BY_HAND % (name, PORT))
            return ([six] if six in have else []) + ([] if "ipv6only=off" in have.get(six, []) else [every]) + own
        socks80, socks443 = sockets("80"), sockets("443")
        lines = lambda socks, more="": "".join("    listen %s%s;\n" % (re.sub(r"^\*:", "", k), more) for k in socks)
        text80 = NGINX_80 % (lines(socks80), name, ACME)
        path = next((x for x in NGINX_SPOTS if os.path.exists(x)), "")
        for spot in [path] if path else [x for x in NGINX_SPOTS if any(fnmatch.fnmatchcase(x, g) for g in globs)]:
            if not path:
                root_file(spot, text80)  # on the disk only: nginx goes on with what it has until it is told to look
            rc, out = root_out(["nginx", "-T"])
            if rc == 0 and not nginx_robbed(nginx_sites(out)[0], spot, socks80 + socks443):
                path = spot
                break
            if not path:
                as_root(["rm", "-f", spot])
        else:
            raise Err(robs % "Write default_server at the listen lines of your main site and run this again, or:" if globs else
                      "This nginx reads no folder of sites. " + BY_HAND % (name, PORT))
        # A door that was shut until now: whoever knocks there for one of your sites must not get the panel. This block comes first
        # in our file, so it answers for the names that nobody has. A site that you add later is read before it, and takes over.
        v = tuple(int(x) for x in (re.search(r"nginx/(\d+)\.(\d+)\.(\d+)", root_out(["nginx", "-v"])[1]) or re.match("()()()", "")).groups() if x)
        shut = "    ssl_reject_handshake on;\n" if v >= (1, 19, 4) else "    ssl_certificate %s/fullchain.pem;\n    ssl_certificate_key %s/privkey.pem;\n    return 444;\n" % (cert, cert)
        new = [[k for k in x if not any(k in y["listen"] for y in theirs)] for x in (socks80, socks443)]
        guard80 = "server {\n%s    server_name _;\n    return 444;\n}\n" % lines(new[0]) if new[0] else ""
        guard443 = "server {\n%s    server_name _;\n%s}\n" % (lines(new[1], " ssl"), shut) if new[1] else ""
        text80 = guard80 + text80
        text = text80 + guard443 + NGINX_443 % (lines(socks443, " ssl"), name, cert, cert, PORT)
    else:
        path, before = APACHE_SPOT, {k: v for k, v in apache_hosts(root_out(["apache2ctl", "-S"])[1]).items() if "zz-ws-panel" not in v}

        def sockets(port):
            have = [k for k in before if k.endswith(":" + port)]
            if not have and not os.path.exists(path) and answers(int(port)):  # its main settings are the site: a virtual host would take that over
                raise Err(robs % "Your site is not in a <VirtualHost> of its own.")
            return ["*:" + port] if "*:" + port in have or not have else sorted(have)
        socks80, socks443 = sockets("80"), sockets("443")
        text80 = APACHE_80 % (" ".join(socks80), name, ACME, ACME, name)
        # port 443 was shut until now: whoever knocks there for one of your sites gets a no, and not the panel
        guard = "" if any(k in before for k in socks443) else ("<VirtualHost %s>\n    ServerName ws-nobody.invalid\n    SSLEngine on\n    SSLCertificateFile %s/fullchain.pem\n"
                 "    SSLCertificateKeyFile %s/privkey.pem\n    Redirect 403 /\n</VirtualHost>\n" % (" ".join(socks443), cert, cert))
        text = text80 + guard + APACHE_443 % (" ".join(socks443), name, cert, cert, PORT, PORT, PORT)
        root_out(["a2enmod", "-q", "proxy", "proxy_http", "proxy_wstunnel", "alias", "ssl"])  # not rewrite or headers: with those, a sleeping .htaccess of yours would wake up
        if not os.path.exists(path):
            root_file(path, text80 + text80.replace(" ".join(socks80), " ".join(socks443)))  # on the disk only, to see what Apache would make of it
            root_out(["a2ensite", "-q", "zz-ws-panel"])
            after = apache_hosts(root_out(["apache2ctl", "-S"])[1])
            if any("zz-ws-panel" in after.get(k, "zz-ws-panel") and k in before for k in socks80 + socks443):
                raise Err(robs % "Another file is read after the panel's.")
    if not as_root(["test", "-e", cert + "/fullchain.pem"]):
        put(text80)
        if not reachable():
            raise Err("Requests for %s do not reach the panel's file in %s. Another of your sites may answer for every name." % (name, title))
        if not shutil.which("certbot") and not as_root("apt_safe certbot"):
            raise Err("certbot was not installed, so there is no certificate. When it is there, run this again: ws domain %s" % name)
        if not as_root(["certbot", "certonly", "--webroot", "-w", ACME, "-d", name, "--non-interactive", "--agree-tos", "--register-unsafely-without-email",
                        "--deploy-hook", "systemctl reload %s" % owner]):
            raise Err("The certificate did not arrive (see above). When that is fixed, run this again: ws domain %s" % name)
    put(text)
    for _ in range(12):  # a last look, while it is still easy to take it out
        for ip in ["127.0.0.1"] + [x[:-4] for x in socks443 if x[0].isdigit()]:
            with contextlib.suppress(OSError):
                with ssl._create_unverified_context().wrap_socket(socket.create_connection((ip, 443), 4), server_hostname=name) as t:
                    t.sendall(("GET /api/hello HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n" % name).encode())
                    if b"passkey" in b"".join(iter(lambda: t.recv(4096), b"")):
                        return
        time.sleep(0.5)
    raise Err("%s took the new file, but %s does not answer on port 443." % (title, name))


def cmd_domain(name):
    if name == "off":
        return domain_off()
    name, ip = domain_name(name), public_ip()
    if name == "auto":
        if not ip:
            raise Err("Could not find this server's address on the internet")
        name = ip.replace(".", "-") + ".sslip.io"
    if not panel_ready():
        raise Err("Run `ws setup` first: the panel needs a password before it goes on the internet")
    print("Putting the panel on https://%s\n" % name, flush=True)
    wait_dns(name, ip)
    if os.geteuid() != 0 and subprocess.call(["sudo", "-v"]) != 0:
        raise Err("This needs a user that may use sudo")
    if shutil.which("ufw") and "Status: active" in sh(([] if os.geteuid() == 0 else ["sudo"]) + ["ufw", "status"])[1]:
        as_root(["ufw", "allow", "80/tcp"])
        as_root(["ufw", "allow", "443/tcp"])
    if shutil.which("firewall-cmd") and as_root(["firewall-cmd", "--state"]):
        for keep in ([], ["--permanent"]):  # now, and after a restart. Not --reload: that would drop the rules that Docker added
            as_root(["firewall-cmd"] + keep + ["--add-service=http", "--add-service=https"])
    owner = web_owner()
    if owner in ("", "caddy"):
        if not shutil.which("caddy"):
            print("\nInstalling Caddy, the web server that gets the certificate and renews it ...\n", flush=True)
            if not shutil.which("apt-get") or not as_root(CADDY):
                raise Err("Caddy was not installed. How to add it by hand: https://caddyserver.com/docs/install")
        caddy_on(name, owner)
        if os.path.isdir("/run/systemd/system"):
            as_root(["systemctl", "enable", "--now", "caddy"])
        web_reload("caddy")
    elif owner in ("nginx", "apache2"):
        web_site(owner, name)
    else:
        also = docker_ip() if "docker" in owner else ""
        print("\nPorts 80 and 443 belong to %s, so add the panel there yourself:\n" % ("Docker (Coolify, Traefik, Nginx Proxy Manager or similar)" if also else owner))
        print("    Domain       %s\n    Forward to   http://%s:%d\n    WebSockets   on\n    Certificate  Let's Encrypt\n" % (name, also or "127.0.0.1", PORT), flush=True)
        if also:
            with locked("panel"):
                c = read_json(PANEL_CFG, {})
                c["also"] = also
                save_panel(c)
            restart_panel()
        input("Press Enter when it is there. ")
    print("\nWaiting for the certificate ...", flush=True)
    why = ""
    for _ in range(40):
        try:
            with urllib.request.urlopen("https://%s/api/hello" % name, timeout=8) as r:
                if "passkey" in json.loads(r.read()):
                    why = ""
                    break
        except (OSError, ValueError, http.client.HTTPException) as e:
            why = str(getattr(e, "reason", "") or e)
        else:
            why = "another site answers there"
        time.sleep(3)
    with locked("panel"):
        c = read_json(PANEL_CFG, {})
        c["url"] = "https://" + name
        save_panel(c)
    if why:
        raise Err("https://%s does not answer yet: %s\nCheck that your hosting company's firewall lets ports 80 and 443 in, then run this again." % (name, why))
    print("\nYour panel is ready. Open this on your phone:\n\n    https://%s\n" % name)
    print("Then add your fingerprint or Face ID under Settings, Getting in.")
    return 0


def docker_ip():
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", sh(["ip", "-4", "addr", "show", "docker0"])[1])
    return m.group(1) if m else ""


def domain_off():
    """Take the panel off the internet again. Your other sites stay as they are."""
    if os.geteuid() != 0 and subprocess.call(["sudo", "-v"]) != 0:
        raise Err("This needs a user that may use sudo")
    if os.path.exists(CADDY_OURS):
        caddy_off()
    web_out()
    with locked("panel"):
        c = read_json(PANEL_CFG, {})
        name = (c.pop("url", None) or "").replace("https://", "")
        also = c.pop("also", None)
        save_panel(c)
    if name and ACME in root_out(["cat", "/etc/letsencrypt/renewal/%s.conf" % name])[1]:  # the certificate that was made for the panel
        root_out(["certbot", "delete", "--non-interactive", "--cert-name", name])
    if os.path.isdir(ACME):
        as_root(["rm", "-rf", ACME])
    if also:
        restart_panel()
        print("Take the panel's domain out of the web server in Docker too: that one is yours to change.")
    print("The panel answers on this server only.")
    return 0


# ---------------------------------------------------------------- web panel

SEC_HEADERS = [
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
]
TYPES = {"html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8",
         "webmanifest": "application/manifest+json", "png": "image/png", "woff2": "font/woff2",
         "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}
SHOWN = dict({k: TYPES[k] for k in ("png", "jpg", "jpeg", "webp", "gif")}, svg="image/svg+xml", ico="image/x-icon", avif="image/avif", pdf="application/pdf",
             mp4="video/mp4", mov="video/mp4", webm="video/webm", mp3="audio/mpeg", wav="audio/wav", m4a="audio/mp4")  # what the panel shows as it is
FILES = ("index.html", "app.js", "code.js", "app.css", "manifest.webmanifest", "icon-180.png", "icon-512.png", "la.woff2", "ar4.woff2", "ar5.woff2", "ar6.woff2")
STATIC = dict({"/" + n: n for n in FILES[1:]}, **{"/": "index.html"})
MAX_JSON = 4 * 2 ** 20
MAX_UPLOAD = 40 * 2 ** 20
MAX_FILE = 4 * 2 ** 30
SESSION_DAYS = 30  # without use
SESSION_MAX_DAYS = 90  # from the sign-in, never extended
USED_EVERY = 3600  # seconds between two writes of a device's last use
MAX_DEVICES = 20
SESSION_CHECK = 10  # seconds between two looks at the session of an open Browser screen


def asset(name):
    """A file of the panel: (bytes, are they gzipped)."""
    text = name.endswith((".html", ".js", ".css", ".webmanifest"))
    if name in ASSETS:
        return base64.b64decode(ASSETS.pop(name)), text
    raw = (SELF.parent.parent / "dist" / name).read_bytes()
    return (gzip.compress(raw, 9), True) if text else (raw, False)


def pw_hash(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def own_panel(need_password=False):
    """Refuse before anything is written, the lock file included: what another user makes there, the panel cannot open.
    With `need_password`, also refuse where this user has no panel yet: such a change must not be what makes one."""
    for path in (WS_HOME, PANEL_CFG):
        try:
            owner = path.stat().st_uid
        except FileNotFoundError:
            continue
        except OSError as e:
            raise cannot_read(e)
        if owner != os.geteuid():
            raise Err("%s belongs to the user %s. Run this command as that user." % (path, user_name(owner)),
                      "هاد تبع المستخدم %s: %s. شغّل الأمر من حسابه." % (user_name(owner), path))
    if not door_file().get("hash") and need_password:
        me = user_name(os.geteuid())
        raise Err("The user %s has no panel here. Run this as the panel's user. To set one up there: ws setup" % me,
                  "ما في لوحة للمستخدم %s هون. شغّل الأمر من حساب صاحب اللوحة، وإذا لسا ما انعملت: ws setup" % me)


def user_name(uid):
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def cannot_read(e):
    return Err("panel.json cannot be read: %s" % e.strerror, "ما قدرت أقرا ملف panel.json: %s" % e.strerror)


def door_file():
    """panel.json before it is written over. One that does not parse is left alone: its address and port would be lost."""
    try:
        with open(str(PANEL_CFG), encoding="utf-8") as f:
            c = json.load(f)
    except FileNotFoundError:
        return {}
    except OSError as e:
        raise cannot_read(e)
    except ValueError:
        c = None
    if not isinstance(c, dict):
        raise Err("panel.json does not parse. Repair it or move it aside, then run this again. With the file moved aside, set the address again with: ws domain",
                  "ملف panel.json خربان. صلّحه أو انقله على جنب، وبعدها جرّب مرة ثانية. إذا نقلته، رجّع العنوان بالأمر: ws domain")
    return c


def end_all(c):
    c["sessions"] = {}
    c["ended"] = secrets.token_hex(8)  # a session is made only while this mark is the one that was read before its check
    c.pop("devices", None)


def set_password(password, reset=False, proof=None):
    """A new password signs every device out. `reset` also removes every other way in. The page passes the `proof`
    of what it was asked with; a terminal has none."""
    if len(password) < 8:
        raise Err("Use at least 8 characters", "كلمة السر لازم تكون 8 خانات أو أكثر")
    own_panel(need_password=reset)
    salt = secrets.token_bytes(16)
    with locked("panel"):
        c = door_file()
        must_hold(c, proof)
        c.update(salt=salt.hex(), hash=pw_hash(password, salt).hex())
        end_all(c)
        if reset:
            c.pop("totp", None)
            c.pop("keys", None)
        save_panel(c)


def sign_out_all():
    own_panel(need_password=True)
    with locked("panel"):
        c = door_file()
        end_all(c)
        save_panel(c)


def check_password(password):
    """The salt it was checked with, or "" when it is not the password."""
    c = read_json(PANEL_CFG, {})
    try:
        return c["salt"] if hmac.compare_digest(pw_hash(password, bytes.fromhex(c["salt"])), bytes.fromhex(c["hash"])) else ""
    except (KeyError, ValueError):
        return ""


def door_mark():
    """What a sign-in or a change of the ways in starts from."""
    c = read_json(PANEL_CFG, {})
    return {"ended": c.get("ended"), "salt": c.get("salt")}


class Stale(Err):
    """What this was asked with is no longer in the file."""


def must_hold(c, proof):
    if proof and not still_holds(c, proof):
        raise Stale(NOT_YOU)


def still_holds(c, proof):
    """Is what was checked still in the file, with no sign-out of every device since the mark was read?"""
    if c.get("ended") != proof["ended"]:
        return False
    if "key" in proof:
        return any(k["id"] == proof["key"] for k in c.get("keys", []))
    return c.get("salt") == proof["salt"]


def token_id(token):
    return hashlib.sha256(token.encode()).hexdigest()


def session_live(sid):
    return read_json(PANEL_CFG, {}).get("sessions", {}).get(sid, 0) > time.time()


# `sessions` holds a number for each token's hash, the expiry, which is all that version 2.0 understands. What else is
# known about a signed-in device is under `devices`, by the same hash.

DEVICE_NAMES = (("iPhone", ("iPhone",)), ("iPad", ("iPad",)), ("Android", ("Android",)), ("Windows", ("Windows",)),
                ("Mac", ("Macintosh", "Mac OS X")), ("Linux", ("Linux", "X11")))
BROWSER_NAMES = (("Edge", ("Edg",)), ("Firefox", ("Firefox", "FxiOS")), ("Chrome", ("Chrome", "CriOS")), ("Safari", ("Safari",)))


def device_name(ua):
    """A label like "iPhone · Safari", out of fixed words only: the visitor chooses the header."""
    found = (next((name for name, signs in names if any(x in ua for x in signs)), "") for names in (DEVICE_NAMES, BROWSER_NAMES))
    return " · ".join(x for x in found if x)


def is_address(text):
    if "%" in text:  # a zone may hold any text
        return False
    try:
        ipaddress.ip_address(text)
    except ValueError:
        return False
    return True


def network(ip):
    """What one visitor is counted by: an IPv4 address, or the first four groups of an IPv6 one, its network."""
    a = ipaddress.ip_address(ip)
    mapped = getattr(a, "ipv4_mapped", None)  # first: Python versions differ in what else such an address is
    if mapped:
        return str(mapped)
    if a.is_loopback:  # one visitor, the server itself, shown as such
        return "::1" if a.version == 6 else "127.0.0.1"
    if a.version == 4:
        return ip
    return ":".join("%x" % int(group, 16) for group in a.exploded.split(":")[:4])


def seen_network(kept):
    """An entry of `seen` as `network` writes it now: an earlier version kept an IPv6 address compressed or cut short."""
    for whole in (kept, kept + ":", kept + "::"):
        with contextlib.suppress(ValueError):
            return network(whole)
    return kept


def as_address(ip):
    """`ip` when it is what `network` gives for an address, else ""."""
    return ip if is_address(ip) or is_address(ip + "::") else ""


def tidy_sessions(c, now):
    """Drop sessions that ran out, and records without a session."""
    c["sessions"] = {k: v for k, v in c.get("sessions", {}).items() if v > now}
    c["devices"] = {k: v for k, v in c.get("devices", {}).items() if k in c["sessions"]}


def last_use(c, sid):
    """A session without a record counts from its sign-in."""
    record = c["devices"].get(sid)
    return record["used"] if record else c["sessions"][sid] - SESSION_DAYS * 86400


def cap_sessions(c, new):
    """Keep MAX_DEVICES: the session just made, whatever the clock says, and of the others those used last."""
    for sid in sorted((k for k in c["sessions"] if k != new), key=lambda k: last_use(c, k))[:1 - MAX_DEVICES]:
        del c["sessions"][sid]
        c["devices"].pop(sid, None)


def renew_session(sid, ip):
    """Only under the lock of panel.json. It looks again: another request may have renewed or ended the session."""
    c, now = read_json(PANEL_CFG, {}), time.time()
    record = c.get("devices", {}).get(sid)
    if not record or c.get("sessions", {}).get(sid, 0) <= now or now - record["used"] <= USED_EVERY:
        return
    record.update(used=now, ip=as_address(ip))
    c["sessions"][sid] = min(now + SESSION_DAYS * 86400, record["at"] + SESSION_MAX_DAYS * 86400)
    tidy_sessions(c, now)
    save_panel(c)


def device_row(c, sid, me):
    record = c["devices"].get(sid) or {}  # none for a session made by version 2.0
    used = last_use(c, sid)
    return {"id": sid[:12], "name": record.get("name", ""), "app": bool(record.get("app")), "how": record.get("how", ""),
            "at": record.get("at", used), "used": used, "ends": c["sessions"][sid], "ip": record.get("ip", ""),
            "guest": bool(record.get("guest")), "me": sid == me, "old": not record}


def device_list(c, me=""):
    """The signed-in devices, the one that asks first and then by last use. Nothing is written."""
    tidy_sessions(c, time.time())
    order = sorted(c["sessions"], key=lambda sid: (sid != me, -last_use(c, sid)))
    return [device_row(c, sid, me) for sid in order]


def end_sessions(which, me, mark):
    """Sign out the devices that `which` picks, asked by the session `me`. Returns how many they were."""
    with locked("panel"):
        c = read_json(PANEL_CFG, {})
        must_hold(c, mark)
        tidy_sessions(c, time.time())
        if me not in c["sessions"]:  # signed out while this request was on its way
            raise Stale(NOT_YOU)
        gone = [sid for sid in c["sessions"] if which(sid)]
        for sid in gone:
            del c["sessions"][sid]
            c["devices"].pop(sid, None)
        if gone:
            save_panel(c)
    return len(gone)


def end_device(short, me, mark):
    """`short` is the id that the page has: the start of the session's hash."""
    if not re.fullmatch(r"[0-9a-f]{12}", short):
        raise Err("Bad request")
    if not end_sessions(lambda sid: sid.startswith(short), me, mark):
        raise Err("That device is already signed out", "الجهاز طالع من قبل")


WAYS_IN = {"key": T("with Face ID or fingerprint", "بالبصمة أو Face ID"), "pw": T("with the password", "بكلمة السر"),
           "code": T("with the password and a code", "بكلمة السر وكود")}
HERE = ("", "127.0.0.1", "::1")  # no address was stored, or the request was made on this server
LRM = "\u200e"  # in plain Arabic text, keeps a Latin name or an address in its order


def sign_in_text(device):
    """(the line for the log, the whole alert) for the record of a device that signs in."""
    name, ip, way = device["name"], device["ip"], WAYS_IN[device["how"]]
    ar_name = LRM + name + LRM if name else "جهاز مش معروف"
    en_ip, ar_ip = ("this server", "السيرفر نفسه") if ip in HERE else (ip, LRM + ip + LRM)
    line = T("Sign-in to your panel: %s, %s, from %s." % (name or "Unknown device", way, en_ip),
             "دخول على لوحتك: %s، %s، من %s." % (ar_name, way.ar, ar_ip))
    return line, T(line + " Not you? Sign it out in Settings now, then over SSH run: ws web reset",
                   line.ar + " مش إنت؟ طلّعه من الإعدادات هلأ، وبعدها من SSH شغّل: ws web reset")


def sign_in_ready(device):
    """Log a sign-in and fix what will be sent about it: (the plan, the text)."""
    line, text = sign_in_text(device)
    event(line)
    return alert_plan(), text


SIGN_IN_WAIT = 1.5  # for Telegram, before the session is made


def send_before_session(plan, text):
    telegram = alert_send(plan, text).telegram
    if telegram:
        telegram.join(SIGN_IN_WAIT)  # when it is slower, the send goes on with the token it holds


def on_screen(text):
    """A stored text as a terminal may print it."""
    return "".join(x for x in str(text) if x.isprintable())


def device_line(d):
    def when(t):
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(t))
    if d["old"]:
        return "Signed in before the update   out by %s" % when(d["ends"])
    name = (on_screen(d["name"]) or "Unknown device") + (" (home screen)" if d["app"] else "")
    ip = on_screen(d["ip"])
    return "%-32s %-28s signed in %s   last used %s   %s" % (
        name, WAYS_IN.get(d["how"], "?"), when(d["at"]), when(d["used"]), "this server" if ip in HERE else ip)


def print_devices():
    own_panel(need_password=True)
    rows = device_list(door_file())
    print("\n".join(map(device_line, rows)) if rows else "No device is signed in.")


def b64u(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def un64u(x):
    x = str(x or "")
    if len(x) > 20000 or len(x) % 4 == 1 or not re.fullmatch(r"[A-Za-z0-9_-]*", x):
        raise Err("Bad request")
    return base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))


# ------------------------------------------- fingerprint and Face ID (passkeys)
# The browser makes a key pair on your device; we keep the public half and check a signature at each sign-in.

EC_P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
EC_N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
EC_B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
EC_G = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
        0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)


def ec_add(a, b):
    if a is None or b is None:
        return a or b
    if a[0] == b[0]:
        if (a[1] + b[1]) % EC_P == 0:
            return None
        m = (3 * a[0] * a[0] - 3) * pow(2 * a[1], -1, EC_P) % EC_P
    else:
        m = (b[1] - a[1]) * pow(b[0] - a[0], -1, EC_P) % EC_P
    x = (m * m - a[0] - b[0]) % EC_P
    return x, (m * (a[0] - x) - a[1]) % EC_P


def der(b, i=0):
    """One DER value: (tag, content, where the next one starts)."""
    tag, n, i = b[i], b[i + 1], i + 2
    if n & 0x80:
        k = n & 0x7f
        if not 1 <= k <= 4:
            raise ValueError("length")
        n, i = int.from_bytes(b[i:i + k], "big"), i + k
    if i + n > len(b):
        raise ValueError("short")
    return tag, b[i:i + n], i + n


def key_parse(spki):
    """A public key as the browser gives it: ("ec", x, y) or ("rsa", n, e)."""
    try:
        body = der(spki)[1]
        _, alg, i = der(body)
        bits = der(body, i)[1]
        _, oid, j = der(alg)
        if oid.hex() == "2a8648ce3d0201" and der(alg, j)[1].hex() == "2a8648ce3d030107" and len(bits) == 66 and bits[:2] == b"\0\4":
            x, y = int.from_bytes(bits[2:34], "big"), int.from_bytes(bits[34:], "big")
            if x < EC_P and y < EC_P and (y * y - (x * x * x - 3 * x + EC_B)) % EC_P == 0:
                return "ec", x, y
        if oid.hex() == "2a864886f70d010101":
            seq = der(bits[1:])[1]
            _, n, i = der(seq)
            n, e = int.from_bytes(n, "big"), int.from_bytes(der(seq, i)[1], "big")
            if n.bit_length() >= 2048 and e >= 3:
                return "rsa", n, e
    except (ValueError, IndexError):
        pass
    raise Err("This device uses a kind of key the panel does not know", "هالجهاز بيستخدم نوع مفتاح مش مدعوم")


def signed(key, sig, msg):
    """Is `sig` this key's signature of `msg` (with SHA-256)?"""
    h = hashlib.sha256(msg).digest()
    if key[0] == "rsa":
        size = (key[1].bit_length() + 7) // 8
        want = b"\0\1" + b"\xff" * (size - 54) + b"\0" + bytes.fromhex("3031300d060960864801650304020105000420") + h
        return len(sig) == size and hmac.compare_digest(pow(int.from_bytes(sig, "big"), key[2], key[1]).to_bytes(size, "big"), want)
    try:
        body = der(sig)[1]
        _, a, i = der(body)
        a, b = int.from_bytes(a, "big"), int.from_bytes(der(body, i)[1], "big")
    except (ValueError, IndexError):
        return False
    if not (0 < a < EC_N and 0 < b < EC_N):
        return False
    w = pow(b, -1, EC_N)
    u, v, q = int.from_bytes(h, "big") * w % EC_N, a * w % EC_N, (key[1], key[2])
    both, p = ec_add(EC_G, q), None
    for k in range(255, -1, -1):
        p = ec_add(p, p)
        t = (EC_G if u >> k & 1 else None) if not v >> k & 1 else (both if u >> k & 1 else q)
        p = ec_add(p, t) if t else p
    return p is not None and p[0] % EC_N == a


class Challenges:
    """What a device has to sign. Each works once, for three minutes. It carries its own kind and end under a key made
    when the panel starts, so that asking for one stores nothing: only a used one is remembered, until it ends."""
    def __init__(self):
        self.key, self.used, self.lock = secrets.token_bytes(32), {}, threading.Lock()

    def mac(self, body):
        return hmac.new(self.key, body, hashlib.sha256).digest()

    def new(self, kind):
        body = kind.encode() + struct.pack(">Q", int(time.time()) + 180) + secrets.token_bytes(16)
        return b64u(body + self.mac(body))

    def read(self, kind, c):
        """(body, end) of a challenge of this kind that this panel gave and that has not ended, else None."""
        try:
            raw = un64u(c)
        except Err:
            return None
        body, mac = raw[:-32], raw[-32:]
        if not hmac.compare_digest(self.mac(body), mac) or body[:-24] != kind.encode():
            return None
        end = struct.unpack(">Q", body[-24:-16])[0]
        return (body, end) if end > time.time() else None

    def good(self, kind, c):
        found = self.read(kind, c)
        return bool(found) and found[0] not in self.used

    def take(self, kind, c):
        """Use it up: True once for each challenge."""
        found = self.read(kind, c)
        with self.lock:
            if not found or found[0] in self.used:
                return False
            self.used = {body: end for body, end in self.used.items() if end > time.time()}
            self.used[found[0]] = found[1]
        return True


CHALLENGES = Challenges()
NOT_YOU = T("That did not work. Try again, or use your password.", "ما زبطت. جرّب مرة ثانية أو استخدم كلمة السر.")


def client_data(client):
    """What the browser says it signed: (the bytes, what is in them)."""
    raw = un64u(client)
    try:
        d = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        d = None
    if not isinstance(d, dict):
        raise Err(NOT_YOU)
    return raw, d


def key_check(host, kind, client, auth):
    """The checks shared by adding a device and signing in with one. Returns the raw client data and the challenge,
    which the caller uses up once everything else holds."""
    raw, d = client_data(client)
    try:
        o = urllib.parse.urlsplit(str(d.get("origin")))
    except ValueError:
        raise Err(NOT_YOU)
    name, challenge = key_name(host), str(d.get("challenge"))
    ok = d.get("type") == kind and o.netloc == host and (o.scheme == "https" or name == "localhost") and CHALLENGES.good(kind, challenge)
    if not ok or len(auth) < 37 or auth[:32] != hashlib.sha256(name.encode()).digest() or auth[32] & 5 != 5:  # touched, and it was you
        raise Err(NOT_YOU)
    return raw, challenge


def key_name(host):
    return host.rsplit(":", 1)[0] if re.search(r":\d+$", host) else host


def passkey_start(host):
    with locked("panel"):
        c = read_json(PANEL_CFG, {})
        if not c.get("user"):
            c["user"] = b64u(secrets.token_bytes(16))
            save_panel(c)
    return {"challenge": CHALLENGES.new("webauthn.create"), "rp": key_name(host), "user": c["user"], "name": getpass.getuser(),
            "have": [k["id"] for k in c.get("keys", []) if k.get("rp") == key_name(host)]}


def passkey_add(host, d, proof):
    kid = str(d.get("id") or "")
    if not re.match(r"^[A-Za-z0-9_-]{16,1400}$", kid):
        raise Err("Bad request")
    pub = un64u(d.get("pub"))
    key_parse(pub)
    challenge = key_check(host, "webauthn.create", d.get("client"), un64u(d.get("auth")))[1]
    if not CHALLENGES.take("webauthn.create", challenge):
        raise Err(NOT_YOU)
    with locked("panel"):
        c = read_json(PANEL_CFG, {})
        must_hold(c, proof)
        keys = [k for k in c.get("keys", []) if k["id"] != kid][-19:]
        keys.append({"id": kid, "name": " ".join(str(d.get("name") or "").split())[:40] or "?", "pub": b64u(pub), "rp": key_name(host), "at": int(time.time())})
        c["keys"] = keys
        save_panel(c)


def find_key(kid):
    k = next((k for k in read_json(PANEL_CFG, {}).get("keys", []) if k["id"] == str(kid)), None)
    if not k:
        raise Err("This device is not added here. Use your password.", "هالجهاز مش مضاف. استخدم كلمة السر.")
    return k


def passkey_known(d):
    """Is this an answer to a challenge that is still good, from a key that is on file? Looked at before the lock of
    sign-ins, so that what fails here is refused at once and is not counted."""
    find_key(d.get("id"))
    if not CHALLENGES.good("webauthn.get", str(client_data(d.get("client"))[1].get("challenge"))):
        raise Err(NOT_YOU)


def passkey_ok(host, d):
    """Sign in with a device that was added before."""
    k = find_key(d.get("id"))
    auth = un64u(d.get("auth"))
    raw, challenge = key_check(host, "webauthn.get", d.get("client"), auth)
    if not signed(key_parse(un64u(k["pub"])), un64u(d.get("sig")), auth + hashlib.sha256(raw).digest()):
        raise Err(NOT_YOU)
    if not CHALLENGES.take("webauthn.get", challenge):
        raise Err(NOT_YOU)
    return k["id"]


# ------------------------------------------------- a code from an app (TOTP)

def totp(secret, step):
    h = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    at = h[-1] & 15
    return "%06d" % ((struct.unpack(">I", h[at:at + 4])[0] & 0x7fffffff) % 10 ** 6)


def totp_step(secret, code, last=0):
    """The time step this code belongs to, or 0. A code works once."""
    now = int(time.time() // 30)
    for step in (now, now - 1, now + 1):
        if step > last and hmac.compare_digest(totp(secret, step), code):
            return step
    return 0


def totp_on(secret, code, proof):
    secret = str(secret or "")
    if not re.match(r"^[A-Z2-7]{32}$", secret):
        raise Err("Bad request")
    step = totp_step(secret, re.sub(r"\D", "", str(code or "")))
    if not step:
        raise Err("That code is not right. Check that your phone's clock is correct.", "الكود مش مزبوط. تأكد إن ساعة هاتفك صح.")
    codes = ["%s-%s" % (secrets.token_hex(2), secrets.token_hex(2)) for _ in range(6)]
    with locked("panel"):
        c = read_json(PANEL_CFG, {})
        must_hold(c, proof)
        c["totp"] = {"secret": secret, "last": step, "codes": [token_id(x) for x in codes]}
        save_panel(c)
    return codes


def second_ok(code):
    """The code from the app, or one of the codes for a lost phone."""
    code = str(code or "").strip().lower()
    with locked("panel"):
        c = read_json(PANEL_CFG, {})
        t = c.get("totp") or {}
        step = totp_step(t["secret"], code, t.get("last", 0)) if re.match(r"^\d{6}$", code) else 0
        spare = token_id(code) if token_id(code) in t.get("codes", []) else ""
        if step:
            t["last"] = step
        elif spare:
            t["codes"].remove(spare)
        else:
            return False
        save_panel(c)
        return True


def public_ip():
    """The address the internet knows this server by."""
    if os.environ.get("WS_IP"):
        return os.environ["WS_IP"]
    with contextlib.suppress(OSError):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
            u.connect(("1.1.1.1", 53))
            ip = u.getsockname()[0]
        if ipaddress.ip_address(ip).is_global:
            return ip
    for url in ("https://api.ipify.org", "https://ipv4.icanhazip.com", "https://ifconfig.me/ip"):
        with contextlib.suppress(OSError, ValueError, http.client.HTTPException):
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "curl/8"}), timeout=6) as x:
                return str(ipaddress.IPv4Address(x.read(64).decode().strip()))
    return ""


def api_door(host, me=""):
    c = read_json(PANEL_CFG, {})
    keys = [{"id": k["id"], "name": k["name"], "at": k.get("at", 0), "here": k.get("rp") == key_name(host)} for k in c.get("keys", [])]
    ip = P.cached("ip", 86400, public_ip)
    return {"keys": keys, "devices": device_list(c, me), "notify": can_alert(), "totp": bool(c.get("totp")),
            "url": c.get("url", ""), "ip": ip, "free": ip.replace(".", "-") + ".sslip.io" if ip else ""}


class PanelState:
    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = OrderedDict()
        self.fails = OrderedDict()  # {address: [wrong attempts, may try again at]}
        self.recent = []            # when the last wrong attempts happened, from anywhere
        self.told_many = 0          # when the owner was last told that they are many
        self.salt = None            # of the password the two above were counted against
        self.cache = {}
        self.files = {}
        self.also = ""
        self.panes = {}

    def new_session(self, device, proof):
        """A token for a new session, or "" when what was checked is no longer in the file. `device` is the record
        without its times."""
        token, now = secrets.token_urlsafe(32), time.time()
        sid = token_id(token)
        with locked("panel"):
            c = read_json(PANEL_CFG, {})
            if not still_holds(c, proof):
                return ""
            c.setdefault("sessions", {})[sid] = now + SESSION_DAYS * 86400
            c.setdefault("devices", {})[sid] = dict(device, at=now, used=now)
            tidy_sessions(c, now)
            cap_sessions(c, sid)
            save_panel(c)
        return token

    def touch(self, sid, ip):
        """Renew a session that is in use. It never fails a request and never makes one wait: while the lock is
        taken, a later request tries again."""
        with contextlib.suppress(OSError):
            with locked("panel", wait=False) as got:
                if got:
                    renew_session(sid, ip)

    def follow_password(self):
        """Waits and counts end with the password they were counted against, which another process may have changed."""
        salt = read_json(PANEL_CFG, {}).get("salt")
        if salt and salt != self.salt:  # a read that failed says nothing about the password
            self.salt = salt
            self.fails.clear()
            self.recent.clear()

    def may_try(self, ip, passkey=False):
        """How many seconds this visitor has to wait before another attempt. A signature cannot be guessed, so a
        passkey meets only the wait of its own address."""
        self.follow_password()
        now = time.time()
        wait = self.fails.get(ip, [0, 0])[1] - now
        self.recent = [t for t in self.recent if t > now - 3600]
        if not passkey and len(self.recent) > 100 and ip not in map(seen_network, read_json(PANEL_CFG, {}).get("seen", {})):
            wait = max(wait, self.recent[-1] + 600 - now)  # many addresses guessing at once: only known ones may go on
        return max(0, wait)

    def wrong(self, ip):
        f = self.fails.pop(ip, [0, 0])
        f[0] += 1
        if f[0] >= 5:
            f[1] = time.time() + min(3600, 30 * 2 ** min(f[0] - 5, 7))
        self.fails[ip] = f
        while len(self.fails) > 5000:
            self.fails.popitem(last=False)
        self.recent.append(time.time())
        del self.recent[:-10000]  # enough to say how many there were in the hour, and it cannot grow without end

    def many_wrong(self):
        """How many wrong attempts the owner is to hear of now, or 0: more than 100 in an hour, once a day."""
        now = time.time()
        if len(self.recent) <= 100 or now - self.told_many < 86400:
            return 0
        self.told_many = now
        return len(self.recent)

    def right(self, ip):
        self.fails.pop(ip, None)
        with locked("panel"):
            c = read_json(PANEL_CFG, {})
            seen = dict(c.get("seen", {}), **{ip: int(time.time())})
            c["seen"] = dict(sorted(seen.items(), key=lambda x: -x[1])[:30])
            save_panel(c)

    def end_session(self, token):
        with locked("panel"):
            c = read_json(PANEL_CFG, {})
            c.get("sessions", {}).pop(token_id(token), None)
            c.get("devices", {}).pop(token_id(token), None)
            save_panel(c)

    def cached(self, key, ttl, fn, fresh=False):
        hit = self.cache.get(key)
        if hit and not fresh and time.time() - hit[0] < ttl:
            return hit[1]
        val = fn()
        self.cache[key] = (time.time(), val)
        return val

    def job(self, title, fn):
        """Run fn(out) in the background; the page polls its output."""
        jid = secrets.token_hex(6)
        j = {"id": jid, "title": title, "out": [], "done": False, "ok": False, "data": None}
        with self.lock:
            while len(self.jobs) >= 30:
                self.jobs.popitem(last=False)
            self.jobs[jid] = j

        def work():
            try:
                j["data"] = fn(lambda line: j["out"].append(line))
                j["ok"] = True
            except Err as e:
                j["out"].append(e)
                j["data"] = {"asks": e.asks} if e.asks else None
            except Exception:
                traceback.print_exc()
                j["out"].append(BROKEN)
            j["done"] = True
            self.cache.clear()

        threading.Thread(target=work, daemon=True).start()
        return {"job": jid}


P = PanelState()


BROKEN = T("Something broke inside the panel. The details are in the tmux session ws-panel.", "صار خطأ جوّا اللوحة. التفاصيل بجلسة ws-panel على السيرفر.")


def pane_target(p, w):
    """Resolve (project, window) from the page to a tmux window. '@' is the panel's own session."""
    if not WINDOW_RE.match(w or ""):
        raise Err("Bad window name")
    if p == "@":
        if w == "web":
            raise Err("No such terminal", "ما في طرفية بهالاسم")
        session = PANEL
    else:
        session = sess(need_project(p))
    win = win_map().get(session, {}).get(w)
    if not win:
        raise Err("That terminal is not running", "هالنافذة مسكّرة")
    return win


def carry_colors(lines):
    """tmux keeps colours running from line to line. Make every line start with its own."""
    res, on = [], {}
    for line in lines:
        res.append(("\x1b[%sm" % ";".join(on.values()) if on else "") + line)
        for m in re.finditer(r"\x1b\[([0-9;:]*)m", line):
            c = m.group(1).replace(":", ";").split(";")
            i = 0
            while i < len(c):
                n = as_int(c[i] or 0)
                if n == 0:
                    on.clear()
                elif n in (38, 48):
                    k = 3 if c[i + 1:i + 2] == ["5"] else 5
                    on[n] = ";".join(c[i:i + k])
                    i += k - 1
                elif 30 <= n <= 37 or 90 <= n <= 97:
                    on[38] = c[i]
                elif 40 <= n <= 47 or 100 <= n <= 107:
                    on[48] = c[i]
                elif n in (39, 49):
                    on.pop(n - 1, None)
                elif n == 22:
                    on.pop(1, None)
                    on.pop(2, None)
                elif 23 <= n <= 29:
                    on.pop(n - 20, None)
                elif n < 10:
                    on[n] = c[i]
                i += 1
    return res


RE_LINK = re.compile(r"https?://[^\s\"'<>`\u2500-\u257f\u2502]+")


def grab(pane, hist):
    """The text of a pane with colours, its cursor and size, and the links in it."""
    mark = "@@%s@@" % secrets.token_hex(8)
    rc, out = tmux("display-message", "-p", "-t", pane, "#{cursor_x} #{cursor_y} #{pane_height} #{pane_width} #{cursor_flag}", ";",
                   "capture-pane", "-p", "-e", "-S", "-%d" % hist, "-t", pane, ";",
                   "display-message", "-p", mark, ";", "capture-pane", "-p", "-J", "-S", "-60", "-t", pane)
    if rc != 0:
        raise Err("That terminal is not running", "هالنافذة مسكّرة")
    head, _, rest = out.partition("\n")
    body, _, joined = rest.partition(mark + "\n")
    cx, cy, rows, cols, flag = (as_int(x) for x in (head.split() + ["0"] * 5)[:5])
    lines = body.split("\n")[:-1]
    cur = [len(lines) - rows + cy, cx] if flag else None
    keep = max(cur[0] + 1 if cur else 0, 1)
    while len(lines) > keep and not strip_ansi(lines[-1]).strip():
        lines.pop()
    links = []
    for u in RE_LINK.findall(joined):
        u = u.rstrip(".,;:!?)]}")
        if u not in links:
            links.append(u)
    return carry_colors(lines), {"cur": cur, "cols": cols, "rows": rows, "links": links[-6:]}


def api_pane(q):
    """Long poll: answers when the screen differs from the one the page has, sending only what changed."""
    win = pane_target(q.get("p", ""), q.get("w", ""))
    hist = max(0, min(as_int(q.get("hist"), 300), 3000))
    seen = P.panes.setdefault(win["pane"], OrderedDict())
    known, end = q.get("h", ""), time.time() + (20 if q.get("wait") else 0)
    while True:
        lines, meta = grab(win["pane"], hist)
        h = hashlib.blake2s(json.dumps([lines, meta]).encode("utf-8", "replace"), digest_size=8).hexdigest()
        if h != known:
            break
        if time.time() >= end:
            return {"h": h, "same": True}
        time.sleep(0.22)
    drop, keep, old = 0, 0, seen.get(known)
    if old:
        for d in range(min(len(old), 400)):
            if old[d:d + 3] == lines[:3]:
                while keep < min(len(old) - d, len(lines)) and old[d + keep] == lines[keep]:
                    keep += 1
                drop = d
                break
        if keep < 5:
            drop = keep = 0
    seen[h] = lines
    while len(seen) > 6:
        seen.popitem(last=False)
    return dict(meta, h=h, drop=drop, keep=keep, lines=lines[keep:])


def api_chat(q):
    """Long poll for the conversation: new messages, and what Claude is doing right now."""
    p, w = q.get("p", ""), q.get("w", "") or "claude"
    need_project(p)
    sid, off, known = q.get("sid", ""), as_int(q.get("off")), q.get("h", "")
    end, server = time.time() + (20 if q.get("wait") else 0), cfg(p)["mode"] == "server" and w == "claude"
    while True:
        win = win_map().get(sess(p), {}).get(w)
        scr = read_screen(capture(win["pane"])) if win else {"state": "off" if cfg(p)["off"] else "down"}
        if server and win and scr["state"] not in ("ask", "retry", "boot"):
            scr = {"state": "app"}
        scr.pop("typed", None)
        h = hashlib.blake2s(json.dumps(scr, sort_keys=True).encode("utf-8", "replace"), digest_size=8).hexdigest()
        res = chat_read(p, w, sid, off)
        if res["items"] or res["reset"] or h != known or time.time() >= end:
            return dict(res, h=h, now=scr)
        time.sleep(0.45)


ORDER = ("ask", "retry", "busy", "boot", "idle", "on", "app")


def api_state(q):
    """Everything the lists need. Sends the big part only when it changed."""
    state, wm, names, desks = load_state(), win_map(), projects(), read_json(DESK, {})
    panes = {(n, w): i["pane"] for n in names for w, i in wm.get(sess(n), {}).items() if w.startswith("claude")}
    screens = {k: read_screen(v)["state"] for k, v in capture_many(panes).items()}
    w8 = read_json(WATCH, {})
    mem = P.cached("mem", 20, proc_mem)
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        gits = dict(zip(names, ex.map(git_info, names)))
    rows = []
    for n in names:
        c, wins = cfg(n, state), wm.get(sess(n), {})
        st = {w: screens.get((n, w), "boot") for w in wins if w.startswith("claude")}
        if c["mode"] == "server" and "claude" in st:
            st["claude"] = "app" if st["claude"] not in ("retry", "boot", "ask") else st["claude"]
        cur = min(st.values(), key=ORDER.index) if st else "off" if c["off"] else "down"
        site = w8.get("up", {}).get(n)
        rows.append({
            "name": n, "path": str(ROOT / n), "desk": desks.get(n), "title": c["title"], "space": c["space"], "client": c["client"], "stage": c["stage"], "hidden": c["hidden"],
            "account": c["account"], "mode": c["mode"], "perm": c["perm"], "url": c["url"], "servers": c["servers"],
            "state": cur, "states": st, "wins": sorted(wins, key=lambda w: (w == "runner", w)), "tasks": c["tasks"],
            "runner": P.cached("runner:" + n, 6, lambda: runner_state(n, wm)),
            "mem": round(sum(mem(i["pid"]) for i in wins.values()) / 2.0 ** 20 / 10) * 10,
            "git": {k: gits[n][k] for k in ("on", "repo", "remote", "branch", "up", "ahead", "behind", "dirty")},
            "site": {k: site.get(k) for k in ("ok", "code", "ms", "fails")} if site and site.get("url") == c["url"] else None})
    data = {"user": getpass.getuser(), "version": VERSION, "projects": rows, "accounts": ["default"] + accounts(),
            "problems": [{k: x.get(k, "") for k in ("id", "kind", "en", "ar", "p", "key", "short", "first")} for x in w8.get("problems", [])],
            "prompts": state.get("prompts", []), "servers": [s["alias"] for s in servers()], "live": live_services(),
            "has": {"claude": bool(shutil.which(claude_name())), "gh": bool(shutil.which("gh"))}}
    h = hashlib.blake2s(json.dumps(data, sort_keys=True).encode(), digest_size=8).hexdigest()
    return {"h": h, "sys": sys_info(), "data": None if q.get("h") == h else data}


def in_tongue(d, key):
    """A stored record whose text `key` also exists in English: only the one that was asked for."""
    if not d:
        return d
    en = d.get(key + "_en")
    return dict({k: v for k, v in d.items() if k != key + "_en"}, **{key: d.get(key, "") if in_ar() or en is None else en})


def api_monitor():
    w8, rows = read_json(WATCH, {}), read_json(METRICS, [])
    step = max(1, len(rows) // 144)
    trend = []
    for i in range(0, len(rows), step):
        part = rows[i:i + step]
        trend.append([part[-1][0]] + [round(sum(r[k] for r in part) / len(part)) for k in (1, 2)])
    tg = read_json(WS_HOME / "telegram.json", {})
    return {"at": w8.get("at", 0), "problems": w8.get("problems", []), "up": {n: in_tongue(u, "why") for n, u in w8.get("up", {}).items()}, "trend": trend, "events": events_read(80),
            "autostart": autostart_on(), "telegram": {"bot": tg.get("bot"), "to": tg.get("to")} if tg.get("token") else None,
            "hook": (WS_HOME / "notify").is_file()}


def api_accounts():
    labels = ["default"] + accounts()
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        return list(ex.map(acct_status, labels))


def gh_status():
    if not shutil.which("gh"):
        return {"ok": False, "missing": True}
    rc, out = sh(["gh", "auth", "status", "--hostname", "github.com"], timeout=20)
    m = re.search(r"(?:account|as)\s+([A-Za-z0-9-]+)", out)
    return {"ok": rc == 0, "login": m.group(1) if rc == 0 and m else ""}


def open_window(w, argv, wide=False):
    """A helper terminal in the panel's own session."""
    old = win_map().get(PANEL, {}).get(w)
    if old and w != "shell":
        tmux("kill-window", "-t", old["wid"])
    ensure_window(PANEL, w, HOME, argv)
    if wide:  # so that long links stay on one line
        win = win_map().get(PANEL, {}).get(w)
        if win:
            tmux("resize-window", "-t", win["wid"], "-x", "700", "-y", "40")
    return {"p": "@", "w": w}


def _check(rc):
    if rc != 0:
        raise Err("Finished with errors (exit code %d)" % rc, "خلص بس مع أخطاء (كود %d)" % rc)


def door_changed():
    """So that the warning follows within seconds, not at the next minute."""
    P.cache.clear()
    threading.Thread(target=watch_pass, daemon=True).start()


PAGE_CHANGES = ("passkey.add", "passkey.rm", "totp.on", "totp.off", "password", "telegram.rm")


def api_do(d, host="", mark=None, me=""):
    """Actions from the page. Long ones return {"job": id}, terminals return {"p", "w"}."""
    mark = mark or door_mark()
    op, p = str(d.get("op") or ""), str(d.get("p") or "")
    g = lambda k: str(d.get(k) or "")
    kind, _, verb = op.partition(".")
    plan = alert_plan() if op in PAGE_CHANGES else None  # read before the change: it may remove what sends the alert
    if op == "project.new":
        f = {k: g(k) for k in ("title", "space", "client", "account")}
        return P.job(op, lambda out: proj_new(g("name"), g("repo"), bool(d.get("create")), g("link"), out, d.get("sure") is True, **f))
    if kind == "fs" and verb in ("new", "mkdir", "move", "copy", "trash", "restore", "empty"):
        return fs_op(verb, d)
    if op == "project.up":
        proj_up(p)
    elif op == "project.stop":
        proj_stop(p)
    elif op == "project.restart":
        proj_restart(p, g("w"))
    elif op == "project.set":
        proj_set(p, d.get("set") if isinstance(d.get("set"), dict) else {})
    elif op == "window.add":
        return {"w": window_add(p, g("kind"))}
    elif op == "window.rm":
        window_rm(p, g("w"))
    elif kind == "task" and verb in ("add", "set", "rm"):
        task_op(p, verb, d)
    elif op in ("issue.new", "issue.close", "issue.reopen", "task.issue"):
        r = issue_op(p, op, d)
        P.cache.pop("issues:" + p, None)
        return r
    elif kind == "git" and verb in ("fetch", "pull", "push", "commit", "branch", "pr"):
        need_project(p)
        return P.job(op, lambda out: git_op(p, verb, out, g("message")[:2000]))
    elif kind == "ci" and verb in ("log", "rerun"):
        return P.job(op, lambda out: ci_op(p, verb, g("run"), out))
    elif op == "runner.add":
        return P.job(op, lambda out: runner_add(p, g("labels"), bool(d.get("allow_public")), out))
    elif op == "runner.rm":
        return P.job(op, lambda out: runner_rm(p, out))
    elif op == "account.login":
        label = g("label") or "default"
        if label != "default":
            acct_add(label)
        claude_bin()
        return open_window("login-" + label, pane_argv("login", label), wide=True)
    elif op == "account.token":
        acct_set_token(g("label"), g("token"))
    elif op == "account.untoken":
        need_account(g("label"))
        with contextlib.suppress(OSError):
            (acct_dir(g("label")) / "ws.env").unlink()
    elif op == "account.rm":
        acct_rm(g("label"))
    elif op == "gh.login":
        if not shutil.which("gh"):
            raise Err("gh is not installed", "أداة GitHub (‏gh) مش منزّلة. نزّلها أول: %sgh" % APT)
        return open_window("login-gh", pane_argv("ghlogin"), wide=True)
    elif op == "git.identity":
        git_identity(lambda s: None)
        if sh(["git", "config", "--global", "user.email"])[0] != 0:
            raise NO_GH
    elif op == "server.save":
        server_save(d)
    elif op == "server.watch":
        need_server(g("alias"))
        with edit_state() as s:
            s.setdefault("servers", {}).setdefault(g("alias"), {})["watch"] = bool(d.get("on"))
    elif op == "server.rm":
        server_rm(g("alias"))
    elif op == "server.check":
        a = need_server(g("alias"))["alias"]

        def look(out):
            r = server_probe(a, trust_new=True)
            with locked("watch"):
                w8 = read_json(WATCH, {})
                seen = w8.setdefault("servers", {})
                seen[a] = dict(r, fails=0 if r["ok"] else seen.get(a, {}).get("fails", 0))
                write_json(WATCH, w8)
            return r
        return P.job(op, look)
    elif op == "server.open":
        a = need_server(g("alias"))["alias"]
        return open_window("ssh-" + a, [login_shell(), "-lc", "ssh %s || { echo; read -r -p '[ws] Press Enter to close.' _; }" % shlex.quote(a)])
    elif op == "server.copykey":
        a = need_server(g("alias"))["alias"]
        ssh_key(create=True)
        return open_window("key-" + a, [login_shell(), "-lc", "ssh-copy-id -o StrictHostKeyChecking=accept-new %s; echo; read -r -p '[ws] Press Enter to close.' _" % shlex.quote(a)])
    elif op == "server.key":
        return {"key": ssh_key(create=True)}
    elif op == "skill.fetch":
        return P.job(op, lambda out: skill_fetch(g("src"), out))
    elif op == "skill.install":
        return {"done": skill_install(g("id"), [str(x) for x in d.get("paths") or []][:200])}
    elif op == "skill.rm":
        skill_rm(g("dir"))
    elif op in ("plugin.install", "plugin.uninstall", "plugin.enable", "plugin.disable", "plugin.update"):
        if not SPEC_RE.match(g("spec")):
            raise Err("Write the plugin as name@marketplace", "اكتب الإضافة هيك: name@marketplace")
        return P.job(op, lambda out: _check(plugin_all([verb, g("spec")], out)))
    elif op == "plugin.marketplace":
        if not (SLUG_RE.match(g("src")) or URL_RE.match(g("src"))):
            raise Err("Give the marketplace as owner/repo or a git URL", "اكتب المتجر هيك: owner/repo، أو رابط git")
        return P.job(op, lambda out: _check(plugin_all(["marketplace", "add", g("src")], out)))
    elif op == "tool.install":
        return tool_install(g("id"))
    elif op == "chrome.shot":
        return chrome_shot(p)
    elif op == "chrome.stop":
        chrome_stop()
    elif op == "desk.set":
        need_project(p)
        if isinstance(d.get("desk"), dict) and len(json.dumps(d["desk"])) < 4000:
            with locked("desk"):
                x = {k: v for k, v in read_json(DESK, {}).items() if (ROOT / k).is_dir()}
                x[p] = d["desk"]
                write_json(DESK, x)
        return {}
    elif op == "lang":
        with edit_state() as s:
            s["lang"] = "ar" if g("lang") == "ar" else "en"
        return {}
    elif op == "domain.open":
        return open_window("domain", [login_shell(), "-lc", "%s %s domain %s; echo; read -r -p '[ws] Press Enter to close.' _" % (
            shlex.quote(sys.executable or "python3"), shlex.quote(str(SELF)), shlex.quote(domain_name(g("name"))))])
    elif op == "passkey.start":
        return passkey_start(host)
    elif op == "passkey.add":
        passkey_add(host, d, mark)
        way_alert(plan, op)
        return {}
    elif op == "passkey.rm":
        with locked("panel"):
            c = read_json(PANEL_CFG, {})
            keys = c.get("keys", [])
            c["keys"] = [k for k in keys if k["id"] != g("id")]
            save_panel(c)
        if len(c["keys"]) < len(keys):
            way_alert(plan, op)
        return {}
    elif op == "device.end":
        end_device(g("id"), me, mark)
        return {}
    elif op == "device.end_others":
        end_sessions(lambda sid: sid != me, me, mark)
        return {}
    elif op == "totp.on":
        codes = totp_on(g("secret"), g("code"), mark)
        way_alert(plan, op)
        door_changed()
        return {"codes": codes}
    elif op == "totp.off":
        with locked("panel"):
            c = read_json(PANEL_CFG, {})
            was_on = c.pop("totp", None)
            save_panel(c)
        if was_on:
            way_alert(plan, op)
        door_changed()
        return {}
    elif op == "claude.update":
        return P.job(op, lambda out: _check(stream([claude_bin(), "update"], out, env=acct_env("default"), timeout=600)))
    elif op == "prompt.add":
        if not g("t").strip() or not g("b").strip():
            raise Err("Give it a name and a text", "اكتب الاسم والنص")
        with edit_state() as s:
            s.setdefault("prompts", []).append({"id": secrets.token_hex(4), "t": g("t").strip()[:60], "b": g("b").strip()[:4000]})
    elif op == "prompt.rm":
        with edit_state() as s:
            s["prompts"] = [x for x in s.get("prompts", []) if x["id"] != g("id")]
    elif op == "autostart":
        autostart_set(bool(d.get("on")))
    elif op == "telegram.set":
        tg_setup(g("token"))
    elif op == "telegram.rm":
        with contextlib.suppress(OSError):
            (WS_HOME / "telegram.json").unlink()
            way_alert(plan, "telegram")
    elif op == "notify.test":
        if not notify(T("A test alert from %s" % socket.gethostname(), "تجربة تنبيه من %s" % socket.gethostname())):
            raise Err("No alert channel works", "ما وصل التنبيه. تأكد من ربط تيليجرام.")
    elif op == "watch.run":
        watch_pass()
    elif op == "shell.open":
        r = open_window("shell", [login_shell(), "-l"])
        if g("text"):
            time.sleep(0.6)
            send_paste(pane_target("@", "shell")["pane"], g("text")[:2000])
        return r
    elif op == "password":
        salt = check_password(g("old"))
        if not salt:
            raise Err("The old password is wrong", "كلمة السر القديمة غلط")
        set_password(g("new"), proof=dict(mark, salt=salt))
        way_alert(plan, op)
    else:
        raise Err("Unknown action: %s" % op)
    P.cache.clear()
    return {}


def api_get(path, q):
    p, fresh = q.get("p", ""), bool(q.get("fresh"))
    if path == "/api/state":
        return api_state(q)
    if path == "/api/pane":
        return api_pane(q)
    if path == "/api/chat":
        return api_chat(q)
    if path == "/api/now":
        return api_now(p)
    if path == "/api/stats":
        return api_stats(q)
    if path == "/api/fs/list":
        return fs_list(q.get("path"))
    if path == "/api/fs/read":
        return fs_read(q.get("path"), q.get("v", ""))
    if path == "/api/fs/find":
        return fs_find(q.get("path"), q.get("q"))
    if path == "/api/fs/grep":
        return fs_grep(q.get("path"), q.get("q"))
    if path == "/api/fs/trash":
        return fs_trash()
    if path == "/api/memory":
        return api_memory(p)
    if path == "/api/tools":
        return P.cached("tools", 60, tools_list, fresh)
    if path == "/api/totp":
        secret = base64.b32encode(secrets.token_bytes(20)).decode()
        return {"secret": secret, "uri": "otpauth://totp/Workspace:%s?secret=%s&issuer=Workspace" % (urllib.parse.quote(getpass.getuser()), secret)}
    if path == "/api/project":
        c = cfg(need_project(p))
        return dict({k: c[k] for k in BASE if k not in ("tasks",)}, path=str(ROOT / p))
    if path == "/api/git":
        return git_detail(p)
    if path == "/api/diff":
        return {"text": git_diff(p, q.get("f", ""))}
    if path == "/api/ci":
        return P.cached("ci:" + p, 15, lambda: ci_runs(p), fresh)
    if path == "/api/issues":
        return P.cached("issues:" + p, 60, lambda: issues(p), fresh)
    if path == "/api/job":
        j = P.jobs.get(q.get("id", ""))
        if not j:
            raise Err("That task is gone (the panel restarted)", "اللوحة اشتغلت من جديد. شوف النتيجة بالصفحة.")
        return {"done": j["done"], "ok": j["ok"], "out": [said(x)[:2000] for x in j["out"][-500:]], "data": j["data"] if j["done"] else None}
    if path == "/api/repos":
        return P.cached("repos", 60, gh_repos, fresh)
    if path == "/api/accounts":
        return P.cached("accounts", 60, api_accounts, fresh)
    if path == "/api/setup":
        return P.cached("setup", 60, lambda: {"gh": gh_status(), "skills": skills_list(), "plugins": plugin_list(),
                                              "claude": sh([claude_name(), "--version"], timeout=20)[1].split(" ")[0]}, fresh)
    if path == "/api/skill":
        return {"text": (skill_dir(q.get("dir", "")) / "SKILL.md").read_text(encoding="utf-8", errors="replace")[:60000]}
    if path == "/api/servers":
        w8 = read_json(WATCH, {}).get("servers", {})
        return {"servers": [dict(s, last=in_tongue(w8.get(s["alias"]), "error")) for s in servers()], "key": ssh_key()}
    if path == "/api/monitor":
        return api_monitor()
    if path == "/api/doctor":
        return P.cached("doctor", 60, doctor, fresh)
    return None


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "ws"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 75

    def log_message(self, fmt, *args):
        pass

    def https(self):
        """Did this come over https? Our web server says so, and the panel's own address is never served without it."""
        return (self.headers.get("X-Forwarded-Proto") or "").lower() == "https" or bool(self.host()) and read_json(PANEL_CFG, {}).get("url") == "https://" + self.host()

    def host(self):
        h = (self.headers.get("Host") or "").lower()
        return h if re.match(r"^[a-z0-9.:\[\]-]{1,255}$", h) else ""

    def visitor(self):
        """The visitor's address. Our own web server on this machine adds it at the end of X-Forwarded-For; what is
        there counts only when it is an address."""
        ip = self.client_address[0].replace("::ffff:", "").split("%")[0]
        if ip in ("127.0.0.1", "::1") or P.also and ipaddress.ip_address(ip).is_private:
            far = [x.strip() for x in (self.headers.get("X-Forwarded-For") or "").split(",") if x.strip()]
            ip = far[-1] if far and is_address(far[-1]) else ip
        return network(ip)

    def head(self, code, ctype, size, extra=(), csp=""):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        me = "wss://%s ws://%s" % (self.host(), self.host()) if self.host() else ""
        self.send_header("Content-Security-Policy", csp or
                         "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
                         "connect-src 'self' %s; manifest-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'" % me)
        for k, v in SEC_HEADERS + ([("Strict-Transport-Security", "max-age=31536000")] if self.https() else []) + list(extra):
            self.send_header(k, v)
        self.end_headers()

    def reply(self, code, body=b"", ctype="application/json; charset=utf-8", extra=()):
        extra = list(extra)
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace")
        if len(body) > 1200 and ctype.startswith("application/json") and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            body = gzip.compress(body, 5)
            extra.append(("Content-Encoding", "gzip"))
        if ctype.startswith("application/json"):
            extra.append(("Cache-Control", "no-store"))
        self.head(code, ctype, len(body), extra)
        if self.command != "HEAD":
            self.wfile.write(body)

    def fail(self, code, message):
        self.close_connection = True  # the rest of the request may be unread
        self.reply(code, {"error": said(message)}, extra=[("Connection", "close")])

    def token(self):
        try:
            c = http.cookies.SimpleCookie(self.headers.get("Cookie") or "")
            return c["ws_s"].value if "ws_s" in c else ""
        except http.cookies.CookieError:
            return ""

    def authed(self):
        t = self.token()
        if not t:
            return False
        sid, c, now = token_id(t), read_json(PANEL_CFG, {}), time.time()
        if c.get("sessions", {}).get(sid, 0) <= now:
            return False
        record = c.get("devices", {}).get(sid)  # none for a session made by version 2.0, which is never renewed
        if record and now - record["used"] > USED_EVERY:
            P.touch(sid, self.visitor())
        return True

    def signed_in(self):
        """`authed`, answering 401 when not. Asked again once a body is in: only a session that is still there acts."""
        if self.authed():
            return True
        self.fail(401, "login")
        return False

    def cookie(self, value, age):
        return ("Set-Cookie", "ws_s=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Strict%s" % (value, age, "; Secure" if self.https() else ""))

    def do_HEAD(self):
        self.do_GET()

    def guard(self, fn):
        """Run a request and turn problems into answers the page can show."""
        LANG.ar = self.headers.get("X-Lang") == "ar"
        try:
            fn()
        except Stale as e:
            self.reply(403, {"error": said(e)})
        except Err as e:
            self.reply(getattr(e, "code", 400), dict(getattr(e, "data", {}), error=said(e)))
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            with contextlib.suppress(Exception):
                self.fail(500, BROKEN)

    def do_GET(self):
        self.guard(self.get)

    def do_POST(self):
        self.guard(self.post)

    def get(self):
        u = urllib.parse.urlsplit(self.path)
        if u.path in STATIC:
            return self.static(STATIC[u.path])
        if not u.path.startswith("/api/"):
            return self.reply(404, {"error": "not found"})
        if u.path == "/api/hello":
            return self.reply(200, {"passkey": any(k.get("rp") == key_name(self.host()) for k in read_json(PANEL_CFG, {}).get("keys", []))})
        if not self.authed():
            return self.reply(401, {"error": "login"})
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query, keep_blank_values=True).items()}
        if u.path == "/api/chrome/ws":
            return self.viewer()
        if u.path == "/api/up":
            return self.uploaded(q)
        if u.path == "/api/fs/raw":
            return self.raw(q)
        if u.path == "/api/fs/zip":
            return self.zip(q)
        res = api_door(self.host(), token_id(self.token())) if u.path == "/api/door" else api_get(u.path, q)
        self.reply(404, {"error": "not found"}) if res is None else self.reply(200, res)

    def static(self, name):
        data, packed = P.files.get(name) or P.files.setdefault(name, asset(name))
        ctype, extra = TYPES[name.rsplit(".", 1)[1]], []
        if packed and (name == "index.html" or "gzip" not in (self.headers.get("Accept-Encoding") or "")):
            data, packed = gzip.decompress(data), False
        if packed:
            extra.append(("Content-Encoding", "gzip"))
        if name == "index.html":  # the code editor writes its own styles: they are let in by a number made for this page alone
            n = secrets.token_urlsafe(16)
            body = data.replace(b"%NONCE%", n.encode())
            me = "wss://%s ws://%s" % (self.host(), self.host()) if self.host() else ""
            self.head(200, ctype, len(body), [("Cache-Control", "no-store")],
                      "default-src 'none'; script-src 'self'; style-src 'self' 'nonce-%s'; font-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
                      "connect-src 'self' %s; manifest-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'" % (n, me))
            if self.command != "HEAD":
                self.wfile.write(body)
            return
        tag = '"%s"' % hashlib.sha256(data).hexdigest()[:20]
        extra += [("ETag", tag), ("Cache-Control", "no-cache"), ("Vary", "Accept-Encoding")]
        same = self.headers.get("If-None-Match") == tag
        self.head(304 if same else 200, ctype, 0 if same else len(data), extra)
        if not same and self.command != "HEAD":
            self.wfile.write(data)

    def uploaded(self, q):
        """An image that was attached to a chat."""
        name, f = need_project(q.get("p", "")), q.get("f", "")
        ext = f.rsplit(".", 1)[-1].lower()
        path = uploads_dir(name) / os.path.basename(f)
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", f) or ext not in ("png", "jpg", "jpeg", "webp", "gif") or not path.is_file():
            return self.reply(404, {"error": "not found"})
        self.reply(200, path.read_bytes(), TYPES[ext], [("Cache-Control", "private, max-age=86400")])

    def raw(self, q):
        """A file as it is: shown when it is a picture, a video or a PDF, downloaded otherwise. Nothing in it can act on the panel."""
        p = fs_path(q.get("path"))
        ext = p.suffix.lower().lstrip(".")
        kind = SHOWN.get(ext) if not q.get("dl") else None
        name = urllib.parse.quote(p.name)
        self.send_file(p, kind or "application/octet-stream", [("Content-Disposition", "%s; filename*=UTF-8''%s" % ("inline" if kind else "attachment", name))],
                       "default-src 'none'; style-src 'unsafe-inline'; img-src data:; media-src 'self'" + ("" if ext == "pdf" else "; sandbox"))

    def send_file(self, p, ctype, extra, csp):
        try:
            f = open(str(p), "rb")
        except OSError as e:
            fs_fail(e)
        with f:
            size = os.fstat(f.fileno()).st_size
            if stat.S_ISDIR(os.fstat(f.fileno()).st_mode):
                raise Err("That is a folder", "هاد مجلد")
            a, b, code = 0, size - 1, 200
            m = re.match(r"^bytes=(\d*)-(\d*)$", self.headers.get("Range") or "")
            if m and (m.group(1) or m.group(2)) and size:  # videos are fetched in pieces
                a = int(m.group(1)) if m.group(1) else max(0, size - int(m.group(2)))
                b = min(int(m.group(2)), size - 1) if m.group(1) and m.group(2) else size - 1
                if a > b:
                    return self.head(416, ctype, 0, [("Content-Range", "bytes */%d" % size)])
                code, extra = 206, extra + [("Content-Range", "bytes %d-%d/%d" % (a, b, size))]
            left = b - a + 1
            self.head(code, ctype, left, extra + [("Accept-Ranges", "bytes"), ("Cache-Control", "private, no-cache")], csp)
            if self.command == "HEAD":
                return
            f.seek(a)
            while left > 0:
                chunk = f.read(min(left, 1 << 18))
                if not chunk:
                    self.close_connection = True
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def zip(self, q):
        p = fs_path(q.get("path"))
        if not p.is_dir():
            raise Err("That is not a folder", "هاد مش مجلد")
        if q.get("check"):  # the page asks first, so that it can show a refusal itself
            zip_fits(zip_plan(p)[1])
            return self.reply(200, {})
        tmp = fs_pack(p)
        try:
            self.send_file(Path(tmp), "application/zip", [("Content-Disposition", "attachment; filename*=UTF-8''%s.zip" % urllib.parse.quote(p.name or "files"))], "default-src 'none'")
        finally:
            os.unlink(tmp)

    def same_site(self):
        origin = self.headers.get("Origin")
        return not origin or urllib.parse.urlsplit(origin).netloc.lower() == self.host()

    def viewer(self):
        """The open Browser page keeps a WebSocket here."""
        if (self.headers.get("Upgrade") or "").lower() != "websocket" or not self.headers.get("Sec-WebSocket-Key") or not self.headers.get("Origin") or not self.same_site():
            return self.fail(400, "bad request")
        upgrade(self)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        Viewer(Wire(self.connection, self.rfile, False), token_id(self.token())).serve(q.get("lang") == ["ar"])

    def post(self):
        u = urllib.parse.urlsplit(self.path)
        if self.headers.get("X-WS") != "1":
            return self.fail(403, "missing header")
        if not self.same_site():
            return self.fail(403, "cross-site request refused")
        n = as_int(self.headers.get("Content-Length"), -1)
        if n < 0:
            return self.fail(411, "length required")
        if u.path in ("/api/login", "/api/passkey"):
            return self.login(n, u.path == "/api/passkey")
        if not self.signed_in():
            return
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if u.path == "/api/upload":
            return self.upload(q, n)
        if n > MAX_JSON:
            return self.fail(413, T("That is too much at once", "الطلب كبير كثير"))
        body = self.rfile.read(n)
        mark = door_mark()  # before the session is looked at, so that no sign-out falls between the two
        if not self.signed_in():
            return
        try:
            d = json.loads(body or b"{}")
        except ValueError:
            d = None
        if not isinstance(d, dict):
            return self.reply(400, {"error": "bad request"})
        if u.path == "/api/logout":
            P.end_session(self.token())
            return self.reply(200, {}, extra=[self.cookie("", 0)])
        if u.path == "/api/do":
            return self.reply(200, api_do(d, self.host(), mark, token_id(self.token())))
        if u.path == "/api/fs/write":
            return self.reply(200, fs_write(d.get("path"), str(d.get("text") or ""), str(d.get("v") or "")))
        if u.path not in ("/api/say", "/api/choose", "/api/keys", "/api/resize"):
            return self.reply(404, {"error": "not found"})
        win = pane_target(str(d.get("p") or ""), str(d.get("w") or ""))
        if u.path == "/api/say":
            if not str(d.get("text") or "").strip():
                raise Err("Nothing to send", "الرسالة فاضية")
            say(win["pane"], str(d["text"])[:100000])
        elif u.path == "/api/choose":
            choose(win["pane"], str(d.get("id") or ""), as_int(d.get("i"), -1))
        elif u.path == "/api/keys":
            if d.get("key"):
                send_key(win["pane"], str(d["key"]))
            elif d.get("type"):
                send_type(win["pane"], str(d["type"])[:2000])
            else:
                send_paste(win["pane"], str(d.get("text") or "")[:100000])
                if d.get("enter"):
                    time.sleep(0.15)
                    send_key(win["pane"], "Enter")
        else:
            cols, rows = max(20, min(as_int(d.get("cols"), 80), 300)), max(10, min(as_int(d.get("rows"), 30), 120))
            tmux("resize-window", "-t", win["wid"], "-x", str(cols), "-y", str(rows))
        self.reply(200, {})

    def login(self, n, begin):
        if n > 32768:
            return self.fail(413, "too large")
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            d = {}
        d, ip = d if isinstance(d, dict) else {}, self.visitor()
        if begin:  # a device asks for the number it has to sign
            name = key_name(self.host())
            return self.reply(200, {"challenge": CHALLENGES.new("webauthn.get"), "rp": name,
                                    "ids": [k["id"] for k in read_json(PANEL_CFG, {}).get("keys", []) if k.get("rp") == name]})
        key = d.get("key") if isinstance(d.get("key"), dict) else None
        if key is not None:
            try:
                passkey_known(key)
            except Err as e:
                return self.reply(403, {"error": said(e)})
        with P.lock:  # one attempt at a time
            status, answer, proof, how = self.attempt(d, key, ip)
            many = P.many_wrong()
            if status == 200:
                device = self.device(d, how, ip)
                plan, text = sign_in_ready(device)
        if many:
            many_wrong_alert(many)
        if status != 200:
            if answer.pop("wrong", False):
                time.sleep(0.4)  # outside the lock: it slows this connection, not the other sign-ins
            return self.reply(status, answer)
        send_before_session(plan, text)  # before whoever signed in holds a session that could stop it
        token = P.new_session(device, proof)
        if not token:
            return self.reply(403, {"error": said(NOT_YOU)})
        with P.lock:
            P.right(ip)
        self.reply(200, {}, extra=[self.cookie(token, SESSION_MAX_DAYS * 86400)])  # the server decides when it ends

    def attempt(self, d, key, ip):
        """One attempt, under P.lock: (200, {}, what was checked, the way in), or (status, the answer, None, "")."""
        wait = P.may_try(ip, key is not None)
        if wait > 0:
            m = int(wait // 60) + 1
            return 429, {"error": said(T("Too many attempts. Wait %d min." % m, "محاولات كثيرة. استنى %d دقيقة." % m))}, None, ""
        proof = door_mark()  # read before the check: see still_holds
        try:
            how = self.way_in(d, key, proof)
        except Err as e:
            P.wrong(ip)
            return 403, dict(getattr(e, "data", {}), error=said(e), wrong=True), None, ""
        if not how:
            return 403, {"need": "code", "error": said(T("Type the code from your app", "اكتب الكود من تطبيقك"))}, None, ""
        return 200, {}, proof, how

    def way_in(self, d, key, proof):
        """Check what was sent and note it in `proof`. "" when the password is right and the code is still needed."""
        if key is not None:
            proof["key"] = passkey_ok(self.host(), key)
            return "key"
        pw = str(d.get("password") or "")[:1000]
        proof["salt"] = check_password(pw) if pw else ""
        if not proof["salt"]:
            raise Err("Wrong password", "كلمة السر غلط")
        if not read_json(PANEL_CFG, {}).get("totp"):
            return "pw"
        if not d.get("code"):
            return ""
        if not second_ok(d["code"]):
            e = Err("That code is not right", "الكود مش مزبوط")
            e.data = {"need": "code"}
            raise e
        return "code"

    def device(self, d, how, ip):
        """The record of a device that signs in. The header of the browser is not kept, only the name made from it."""
        return {"name": device_name(self.headers.get("User-Agent") or ""), "app": d.get("app") is True, "how": how, "ip": as_address(ip)}

    def upload(self, q, n):
        """Save a file into a folder or attach it to a chat, or read a skill archive."""
        into, skill = q.get("dir"), q.get("kind") == "skill"
        if not 0 <= n <= (MAX_FILE if into else MAX_UPLOAD) or not (n or into):
            return self.fail(413, T("Files can be up to 4 GB", "الملف لازم يكون أقل من 4 جيجا") if into else T("Attachments can be up to 40 MB", "المرفق لازم يكون أقل من 40 ميجا"))
        name = os.path.basename(q.get("n", "")).strip()
        if into:
            folder, name = fs_path(into), name[:200] or "file"
            if folder == DOWNLOADS:
                folder.mkdir(exist_ok=True)
            if not folder.is_dir():
                return self.fail(400, T("There is no such folder", "ما في مجلد بهالمسار"))
            path, i = folder / name, 2
            stem, ext = os.path.splitext(name)
            while os.path.lexists(str(path)):
                path, i = folder / ("%s %d%s" % (stem, i, ext)), i + 1
        else:
            folder = home_dir()
            if not skill:
                folder = uploads_dir(q.get("p", ""))
            base = re.sub(r"[^A-Za-z0-9._-]+", "_", name)[-80:].strip("._-") or "file"
            path = folder / ("%s-%s-%s" % (time.strftime("%m%d-%H%M%S"), secrets.token_hex(2), base))
        tmp, left = path.with_name(".%s.part" % secrets.token_hex(6)), n
        try:
            with open(str(tmp), "wb") as f:
                while left > 0:
                    chunk = self.rfile.read(min(left, 1 << 18))
                    if not chunk:
                        break
                    f.write(chunk)
                    left -= len(chunk)
            if left:
                return self.fail(400, T("The upload was cut off. Try again.", "الرفع انقطع، جرّب مرة ثانية"))
            if not self.signed_in():
                return
            os.replace(str(tmp), str(path))
        except OSError as e:
            self.close_connection = True
            fs_fail(e)
        finally:
            with contextlib.suppress(OSError):
                tmp.unlink()
        if skill:
            try:
                return self.reply(200, skill_unzip(path))
            finally:
                path.unlink()
        self.reply(200, {"path": str(path if into else path.resolve()), "f": path.name})


def watch_loop():
    time.sleep(2)
    while True:
        for step in (stats_update, metrics_add, watch_pass, trash_old, chrome_rest):
            try:
                step()
            except Exception:
                traceback.print_exc()
        time.sleep(60 - time.time() % 60)


def cmd_web():
    if not panel_ready():
        raise Err("Set the panel password first:  ws web passwd")
    if BIND not in ("127.0.0.1", "::1", "localhost"):
        print("[ws] WARNING: listening on %s without HTTPS. Use 127.0.0.1 and `ws domain <name>` instead." % BIND, flush=True)

    class Server(http.server.ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True
        request_queue_size = 32
        address_family = socket.AF_INET6 if ":" in BIND else socket.AF_INET

        def handle_error(self, request, client_address):
            if not isinstance(sys.exc_info()[1], (ConnectionError, socket.timeout, TimeoutError)):
                traceback.print_exc()

    try:
        srv = Server((BIND, PORT), Handler)
    except OSError as e:
        raise Err("Port %d: %s. To pick another one, run:  WS_PORT=%d ws setup" % (PORT, e.strerror, PORT + 1))
    P.also = str(read_json(PANEL_CFG, {}).get("also") or "")
    if P.also:
        with contextlib.suppress(OSError):
            two = Server((P.also, PORT), Handler)
            threading.Thread(target=two.serve_forever, daemon=True).start()
    chrome_forget_gone()
    threading.Thread(target=watch_loop, daemon=True).start()
    print("[ws] panel %s on http://%s:%d" % (VERSION, BIND, PORT), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


# ---------------------------------------------------------------------- CLI

LABELS = {"on": "open", "idle": "ready", "busy": "working", "ask": "NEEDS YOU", "retry": "retrying", "boot": "starting",
          "app": "in the app", "down": "down", "off": "off"}


def cmd_ls(as_json=False):
    st = api_state({})
    s, rows = st["sys"], st["data"]["projects"]
    if as_json:
        print(json.dumps({"sys": s, "projects": rows}, indent=1, ensure_ascii=False))
        return 0
    print("%s  load %.2f/%d  mem %d%%  disk %d%%  panel %s" % (
        s["host"], s["load"], s["cpus"], pct(s["mem_free"], s["mem_total"]), pct(s["disk_free"], s["disk_total"]),
        "on :%d" % PORT if "web" in win_map().get(PANEL, {}) else "off"))
    if not rows:
        print("No projects yet. Create one:  ws new <name> [owner/repo]")
        return 0
    fmt = "%-22s %-10s %-9s %-16s %-6s %-6s %s"
    print(fmt % ("PROJECT", "CLAUDE", "ACCOUNT", "BRANCH", "CHANGED", "SYNC", "RUNNER"))
    for r in rows:
        g = r["git"]
        sync = "-" if not g["up"] else "+%d-%d" % (g["ahead"], g["behind"]) if g["ahead"] or g["behind"] else "="
        print(fmt % (r["name"], LABELS[r["state"]], r["account"], g["branch"] or "-", g["dirty"], sync, r["runner"] or "-"))
    return 0


def cmd_open(name):
    need_project(name)
    proj_up(name)
    for w in win_map().get(sess(name), {}).values():
        tmux("resize-window", "-A", "-t", w["wid"])
    os.execvp("tmux", ["tmux", "switch-client" if os.environ.get("TMUX") else "attach-session", "-t", "=%s" % sess(name)])


def here():
    """The project whose tmux session this command runs in."""
    if os.environ.get("TMUX"):
        s = tmux("display-message", "-p", "#{session_name}")[1].strip()
        for n in projects():
            if sess(n) == s:
                return n
    raise Err("Run this inside a project's tmux session, or name the project")


def ask_yes(q, default=True):
    try:
        a = input(q + (" [Y/n] " if default else " [y/N] ")).strip().lower()
        return a in ("y", "yes") or (default and not a)
    except EOFError:
        return False


def install_self():
    """Setup can be run from wherever the file was copied to: it moves itself where the shell finds it."""
    dest = HOME / ".local" / "bin" / "ws"
    if not ASSETS or SELF == dest.resolve():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    new = dest.with_name(".ws.%d.new" % os.getpid())
    shutil.copyfile(str(SELF), str(new))
    os.chmod(str(new), 0o755)
    os.replace(str(new), str(dest))
    print("Installed as %s\n" % dest, flush=True)
    os.environ["PATH"] = LOGIN_PATH  # so that the copy can tell whether the shell finds `ws` already
    os.execv(sys.executable, [sys.executable, str(dest), "setup"])


def cmd_setup():
    global PORT
    if os.geteuid() == 0:
        print("You are signed in as root. Claude Code and GitHub's runner are meant for a normal user, so create one first:\n\n"
              "  adduser dev && usermod -aG sudo dev\n  cp %s /home/dev/ws && chown dev:dev /home/dev/ws\n"
              "  su - dev\n  python3 ~/ws setup\n" % shlex.quote(str(SELF)))
        if not ask_yes("Continue as root anyway?", default=False):
            return 1
    install_self()
    print("ws %s setup\n" % VERSION)
    live = live_services()
    if live:
        print("This server already runs: %s.\nThey stay as they are: no restarts, no changes to their files, and Claude has to ask you before it touches them.\n" % ", ".join(live))

    def show():
        rows = doctor()
        for c in rows:
            print("  %s %s%s" % ("ok " if c["ok"] else "!! ", c["en"], "" if c["ok"] else "\n        " + c["fix"]))
        print()
        return rows
    rows = show()
    apt = [c["fix"][len(APT):] for c in rows if not c["ok"] and c["fix"].startswith(APT)]
    if not shutil.which("crontab"):
        apt.append("cron")
    if apt and shutil.which("apt-get") and ask_yes("Install the missing packages (%s) with apt now?" % " ".join(apt)):
        if not as_root("apt_safe " + " ".join(apt)) and len(apt) > 1:
            for x in apt:  # one unknown package must not hold back the rest
                as_root("apt_safe " + x)
        if not shutil.which("gh"):
            print("\nThis system has no package for GitHub's gh tool. How to add it: https://github.com/cli/cli/blob/trunk/docs/install_linux.md\n")
    if not shutil.which(claude_name()) and shutil.which("curl") and ask_yes("Install Claude Code with Anthropic's installer now?"):
        subprocess.call(["bash", "-c", "curl -fsSL https://claude.ai/install.sh | bash"])
    own_panel()  # stop here: the question below would be asked for ever
    if not panel_ready() or not ask_yes("The panel already has a password. Keep it?"):
        while True:
            a = getpass.getpass("Choose a password for the web panel (8+ characters): ")
            if a != getpass.getpass("Again: "):
                print("They differ - try again.")
                continue
            try:
                set_password(a)
                break
            except Err as e:
                print(e)
    if shutil.which("crontab") and not autostart_on() and \
            ask_yes("Start everything by itself after a reboot, and check on it every 5 minutes?"):
        try:
            autostart_set(True)
        except Err as e:  # the rest of the setup does not depend on it
            print("%s\n  Later: ws autostart on" % e)
    ROOT.mkdir(mode=0o750, parents=True, exist_ok=True)  # not for the server's other users
    ssh_key(create=True)
    if "web" not in win_map().get(PANEL, {}):  # keep clear of whatever else runs on this server
        first = PORT
        while panel_answers() and PORT < first + 50:
            PORT += 1
        if PORT != first:
            os.environ.pop("WS_PORT", None)
            print("\nPort %d belongs to another program here, so the panel uses %d." % (first, PORT))
    with locked("panel"):
        c = read_json(PANEL_CFG, {})
        c["port"] = PORT
        save_panel(c)
    restart_panel()
    print("\nThe panel is running.")
    url = read_json(PANEL_CFG, {}).get("url")
    if url:
        print("\n    %s\n" % url)
    else:
        print("\nWhat address should it have? Write a name under your own domain, for example panel.example.com.")
        print("Without a domain, press Enter for a free https address. Or write no, to keep it on this server only.\n")
        while True:
            try:
                a = input("Address: ").strip()
                if a.lower() in ("no", "n"):
                    print("\nIt answers on this server at http://127.0.0.1:%d. From a computer, open a tunnel and go to http://localhost:%d:" % (PORT, PORT))
                    print("  ssh -L %d:127.0.0.1:%d %s@<server>" % (PORT, PORT, getpass.getuser()))
                    print("To give it an address later:  ws domain panel.example.com")
                else:
                    cmd_domain(a)
                break
            except EOFError:
                print("\nTo give it an address later:  ws domain panel.example.com")
                break
            except Err as e:
                print("\n%s\n" % e)
                if not ask_yes("Try again?"):
                    print("To do it later:  ws domain %s" % (a or "panel.example.com"))
                    break
    print("The rest (Claude sign-in, GitHub, projects) is done from the panel.")
    if not shutil.which("ws", path=LOGIN_PATH):
        print("The `ws` command works from your next SSH login, or after:  source ~/.profile")
    return 0


def cmd_uninstall():
    """Take the panel off this server. Your projects, and everything that was here before it, stay."""
    if os.environ.get("TMUX"):
        raise Err("Run this from a plain SSH login: it closes the tmux sessions, this one included")
    names = projects()
    runners = [n for n in names if runner_dir(n).is_dir()]
    if runners:
        raise Err("These projects still have a GitHub runner: %s\nRemove each one first, so that GitHub hears of it:  ws runner rm <name>" % ", ".join(runners))
    print("This removes the panel, its address, its settings and trash, the sign-ins of extra Claude accounts, and the shared browser with its sign-ins.\n"
          "It closes %d project session%s. Your projects stay in %s, and nothing else on this server is changed.\n" % (len(names), "" if len(names) == 1 else "s", ROOT))
    if not ask_yes("Remove it?", default=False):
        return 1
    if read_json(PANEL_CFG, {}).get("url") or any(os.path.exists(x) for x in (CADDY_OURS, APACHE_SPOT) + NGINX_SPOTS):
        domain_off()
    if shutil.which("crontab"):
        try:
            autostart_set(False)
        except Err as e:  # go on removing; the two lines can be taken out by hand
            print("%s\n  Remove the lines marked '%s' yourself: crontab -e" % (e, CRON_TAG))
            if CRON_BEFORE.exists():  # its folder is removed below
                os.replace(str(CRON_BEFORE), str(HOME / "crontab.before-ws"))
                print("  The copy of the table is now %s" % (HOME / "crontab.before-ws"))
    chrome_stop()
    for n in names:
        write_brief(n, gone=True)
    for x in [PANEL] + [sess(n) for n in names]:
        tmux("kill-session", "-t", "=%s" % x)
    time.sleep(1)
    shutil.rmtree(str(WS_HOME), ignore_errors=True)
    me = HOME / ".local" / "bin" / "ws"
    if me.exists():
        me.unlink()
    print("\nRemoved. These are yours and stay: %s, ~/.claude (Claude Code's sign-in, skills and conversations), and ~/.ssh (your key, and the servers you added in ws_hosts)." % ROOT)
    return 0


def panel_answers():
    try:
        with socket.create_connection(({"0.0.0.0": "127.0.0.1", "::": "::1"}.get(BIND, BIND), PORT), timeout=2):
            return True
    except OSError:
        return False


def restart_panel():
    """(Re)start the web panel and wait until it answers."""
    w = win_map().get(PANEL, {}).get("web")
    if w:
        tmux("kill-window", "-t", w["wid"])
    for _ in range(20):
        if not panel_answers():
            break
        time.sleep(0.25)
    panel_up()
    for _ in range(60):
        w = win_map().get(PANEL, {}).get("web")
        if w and panel_answers():
            return
        time.sleep(0.25)
    tail = [l for l in capture(w["pane"]).splitlines() if l.strip()][-6:] if w else []
    raise Err("The panel did not start on port %d.\n%s" % (PORT, "\n".join(tail)))


def ask_password():
    x = getpass.getpass("New panel password (8+ characters): ")
    if x != getpass.getpass("Again: "):
        raise Err("They differ")
    return x


def cmd_door(action):
    """`ws web passwd|reset|signout|devices`: who gets into the panel, seen and changed from a terminal."""
    if action == "devices":
        return print_devices()
    if action == "signout":
        sign_out_all()
        print("Every device is signed out of the panel. The password, Face ID and the code from an app are as they were.")
        return
    own_panel(need_password=action == "reset")  # say no before asking for anything
    password = ask_password()
    plan = alert_plan()
    set_password(password, reset=action == "reset")
    sending = way_alert(plan, "password" if action == "passwd" else "reset")
    if action == "passwd":
        print("Saved. Everyone is signed out of the panel.")
    else:
        print("Saved. Face ID and fingerprint keys and the code from an app are removed, and every device is signed out.\n"
              "The panel now opens with the new password alone, until you add Face ID and the code again in Settings.")
    wait_sent(sending)  # its threads would end with the command


def cmd_account(a):
    if a.action == "ls":
        for s in api_accounts():
            left = days_left(s["expires"]) if s["expires"] else None
            used = [n for n in projects() if cfg(n)["account"] == s["label"]]
            print("%-12s %-11s %-30s %-8s %s%s" % (
                s["label"], "signed in" if s["ok"] else "SIGNED OUT", s["email"] or ("(token)" if s["token"] else "-"), s["plan"],
                "ends in %dd  " % left if left is not None else "", "used by: " + ", ".join(used) if used else ""))
    elif a.action in ("add", "login"):
        if a.label != "default":
            acct_add(a.label)
        subprocess.call([claude_bin(), "auth", "login"], env=acct_env(a.label))
        print("\nUse it for a project with:  ws use %s <project>" % a.label)
    elif a.action == "token":
        acct_set_token(a.label, getpass.getpass("Paste the token from `claude setup-token` (hidden): "))
        print("Saved for account '%s'. Token accounts work in the terminal and the panel, not in the Claude phone app." % a.label)
    elif a.action == "rm":
        acct_rm(a.label)
        print("Removed.")
    return 0


HELP = """ws %s - every project gets a folder, a tmux session and Claude Code, with a web panel

  ws setup                         first run (and updates): checks, panel password, autostart, start the panel
  ws                               list projects and their state (ws ls --json for scripts)
  ws new <name> [owner/repo|url]   create a project (or --create a private GitHub repo, or --link <folder>)
  ws up [name...]                  start everything that is on, or the named projects
  ws stop <name>                   stop a project until you start it again
  ws restart <name>                restart Claude in a project (same conversation)
  ws open <name>                   attach to the project's tmux session
  ws use <account> [name]          switch the Claude account of a project (inside its tmux: no name needed)
  ws set <name> <key> <value>      mode tui|server, perm default|acceptEdits|plan|auto, args "<flags>", title, url ...

  ws account ls|add|token|rm [label]   Claude accounts: browser sign-in, or a token from `claude setup-token`
  ws as <account> <command...>     run a command as an account, e.g. ws as work claude
  ws skills                        list the skills in ~/.claude/skills and share them with every account
  ws plugin <args...>              run `claude plugin <args>` for every account
  ws runner add|rm <name>          GitHub Actions self-hosted runner for the project's repo
  ws watch                         one check: restart what stopped, report problems (cron runs it)
  ws autostart on|off              start after a reboot + check every 5 minutes
  ws domain <panel.example.com>    open the panel at an https address of your own (ws domain off: take it off again)
  ws web restart|passwd            restart the panel, or change its password
  ws web reset                     locked out: a new password, and Face ID and the code from an app are removed
  ws web signout                   sign every device out of the panel
  ws web devices                   the devices that are signed in to the panel
  ws chrome up|stop                the shared browser
  ws doctor                        check the server
  ws uninstall                     take the panel off this server; your projects stay
""" % VERSION


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "_run":
        return cmd_run(*argv[1:4])
    if argv and argv[0] == "_exec":
        return cmd_exec(*argv[1:6])
    if argv and argv[0] == "_mcp":
        return run_mcp()
    if argv and argv[0] == "_relay":
        return run_relay(int(argv[1]), argv[2:])
    if argv and argv[0] == "as":
        if len(argv) < 3:
            raise Err("Usage: ws as <account> <command...>")
        os.execvpe(argv[2], argv[2:], acct_env(need_account(argv[1])))
    if argv and argv[0] == "plugin":
        return plugin_all(argv[1:], print)
    if argv and argv[0] in ("help", "-h", "--help"):
        print(HELP)
        return 0
    ap = argparse.ArgumentParser(prog="ws", add_help=False)
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("setup")
    sub.add_parser("ls").add_argument("--json", action="store_true")
    x = sub.add_parser("new")
    x.add_argument("name")
    x.add_argument("repo", nargs="?", default="")
    x.add_argument("--create", action="store_true")
    x.add_argument("--link", default="")
    x.add_argument("--account", default="default")
    sub.add_parser("up").add_argument("names", nargs="*")
    for c in ("stop", "restart", "open"):
        sub.add_parser(c).add_argument("name")
    x = sub.add_parser("use")
    x.add_argument("account")
    x.add_argument("name", nargs="?", default="")
    x = sub.add_parser("set")
    x.add_argument("name")
    x.add_argument("key")
    x.add_argument("value")
    x = sub.add_parser("account")
    x.add_argument("action", choices=["ls", "add", "login", "token", "rm"], nargs="?", default="ls")
    x.add_argument("label", nargs="?", default="")
    sub.add_parser("skills")
    x = sub.add_parser("runner")
    x.add_argument("action", choices=["add", "rm"])
    x.add_argument("name")
    x.add_argument("--labels", default="")
    x.add_argument("--allow-public", action="store_true")
    sub.add_parser("watch")
    sub.add_parser("autostart").add_argument("state", nargs="?", choices=["on", "off", "status"], default="status")
    sub.add_parser("web").add_argument("action", nargs="?", choices=["passwd", "reset", "signout", "devices", "restart"])
    sub.add_parser("domain").add_argument("name", nargs="?", default="")
    sub.add_parser("chrome").add_argument("action", choices=["up", "stop"])
    sub.add_parser("doctor")
    sub.add_parser("uninstall")
    a = ap.parse_args(argv)

    if a.cmd in (None, "ls"):
        return cmd_ls(getattr(a, "json", False))
    if a.cmd == "setup":
        return cmd_setup()
    if a.cmd == "uninstall":
        return cmd_uninstall()
    if a.cmd == "new":
        name, repo = a.name, a.repo
        if not repo and ("/" in name or ":" in name):
            name, repo = "", name
        try:
            name = proj_new(name, repo, a.create, a.link, account=a.account)["p"]
        except Err as e:
            if e.asks != "live" or not sys.stdin.isatty():
                raise
            print("%s\n" % e)
            if input("Work on the live folder anyway? [y/N] ").strip().lower() not in ("y", "yes"):
                return 1
            name = proj_new(name, repo, a.create, a.link, sure=True, account=a.account)["p"]
        print("Open it with:  ws open %s" % name)
    elif a.cmd == "up":
        wm = win_map()
        with contextlib.suppress(Err):
            if not a.names and panel_up(wm):
                print("web panel: started on port %d" % PORT)
        for n in a.names or [n for n in projects() if not cfg(n)["off"]]:
            try:
                new = proj_up(n, wm)
            except Err as e:
                if a.names:
                    raise
                print("%s: %s" % (n, e))
                continue
            print("%s: %s" % (n, "started " + ", ".join(new) if new else "already running"))
            if new and live_services() and not a.names:
                time.sleep(4)  # one after another, so that each sees how much memory the last one took
        skills_sync()
    elif a.cmd == "stop":
        proj_stop(a.name)
    elif a.cmd == "restart":
        proj_restart(a.name)
    elif a.cmd == "open":
        cmd_open(a.name)
    elif a.cmd == "use":
        name = a.name or here()
        proj_set(name, {"account": a.account})
        print("%s now uses the account '%s'" % (name, a.account))
    elif a.cmd == "set":
        v = a.value
        proj_set(a.name, {a.key: v.lower() in ("1", "on", "yes", "true") if a.key in ("ssh_ask", "hidden", "chrome") else
                          [s for s in v.split(",") if s] if a.key == "servers" else v})
    elif a.cmd == "account":
        if a.action != "ls" and not a.label:
            raise Err("Usage: ws account %s <label>" % a.action)
        return cmd_account(a)
    elif a.cmd == "skills":
        skills_sync()
        for s in skills_list():
            print("%-24s %s" % (s["name"], s["description"][:70]))
        print("%d skill(s) in %s, shared with %d extra account(s)." % (len(skills_list()), skills_home(), len(accounts())))
    elif a.cmd == "runner":
        runner_add(a.name, a.labels, a.allow_public) if a.action == "add" else runner_rm(a.name)
    elif a.cmd == "watch":
        res = watch_pass()
        if res is None:
            print("another check is running")
            return 0
        for x in res[0]:
            print("started %s" % x)
        for x in res[1]:
            print("problem: %s%s" % (x["p"] + ": " if x["p"] else "", x["en"]))
        if not res[0] and not res[1]:
            print("all good")
    elif a.cmd == "autostart":
        if a.state != "status":
            autostart_set(a.state == "on")
        print("autostart is %s" % ("on" if CRON_TAG.encode() in cron_table() else "off"))  # says why when it cannot tell
    elif a.cmd == "web":
        if a.action in ("passwd", "reset", "signout", "devices"):
            cmd_door(a.action)
        elif a.action == "restart":
            restart_panel()
            print("panel restarted on port %d" % PORT)
        else:
            return cmd_web()
    elif a.cmd == "domain":
        if not a.name:
            print(read_json(PANEL_CFG, {}).get("url") or "The panel answers on this server only, at http://127.0.0.1:%d\nGive it an address:  ws domain panel.example.com" % PORT)
            return 0
        return cmd_domain(a.name)
    elif a.cmd == "chrome":
        chrome_up() if a.action == "up" else chrome_stop()
    elif a.cmd == "doctor":
        rows = doctor()
        for c in rows:
            print("  %s %s%s" % ("ok " if c["ok"] else "!! ", c["en"], "" if c["ok"] else "\n        " + c["fix"]))
        return 0 if all(c["ok"] for c in rows) else 1
    return 0


# @@ASSETS@@

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Err as e:
        print("ws: %s" % e, file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
