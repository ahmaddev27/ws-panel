import sys, time, json, os, subprocess; sys.path.insert(0, "/home/claude/ws/test/rig"); from client import C
c = C(); fails = []
def ok(n, v, x=""):
    print(("PASS " if v else "FAIL ") + n, "" if v else x)
    if not v: fails.append(n)
dev = lambda cmd: subprocess.run(["/home/claude/ws/test/rig/as-dev.sh", "bash", "-lc", cmd], capture_output=True, text=True).stdout
proj = lambda n="shop": [p for p in c.get("/api/state")[1]["data"]["projects"] if p["name"] == n][0]
W = "python3 /home/claude/ws/src/ws.py "
c.post("/api/login", {"password": "panel-pass-1"})
r = c.do("server.check", alias="prod-1"); print("  ", r[1]["data"]); ok("server probed", r[1]["data"]["ok"] and r[1]["data"]["disk"] > 0, r)
r = c.do("server.open", alias="prod-1"); time.sleep(2.5); w = r[1]["w"]; pane = c.get("/api/pane", p="@", w=w)[1]; ok("ssh terminal opens", any("$" in l for l in pane["lines"]), pane)
# --- terminal: typing, diffs, colours, long poll
c.post("/api/keys", {"p": "@", "w": w, "type": "for i in $(seq 1 60); do echo line $i; done; printf '\\033[31mred\\nstill red\\033[0m\\nplain\\n'; echo https://example.com/a?b=1."}); c.post("/api/keys", {"p": "@", "w": w, "key": "Enter"}); time.sleep(1)
a = c.get("/api/pane", p="@", w=w)[1]; ls = a["lines"]; i = [k for k, l in enumerate(ls) if l.startswith("\x1b[31mred")]; print("  ", [ls[k] for k in range(i[-1], i[-1] + 3)]); ok("colour carries to the next line", ls[i[-1] + 1].startswith("\x1b[31mstill red") and ls[i[-1] + 2].endswith("plain") and "31" not in ls[i[-1] + 2])
ok("history included", "line 1" in ls and "line 60" in ls); ok("links found", "https://example.com/a?b=1" in a["links"], a["links"])
import threading
def later(): time.sleep(1.2); c2 = C(); c2.jar = c.jar; c2.o = c.o; c.post("/api/keys", {"p": "@", "w": w, "text": "echo later-on", "enter": True})
threading.Thread(target=later).start(); t0 = time.time(); b = c.get("/api/pane", p="@", w=w, h=a["h"], wait=1)[1]; dt = time.time() - t0; print("   waited %.2fs, keep=%s drop=%s sent %d of %d lines" % (dt, b.get("keep"), b.get("drop"), len(b["lines"]), len(ls)))
ok("long poll wakes on change", 1.0 < dt < 3 and b["keep"] > 50, b); full = ls[b["drop"]:b["drop"] + b["keep"]] + b["lines"]; time.sleep(0.8); d = c.get("/api/pane", p="@", w=w, h=b["h"])[1]; full = full[d.get("drop", 0):d.get("drop", 0) + d["keep"]] + d["lines"] if "lines" in d else full
fresh = c.get("/api/pane", p="@", w=w)[1]["lines"]; ok("pieces add up to the whole", full == fresh, (full[-5:], fresh[-5:]))
ok("resize", c.post("/api/resize", {"p": "@", "w": w, "cols": 48, "rows": 30})[0] == 200 and c.get("/api/pane", p="@", w=w)[1]["cols"] == 48); ok("bad key refused", c.post("/api/keys", {"p": "@", "w": w, "key": "C-b; kill-server"})[0] == 400); ok("panel window hidden", c.get("/api/pane", p="@", w="web")[0] == 400)
# --- extra windows
r = c.do("window.add", p="shop", kind="claude"); ok("second Claude", r[1].get("w") == "claude-2", r); r = c.do("window.add", p="shop", kind="shell"); time.sleep(6); ok("extra windows run", {"claude-2", "shell-2"} <= set(proj()["wins"]), proj()); s = c.get("/api/chat", p="shop", w="claude-2")[1]; print("  ", s["now"], s["sid"]); ok("second Claude has its own conversation", s["sid"] and s["sid"] != c.get("/api/chat", p="shop", w="claude")[1]["sid"]); c.do("window.rm", p="shop", w="claude-2"); c.do("window.rm", p="shop", w="shell-2"); ok("closed", not {"claude-2", "shell-2"} & set(proj()["wins"])); ok("main window cannot be closed", c.do("window.rm", p="shop", w="claude")[0] == 400)
# --- accounts: same conversation after the switch
sid = c.get("/api/chat", p="shop", w="claude")[1]["sid"]; ok("bad label", c.do("account.login", label="Work!")[0] == 400); ok("account added", c.do("account.login", label="work")[0] == 200); dev("echo '{\"loggedIn\":true,\"authMethod\":\"claude.ai\",\"email\":\"work@example.com\",\"subscriptionType\":\"pro\",\"loginExpiresAt\":\"2026-12-27T10:00:00Z\"}' > ~/.ws/accounts/work/.fake-login; ls -la ~/.ws/accounts/work")
a = c.get("/api/accounts")[1]; print("  ", [(x["label"], x["ok"], x["email"], x["plan"]) for x in a]); ok("both accounts seen", [x["email"] for x in a] == ["me@example.com", "work@example.com"], a)
r = c.do("project.set", p="shop", set={"account": "work"}); time.sleep(7); s = c.get("/api/chat", p="shop", w="claude")[1]; print("  ", s["now"]["state"], [o["t"] for o in s["now"].get("opts", [])]); print("  ", open("/tmp/claude-args.log").read().splitlines()[-1])
if s["now"]["state"] == "ask": c.post("/api/choose", {"p": "shop", "w": "claude", "id": s["now"]["id"], "i": 1}); time.sleep(5); s = c.get("/api/chat", p="shop", w="claude")[1]
ok("same conversation on the other account", s["sid"] == sid and any("CREATE INDEX" in i.get("t", "") for i in s["items"]), (s["sid"], sid)); ok("used account cannot be removed", c.do("account.rm", label="work")[0] == 400)
ok("token must look right", c.do("account.token", label="ci", token="sk-ant-api03-xxxxxxxxxxxxxxxxxxxxxxxx")[0] == 400); ok("token account", c.do("account.token", label="ci", token="sk-ant-oat01-" + "a" * 60)[0] == 200); ok("token file is private", dev("stat -c %a ~/.ws/accounts/ci/ws.env").strip() == "600"); ok("token account not for app mode", c.do("project.set", p="shop", set={"account": "ci", "mode": "server"})[0] == 400)
ok("removing an account keeps conversations", c.do("account.rm", label="ci")[0] == 200 and dev("ls ~/.claude/projects | wc -l").strip() != "0")
r = c.do("account.login", label="new1"); time.sleep(5); a = c.get("/api/pane", p="@", w=r[1]["w"])[1]; print("  ", [l for l in a["lines"] if l.strip()][:6], a["links"]); ok("sign-in link offered", any(l.startswith("https://claude.ai/oauth/authorize?") for l in a["links"]), a)
print("FAILED:", fails)
