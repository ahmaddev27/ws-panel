#!/usr/bin/env python3
"""The browser's port: the panel and Claude's browser tool talk to it only while a program of ours answers there.

Safe anywhere: no Chrome and no tmux. Stand-ins listen on 127.0.0.1 on ports that the system picks, and everything is in a
temp folder. Run it as `python3 checks/browser_port.py`. It needs Linux (/proc/net/tcp).
"""
import contextlib
import http.server
import importlib.util
import io
import json
import os
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

TOOL = """import sys
sys.stdout.buffer.write(" ".join(sys.argv[1:]).encode() + b"\\n")
for line in iter(sys.stdin.buffer.readline, b""):
    sys.stdout.buffer.write(b"tool got " + line)
    sys.stdout.buffer.flush()
"""

failed = []


def ok(name, good):
    print("%s  %s" % ("ok " if good else "FAIL", name))
    if not good:
        failed.append(name)


def refused(call):
    try:
        call()
    except OSError:
        return True
    return False


def listener(backlog=8):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(backlog)
    s.settimeout(20)
    return s, s.getsockname()[1]


def heard(srv):
    """Everything that the next connection sends before it hangs up."""
    c = srv.accept()[0]
    c.settimeout(20)
    with c:
        return b"".join(iter(lambda: c.recv(4096), b""))


class Browser(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        b = json.dumps({"webSocketDebuggerUrl": "ws://127.0.0.1/devtools/browser/shared"}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


def as_another_user(check):
    """Run `check(port)` against a listener that really belongs to another user. Returns what that listener was sent."""
    (port_r, port_w), (got_r, got_w) = os.pipe(), os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            os.setgid(65534)
            os.setuid(65534)
            srv, port = listener()
            os.write(port_w, str(port).encode())
            os.write(got_w, b"got:" + heard(srv))
        finally:
            os._exit(0)
    os.close(port_w), os.close(got_w)
    check(int(os.read(port_r, 16)))
    os.waitpid(pid, 0)
    with os.fdopen(got_r, "rb") as f:
        return f.read()


signal.alarm(120)  # a hang fails the check instead of holding it
tmp = Path(tempfile.mkdtemp())
os.environ.update(HOME=str(tmp), WS_HOME=str(tmp / ".ws"), WS_ROOT=str(tmp / "projects"))
(tmp / ".ws").mkdir()
spec = importlib.util.spec_from_file_location("ws", str(Path(__file__).resolve().parent.parent / "src" / "ws.py"))
ws = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ws)
real_uid = ws.peer_uid


def at(port):
    ws.CHROME_AT.write_text(str(port))


def foreign(sock):
    """Two users cannot be arranged without root, so the reading of the far end's owner is replaced by another user's number."""
    return os.getuid() + 1


# a real listener of another user (only root can make one), before any thread is started
if os.getuid() == 0:
    def check(port):
        at(port)
        ok("another user's listener (real): refused", not ws.chrome_on())
    ok("another user's listener (real): nothing is sent to it", as_another_user(check) == b"got:")

# the right owner
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Browser)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
ours = srv.server_port
at(ours)
ok("our own listener: its answer is read", ws.chrome_json("/json/version")["webSocketDebuggerUrl"].startswith("ws://"))
ok("our own listener: the browser is on", ws.chrome_on())

# a foreign owner: every way in refuses, and the listener hears nothing
other, port = listener()
at(port)
ws.peer_uid = foreign
for name, call in (("dial", lambda: ws.chrome_dial(port)), ("chrome_json", lambda: ws.chrome_json("/json/version")),
                   ("Cdp", lambda: ws.Cdp(lambda m: None))):
    ok("another user's listener: %s refuses" % name, refused(call))
    ok("another user's listener: %s sends nothing" % name, heard(other) == b"")
