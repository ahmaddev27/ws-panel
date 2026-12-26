import sys; sys.path.insert(0, "/home/claude/ws/test/rig"); import guard
import subprocess, json, os, sys, time, threading
env = dict(os.environ, WS_HOME="/tmp/mcp-ws", TMUX_TMPDIR="/tmp/mcp-ws/tm"); os.makedirs("/tmp/mcp-ws/tm", exist_ok=True)
p = subprocess.Popen([sys.executable, "/home/claude/ws/src/ws.py", "_mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open("/tmp/mcp1.err", "w"), env=env, text=True, bufsize=1)
def call(i, m, **k):
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": k}) + "\n"); p.stdin.flush()
    while True:
        l = p.stdout.readline()
        if not l: return "ended"
        d = json.loads(l)
        if d.get("id") == i: return d
t = time.time(); r = call(1, "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "t", "version": "1"}); print("init %.1fs" % (time.time() - t), json.dumps(r)[:200])
p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"); p.stdin.flush()
r = call(2, "tools/list"); print(len(r["result"]["tools"]), "tools:", ", ".join(x["name"] for x in r["result"]["tools"])[:300]); print("chrome running before use:", os.path.exists("/tmp/mcp-ws/chrome.port"))
r = call(3, "tools/call", name="list_pages", arguments={}); print(json.dumps(r)[:300])
r = call(4, "tools/call", name="new_page", arguments={"url": "http://127.0.0.1:5511/"}); print(json.dumps(r)[:400])
import re; n = int(re.findall(r"(\d+): [^\n]*?http://127.0.0.1:5511", json.dumps(r))[-1]); r = call(5, "tools/call", name="take_snapshot", arguments={"pageId": n}); print(json.dumps(r)[:500])
p.stdin.close(); print("exit", p.wait(20))
