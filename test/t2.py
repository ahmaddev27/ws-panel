import sys, time, json, os, subprocess, io, zipfile; sys.path.insert(0, "/home/claude/ws/test/rig"); from client import C
c = C(); fails = []
def ok(n, v, x=""):
    print(("PASS " if v else "FAIL ") + n, "" if v else x)
    if not v: fails.append(n)
dev = lambda cmd: subprocess.run(["/home/claude/ws/test/rig/as-dev.sh", "bash", "-lc", cmd], capture_output=True, text=True).stdout
proj = lambda n="shop": [p for p in c.get("/api/state")[1]["data"]["projects"] if p["name"] == n][0]
time.sleep(1.5); c.post("/api/login", {"password": "panel-pass-1"})
# --- CRM fields and tasks

ok("set fields 2", c.do("project.set", p="shop", set={"title": "متجر أبو علي", "space": "عملاء", "client": "علي", "stage": "live", "url": "http://127.0.0.1:9911/", "notes": "سري", "brief": "الدفع عن طريق Stripe"}) == (200, {}))
ok("bad field refused", c.do("project.set", p="shop", set={"off": True})[0] == 400)
ok("path tricks refused", c.do("project.stop", p="../..")[0] == 400 and c.do("project.stop", p="@")[0] == 400)
c.do("task.add", p="shop", t="صلّح الفاتورة", hot=True); c.do("task.add", p="shop", t="  ثانية  "); t = proj()["tasks"]; ok("tasks", [x["t"] for x in t] == ["ثانية", "صلّح الفاتورة"] and t[1]["hot"], t)
c.do("task.set", p="shop", id=t[0]["id"], done=True); c.do("task.rm", p="shop", id=t[1]["id"]); t = proj()["tasks"]; ok("task done and removed", len(t) == 1 and t[0]["done"] > 0, t)
md = dev("cat ~/projects/shop/CLAUDE.local.md"); print(md); ok("brief for Claude, notes kept private", "Stripe" in md and "@AGENTS.md" in md and "سري" not in md)
ok("brief is not committed", "CLAUDE.local.md" not in dev("cd ~/projects/shop && git status --porcelain"))
# --- servers
k = c.do("server.key")[1]["key"]; ok("ssh key made", k.startswith("ssh-ed25519 "), k)
ok("bad server refused", c.do("server.save", alias="x y", host="1.1.1.1")[0] == 400 and c.do("server.save", alias="x", host="1.1.1.1\nProxyCommand rm")[0] == 400 and c.do("server.save", alias="x", host="-oProxyCommand=x")[0] == 400)
ok("server saved", c.do("server.save", alias="prod-1", host="127.0.0.1", user="dev", port="2222", note="ويب وقاعدة بيانات")[0] == 200); print(dev("cat ~/.ssh/config ~/.ssh/ws_hosts; ls -la ~/.ssh"))
r = c.do("server.check", alias="prod-1"); print("  before key:", r[1]["data"]); ok("refused without key", r[1]["data"]["ok"] is False and "المفتاح" in r[1]["data"]["error"], r)
dev("cat ~/.ssh/id_ed25519.pub >> ~/.ssh/authorized_keys"); r = c.do("server.check", alias="prod-1"); print("  after key:", r[1]["data"]); ok("server probed", r[1]["data"]["ok"] and r[1]["data"]["disk"] > 0, r)
ok("link server", c.do("project.set", p="shop", set={"servers": ["prod-1", "nope"]})[0] == 200 and proj()["servers"] == ["prod-1"]); ok("Claude knows it", "`prod-1`: ويب وقاعدة بيانات" in dev("cat ~/projects/shop/CLAUDE.local.md"))
r = c.do("server.open", alias="prod-1"); time.sleep(2.5); pane = c.get("/api/pane", p="@", w=r[1]["w"])[1]; ok("ssh terminal opens", any("$" in l for l in pane["lines"]), pane)
# --- git
dev("cd ~/projects/shop && echo 'exports.x = 1;' >> src/total.js && echo new > 'ملف جديد.txt'"); g = c.get("/api/git", p="shop")[1]; print("  ", g["files"], g["branches"]); ok("changes listed", sorted(f[1] for f in g["files"]) == ["src/total.js", "ملف جديد.txt"], g)
ok("diff", "+exports.x = 1;" in c.get("/api/diff", p="shop", f="src/total.js")[1]["text"]); ok("diff of a new file", c.get("/api/diff", p="shop", f="ملف جديد.txt")[1]["text"] == "+new"); ok("diff outside refused", c.get("/api/diff", p="shop", f="../../.ssh/id_ed25519")[0] == 400)
ok("commit needs a message", c.do("git.commit", p="shop", message=" ")[0] == 400); r = c.do("git.commit", p="shop", message="إضافة x"); ok("commit", r[0] == 200, r); g = proj()["git"]; ok("ahead 1", g["ahead"] == 1 and g["dirty"] == 0, g)
r = c.do("git.push", p="shop"); ok("push", r[0] == 200, r); ok("in sync", c.get("/api/git", p="shop")[1]["ahead"] == 0); r = c.do("git.branch", p="shop", message="fix/total"); ok("new branch", r[0] == 200 and proj()["git"]["branch"] == "fix/total", r); r = c.do("git.push", p="shop"); ok("push new branch", r[0] == 200 and c.get("/api/git", p="shop")[1]["up"], r)
r = c.do("git.pr", p="shop"); ok("pull request", r[0] == 200 and "pull/7" in " ".join(r[1]["out"]), r); c.do("git.branch", p="shop", message="main"); r = c.do("git.pull", p="shop"); ok("pull", r[0] == 200, r); ok("bad branch name", c.do("git.branch", p="shop", message="-D main")[0] == 400)
# --- CI and runner
r = c.get("/api/ci", p="shop")[1]; ok("runs", [x["conclusion"] for x in r["runs"]] == ["failure", "success"], r); ok("failed log", "expected 40" in " ".join(c.do("ci.log", p="shop", run="901")[1]["out"])); ok("rerun", c.do("ci.rerun", p="shop", run="901")[0] == 200)
open("/tmp/gh-public", "w").close(); r = c.do("runner.add", p="shop"); ok("public repo refused", r[0] == 400 and "عام" in r[1]["out"][-1], r); os.remove("/tmp/gh-public")
open("/tmp/gh-badsum", "w").close(); r = c.do("runner.add", p="shop"); ok("bad checksum refused", r[0] == 400 and "مطابقة" in r[1]["out"][-1], r); os.remove("/tmp/gh-badsum")
r = c.do("runner.add", p="shop"); print("  ", r[1]["out"]); ok("runner added", r[0] == 200, r); time.sleep(3); ok("runner on", proj()["runner"] == "on", proj()); ok("runner window", "runner" in proj()["wins"])
r = c.do("runner.rm", p="shop"); ok("runner removed", r[0] == 200 and proj()["runner"] == "", r)
print("FAILED:", fails)
