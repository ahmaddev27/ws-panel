#!/usr/bin/env python3
"""Sign-in: the way back in over SSH, and what a signed-out device loses.

Safe anywhere: everything is in a temp folder, the panel's request handler runs inside this check on a free port of
127.0.0.1, and the installed panel, tmux and Chrome are not touched. Run it as `python3 checks/signin.py`. It needs a
POSIX system.
"""
import contextlib
import http.client
import importlib.util
import json
import os
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "ws.py"

# The command line in a process of its own, as over SSH: the panel's memory is out of its reach.
CLI = """
import getpass, json, runpy, sys
answers = iter(json.loads(sys.argv[1]))
getpass.getpass = lambda prompt="": next(answers)
sys.argv = [sys.argv[2]] + sys.argv[3:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""

tmp = Path(tempfile.mkdtemp(prefix="ws-check-"))
os.environ.update(HOME=str(tmp), WS_HOME=str(tmp / "ws"), WS_ROOT=str(tmp / "projects"), WS_IP="192.0.2.1")
spec = importlib.util.spec_from_file_location("ws", str(SRC))
ws = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ws)

failed = []


def ok(name, cond):
    print("%s %s" % ("ok " if cond else "!! ", name))
    if not cond:
        failed.append(name)


def cli(*argv, answers=()):
    r = subprocess.run([sys.executable, "-c", CLI, json.dumps(list(answers)), str(SRC)] + list(argv),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=60)
    return r.returncode, r.stdout + r.stderr


def door():
    return ws.read_json(ws.PANEL_CFG, {})


def request(method, path, body=None, cookie=""):
    """(status, the answer, the cookie that was set)"""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    c.request(method, path, None if body is None else json.dumps(body), {"X-WS": "1", "Cookie": cookie})
    r = c.getresponse()
    data = json.loads(r.read().decode("utf-8") or "{}")
    c.close()
    return r.status, data, (r.getheader("Set-Cookie") or "").split(";")[0]


def login(password, **more):
    return request("POST", "/api/login", dict(more, password=password))


def alive(cookie):
    return request("GET", "/api/door", cookie=cookie)[0]


OTHERS = {"url": "https://panel.example.com", "port": 8787, "also": "", "seen": {"192.0.2.7": 1}, "user": "u1"}


def seed(password):
    """A panel with every way in, two signed-in devices and the settings a reset has to keep."""
    ws.home_dir()
    ws.write_json(ws.PANEL_CFG, dict(OTHERS, keys=[{"id": "k", "name": "Phone", "rp": "panel.example.com"}],
                                     totp={"secret": "A" * 32, "last": 0, "codes": []}))
    ws.set_password(password)
    c = door()
    c.update(sessions={"a": 2e9, "b": 2e9}, devices={"a": {}})
    ws.write_json(ws.PANEL_CFG, c)


def ways(c):
    return {k: c.get(k) for k in ("salt", "hash", "keys", "totp")}


# ---- reset, on the file
seed("first-password")
before = door()
code, out = cli("web", "reset", answers=["second-password"] * 2)
c = door()
ok("reset: succeeds and says what it did", code == 0 and "removed" in out and "signed out" in out)
ok("reset: keys, the code, sessions and devices are gone", not any(c.get(k) for k in ("keys", "totp", "sessions", "devices")))
ok("reset: address, port, listening, seen and user are unchanged", {k: c[k] for k in OTHERS} == OTHERS)
ok("reset: the new password, and only it", ws.check_password("second-password") and not ws.check_password("first-password"))
ok("reset: the file is still 0600", stat.S_IMODE(ws.PANEL_CFG.stat().st_mode) == 0o600)

seed("first-password")
before = ws.PANEL_CFG.read_bytes()
code, out = cli("web", "reset", answers=["second-password", "another-password"])
ok("reset: two different passwords change nothing", code == 1 and "differ" in out and ws.PANEL_CFG.read_bytes() == before)
code, out = cli("web", "reset", answers=["short"] * 2)
ok("reset: a short password changes nothing", code == 1 and ws.PANEL_CFG.read_bytes() == before)

code, out = cli("web", "passwd", answers=["second-password"] * 2)
c = door()
ok("passwd: keys and the code stay", code == 0 and c["keys"] == json.loads(before)["keys"] and c["totp"])
ok("passwd: sessions and device records are gone", not c.get("sessions") and "devices" not in c)

# ---- signout, on the file
seed("first-password")
before = door()
code, out = cli("web", "signout")
ok("signout: succeeds and says so", code == 0 and "signed out" in out)
ok("signout: every session and device record is gone", not door().get("sessions") and "devices" not in door())
ok("signout: password, keys and the code are unchanged", ways(door()) == ways(before) and {k: door()[k] for k in OTHERS} == OTHERS)

# ---- a file that does not parse is left alone
for label, torn in (("torn", b'{"url": "https://panel.example.com", "po'), ("empty", b""), ("not an object", b"[]")):
    for argv in (["web", "reset"], ["web", "passwd"], ["web", "signout"]):
        ws.PANEL_CFG.write_bytes(torn)
        code, out = cli(*argv, answers=["second-password"] * 2)
        ok("%s file, ws %s: stops with the message, file as it was" % (label, " ".join(argv)),
           code == 1 and "does not parse" in out and "Traceback" not in out and ws.PANEL_CFG.read_bytes() == torn)
try:
    ws.set_password("second-password")
    said = None
except ws.Err as e:
    said = e
ok("torn file: the page hears it in both languages", said is not None and said.ar != str(said))
ws.PANEL_CFG.unlink()
ws.set_password("first-password")
ok("no file yet: a password makes one", ws.check_password("first-password"))


# ---- the running panel
class Server(ws.http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):  # a client of this check that hung up
            super().handle_error(request, client_address)


srv = Server(("127.0.0.1", 0), ws.Handler)
port = srv.server_port
threading.Thread(target=srv.serve_forever, daemon=True).start()

status, _, old = login("first-password")
ok("panel: signs in", status == 200 and alive(old) == 200)
for _ in range(6):
    status = login("wrong-password")[0]
ok("panel: six wrong passwords make this address wait", status == 429 and login("first-password")[0] == 429)

c = door()
c["totp"] = {"secret": "A" * 32, "last": 0, "codes": []}
ws.write_json(ws.PANEL_CFG, c)
cli("web", "reset", answers=["second-password"] * 2)
ok("after reset: the old cookie gets 401", alive(old) == 401)
status, _, new = login("second-password")
ok("after reset: the new password signs in at once, without a code, no restart", status == 200 and alive(new) == 200)

for _ in range(5):
    login("wrong-password")
ok("after reset: wrong passwords count again", login("second-password")[0] == 429)
cli("web", "passwd", answers=["third-password"] * 2)
status, _, new = login("third-password")
ok("after passwd: the wait is over too", status == 200)

cli("web", "signout")
ok("after signout: the cookie gets 401", alive(new) == 401)
status, _, new = login("third-password")
ok("after signout: the same password signs in", status == 200 and alive(new) == 200)


# ---- the Browser screen: the real WebSocket, without the thread that draws Chrome
def browser(cookie):
    """An open Browser screen: its socket, after the upgrade."""
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    s.sendall(("GET /api/chrome/ws HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nOrigin: http://127.0.0.1:%d\r\nUpgrade: websocket\r\n"
               "Connection: Upgrade\r\nSec-WebSocket-Key: c2lnbmluLWNoZWNrLWtleQ==\r\nCookie: %s\r\n\r\n" % (port, port, cookie)).encode())
    head = b""
    while b"\r\n\r\n" not in head:
        head += s.recv(1) or b"\r\n\r\n"
    return s if head.startswith(b"HTTP/1.1 101") else None


def closed(s, within):
    s.settimeout(within)
    try:
        return s.recv(100) == b""
    except socket.timeout:
        return False
    except OSError:
        return True


def signed_in():
    cookie = login("third-password")[2]
    return cookie, browser(cookie)


ws.Viewer.watch = lambda self: None
ok("browser: the session is looked at often enough to close within 15 seconds", ws.SESSION_CHECK <= 10)
ws.SESSION_CHECK = 0.2

(one, s1), (two, s2) = signed_in(), signed_in()
before = ws.PANEL_CFG.stat().st_mtime_ns, door()["sessions"]
ok("browser: a live session keeps its screen", s1 is not None and not closed(s1, 1.5) and not closed(s2, 0.1))
ok("browser: looking at the session does not renew it", (ws.PANEL_CFG.stat().st_mtime_ns, door()["sessions"]) == before)

cli("web", "signout")
ok("browser: ws web signout closes every screen", closed(s1, 5) and closed(s2, 5))
ok("browser: a signed-out cookie cannot open one", browser(one) is None)

(one, s1), (two, s2) = signed_in(), signed_in()
request("POST", "/api/logout", {}, cookie=one)
ok("browser: Sign out closes that device's screen only", closed(s1, 5) and not closed(s2, 1))

one, s1 = signed_in()
status = request("POST", "/api/do", {"op": "password", "old": "third-password", "new": "third-password"}, cookie=two)[0]
ok("browser: a password change from another device closes the screen", status == 200 and closed(s1, 5) and closed(s2, 5))

one, s1 = signed_in()
c = door()
c["sessions"][ws.token_id(one.split("=", 1)[1])] = time.time() - 1
ws.write_json(ws.PANEL_CFG, c)
ok("browser: a session that ran out closes its screen", closed(s1, 5))

srv.shutdown()
with contextlib.suppress(OSError):
    shutil.rmtree(str(tmp))
print("\n%d failed" % len(failed) if failed else "\nall good")
sys.exit(1 if failed else 0)
