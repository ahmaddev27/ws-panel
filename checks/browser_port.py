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
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

TOOL = """import sys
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
os.environ.update(HOME=str(tmp), WS_HOME=str(tmp / ".ws"))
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
ok("another user takes over after the first question: Cdp refuses", refused(lambda: ws.Cdp(lambda m: None)))
ok("another user takes over after the first question: Cdp sends nothing", heard(other) == b"")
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

# Claude's browser tool: a call goes on only while our browser answers on the tool's port
ws.chrome_up = lambda wait=25: True  # no Chrome and no tmux here
at(ours)
ok("tool: our browser on its port: the call goes on", ws.browser_for_tool(ours) is None)
ok("tool: the browser is on another port: held back", ws.browser_for_tool(port) is ws.OTHER_PORT)
ws.peer_uid = foreign
ok("tool: another user answers there: held back", ws.browser_for_tool(ours) is ws.OTHER_PORT)
ws.peer_uid = real_uid


def no_chrome(wait=25):
    raise ws.NO_CHROME


at(port)
ws.chrome_up = no_chrome
ok("tool: the browser cannot start: says why", ws.browser_for_tool(port) is ws.NO_CHROME)
ws.chrome_up = lambda wait=25: True
answer = json.loads(ws.mcp_refusal(b'{"id": 3, "method": "tools/call"}', ws.OTHER_PORT))
ok("tool: a held call is answered as an error", answer["id"] == 3 and answer["result"]["isError"])
ok("tool: a line without an id gets no answer", ws.mcp_refusal(b'{"method": "tools/call"}', ws.OTHER_PORT) == b"")


def calls():
    """What Claude sends. Another user takes the port over before the last call."""
    yield b'{"id": 1, "method": "initialize"}\n'
    yield b'{"id": 2, "method": "tools/call"}\n'
    ws.peer_uid = foreign
    yield b'{"id": 3, "method": "tools/call"}\n'


(tmp / "tool.py").write_text(TOOL)
os.environ["WS_CHROME_MCP"] = " ".join(shlex.quote(str(x)) for x in (sys.executable, tmp / "tool.py"))
at(ours)
out = io.BytesIO()
stdin, stdout = sys.stdin, sys.stdout
sys.stdin, sys.stdout = types.SimpleNamespace(buffer=calls()), types.SimpleNamespace(buffer=out, flush=lambda: None)
try:
    rc = ws.run_mcp()
finally:
    sys.stdin, sys.stdout = stdin, stdout
    ws.peer_uid = real_uid
lines = out.getvalue().splitlines()
passed = [x for x in lines if x.startswith(b"tool got ")]
held_back = [json.loads(x) for x in lines if not x.startswith(b"tool got ")]
ok("tool: calls reach it while our browser answers", rc == 0 and [b'"id": 1' in passed[0], b'"id": 2' in passed[1]] == [True, True])
ok("tool: the call after that does not reach it", len(passed) == 2 and [x["id"] for x in held_back] == [3])

# a port file left over from a browser that is gone
ws.win_map = lambda: {ws.PANEL: {"chrome": {}}}
ws.chrome_forget_gone()
ok("browser window there: the port file stays", ws.CHROME_AT.exists())
ws.win_map = lambda: {}
ws.PORT, ws.panel_ready, ws.watch_loop = 0, lambda: True, lambda: None
http.server.ThreadingHTTPServer.serve_forever = lambda self: None
with contextlib.redirect_stdout(io.StringIO()):
    ws.cmd_web()
ok("panel start: a left-over port file is removed", not ws.CHROME_AT.exists())

shutil.rmtree(str(tmp), ignore_errors=True)
print("\n%d failed" % len(failed) if failed else "\nall good")
sys.exit(1 if failed else 0)
