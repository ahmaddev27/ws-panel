import sys, time, json, subprocess; sys.path.insert(0, "/home/claude/ws/test/rig"); from client import C
c = C(); fails = []
def ok(n, v, x=""):
    print(("PASS " if v else "FAIL ") + n, "" if v else str(x)[:500])
    if not v: fails.append(n)
dev = lambda cmd: subprocess.run(["/home/claude/ws/test/rig/as-dev.sh", "bash", "-lc", cmd], capture_output=True, text=True)
proj = lambda n="shop": [p for p in c.get("/api/state")[1]["data"]["projects"] if p["name"] == n][0]
W = "python3 /home/claude/ws/src/ws.py "
c.post("/api/login", {"password": "panel-pass-1"})
# secrets are not committed by accident
dev("cd ~/projects/shop && echo A=1 > .env && echo x > .env.example && mkdir -p conf && echo k > conf/server.key"); r = c.do("git.commit", p="shop", message="كل شي"); ok("secret files stop the commit", r[0] == 400 and ".env" in r[1]["out"][-1] and "conf/server.key" in r[1]["out"][-1] and "example" not in r[1]["out"][-1], r)
dev("cd ~/projects/shop && printf '.env\\nconf/\\n' > .gitignore"); r = c.do("git.commit", p="shop", message="كل شي"); ok("fine once ignored", r[0] == 200, r)
# choosing in real menus: model, then the follow-up question
c.post("/api/say", {"p": "shop", "w": "claude", "text": "hello there"}); time.sleep(3); c.post("/api/say", {"p": "shop", "w": "claude", "text": "/model"}); time.sleep(1.5); s = c.get("/api/chat", p="shop", w="claude")[1]["now"]; i = [k for k, o in enumerate(s["opts"]) if o["t"].startswith("Sonnet")][0]; c.post("/api/choose", {"p": "shop", "w": "claude", "id": s["id"], "i": i}); time.sleep(1); s = c.get("/api/chat", p="shop", w="claude")[1]["now"]; print("  ", s["state"], [o["t"] for o in s.get("opts", [])])
if s["state"] == "ask": c.post("/api/choose", {"p": "shop", "w": "claude", "id": s["id"], "i": 0}); time.sleep(1.5); s = c.get("/api/chat", p="shop", w="claude")[1]["now"]
scr = dev("tmux capture-pane -p -t shop:claude -S -30").stdout; ok("model changed with buttons", s["state"] == "idle" and "Sonnet" in scr, scr[-900:])
c.post("/api/say", {"p": "shop", "w": "claude", "text": "/clear"}); time.sleep(3); s = c.get("/api/chat", p="shop", w="claude", sid="x")[1]; ok("new conversation is empty", s["now"]["state"] == "idle" and not [i for i in s["items"] if i["k"] in ("me", "ai")], s["items"])
# the switch command inside tmux
dev("tmux send-keys -t shop:shell '" + W + "use default' Enter"); time.sleep(7); ok("ws use, typed inside the project's own terminal", proj()["account"] == "default", dev("tmux capture-pane -p -t shop:shell").stdout[-400:])
# plugin command reaches every account, claude's own answer is passed on
r = c.do("plugin.install", spec="nope@nowhere"); print("  ", r[1]["out"][:6]); ok("plugin errors are shown", r[0] == 400 and any("work" in l for l in r[1]["out"]), r)
# app-only mode and back
r = c.do("project.set", p="shop", set={"mode": "server"}); time.sleep(6); s = c.get("/api/chat", p="shop", w="claude")[1]["now"]; print("  ", s, open("/tmp/claude-args.log").read().splitlines()[-1][-170:]); ok("app mode", s["state"] in ("app", "retry")); c.do("project.set", p="shop", set={"mode": "tui", "perm": "plan"}); time.sleep(6); scr = dev("tmux capture-pane -p -t shop:claude").stdout; ok("back to the terminal, in plan mode", "plan mode on" in scr, scr[-500:]); c.do("project.set", p="shop", set={"perm": ""})
# archived and unknown folders do not start by themselves
dev("mkdir -p ~/projects/old-thing"); dev(W + "watch"); ok("a folder you never opened stays off", proj("old-thing")["state"] == "off" and not proj("old-thing")["wins"])
r = dev(W + "ls --json"); ok("json list for scripts", len(json.loads(r.stdout)["projects"]) >= 3, r.stderr); print(dev(W).stdout)
print("FAILED:", fails)
