import sys, time, json, os, subprocess, io, zipfile, threading, http.server; sys.path.insert(0, "/home/claude/ws/test/rig"); from client import C
c = C(); fails = []
def ok(n, v, x=""):
    print(("PASS " if v else "FAIL ") + n, "" if v else x)
    if not v: fails.append(n)
dev = lambda cmd: subprocess.run(["/home/claude/ws/test/rig/as-dev.sh", "bash", "-lc", cmd], capture_output=True, text=True).stdout
st = lambda: c.get("/api/state")[1]["data"]
proj = lambda n="shop": [p for p in st()["projects"] if p["name"] == n][0]
W = "python3 /home/claude/ws/src/ws.py "
c.post("/api/login", {"password": "panel-pass-1"})
c.do("lang", lang="ar")  # alerts go out in this language
# --- uploads
png = open("/home/claude/cc/proj/shot.png", "rb").read()
code, r = c.post("/api/upload?p=shop&n=" + "%D8%B5%D9%88%D8%B1%D8%A9%20..%2F..%2Fa.png", raw=png, headers={"Content-Type": "image/png"}); print("  ", r); ok("photo saved inside the project", code == 200 and "/projects/shop/.ws-uploads/" in r["path"] and r["f"].endswith("a.png"), r)
code, b = c.get("/api/up", p="shop", f=r["f"]); ok("photo comes back", b == png); ok("no reading outside uploads", c.get("/api/up", p="shop", f="../README.md")[0] == 404 and c.get("/api/up", p="shop", f="../../.ssh/id_ed25519")[0] == 404); ok("uploads stay out of git", ".ws-uploads" not in dev("cd ~/projects/shop && git status --porcelain"))
# --- skills
z = io.BytesIO(); f = zipfile.ZipFile(z, "w"); f.writestr("my-skill/SKILL.md", "---\nname: my-skill\ndescription: >-\n  Does a thing\n  in two lines\n---\nHello"); f.writestr("my-skill/run.sh", "echo hi"); f.close()
code, r = c.post("/api/upload?kind=skill&n=my.skill", raw=z.getvalue()); print("  ", r); ok("skill file read", code == 200 and r["skills"][0]["name"] == "my-skill" and "two lines" in r["skills"][0]["description"], r)
ok("skill installed", c.do("skill.install", id=r["id"], paths=[r["skills"][0]["path"]])[0] == 200); s = c.get("/api/setup", fresh=1)[1]; print("  ", s); ok("skill listed", [x["dir"] for x in s["skills"]] == ["my-skill"], s); ok("shared with the other account", "my-skill" in dev("ls ~/.ws/accounts/work/skills")); ok("skill text", "Hello" in c.get("/api/skill", dir="my-skill")[1]["text"] and c.get("/api/skill", dir="../..")[0] == 400)
z = io.BytesIO(); f = zipfile.ZipFile(z, "w"); f.writestr("../evil/SKILL.md", "x"); f.close(); ok("unsafe archive refused", c.post("/api/upload?kind=skill&n=e.zip", raw=z.getvalue())[0] == 400); ok("not an archive", c.post("/api/upload?kind=skill&n=e.zip", raw=b"hello")[0] == 400)
dev("rm -rf /tmp/sk && git init -q /tmp/sk && cd /tmp/sk && mkdir -p skills/alpha skills/beta && printf -- '---\\nname: alpha\\ndescription: A\\n---\\n' > skills/alpha/SKILL.md && printf -- '---\\nname: beta\\n---\\n' > skills/beta/SKILL.md && ln -s /etc/passwd skills/alpha/leak && git add -A && git commit -qm x && git config --global url./tmp/sk.insteadOf https://github.com/someone/skills.git")
r = c.do("skill.fetch", src="https://github.com/someone/skills/tree/main/skills"); print("  ", r[1]["data"]); ok("skills found in a repo", [x["name"] for x in r[1]["data"]["skills"]] == ["alpha", "beta"], r); c.do("skill.install", id=r[1]["data"]["id"], paths=["skills/alpha"]); ok("only the chosen one, no links", dev("ls ~/.claude/skills").split() == ["alpha", "my-skill"] and "leak" not in dev("ls ~/.claude/skills/alpha")); c.do("skill.rm", dir="alpha"); ok("skill removed everywhere", "alpha" not in dev("ls ~/.claude/skills ~/.ws/accounts/work/skills"))
ok("bad plugin name", c.do("plugin.install", spec="x; rm -rf /")[0] == 400)
# --- monitor: a site that goes down and comes back, Telegram messages
sent = []; up = {"code": 200}
class S(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def do_GET(s): s.send_response(up["code"]); s.end_headers(); s.wfile.write(b"x")
    def do_POST(s):
        d = s.rfile.read(int(s.headers["content-length"])).decode(); import urllib.parse; q = dict(urllib.parse.parse_qsl(d)); m = s.path.rsplit("/", 1)[1]
        res = {"getMe": {"username": "my_ws_bot"}, "getUpdates": [{"message": {"chat": {"id": 77, "type": "private", "first_name": "أبو علي"}}}] if up.get("chat") else [], "sendMessage": {}}[m]
        if m == "sendMessage": sent.append(q["text"])
        b = json.dumps({"ok": True, "result": res}).encode(); s.send_response(200); s.send_header("content-length", str(len(b))); s.end_headers(); s.wfile.write(b)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 9911), S); threading.Thread(target=srv.serve_forever, daemon=True).start()
