#!/usr/bin/env python3
"""Sign-in: the way back in over SSH, what a signed-out device loses, the warning about the password, how long a
device stays signed in, and the alerts about a sign-in and about the ways in.

Safe anywhere: everything is in a temp folder, the panel's request handler runs inside this check on a free port of
127.0.0.1, a stand-in takes the place of Telegram, and the installed panel, tmux and Chrome are not touched. Run it as
`python3 checks/signin.py`. It needs a POSIX system.
"""
import contextlib
import hashlib
import http.client
import http.server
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
import urllib.parse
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

heard = []  # what reached the stand-in for Telegram: (the path, which names the bot and the method, the values)


class Telegram(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        sent = self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8")
        heard.append((self.path, dict(urllib.parse.parse_qsl(sent))))
        chat = {"message": {"chat": {"type": "private", "id": 2, "first_name": "Owner"}}}
        result = {"getMe": {"username": "other_bot"}, "getUpdates": [chat]}.get(self.path.rsplit("/", 1)[1], {})
        data = json.dumps({"ok": True, "result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


telegram = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Telegram)
threading.Thread(target=telegram.serve_forever, daemon=True).start()

tmp = Path(tempfile.mkdtemp(prefix="ws-check-"))
os.environ.update(HOME=str(tmp), WS_HOME=str(tmp / "ws"), WS_ROOT=str(tmp / "projects"), WS_IP="192.0.2.1",
                  WS_TG_API="http://127.0.0.1:%d" % telegram.server_port)
spec = importlib.util.spec_from_file_location("ws", str(SRC))
ws = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ws)

failed = []


def ok(name, cond):
    print("%s %s" % ("ok " if cond else "!! ", name))
    if not cond:
        failed.append(name)


def cli(*argv, answers=(), **env):
    r = subprocess.run([sys.executable, "-c", CLI, json.dumps(list(answers)), str(SRC)] + list(argv),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=120, env=dict(os.environ, **env))
    return r.returncode, r.stdout + r.stderr


def door():
    return ws.read_json(ws.PANEL_CFG, {})


def request(method, path, body=None, cookie=""):
    """(status, the answer, the cookie that was set)"""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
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


# ---- a command run where there is no panel, or as someone else
def refusal(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except ws.Err as e:
        return e


nowhere = tmp / "nowhere"
for argv in (["web", "reset"], ["web", "signout"]):
    code, out = cli(*argv, answers=["second-password"] * 2, WS_HOME=str(nowhere))
    ok("no panel, ws %s: refused, nothing made" % " ".join(argv), code == 1 and "ws setup" in out and not nowhere.exists())
ws.PANEL_CFG.write_bytes(b'{"url": "https://panel.example.com"}')
for argv in (["web", "reset"], ["web", "signout"]):
    code, out = cli(*argv, answers=["second-password"] * 2)
    ok("no password set, ws %s: refused, file as it was" % " ".join(argv),
       code == 1 and "ws setup" in out and ws.PANEL_CFG.read_bytes() == b'{"url": "https://panel.example.com"}')

seed("first-password")
before = ws.PANEL_CFG.read_bytes()


def never_asked(prompt=""):
    raise AssertionError("asked for a password")


real_uid, real_getpass = os.geteuid, ws.getpass.getpass
os.geteuid, ws.getpass.getpass = lambda: real_uid() + 1, never_asked
for action in ("reset", "passwd", "signout"):
    e = refusal(ws.cmd_door, action)
    ok("another user's panel, %s: refused before any question, in both languages, file as it was" % action,
       e is not None and "belongs to the user" in str(e) and e.ar != str(e) and ws.PANEL_CFG.read_bytes() == before)
ok("another user's panel: the password function refuses too", refusal(ws.set_password, "second-password") is not None)
os.geteuid, ws.getpass.getpass = real_uid, real_getpass


def denied(path, *args, **kw):
    if str(path) == str(ws.PANEL_CFG):
        raise PermissionError(13, "Permission denied")
    return open(path, *args, **kw)


ws.open = denied
for name, e in (("signout", refusal(ws.sign_out_all)), ("password", refusal(ws.set_password, "second-password"))):
    ok("unreadable file, %s: says it cannot be read" % name, e is not None and "cannot be read" in str(e) and "parse" not in str(e))
del ws.open
ok("unreadable file: left as it was", ws.PANEL_CFG.read_bytes() == before)
ws.PANEL_CFG.unlink()
ws.set_password("first-password")


# ---- the running panel
class Server(ws.http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 32  # as the panel's own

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


# ---- a session is made only if what was checked is still in the file: each change is made right after the check
@contextlib.contextmanager
def meanwhile(name, change):
    real = getattr(ws, name)

    def then(*args):
        result = real(*args)
        change()
        return result

    setattr(ws, name, then)
    try:
        yield
    finally:
        setattr(ws, name, real)


def refused(answer):
    status, data, cookie = answer
    return status == 403 and data == {"error": str(ws.NOT_YOU)} and not cookie and not door().get("sessions")


with meanwhile("check_password", lambda: cli("web", "signout")):
    ok("meanwhile signout: no session", refused(login("third-password")))
with meanwhile("check_password", lambda: cli("web", "passwd", answers=["fourth-password"] * 2)):
    ok("meanwhile passwd: no session", refused(login("third-password")))
with meanwhile("check_password", lambda: cli("web", "reset", answers=["third-password"] * 2)):
    ok("meanwhile reset: no session", refused(login("fourth-password")))

c = door()
c["totp"] = {"secret": "A" * 32, "last": 0, "codes": [ws.token_id("aaaa-bbbb"), ws.token_id("cccc-dddd")]}
ws.write_json(ws.PANEL_CFG, c)
with meanwhile("second_ok", lambda: cli("web", "signout")):
    ok("meanwhile signout, after the code: no session", refused(login("third-password", code="aaaa-bbbb")))
status, _, new = login("third-password", code="cccc-dddd")
ok("after those: a normal sign-in works, and no wait was counted", status == 200 and alive(new) == 200 and not ws.P.fails)

# a passkey, with a stand-in for the check of its signature
def keyed():
    client = json.dumps({"challenge": ws.CHALLENGES.new("webauthn.get")}).encode()
    return {"key": {"id": "k", "client": ws.b64u(client)}}


c = door()
c.pop("totp")
ws.write_json(ws.PANEL_CFG, dict(c, keys=[{"id": "k", "name": "Phone", "rp": "panel.example.com"}]))
real_passkey, ws.passkey_ok = ws.passkey_ok, lambda host, d: "k"
status, _, new = request("POST", "/api/login", keyed())
ok("passkey: signs in", status == 200 and alive(new) == 200)
ws.sign_out_all()
with meanwhile("passkey_ok", ws.sign_out_all):
    ok("passkey, meanwhile signout: no session", refused(request("POST", "/api/login", keyed())))
with meanwhile("passkey_ok", lambda: cli("web", "reset", answers=["third-password"] * 2)):
    ok("passkey, meanwhile reset: no session", refused(request("POST", "/api/login", keyed())))
ws.passkey_ok = real_passkey
proof = {"ended": door()["ended"], "key": "gone"}
ok("passkey: no session for a key that is not in the file", ws.P.new_session({}, proof) == "" and not door().get("sessions"))


# ---- a request is done only if its session is still there once the body is in
def held(path, body, cookie, change):
    """The status of a POST whose body is sent only after the panel let it in and `change` was made."""
    let_in, real = threading.Event(), ws.Handler.authed

    def authed(handler):
        result = real(handler)
        let_in.set()
        return result

    ws.Handler.authed = authed
    s = socket.create_connection(("127.0.0.1", port), timeout=30)
    s.sendall(("POST %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nX-WS: 1\r\nCookie: %s\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"
               % (path, port, cookie, len(body))).encode())
    let_in.wait(30)
    ws.Handler.authed = real
    change()
    s.sendall(body)
    status = int(s.makefile("rb").readline().split()[1])
    s.close()
    return status


def emptied(folder):
    """The part file goes just after the answer, so look until it has."""
    end = time.time() + 30
    while time.time() < end and os.listdir(str(folder)):
        time.sleep(0.05)
    return not os.listdir(str(folder))


def tasks():
    return [t["t"] for t in ws.cfg("shop")["tasks"]]


(tmp / "projects" / "shop").mkdir(parents=True)
drop = tmp / "drop"
drop.mkdir()
upload = "/api/upload?n=note.txt&dir=" + ws.urllib.parse.quote(drop.as_posix()[len(drop.drive):])


def add(text):
    return json.dumps({"op": "task.add", "p": "shop", "t": text}).encode()


cookie = login("third-password")[2]
ok("body: a request that stays signed in is done", held("/api/do", add("kept"), cookie, lambda: None) == 200 and tasks() == ["kept"])
ok("upload: a session that stays gets the file", held(upload, b"hello", cookie, lambda: None) == 200 and os.listdir(str(drop)) == ["note.txt"])
os.unlink(str(drop / "note.txt"))
ok("body: signed out before it arrived: 401, nothing done",
   held("/api/do", add("late"), cookie, lambda: cli("web", "signout")) == 401 and tasks() == ["kept"])
cookie = login("third-password")[2]
ok("upload: signed out before it arrived: 401, no file and no part of one",
   held(upload, b"hello", cookie, lambda: cli("web", "signout")) == 401 and emptied(drop))


# ---- a read that fails says nothing about the password
saved = ws.PANEL_CFG.read_bytes()
ws.P.follow_password()
ws.P.fails["192.0.2.9"] = [7, time.time() + 600]
ws.PANEL_CFG.write_bytes(b"")
ws.P.follow_password()
ok("waits: kept when the file cannot be read", "192.0.2.9" in ws.P.fails)
ws.PANEL_CFG.write_bytes(saved)
ws.P.follow_password()
ok("waits: kept when the same password is read again", "192.0.2.9" in ws.P.fails)
ws.set_password("third-password")
ws.P.follow_password()
ok("waits: lifted by a new one", not ws.P.fails)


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
ok("browser: ws web signout closes every screen", closed(s1, 20) and closed(s2, 20))
ok("browser: a signed-out cookie cannot open one", browser(one) is None)

(one, s1), (two, s2) = signed_in(), signed_in()
request("POST", "/api/logout", {}, cookie=one)
ok("browser: Sign out closes that device's screen only", closed(s1, 20) and not closed(s2, 1))

one, s1 = signed_in()
status = request("POST", "/api/do", {"op": "password", "old": "third-password", "new": "third-password"}, cookie=two)[0]
ok("browser: a password change from another device closes the screen", status == 200 and closed(s1, 20) and closed(s2, 20))

one, s1 = signed_in()
c = door()
c["sessions"][ws.token_id(one.split("=", 1)[1])] = time.time() - 1
ws.write_json(ws.PANEL_CFG, c)
ok("browser: a session that ran out closes its screen", closed(s1, 20))


# ---- the warning: one pass of the watch, with stand-ins for what it reads from the machine
ws.panel_up = lambda *a: False
ws.win_map, ws.capture_many, ws.servers = dict, lambda panes: {}, list
ws.sys_info = lambda: {"disk_free": 9, "disk_total": 10, "mem_free": 9, "mem_total": 10}
ws.claude_name = lambda: "ws-check-no-claude"
PASSKEY = [{"id": "k", "name": "Phone", "rp": "panel.example.com"}]


def warning():
    return next((p for p in ws.read_json(ws.WATCH, {}).get("problems", []) if p["kind"] == "door"), None)


def set_door(url="https://panel.example.com", **ways_in):
    c = door()
    c.pop("totp", None)
    c.pop("keys", None)
    ws.write_json(ws.PANEL_CFG, dict(c, url=url, **ways_in))


def looked(**kw):
    set_door(**kw)
    ws.watch_pass()
    return warning()


def follows(there):
    end = time.time() + 30
    while time.time() < end and bool(warning()) != there:
        time.sleep(0.05)
    return bool(warning()) == there


w = looked(keys=PASSKEY)
ok("warning: a public address and a passkey but no code", w is not None and w["en"] == "The password alone still opens your panel. Turn on the code from an app.")
ok("warning: in Arabic too", w is not None and w["ar"] == "كلمة السر لحالها لسا بتفتح لوحتك. شغّل «كود من تطبيق».")
ok("warning: a public address and only a password", looked() is not None)
ok("warning: none once the code is on", looked(totp={"secret": "A" * 32}) is None)
ok("warning: none without a public address", looked(url="") is None)

secret = "JBSWY3DPEHPK3PXP" * 2
looked(keys=PASSKEY)
ws.P.cache["stale"] = 1
ws.api_do({"op": "totp.on", "secret": secret, "code": ws.totp(secret, int(time.time() // 30))})
ok("warning: turning the code on takes it away within 10 seconds", follows(False) and "stale" not in ws.P.cache)
with ws.locked("watch"):  # held until that pass has ended: the next one would step aside
    pass
ws.api_do({"op": "totp.off"})
ok("warning: turning the code off brings it back within 10 seconds", follows(True))
with ws.locked("watch"):
    pass


# ---- a change asked from the page is written only if what it was asked with is still in the file
def ask(cookie, **d):
    status, data, _ = request("POST", "/api/do", d, cookie=cookie)
    return status, data


def stale(answer):
    return answer == (403, {"error": str(ws.NOT_YOU)})


def fresh(password):
    set_door()
    ws.set_password(password)
    return login(password)[2]


changes = (("reset", lambda: cli("web", "reset", answers=["reset-password"] * 2), "reset-password"),
           ("passwd", lambda: cli("web", "passwd", answers=["passwd-password"] * 2), "passwd-password"),
           ("signout", lambda: cli("web", "signout"), "page-password"))
for name, change, after in changes:
    cookie = fresh("page-password")
    with meanwhile("check_password", change):
        answer = ask(cookie, op="password", old="page-password", new="other-password")
    ok("password op, meanwhile %s: not written" % name, stale(answer) and bool(ws.check_password(after)))

real_parse, real_check = ws.key_parse, ws.key_check
ws.key_parse, ws.key_check = lambda pub: None, lambda *args: (b"", ws.CHALLENGES.new("webauthn.create"))
passkey = {"op": "passkey.add", "id": "A" * 20, "pub": "AAAA", "auth": "AAAA", "name": "Phone"}
for name, change, _ in changes:
    cookie = fresh("page-password")
    with meanwhile("key_check", change):
        answer = ask(cookie, **passkey)
    ok("passkey.add, meanwhile %s: not written" % name, stale(answer) and not door().get("keys"))
    cookie = fresh("page-password")
    with meanwhile("totp_step", change):
        answer = ask(cookie, op="totp.on", secret=secret, code=ws.totp(secret, int(time.time() // 30)))
    ok("totp.on, meanwhile %s: not written" % name, stale(answer) and not door().get("totp"))

cookie = fresh("page-password")
ok("passkey.add: written when nothing changed", ask(cookie, **passkey)[0] == 200 and door()["keys"][0]["id"] == "A" * 20)
ok("totp.on: written when nothing changed",
   ask(cookie, op="totp.on", secret=secret, code=ws.totp(secret, int(time.time() // 30)))[0] == 200 and bool(door().get("totp")))
with ws.locked("watch"):
    pass
ok("password op: written when nothing changed",
   ask(cookie, op="password", old="page-password", new="other-password")[0] == 200 and bool(ws.check_password("other-password")))
ws.key_parse, ws.key_check = real_parse, real_check

# ---- a refused sign-in is not a right one: what was counted for the address stays
fresh("page-password")
login("wrong-password")
with meanwhile("check_password", lambda: cli("web", "signout")):
    ok("refused sign-in: the failure count stays", refused(login("page-password")) and ws.P.fails.get("127.0.0.1", [0])[0] == 1)
ok("sign-in: the failure count is cleared", login("page-password")[0] == 200 and "127.0.0.1" not in ws.P.fails)

# ---- a signed-in device: its record, how long it lasts, and how many there may be
DAY = 86400
AGENTS = (("iPhone · Safari", "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1"),
          ("iPhone · Chrome", "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 CriOS/120.0 Mobile/15E148 Safari/604.1"),
          ("Android · Chrome", "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/120.0 Mobile Safari/537.36"),
          ("Windows · Edge", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36 Edg/120.0"),
          ("Mac · Safari", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/17.0 Safari/605.1.15"),
          ("Linux · Firefox", "Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0"),
          ("", "<b>made-up</b>/1.0"))


def signs_in(agent="", via="", **more):
    """(the cookie, the whole Set-Cookie header)"""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    c.request("POST", "/api/login", json.dumps(dict(more, password="other-password")), {"X-WS": "1", "User-Agent": agent, "X-Forwarded-For": via})
    r = c.getresponse()
    r.read()
    c.close()
    header = r.getheader("Set-Cookie") or ""
    return header.split(";")[0], header


def sid_of(cookie):
    return ws.token_id(cookie.split("=", 1)[1])


def record(cookie):
    return door().get("devices", {}).get(sid_of(cookie), {})


def expiry(cookie):
    return door().get("sessions", {}).get(sid_of(cookie), 0)


def edit(change):
    c = door()
    change(c)
    ws.write_json(ws.PANEL_CFG, c)


def aged(cookie, used_ago, at_ago=None, expires_in=None):
    def change(c):
        r = c.setdefault("devices", {})[sid_of(cookie)]
        r["used"] = time.time() - used_ago
        if at_ago is not None:
            r["at"] = time.time() - at_ago
        if expires_in is not None:
            c["sessions"][sid_of(cookie)] = time.time() + expires_in
    edit(change)


def writes(during):
    """How many times panel.json was replaced."""
    real, count = os.replace, []

    def replace(a, b):
        if str(b) == str(ws.PANEL_CFG):
            count.append(1)
            time.sleep(0.2)  # so that a second writer would overlap
        real(a, b)

    os.replace = replace
    try:
        during()
    finally:
        os.replace = real
    return len(count)


set_door()
ws.set_password("other-password")
names = []
for name, agent in AGENTS:
    names.append(record(signs_in(agent)[0]).get("name"))
ok("record: a name for each browser out of fixed words, and none for a made-up one", names == [name for name, _ in AGENTS])
kept = ws.PANEL_CFG.read_text(encoding="utf-8")
ok("record: the header itself is not stored", '"devices"' in kept and "Mozilla" not in kept and "made-up" not in kept)
ws.sign_out_all()
phone, header = signs_in(AGENTS[0][1], app=True)
r = record(phone)
ok("record: the cookie lasts 90 days", "Max-Age=%d;" % (90 * DAY) in header)
ok("record: the session is a number, 30 days ahead", bool(r) and isinstance(expiry(phone), float) and abs(expiry(phone) - time.time() - 30 * DAY) < 60)
ok("record: one device, with what is known about it", len(door().get("devices", {})) == 1 and sorted(r) == ["app", "at", "how", "ip", "name", "used"]
   and r["app"] is True and r["how"] == "pw" and r["ip"] == "127.0.0.1" and r["at"] == r["used"] and abs(r["at"] - time.time()) < 60)
ok("record: from a browser when the page does not say", record(signs_in(app="yes")[0]).get("app") is False)
edit(lambda c: c.update(totp={"secret": "A" * 32, "last": 0, "codes": [ws.token_id("eeee-ffff")]}))
ok("record: signed in with the password and a code", record(signs_in(code="eeee-ffff")[0]).get("how") == "code")
edit(lambda c: c.pop("totp"))
edit(lambda c: c.update(keys=PASSKEY))
ws.passkey_ok = lambda host, d: "k"
ok("record: signed in with a key", record(request("POST", "/api/login", keyed())[2]).get("how") == "key")
ws.passkey_ok = real_passkey

real_fsync, synced = os.fsync, []
os.fsync = lambda fd: synced.append(fd) or real_fsync(fd)
ws.sign_out_all()
os.fsync = real_fsync
ok("writing: panel.json is on the disk before it replaces the old one", len(synced) == 1)

# renewal
cookie = signs_in()[0]
aged(cookie, 2 * 3600, expires_in=10 * DAY)
ok("renewal: one request moves the last use and the expiry", alive(cookie) == 200 and abs(record(cookie).get("used", 0) - time.time()) < 60
   and abs(expiry(cookie) - time.time() - 30 * DAY) < 60)
before = ws.PANEL_CFG.stat().st_mtime_ns, expiry(cookie)
ok("renewal: twenty more requests do not write", all(alive(cookie) == 200 for _ in range(20))
   and (ws.PANEL_CFG.stat().st_mtime_ns, expiry(cookie)) == before and record(cookie).get("used", 0) > time.time() - 60)


def twice():
    both = [threading.Thread(target=alive, args=(cookie,)) for _ in range(2)]
    for t in both:
        t.start()
    for t in both:
        t.join()


aged(cookie, 2 * 3600)
ok("renewal: two requests at once write once", writes(twice) == 1)

HOLD = "import runpy, sys, time\nws = runpy.run_path(sys.argv[1])\nwith ws['locked']('panel'):\n    print('held', flush=True)\n    time.sleep(5)\n"
aged(cookie, 2 * 3600, expires_in=10 * DAY)
other = subprocess.Popen([sys.executable, "-c", HOLD, str(SRC)], stdout=subprocess.PIPE, universal_newlines=True)
other.stdout.readline()
start, before = time.time(), expiry(cookie)
status = alive(cookie)
waited = time.time() - start
held_off = status == 200 and waited < 1 and expiry(cookie) == before
other.wait(30)
ok("renewal: a request does not wait for the lock, and a later one renews", held_off and alive(cookie) == 200 and expiry(cookie) > before + DAY)

# a session that is ended after the request was let in, and before the lock is taken
def ended_meanwhile(end):
    """Is it still ended after the renewal that was on its way?"""
    cookie = signs_in()[0]
    aged(cookie, 2 * 3600)
    real = ws.P.touch

    def touch(sid, ip):
        end()
        real(sid, ip)

    ws.P.touch = touch
    status = alive(cookie)
    del ws.P.touch
    return status == 200 and not door().get("sessions")


ok("renewal: does not bring back a session that ws web signout ended meanwhile",
   ended_meanwhile(lambda: cli("web", "signout")) and not door().get("devices"))
ok("renewal: nor one that version 2.0 ended, which leaves the record", ended_meanwhile(lambda: edit(lambda c: c.update(sessions={}))))

# the address
odd = record(signs_in(via="bad \x1b[31m\ttext")[0])
ok("address: text that is not an address gives the address of the connection", odd.get("ip") == "127.0.0.1")
ok("address: an IPv6 visitor is stored as its network", record(signs_in(via="2001:db8:85a3:8d3::1")[0]).get("ip") == "2001:db8:85a3:8d3")
cookie = signs_in()[0]
aged(cookie, 2 * 3600)
ws.P.touch(sid_of(cookie), "fe80::1%\x00text")
ok("address: a renewal keeps the same rule", record(cookie).get("ip") == "" and record(cookie)["used"] > time.time() - 60)

# a write that fails
before, real_fsync = ws.PANEL_CFG.read_bytes(), os.fsync


def full(fd):
    raise OSError(28, "No space left on device")


os.fsync = full
failure = None
try:
    ws.save_panel({"sessions": {}})
except OSError as e:
    failure = e
os.fsync = real_fsync
ok("writing: a failed write leaves the file as it was and no .tmp beside it",
   failure is not None and ws.PANEL_CFG.read_bytes() == before and not list(ws.WS_HOME.glob("*.tmp")))
ws.sign_out_all()
cookie = signs_in()[0]

# the hard limit
aged(cookie, 2 * 3600, at_ago=89 * DAY, expires_in=DAY / 2)
stopped = alive(cookie) == 200 and expiry(cookie) == record(cookie).get("at", 0) + 90 * DAY
aged(cookie, 2 * 3600, expires_in=-1)
before = ws.PANEL_CFG.read_bytes()
ok("hard limit: the expiry stops at 90 days from the sign-in, and past it the answer is 401 with nothing renewed",
   stopped and alive(cookie) == 401 and ws.PANEL_CFG.read_bytes() == before)
other_one = signs_in()[0]
ok("cleaning: a sign-in drops what ran out", sid_of(cookie) not in door()["sessions"] and list(door().get("devices", {})) == [sid_of(other_one)])
edit(lambda c: c.update(sessions={}))  # what a password change by version 2.0 leaves
cookie = signs_in()[0]
ok("cleaning: a sign-in drops records without a session", list(door().get("devices", {})) == [sid_of(cookie)])
had = bool(record(cookie))
request("POST", "/api/logout", {}, cookie=cookie)
ok("cleaning: Sign out takes the record too", had and not door().get("sessions") and not door().get("devices"))


# the limit of devices
def signed():
    return ws.P.new_session({"name": "", "app": False, "how": "pw", "ip": "192.0.2.1"}, ws.door_mark())


ws.sign_out_all()
many = ["ws_s=" + signed() for _ in range(20)]
for i, one in enumerate(many):
    aged(one, (30 - i) * 60)
aged(many[0], 60)  # the oldest sign-in, used just now
aged(many[5], 3600)  # used longest ago
many.append("ws_s=" + signed())
left = [m for m in many if expiry(m)]
ok("limit: 21 sign-ins leave 20 sessions and 20 records, without the one used longest ago",
   len(door()["sessions"]) == 20 and len(door().get("devices", {})) == 20 and left == many[:5] + many[6:])

ws.sign_out_all()
many = ["ws_s=" + signed() for _ in range(20)]
for one in many:
    aged(one, -3600)  # used "later" than now: the clock went back since
newest = "ws_s=" + signed()
ok("limit: the session just made stays, though the clock went back", len(door()["sessions"]) == 20 and alive(newest) == 200)

# a session that version 2.0 made has no record
ws.sign_out_all()
edit(lambda c: c.update(sessions={ws.token_id("from-before"): time.time() + 3 * DAY}))
before = ws.PANEL_CFG.read_bytes()
untouched = alive("ws_s=from-before") == 200 and ws.PANEL_CFG.read_bytes() == before
another = "ws_s=" + signed()
ok("old session: works, is not renewed, and stays when another device signs in",
   untouched and alive("ws_s=from-before") == 200 and list(door().get("devices", {})) == [sid_of(another)])
request("POST", "/api/logout", {}, cookie="ws_s=from-before")
ok("old session: can be ended, and the other device keeps its record",
   alive("ws_s=from-before") == 401 and list(door().get("devices", {})) == [sid_of(another)])


# ---- the list of signed-in devices, and signing them out from it
def opened(cookie):
    return request("GET", "/api/door", cookie=cookie)[1]


def rows(cookie):
    return opened(cookie).get("devices", [])


def short(cookie):
    return sid_of(cookie)[:12]


def end(cookie, did):
    return ask(cookie, op="device.end", id=did)


ws.sign_out_all()
first, second, third = signs_in(AGENTS[0][1], app=True)[0], signs_in(AGENTS[3][1], via="203.0.113.9")[0], signs_in()[0]
aged(second, 2 * 86400)
aged(third, 60)
listed = rows(first)
ok("list: this device first, then by last use", [(d["id"], d["me"]) for d in listed] == [(short(first), True), (short(third), False), (short(second), False)])
row = listed[2] if len(listed) == 3 else {}
ok("list: what is known about a device, without its token or the whole hash",
   sorted(row) == ["app", "at", "ends", "guest", "how", "id", "ip", "me", "name", "old", "used"] and row["name"] == "Windows · Edge"
   and row["how"] == "pw" and row["ip"] == "203.0.113.9" and row["ends"] == expiry(second) and row["old"] is False)

odd_ids = [end(first, x) for x in ("", "abc", sid_of(second), "G" * 12, short(second) + "\n")]
ok("end: an id that is not 12 hex characters is 400", odd_ids == [(400, {"error": "Bad request"})] * 5 and alive(second) == 200)
ok("end: the other device gets 401 and this one stays", end(first, short(second))[0] == 200 and alive(second) == 401
   and alive(first) == 200 and alive(third) == 200 and sid_of(second) not in door().get("devices", {}))
status, data = end(first, short(second))
ok("end: again is 400, and says why", status == 400 and data.get("error") == "That device is already signed out")

fourth = signs_in()[0]
ok("end others: only the device that asked stays", ask(first, op="device.end_others")[0] == 200 and alive(first) == 200
   and alive(third) == 401 and alive(fourth) == 401 and list(door()["sessions"]) == [sid_of(first)] == list(door()["devices"]))

fifth = signs_in()[0]
ok("end: this device's own id signs it out", end(fifth, short(fifth))[0] == 200 and alive(fifth) == 401 and alive(first) == 200)

sixth = signs_in()[0]
end(first, short(sixth))
e = refusal(ws.api_do, {"op": "device.end_others"}, "", ws.door_mark(), sid_of(sixth))
ok("end others: asked by a session that was ended meanwhile, it signs nobody out", isinstance(e, ws.Stale) and alive(first) == 200)
mark = ws.door_mark()
ws.set_password("other-password")
late = signs_in()[0], signs_in()[0]
e = refusal(ws.api_do, {"op": "device.end_others"}, "", mark, sid_of(late[0]))
ok("end others: asked with the old password, it signs nobody out", isinstance(e, ws.Stale) and alive(late[1]) == 200)

ws.sign_out_all()
first = signs_in()[0]
edit(lambda c: c["sessions"].update({ws.token_id("from-before"): time.time() + 3 * DAY}))
old_row = next((d for d in rows(first) if d["old"]), {})
ok("old session: listed without a name or an address, and can be ended", old_row.get("name") == "" and old_row.get("ip") == ""
   and end(first, old_row["id"])[0] == 200 and alive("ws_s=from-before") == 401)

tg = ws.WS_HOME / "telegram.json"
quiet = opened(first).get("notify")
ws.write_json(tg, {"token": "made-up", "chat": 1})
told = opened(first).get("notify")
tg.unlink()
ok("list: says whether an alert can reach the owner", quiet is False and told is True)

edit(lambda c: c.update(keys=[{"id": "old-key", "name": "Phone", "rp": "panel.example.com", "at": 1700000000}]))
ok("keys: one of another address is listed as not working here",
   opened(first).get("keys") == [{"id": "old-key", "name": "Phone", "at": 1700000000, "here": False}])
ok("keys: it does not offer Face ID on the sign-in form", opened(first)["keys"] and request("GET", "/api/hello")[1] == {"passkey": False})
edit(lambda c: c["keys"].append({"id": "new-key", "name": "Mac", "rp": "127.0.0.1"}))
both = [(k["id"], k["here"]) for k in opened(first)["keys"]]
ok("keys: both are listed, and the one of the other address can be removed", both == [("old-key", False), ("new-key", True)]
   and ask(first, op="passkey.rm", id="old-key")[0] == 200 and [k["id"] for k in opened(first)["keys"]] == ["new-key"])

second = signs_in(AGENTS[0][1], app=True, via="203.0.113.9")[0]
edit(lambda c: c["devices"][sid_of(second)].update(name="Phone\x1b[2J\nx", ip="1.2.3.4\r\x07"))
before = ws.PANEL_CFG.read_bytes()
code, out = cli("web", "devices")
lines = out.strip().splitlines()
ok("ws web devices: one line for each signed-in device, and the file is as it was", code == 0 and len(lines) == 2 and ws.PANEL_CFG.read_bytes() == before)
ok("ws web devices: name, way in, both times and the address", any("(home screen)" in x and "with the password" in x and "signed in 2" in x
   and "last used 2" in x and "1.2.3.4" in x for x in lines) and any("this server" in x for x in lines))
ok("ws web devices: stored text cannot drive the terminal", "Phone[2Jx" in out and "\x1b" not in out and "\x07" not in out)
ws.sign_out_all()
code, out = cli("web", "devices")
ok("ws web devices: says when nobody is signed in", code == 0 and "No device" in out)
code, out = cli("web", "devices", WS_HOME=str(tmp / "nowhere"))
ok("ws web devices: refused where there is no panel, nothing made", code == 1 and "ws setup" in out and not (tmp / "nowhere").exists())

# ---- signing in while the panel is being guessed at, with a real key and real signatures
def point(times):
    total = None
    for bit in bin(times)[2:]:
        total = ws.ec_add(total, total)
        total = ws.ec_add(total, ws.EC_G) if bit == "1" else total
    return total


def number(n):
    raw = n.to_bytes(n.bit_length() // 8 + 1, "big")
    return b"\2" + bytes([len(raw)]) + raw


def ecdsa(secret, message):
    once = int.from_bytes(os.urandom(32), "big") % (ws.EC_N - 1) + 1
    r = point(once)[0] % ws.EC_N
    s = pow(once, -1, ws.EC_N) * (int.from_bytes(hashlib.sha256(message).digest(), "big") + r * secret) % ws.EC_N
    body = number(r) + number(s)
    return b"0" + bytes([len(body)]) + body


SECRET, OTHER, KID = 0x1234567890abcdef1234567890abcdef, 0xfedcba0987654321, "K" * 20
SPKI = bytes.fromhex("3059301306072a8648ce3d020106082a8648ce3d03010703420004") + b"".join(n.to_bytes(32, "big") for n in point(SECRET))
AUTH = hashlib.sha256(b"127.0.0.1").digest() + b"\5\0\0\0\1"


def client_of(challenge, kind="webauthn.get"):
    return json.dumps({"type": kind, "origin": "https://127.0.0.1:%d" % port, "challenge": challenge}).encode()


def asked(via=""):
    """A challenge, asked for as the page does."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    c.request("POST", "/api/passkey", "{}", {"X-WS": "1", "X-Forwarded-For": via})
    challenge = json.loads(c.getresponse().read().decode())["challenge"]
    c.close()
    return challenge


def answer(challenge=None, secret=SECRET, kid=KID):
    client = client_of(challenge or asked())
    sig = ecdsa(secret, AUTH + hashlib.sha256(client).digest())
    return {"key": {"id": kid, "client": ws.b64u(client), "auth": ws.b64u(AUTH), "sig": ws.b64u(sig)}}


def send(body, via):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    c.request("POST", "/api/login", json.dumps(body), {"X-WS": "1", "X-Forwarded-For": via})
    r = c.getresponse()
    data = json.loads(r.read().decode())
    c.close()
    return r.status, data


def counted():
    return sum(f[0] for f in ws.P.fails.values())


def guarded(password):
    set_door(keys=[{"id": KID, "name": "Phone", "rp": "127.0.0.1", "pub": ws.b64u(SPKI)}])
    ws.set_password(password)
    ws.P.follow_password()


guarded("guarded-password")
for i in range(101):
    ws.P.wrong("198.51.100.%d" % i)
ok("guessed at: a passkey signs in from a new address", send(answer(), "203.0.113.1")[0] == 200)
ok("guessed at: a password from a new address waits", send({"password": "guarded-password"}, "203.0.113.2")[0] == 429)

guarded("challenge-password")
early = asked()
for i in range(300):
    asked("10.%d.%d.1" % divmod(i, 250))
for _ in range(10000 - 300):  # made as a request makes them, without the time that requests take
    ws.CHALLENGES.new("webauthn.get")
ok("challenges: 10 000 more from 300 addresses, and the one given before them still signs in", send(answer(early), "203.0.113.3")[0] == 200)

guarded("unknown-password")
forged = ws.b64u(ws.un64u(asked())[:-1] + b"?")
real_clock = time.time
ws.time.time = lambda: real_clock() - 181
old_one = asked()
ws.time.time = real_clock
started = ws.CHALLENGES
ws.CHALLENGES = ws.Challenges()  # as after a restart
before_restart = ws.CHALLENGES.new("webauthn.get")
ws.CHALLENGES = started
refusals = [send(answer(c), "203.0.113.4") for c in ("never-given", forged, old_one, before_restart, asked()[:-4])]
ok("unknown challenge: five are refused at once and counted for nobody",
   all(r == (403, {"error": str(ws.NOT_YOU)}) for r in refusals) and not ws.P.fails and not ws.P.recent)
refusals = [send(answer(kid="Z" * 20), "203.0.113.4")[0] for _ in range(5)]
ok("unknown key: refused and counted for nobody", refusals == [403] * 5 and not ws.P.fails and send(answer(), "203.0.113.4")[0] == 200)
made = ws.passkey_start("127.0.0.1:%d" % port)["challenge"]
ok("challenges: one for adding a key is of its own kind, and is used up once",
   ws.CHALLENGES.good("webauthn.create", made) and not ws.CHALLENGES.good("webauthn.get", made)
   and ws.CHALLENGES.take("webauthn.create", made) and not ws.CHALLENGES.take("webauthn.create", made))

guarded("replay-password")
once = answer()
first, second = send(once, "203.0.113.5")[0], send(once, "203.0.113.5")[0]
ok("same answer twice: the second is refused, at once", (first, second) == (200, 403) and counted() == 0 and len(ws.CHALLENGES.used) > 0)

wrong = answer(secret=OTHER)
statuses = [send(wrong, "203.0.113.6")[0] for _ in range(5)]
ok("wrong signature: counted for its address, which then waits",
   statuses == [403] * 5 and counted() == 5 and send(answer(), "203.0.113.6")[0] == 429 and send(answer(), "203.0.113.7")[0] == 200)

guarded("busy-password")
wrong, stop, sent = answer(secret=OTHER), threading.Event(), []


def guesser(i):
    n = 0
    while not stop.is_set():
        n += 1
        with contextlib.suppress(OSError, http.client.HTTPException, ValueError):
            sent.append(send(wrong, "10.%d.%d.%d" % (i, n // 250, n % 250))[0])


guessers = [threading.Thread(target=guesser, args=(i,), daemon=True) for i in range(30)]
for t in guessers:
    t.start()
time.sleep(1.5)  # until all of them are at it
right = answer()
start = time.time()
status = send(right, "203.0.113.8")[0]
took = time.time() - start
stop.set()
for t in guessers:
    t.join(60)
ok("30 connections with wrong key answers: a passkey is answered within 3 seconds (%.1f)" % took,
   status == 200 and took < 3 and 403 in sent)

guarded("address-password")
for junk in ("hello world", "203.0.113.9.1", "fe80::1%x", "1" * 60):
    send({"password": "wrong-password"}, junk)
ok("address: what is not one is counted under the connection's address", list(ws.P.fails) == ["127.0.0.1"] and counted() == 4)
guarded("network-password")
for one in ("2001:db8:1::5", "2001:db8:1::6", "2001:0db8:0001:0000:aaaa::1"):
    send({"password": "wrong-password"}, one)
ok("address: every way of writing an IPv6 network is one visitor", list(ws.P.fails) == ["2001:db8:1:0"] and ws.as_address("2001:db8:1:0") == "2001:db8:1:0")
ok("address: an IPv4 one written as IPv6 is that IPv4 one", ws.network("::ffff:127.0.0.1") == "127.0.0.1" and ws.network("::ffff:203.0.113.9") == "203.0.113.9")
ok("address: every IPv4 loopback address is this server", ws.network("127.8.9.1") == "127.0.0.1" and ws.network("::1") == "::1")

guarded("known-password")
for i in range(500):
    ws.P.wrong("198.51.%d.%d" % divmod(i, 250))
counted_all = len(ws.P.recent) == 500
ws.P.recent = [time.time()] * 10000
ws.P.wrong("198.51.100.1")
ok("many wrong attempts: all are counted, up to 10 000 times kept", counted_all and len(ws.P.recent) == 10000 and ws.P.may_try("203.0.113.10") > 0)
edit(lambda c: c.update(seen={"2001:db8::1": 1, "2001:db8:1:": 1, "192.0.2.7": 1}))  # as an earlier version wrote them
ok("known addresses: the ones kept by an earlier version stay known",
   [ws.P.may_try(a) == 0 for a in ("2001:db8:0:0", "2001:db8:1:0", "192.0.2.7", "2001:db8:2:0")] == [True, True, True, False])

guarded("malformed-password")
broken = answer()
broken["key"]["sig"] = "AAA\n"
ok("malformed value: a plain refusal, before the lock and inside it",
   [send(b, "203.0.113.11")[0] for b in ({"key": {"id": KID, "client": "AAA\n"}}, broken)] == [403, 403] and counted() == 1)

guarded("both-password")
both = dict(answer(secret=OTHER), password="both-password")
refused_status = send(both, "203.0.113.12")[0]
both = dict(answer(), password="wrong-password")
ok("a key and a password together: the key decides", refused_status == 403 and send(both, "203.0.113.12")[0] == 200
   and [d["how"] for d in door()["devices"].values()] == ["key"])

guarded("retry-password")
challenge = asked()
ok("a challenge that got a wrong signature still takes the right one",
   [send(answer(challenge, secret=s), "203.0.113.13")[0] for s in (OTHER, SECRET)] == [403, 200])


# ---- alerts: to the program and to the stand-in for Telegram
OLD_BOT, NEW_BOT = "1234567:" + "a" * 35, "7654321:" + "b" * 35
CHANGED = "The way into your panel changed: "
told = tmp / "told"
program = ws.WS_HOME / "notify"


def hook(script):
    program.write_text("#!/bin/sh\n%s\n" % script)
    program.chmod(0o700)


def until(cond, seconds=5):
    end = time.time() + seconds
    while time.time() < end and not cond():
        time.sleep(0.02)
    return cond()


def messages(start="", bot=""):
    return [v["text"] for path, v in list(heard) if path.endswith("/sendMessage") and bot in path and v["text"].startswith(start)]


def program_got(text):
    return until(lambda: told.exists() and text in told.read_text(encoding="utf-8"))


def connect(token=OLD_BOT):
    ws.write_json(ws.WS_HOME / "telegram.json", {"token": token, "chat": 1})


def last_event():
    return ws.events_read(1)[0]


def tongue(lang):
    with ws.edit_state() as s:
        s["lang"] = lang


hook("printf '%%s\\n' \"$1\" >> '%s'" % told.as_posix())
connect()
tongue("en")
guarded("other-password")  # the one `signs_in` types
PHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS) Version/17 Safari/604 zzmadeup"
heard.clear()
cookie = signs_in(PHONE, via="203.0.113.9")[0]
line = "Sign-in to your panel: iPhone · Safari, with the password, from 203.0.113.9."
whole = line + " Not you? Sign it out in Settings now, then over SSH run: ws web reset"
ok("sign-in: one message with the device, the way in and the address, there before the answer", cookie and messages() == [whole])
ok("sign-in: the program gets the same text", program_got(whole))
ok("sign-in: the log keeps the first sentence", last_event()["en"] == line and last_event()["k"] == "")
ok("sign-in: nothing of the User-Agent is in the message or the log", "zzmadeup" not in whole + messages()[0] + last_event()["en"])
heard.clear()
ok("sign-in: a wrong password sends none", send({"password": "not-it"}, "203.0.113.20")[0] == 403 and not messages())

tongue("ar")
signs_in(PHONE, via="2001:db8:85a3:8d3::1")
ok("Arabic: the sign-in, with the name and an IPv6 address that read in order", messages() == [
    "دخول على لوحتك: \u200eiPhone · Safari\u200e، بكلمة السر، من \u200e2001:db8:85a3:8d3\u200e. مش إنت؟ طلّعه من الإعدادات هلأ، وبعدها من SSH شغّل: ws web reset"])
heard.clear()
send(answer(), "")
ok("Arabic: an unknown device on the server itself, with a key", len(messages()) == 1 and messages()[0].startswith(
    "دخول على لوحتك: جهاز مش معروف، بالبصمة أو Face ID، من السيرفر نفسه."))

tongue("en")
cookie = signs_in()[0]
heard.clear()


def changed(ending, bot=OLD_BOT):
    """Exactly one more message about a way in, with this ending."""
    got = until(lambda: messages(CHANGED, bot))
    time.sleep(0.05)
    got = got and messages(CHANGED) == [CHANGED + ending]
    heard.clear()
    return got and last_event()["en"] == CHANGED + ending


client = client_of(ask(cookie, op="passkey.start")[1]["challenge"], "webauthn.create")
added = ask(cookie, op="passkey.add", id="N" * 20, client=ws.b64u(client), auth=ws.b64u(AUTH), pub=ws.b64u(SPKI), name="Mac")[0]
ok("changed: a key added", added == 200 and changed("Face ID or fingerprint added."))
ok("changed: a key removed", ask(cookie, op="passkey.rm", id="N" * 20)[0] == 200 and changed("Face ID or fingerprint removed."))
ask(cookie, op="passkey.rm", id="N" * 20)
ask(cookie, op="totp.off")
ok("changed: nothing was there to remove, nothing is sent", not until(lambda: messages(CHANGED), 0.3))
code = ws.totp("A" * 32, int(time.time() // 30))
ok("changed: the code turned on", ask(cookie, op="totp.on", secret="A" * 32, code=code)[0] == 200
   and changed("the code from an app was turned on."))
ok("changed: the code turned off", ask(cookie, op="totp.off")[0] == 200 and changed("the code from an app was turned off."))
ok("changed: the password, in the page", ask(cookie, op="password", old="other-password", new="changed-password")[0] == 200
   and changed("the password was changed."))

cli("web", "passwd", answers=["other-password"] * 2)
ok("ws web passwd: its message is out when the command ends", messages(CHANGED) == [CHANGED + "the password was changed."])
heard.clear()
cli("web", "reset", answers=["other-password"] * 2)
ok("ws web reset: the same", messages(CHANGED) == [CHANGED + "everything was reset over SSH. Only the new password opens it now."])
heard.clear()

cookie = signs_in()[0]
heard.clear()
ok("Telegram: another bot, the chat that is left hears of it", ask(cookie, op="telegram.set", token=NEW_BOT)[0] == 200
   and changed("Telegram was disconnected.", OLD_BOT))
heard.clear()
ok("Telegram: Disconnect still reaches it", ask(cookie, op="telegram.rm")[0] == 200
   and changed("Telegram was disconnected.", NEW_BOT) and not (ws.WS_HOME / "telegram.json").exists())
ok("Telegram: a first connection tells of no change", ask(cookie, op="telegram.set", token=NEW_BOT)[0] == 200
   and until(lambda: messages()) and not messages(CHANGED))
heard.clear()
ok("Telegram: the same bot and chat again tell of no change", ask(cookie, op="telegram.set", token=NEW_BOT)[0] == 200
   and until(lambda: messages()) and not until(lambda: messages(CHANGED), 0.3))

hook("exec sleep 20")
connect()
heard.clear()
cookie = signs_in()[0]
ask(cookie, op="telegram.rm")
ok("a program that hangs does not keep the sign-in from Telegram",
   until(lambda: messages("Sign-in") and messages(CHANGED), 3))

program.unlink()
silent = socket.socket()  # takes a connection and never answers
silent.bind(("127.0.0.1", 0))
silent.listen(8)
connect()
real_api, ws.TG_API = ws.TG_API, "http://127.0.0.1:%d" % silent.getsockname()[1]
start = time.time()
cookie = signs_in()[0]
took = time.time() - start
ok("Telegram that never answers: signed in within 3 seconds, after waiting for it (%.1f)" % took, cookie and 1.4 < took < 3)
ws.TG_API = real_api

guarded("many-password")
ws.P.told_many = 0
for i in range(100):  # as requests count them, without the wait each refusal takes
    ws.P.wrong("198.51.100.%d" % i)
heard.clear()
send({"password": "not-it"}, "203.0.113.21")
many = "Many wrong sign-ins on your panel in the last hour: 101."
ok("many wrong: one message after the 101st", until(lambda: messages() == [many]) and last_event()["en"] == many and last_event()["k"] == "warn")
send(answer(secret=OTHER), "203.0.113.22")
ok("many wrong: no second one that day", not until(lambda: len(messages()) > 1, 0.3))
ws.P.told_many -= 86401
for i in range(50):
    ws.P.wrong("198.51.101.%d" % i)
send(answer(secret=OTHER), "203.0.113.23")
ok("many wrong: a day later, again, with the number there were", until(lambda: messages()[1:] == [many.replace("101", "153")]))
(ws.WS_HOME / "telegram.json").unlink()
silent.close()

srv.shutdown()
with contextlib.suppress(OSError):
    shutil.rmtree(str(tmp))
print("\n%d failed" % len(failed) if failed else "\nall good")
sys.exit(1 if failed else 0)