ok("another user's listener: the browser is not on", not ws.chrome_on())
heard(other)
real_json, ws.chrome_json = ws.chrome_json, lambda path, timeout=2: {"webSocketDebuggerUrl": "ws://127.0.0.1/devtools/browser/shared"}
ok("the far end's owner changes after the first question: Cdp refuses", refused(lambda: ws.Cdp(lambda m: None)))
ok("the far end's owner changes after the first question: Cdp sends nothing", heard(other) == b"")
ws.chrome_json = real_json
ws.peer_uid = real_uid

# accepted late: the owner has no name until then
late, port = listener()
waiting = threading.Event()


def seen(sock):
    who = real_uid(sock)
    if who is None:
        waiting.set()
    return who


held = []
threading.Thread(target=lambda: waiting.wait(20) and held.append(late.accept()), daemon=True).start()
ws.peer_uid = seen
s = ws.chrome_dial(port, 20)
ok("a listener that accepts late: waited for, then let in", waiting.is_set() and ws.same_user(s))
s.close()
ws.peer_uid = real_uid

# nothing listening, and listeners that never answer
gone, port = listener()
gone.close()
at(port)
ok("nothing listening: refused", refused(lambda: ws.chrome_dial(port)) and not ws.chrome_on())
ws.CHROME_AT.unlink()
ok("no port file: the browser is not on", not ws.chrome_on())
deaf, port = listener()
ok("never accepted: refused at the deadline", refused(lambda: ws.chrome_dial(port, 0.3)))
mute, port = listener()
at(port)
kept = []
threading.Thread(target=lambda: kept.extend([mute.accept(), mute.accept()]), daemon=True).start()
start = time.time()
ok("accepted but never answered: not on, and no hang", not ws.chrome_on() and time.time() - start < 30)

# Claude's browser tool has a port of its own, and reaches the browser through it
ASK = b"GET /json/version HTTP/1.1\r\nHost: %s\r\n\r\n"