r = c.do("telegram.set", token="12345678:" + "A" * 35); ok("asks to message the bot first", r[0] == 400 and "my_ws_bot" in r[1]["error"], r); up["chat"] = 1; ok("telegram linked", c.do("telegram.set", token="12345678:" + "A" * 35)[0] == 200 and sent, sent); ok("bad token", c.do("telegram.set", token="zzz")[0] == 400)
c.do("project.set", p="shop", set={"url": "http://127.0.0.1:9911/"}); dev(W + "watch"); m = c.get("/api/monitor")[1]; print("  ", m["up"]); ok("site up", m["up"]["shop"]["ok"], m["up"])
up["code"] = 502; dev(W + "watch"); n0 = len(sent); dev(W + "watch"); m = c.get("/api/monitor")[1]; print("  ", m["problems"], sent[n0:]); ok("site down after two misses", any(x["kind"] == "site" for x in m["problems"]) and any("502" in t for t in sent), (m["problems"], sent)); n = len(sent); dev(W + "watch"); ok("told only once", len(sent) == n, sent)
up["code"] = 200; dev(W + "watch"); ok("told when it is back", "رجع طبيعي" in sent[-1], sent); ok("history kept", c.get("/api/monitor")[1]["up"]["shop"]["hist"].endswith("1"), c.get("/api/monitor")[1]["up"])
s = c.get("/api/chat", p="shop", w="claude")[1]
if s["now"]["state"] == "ask": c.post("/api/choose", {"p": "shop", "w": "claude", "id": s["now"]["id"], "i": 1}); time.sleep(5)
# --- it keeps running: kill Claude, kill the panel, kill everything
sid = c.get("/api/chat", p="shop", w="claude")[1]["sid"]; pid = dev("pgrep -f 'claude.exe --remote-control متجر' | head -1").strip(); print("   Claude pid", pid, "sid", sid); dev("kill -9 " + pid); time.sleep(12); s = c.get("/api/chat", p="shop", w="claude")[1]; ok("Claude came back to the same conversation", s["sid"] == sid and s["now"]["state"] == "idle" and any("CREATE INDEX" in i.get("t", "") for i in s["items"]), (s["sid"], s["now"]))
dev("tmux kill-window -t ws-panel:web"); time.sleep(1)
try: c.get("/api/state"); ok("panel is really down", False)
except Exception: ok("panel is really down", True)
ok("projects kept running without the panel", "shop:claude" in dev("tmux list-windows -a -F '#{session_name}:#{window_name}'")); dev(W + "watch"); time.sleep(2.5); ok("watch brings the panel back, still signed in", c.get("/api/state")[0] == 200)
dev("tmux kill-server"); time.sleep(1.5); dev(W + "up"); time.sleep(8); s = c.get("/api/chat", p="shop", w="claude")[1]; ok("after a reboot: same conversation", s["sid"] == sid and s["now"]["state"] in ("idle", "ask"), (s["sid"], s["now"]))
c.do("project.stop", p="shop"); time.sleep(1); dev(W + "watch"); ok("a stopped project stays stopped", proj()["state"] == "off" and proj()["wins"] == [], proj()); c.do("project.up", p="shop"); time.sleep(6); ok("started again", proj()["state"] in ("idle", "ask"), proj())
# --- autostart, prompts, password
c.do("autostart", on=True); print(dev("crontab -l")); ok("autostart on", dev("crontab -l").count("ws-managed") == 2 and c.get("/api/monitor")[1]["autostart"]); c.do("autostart", on=False); ok("autostart off", "ws-managed" not in dev("crontab -l"))
c.do("prompt.add", t="تجربة", b="نص"); ok("prompt saved", [x["t"] for x in st()["prompts"]] == ["تجربة"]); c.do("prompt.rm", id=st()["prompts"][0]["id"]); ok("prompt removed", st()["prompts"] == [])
ok("password change needs the old one", c.do("password", old="nope", new="another-pass-2")[0] == 400); ok("password changed", c.do("password", old="panel-pass-1", new="another-pass-2")[0] == 200); ok("everyone signed out", c.get("/api/state")[0] == 401); c.post("/api/login", {"password": "another-pass-2"}); c.do("password", old="another-pass-2", new="panel-pass-1"); c2 = C()
codes = [c2.post("/api/login", {"password": "bad"})[0] for _ in range(6)]; print("  ", codes); ok("locked after 5 misses", codes[-1] == 429, codes)
ev = c.get("/api/monitor")[1] if c.get("/api/state")[0] == 200 else {}
print("FAILED:", fails)
