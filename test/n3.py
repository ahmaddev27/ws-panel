# The shared browser belongs to one user: nobody else on this server gets to its port or its screen.
import json, os, socket, struct, subprocess, sys, time; sys.path.insert(0, "/home/claude/ws/test/rig"); from client import C
fails = []
def ok(n, v, x=""):
    print(("PASS " if v else "FAIL ") + n, "" if v else str(x)[:400])
    if not v: fails.append(n)
def as_(user, code): return subprocess.run(["runuser", "-u", user, "--", "python3", "-c", code], capture_output=True, text=True)
c = C(); c.post("/api/login", {"password": "panel-pass-1"})
subprocess.run(["/home/claude/ws/test/rig/as-dev.sh", "python3", "/home/claude/ws/src/ws.py", "chrome", "up"], capture_output=True); time.sleep(1)
P = int(open("/home/dev/.ws/chrome.port").read())
get = "import urllib.request as u, urllib.error as e\ntry: print(u.build_opener(u.ProxyHandler({})).open('http://127.0.0.1:%d%s', timeout=5).read().decode()[:3000])\nexcept e.HTTPError as x: print(x.code)"
ok("our own user gets in", "webSocketDebuggerUrl" in as_("dev", get % (P, "/json/version")).stdout); ok("another user does not", as_("fresh", get % (P, "/json/version")).stdout.strip() == "403"); ok("nor to the list of pages", as_("fresh", get % (P, "/json/list")).stdout.strip() == "403")
blind = '''import socket, struct, os, json
m = json.dumps({"id": 1, "method": "Target.createTarget", "params": {"url": "data:text/html,<title>broken-in</title>"}}).encode()
s = socket.create_connection(("127.0.0.1", %d)); f = bytes([0x81, 0x80 | 126]) + struct.pack(">H", len(m)) + bytes(4) + m if len(m) > 125 else bytes([0x81, 0x80 | len(m)]) + bytes(4) + m
s.sendall(b"GET /devtools/browser/shared HTTP/1.1\\r\\nHost: 127.0.0.1:%d\\r\\nUpgrade: websocket\\r\\nConnection: Upgrade\\r\\nSec-WebSocket-Key: AAAAAAAAAAAAAAAAAAAAAA==\\r\\nSec-WebSocket-Version: 13\\r\\n\\r\\n" + f)
if %d: s.close()
else: print(s.recv(200))'''
pages = lambda: as_("dev", get % (P, "/json/list")).stdout
for _ in range(20): as_("fresh", blind % (P, P, 1))
ok("orders thrown in blindly do nothing", (time.sleep(1), "broken-in" not in pages())[1], pages()); ok("an open line is refused", "403" in as_("fresh", blind % (P, P, 0)).stdout)
ok("(the same order from our user works)", (as_("dev", blind % (P, P, 0)), time.sleep(1), "broken-in" in pages())[-1], pages())
page = "import socket;s=socket.create_connection(('127.0.0.1',%d));s.sendall(b'GET /json/version HTTP/1.1\\r\\nHost: %s\\r\\n%s\\r\\n');print(s.recv(300))"
ok("a web page cannot ask either", "403" in as_("dev", page % (P, "127.0.0.1:%d" % P, "Origin: http://evil.example\\r\\n")).stdout); ok("nor under another name", "403" in as_("dev", page % (P, "evil.example:%d" % P, "")).stdout)
d = subprocess.run("tr '\\0' ' ' < /proc/$(pgrep -u dev -x Xvfb | head -1)/cmdline", shell=True, capture_output=True, text=True).stdout.split(); n = next(x for x in d if x.startswith(":"))[1:]
look = "import socket,struct;s=socket.socket(socket.AF_UNIX);s.connect('/tmp/.X11-unix/X%s');s.sendall(struct.pack('<BxHHHHxx',0x6c,11,0,0,0));print(s.recv(8)[0])" % n
ok("the hidden screen is closed too", as_("fresh", look).stdout.strip() == "0" and as_("dev", look).stdout.strip() == "0")
ok("its password is private", oct(os.stat("/home/dev/.ws/chrome.xauth").st_mode & 0o777) == "0o600" and oct(os.stat("/home/dev/.ws").st_mode & 0o77) == "0o0", oct(os.stat("/home/dev/.ws").st_mode))
l = subprocess.run("ss -ltnHp | grep -E 'chrome|chromium' | grep -oE 'pid=[0-9]+' | cut -d= -f2 | xargs -r ps -o user=,args= -p | grep '^dev '", shell=True, capture_output=True, text=True).stdout; ok("Chrome itself listens nowhere", not l.strip(), l)
subprocess.run(["/home/claude/ws/test/rig/as-dev.sh", "python3", "-c", "import json,urllib.request as u,sys; sys.path.insert(0,'/home/claude/ws/src'); import ws; c=ws.Cdp(lambda m: None); [c.call('Target.closeTarget',{'targetId':t['id']}) for t in ws.chrome_json('/json/list') if 'broken-in' in t['title']+t['url']]"])
print("FAILED:", fails) if fails else print("all good")