class Relayish(Browser):
    """Like the relay: it names its own port in the answer, and takes no other Host."""
    def do_GET(self):
        at_ = "127.0.0.1:%d" % self.server.server_port
        if self.headers["Host"] != at_:
            return self.send_error(403)
        if self.headers.get("Upgrade"):
            self.wfile.write(b"HTTP/1.1 101 Switching Protocols\r\n\r\n")
            self.wfile.write(self.rfile.read(4))
            self.close_connection = True
            return
        b = json.dumps({"webSocketDebuggerUrl": "ws://%s/devtools/browser/shared" % at_}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


def serve(handler):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_port


def ask(port, request, then=b""):
    """Everything that comes back for a request, and for the bytes sent after its answer began."""
    with socket.create_connection(("127.0.0.1", port), timeout=20) as c:
        got = b""
        try:
            c.sendall(request)
            if then:
                got = c.recv(4096)
                c.sendall(then)
            return got + b"".join(iter(lambda: c.recv(4096), b""))
        except ConnectionError:
            return got


browser, door = serve(Relayish), serve(ws.ToolDoor)
own = b"127.0.0.1:%d" % door
at(browser)
reply = ask(door, ASK % own)
body = reply.partition(b"\r\n\r\n")[2]
ok("tool's port: the answer names the tool's port", json.loads(body)["webSocketDebuggerUrl"] == "ws://%s/devtools/browser/shared" % own.decode())
ok("tool's port: its length matches", b"Content-Length: %d\r\n" % len(body) in reply)
upgrade = b"GET /devtools/browser/shared HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\n\r\n" % own
ok("tool's port: a WebSocket goes both ways", ask(door, upgrade, b"ping").endswith(b"\r\n\r\nping"))
ok("tool's port: another Host stays refused", ask(door, ASK % b"example.invalid").split()[1] == b"403")

ws.peer_uid = lambda sock: foreign(sock) if sock.getsockname()[1] == door else real_uid(sock)
ok("tool's port: another user is not let in", ask(door, ASK % own) == b"")
ws.peer_uid = real_uid
other, port = listener()
at(port)
ws.peer_uid = lambda sock: foreign(sock) if sock.getpeername()[1] == port else real_uid(sock)
ok("tool's port: the far end belongs to another user: no answer", ask(door, ASK % own) == b"")
ok("tool's port: the far end belongs to another user: it is sent nothing", heard(other) == b"")
ws.peer_uid = real_uid

# the tool is pointed at that port, and its calls open the browser
(tmp / "tool.py").write_text(TOOL)
os.environ["WS_CHROME_MCP"] = " ".join(shlex.quote(str(x)) for x in (sys.executable, tmp / "tool.py"))
ups = []
ws.chrome_up = lambda wait=25: ups.append(1)  # no Chrome and no tmux here
at(browser)
read_end, write_end = os.pipe()
sys.stdout.flush()
saved = os.dup(1)
os.dup2(write_end, 1)  # the tool writes to our output itself
stdin, sys.stdin = sys.stdin, types.SimpleNamespace(buffer=[b'{"id": 1, "method": "tools/call"}\n'])
try:
    rc = ws.run_mcp()
finally:
    sys.stdin = stdin
    os.dup2(saved, 1)
    os.close(write_end)
with os.fdopen(read_end, "rb") as f:
    told = f.read()
url = told.split(b"--browserUrl ")[1].split()[0]
ok("tool: it is given a port that is not the browser's", rc == 0 and url.startswith(b"http://127.0.0.1:") and url != b"http://127.0.0.1:%d" % browser)
ok("tool: its call opens the browser and reaches it", ups == [1] and b'"id": 1' in told)

# the tool's port is no site to offer (the list of ports needs a real /proc)
if os.path.isdir("/proc/self"):
    LISTEN = "import socket,time;s=socket.socket();s.bind(('127.0.0.1',0));s.listen();print(s.getsockname()[1],flush=True);time.sleep(60)"
    site_dir = ws.ROOT / "demo"  # a project's own programs are listed first, so the list's limit cannot hide them
    site_dir.mkdir(parents=True)
    kids = [subprocess.Popen([sys.executable, "-c", LISTEN] + extra, stdout=subprocess.PIPE, cwd=str(site_dir)) for extra in ([], ["_mcp"])]
    try:
        site, tool = (int(k.stdout.readline()) for k in kids)
        shown = [x["port"] for x in ws.dev_ports()]
        ok("ports: a site is listed, the tool's port is not", site in shown and tool not in shown)
    finally:
        for k in kids:
            k.kill()
            k.wait()
            k.stdout.close()

# a port file left over from a browser that is gone
for name, said, stays in (("browser window there", (0, "%s\tchrome\n" % ws.PANEL), True),
                          ("tmux did not answer", (124, "(timed out after 15s)"), True),
                          ("tmux is not there", (127, "tmux: command not found"), True),
                          ("no browser window", (0, ""), False),
                          ("no tmux server", (1, "no server running on /tmp/tmux-0/default"), False),
                          ("no tmux socket", (1, "error connecting to /tmp/tmux-0/default (No such file or directory)"), False)):
    at(browser)
    ws.tmux = lambda *args, said=said, **kw: said
    ws.chrome_forget_gone()
    ok("%s: the port file %s" % (name, "stays" if stays else "is removed"), ws.CHROME_AT.exists() == stays)
at(browser)
ws.PORT, ws.panel_ready, ws.watch_loop = 0, lambda: True, lambda: None
http.server.ThreadingHTTPServer.serve_forever = lambda self: None
with contextlib.redirect_stdout(io.StringIO()):
    ws.cmd_web()
ok("panel start: a left-over port file is removed", not ws.CHROME_AT.exists())

shutil.rmtree(str(tmp), ignore_errors=True)
print("\n%d failed" % len(failed) if failed else "\nall good")
sys.exit(1 if failed else 0)
