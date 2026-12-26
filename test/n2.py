# A folder that is live on this server: asked about first, left untouched, and Claude has to show every change.
import sys, time, json, os, subprocess; sys.path.insert(0, "/home/claude/ws/test/rig"); from client import C
c = C(); fails = []
def ok(n, v, x=""):
    print(("PASS " if v else "FAIL ") + n, "" if v else str(x)[:500])
    if not v: fails.append(n)
def sh(cmd): return subprocess.run(["bash", "-c", cmd], capture_output=True, text=True).stdout
dev = lambda cmd: subprocess.run(["/home/claude/ws/test/rig/as-dev.sh", "bash", "-lc", cmd], capture_output=True, text=True).stdout
def wait(f, s=25):
    end = time.time() + s
    while time.time() < end:
        r = f()
        if r: return r
        time.sleep(.4)
    return f()
c.post("/api/login", {"password": "panel-pass-1"})
for n in ("livesite", "plain", "runs", "byname"): c.do("project.stop", p=n); sh("rm -f /home/dev/projects/" + n)
sh("rm -rf /var/www/shop-live /home/dev/apps/plain; install -d -o dev -g dev /var/www/shop-live /home/dev/apps/plain; echo '<h1>live</h1>' > /var/www/shop-live/index.html; echo hi > /home/dev/apps/plain/a.txt; chown -R dev:dev /var/www/shop-live /home/dev/apps/plain")
dev("cd /var/www/shop-live && git init -q . && git add -A && git commit -qm one")
snap = lambda d: sh("cd %s && find . -type f -exec sha256sum {} + | sort -k2; find . -type d | sort" % d)
before = snap("/var/www/shop-live"); plain = snap("/home/dev/apps/plain")
r = c.do("project.new", name="livesite", link="/var/www/shop-live"); ok("a live folder is asked about first", r[0] == 400 and (r[1].get("data") or {}).get("asks") == "live" and "حي" in " ".join(r[1]["out"]), r)
ok("and nothing was linked", not os.path.lexists("/home/dev/projects/livesite"))
r = c.do("project.new", name="livesite", link="/var/www/shop-live", sure="yes"); ok("only a real yes counts", r[0] == 400)
r = c.do("project.new", name="livesite", link="/var/www/shop-live", sure=True); ok("linked after a yes", r[0] == 200, r)
r = c.do("project.new", name="plain", link="/home/dev/apps/plain"); ok("an ordinary folder needs no question", r[0] == 200, r)
srv = subprocess.Popen(["/home/claude/ws/test/rig/as-dev.sh", "bash", "-lc", "mkdir -p ~/apps/runs && cd ~/apps/runs && exec perl -e 'sleep 60'"]); time.sleep(1)
r = c.do("project.new", name="runs", link="/home/dev/apps/runs"); ok("a program that runs from it counts as live", (r[1].get("data") or {}).get("asks") == "live", r); srv.kill(); sh("pkill -f 'perl -e sleep'")
sh("mkdir -p /home/dev/apps/byname/public && chown -R dev:dev /home/dev/apps/byname; mkdir -p /etc/nginx/conf.d; printf 'server {\\n  listen 8099;\\n  root /home/dev/apps/byname/public;\\n}\\n' > /etc/nginx/conf.d/n2.conf")
r = c.do("project.new", name="byname", link="/home/dev/apps/byname"); ok("named in the web server's settings", (r[1].get("data") or {}).get("asks") == "live", r); sh("rm /etc/nginx/conf.d/n2.conf")
r = c.get("/api/project", p="livesite")[1]; ok("the project knows it is live", r["live"] is True and c.get("/api/project", p="plain")[1]["live"] is False, r)
s = json.load(open("/home/dev/.ws/run/livesite.settings.json")) if wait(lambda: os.path.exists("/home/dev/.ws/run/livesite.settings.json")) else {}
ok("every change to a file asks", {"Edit", "Write"} <= set(s["permissions"]["ask"]) and "Edit" not in json.load(open("/home/dev/.ws/run/plain.settings.json"))["permissions"]["ask"], s)
now = lambda: c.get("/api/chat", p="livesite", w="claude")[1].get("now", {})
wait(lambda: now().get("state") in ("ask", "idle"), 40); q = now()
if q.get("state") == "ask":  # only the first time: Claude remembers the answer
    i = next(i for i, o in enumerate(q["opts"]) if o["t"].startswith("Yes")); r = c.post("/api/choose", {"p": "livesite", "w": "claude", "id": q["id"], "i": i}); ok("the folder is trusted by hand", r[0] == 200, r)
ok("Claude is ready", wait(lambda: now().get("state") == "idle", 40), now())
r = c.post("/api/upload?p=livesite&n=shot.png", raw=b"\x89PNG\r\n\x1a\nxx"); ok("a photo stays outside the live folder", r[0] == 200 and r[1]["path"].startswith("/home/dev/.ws/uploads/livesite/.ws-uploads/"), r)
f = r[1]["path"].split("/")[-1]; g = c.get("/api/up", p="livesite", f=f); ok("and is shown in the chat", g[0] == 200, g[0])
r = c.post("/api/say", {"p": "livesite", "w": "claude", "text": "hello from n2"}); ok("message sent", r[0] == 200, r)
def told():
    try: b = json.load(open("/tmp/mock-last.json"))
    except (OSError, ValueError): return ""
    t = json.dumps(b, ensure_ascii=False); return t if "hello from n2" in t else ""
t = wait(told, 30); ok("Claude was told the folder is live", "This folder is live" in t and "live services that belong to other work" in t, t[:300])
c.post("/api/say", {"p": "livesite", "w": "claude", "text": "editfile /var/www/shop-live/index.html please"})
r = wait(lambda: (lambda x: x if x["state"] == "ask" else None)(c.get("/api/chat", p="livesite", w="claude")[1].get("now", {"state": ""})), 30); ok("a change waits for a yes", bool(r), c.get("/api/chat", p="livesite", w="claude")[1].get("now")); print("   ", json.dumps(r, ensure_ascii=False)[:600])
ok("nothing changed so far", snap("/var/www/shop-live") == before, snap("/var/www/shop-live")); c.post("/api/keys", {"p": "livesite", "w": "claude", "key": "Escape"}); time.sleep(2)
ok("the plain folder has none of our files either", snap("/home/dev/apps/plain") == plain, snap("/home/dev/apps/plain")); c.do("project.stop", p="livesite"); c.do("project.stop", p="plain"); ok("and after closing it is as it was", snap("/var/www/shop-live") == before)
sh("rm -f /home/dev/projects/livesite /home/dev/projects/plain; rm -rf /home/dev/apps/byname /home/dev/apps/runs")
print("FAILED:", fails) if fails else print("all good")
