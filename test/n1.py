# New in version 2: files, memory, tools, statistics, languages, layout, codes, lockout.
import sys, time, json, os, subprocess, io, zipfile, hashlib, hmac, base64, struct; sys.path.insert(0, "/home/claude/ws/test/rig"); from client import C
c = C(); fails = []
def ok(n, v, x=""):
    print(("PASS " if v else "FAIL ") + n, "" if v else str(x)[:400])
    if not v: fails.append(n)
dev = lambda cmd: subprocess.run(["/home/claude/ws/test/rig/as-dev.sh", "bash", "-lc", cmd], capture_output=True, text=True).stdout
c.post("/api/login", {"password": "panel-pass-1"}); P = "/home/dev/projects/shop"
# ---------------------------------------------------------------- files
r = c.get("/api/fs/list", path=P)[1]; names = [i["n"] for i in r["items"]]; ok("folder listed, folders first", names[0] == ".git" and "README.md" in names and r["home"] == "/home/dev", r)
dev("cd %s && echo changed >> README.md && mkdir -p new && echo x > new/a.txt" % P); time.sleep(4.2)
r = {i["n"]: i.get("g") for i in c.get("/api/fs/list", path=P)[1]["items"]}; ok("git marks", r["README.md"] == "M" and r["new"] in ("A", "M"), r); dev("cd %s && git checkout README.md && rm -rf new" % P)
r = c.do("fs.new", path=P + "/ملاحظات.md"); ok("new file with an Arabic name", r[0] == 200, r); r = c.do("fs.new", path=P + "/ملاحظات.md"); ok("a taken name is refused", r[0] == 400 and "نفس الاسم" in r[1]["error"], r)
r = c.get("/api/fs/read", path=P + "/ملاحظات.md")[1]; ok("read", r["text"] == "" and r["v"], r)
w = c.post("/api/fs/write", {"path": P + "/ملاحظات.md", "text": "مرحبا\nسطر", "v": r["v"]}); ok("write", w[0] == 200 and w[1]["v"] != r["v"], w); ok("on disk", dev("cat '%s/ملاحظات.md'" % P) == "مرحبا\nسطر")
x = c.post("/api/fs/write", {"path": P + "/ملاحظات.md", "text": "old", "v": r["v"]}); ok("an older version does not overwrite", x[0] == 409 and x[1]["v"] == w[1]["v"], x)
x = c.post("/api/fs/write", {"path": P + "/ملاحظات.md", "text": "mine", "v": ""}); ok("unless you say so", x[0] == 200, x); ok("same answer when nothing changed", c.get("/api/fs/read", path=P + "/ملاحظات.md", v=x[1]["v"])[1].get("same") is True)
dev(r"printf 'a\r\nb\r\n' > %s/win.txt; chmod 750 %s/win.txt; head -c 3000 /dev/urandom > %s/bin.dat" % (P, P, P)); r = c.get("/api/fs/read", path=P + "/win.txt")[1]; c.post("/api/fs/write", {"path": P + "/win.txt", "text": r["text"] + "c\n", "v": r["v"]})
ok("Windows line ends and rights are kept", dev("od -c %s/win.txt | head -2; stat -c %%a %s/win.txt" % (P, P)).count("\\r") == 3 and "750" in dev("stat -c %%a %s/win.txt" % P), dev("od -c %s/win.txt" % P)); ok("binary is said so", c.get("/api/fs/read", path=P + "/bin.dat")[1].get("bin") is True)
ok("missing file", c.get("/api/fs/read", path=P + "/none")[0] == 400); ok("relative path refused", c.get("/api/fs/list", path="etc")[0] == 400); ok("no rights", c.get("/api/fs/list", path="/root")[0] == 400)
ok("a project cannot be deleted by a slip", c.do("fs.trash", path=P)[0] == 400); ok("nor the home folder", c.do("fs.trash", path="/home/dev")[0] == 400 and c.do("fs.trash", path="/home")[0] == 400)
c.do("fs.mkdir", path=P + "/box"); c.do("fs.copy", path=P + "/win.txt", to=P + "/box/copy.txt"); c.do("fs.move", path=P + "/box/copy.txt", to=P + "/box/moved.txt"); r = c.get("/api/fs/list", path=P + "/box")[1]["items"]; ok("copy and move", [i["n"] for i in r] == ["moved.txt"], r)
ok("a folder cannot go into itself", c.do("fs.move", path=P + "/box", to=P + "/box/in")[0] == 400); c.do("fs.copy", path=P + "/win.txt", to=P + "/win.txt"); ok("copy beside itself", os.path.exists(P + "/win 2.txt"))
r = c.do("fs.trash", path=P + "/box"); t = c.get("/api/fs/trash")[1]["items"]; ok("trash", r[0] == 200 and t and t[0]["n"] == "box" and t[0]["d"] and not os.path.exists(P + "/box"), t); c.do("fs.restore", id=t[0]["id"]); ok("and back", os.path.exists(P + "/box/moved.txt"))
r = c.get("/api/fs/find", path=P, q="tojs")[1]["hits"]; ok("find by letters", r and r[0]["f"] == "src/total.js", r); r = c.get("/api/fs/grep", path=P, q="EXPORTS.total")[1]["hits"]; ok("search inside", r and r[0]["f"] == "src/total.js" and r[0]["l"] == 1, r)
# download, ranges, zip, upload
raw = lambda _u, h=None, **q: c.o.open(__import__("urllib.request").request.Request(c.b + _u + "?" + __import__("urllib.parse").parse.urlencode(q), headers=h or {}))
r = raw("/api/fs/raw", path=P + "/bin.dat"); b = r.read(); ok("unknown files are downloads", "attachment" in r.headers["Content-Disposition"] and len(b) == 3000 and "sandbox" in r.headers["Content-Security-Policy"], dict(r.headers))
r = raw("/api/fs/raw", {"Range": "bytes=10-19"}, path=P + "/bin.dat"); ok("a piece of a file", r.status == 206 and r.read() == b[10:20] and r.headers["Content-Range"] == "bytes 10-19/3000", dict(r.headers)); r = raw("/api/fs/raw", {"Range": "bytes=-5"}, path=P + "/bin.dat"); ok("its end", r.read() == b[-5:])
dev("echo '<svg xmlns=\"http://www.w3.org/2000/svg\"><script>1</script></svg>' > %s/x.svg" % P); r = raw("/api/fs/raw", path=P + "/x.svg"); ok("a picture cannot run scripts", r.headers["Content-Type"] == "image/svg+xml" and "default-src 'none'" in r.headers["Content-Security-Policy"] and "sandbox" in r.headers["Content-Security-Policy"])
r = raw("/api/fs/zip", path=P + "/src"); z = zipfile.ZipFile(io.BytesIO(r.read())); ok("folder as zip", z.namelist() == ["src/total.js"], z.namelist())
big = os.urandom(5 * 2 ** 20); r = c.post("/api/upload?" + "dir=" + P + "/box&n=%D8%B5%D9%88%D8%B1%D8%A9.png", raw=big); ok("upload into a folder", r[0] == 200 and open(r[1]["path"], "rb").read() == big and r[1]["path"].endswith("صورة.png"), r[1]); r = c.post("/api/upload?" + "dir=" + P + "/box&n=%D8%B5%D9%88%D8%B1%D8%A9.png", raw=b"x"); ok("a second one keeps both", r[1]["path"].endswith("صورة 2.png"), r)
r = c.post("/api/upload?dir=~/Downloads&n=a.txt", raw=b"hi"); ok("downloads folder", r[0] == 400 or r[1]["path"] == "/home/dev/Downloads/a.txt", r); c.get("/api/fs/list", path="/home/dev/Downloads"); r = c.post("/api/upload?dir=~/Downloads&n=../../etc/x", raw=b"hi"); ok("no way out by name", r[1].get("path") == "/home/dev/Downloads/x", r)
dev("cd %s && rm -rf box win* bin.dat x.svg ملاحظات.md" % P)
# ---------------------------------------------------------------- memory
dev("mkdir -p ~/.claude/projects/-home-dev-projects-shop/memory && cd ~/.claude/projects/-home-dev-projects-shop/memory && echo '- [Deploy](deploy.md)' > MEMORY.md && echo 'Goes to prod-1.' > deploy.md"); r = c.get("/api/memory", p="shop")[1]
ok("Claude's notes", [f["n"] for f in r["own"]] == ["MEMORY.md", "deploy.md"] and r["own"][1]["text"] == "Goes to prod-1.\n", r); ok("the project's own rules", r["project"]["name"] in ("AGENTS.md", "CLAUDE.md") and r["project"]["v"], r["project"])
x = c.post("/api/fs/write", {"path": r["all"]["path"], "text": "Answer in Arabic.\n", "v": r["all"]["v"]}); ok("rules for every project", x[0] == 200 and dev("cat ~/.claude/CLAUDE.md") == "Answer in Arabic.\n", x); dev("rm ~/.claude/CLAUDE.md")
r = c.get("/api/tools")[1]; ok("tools with their versions", {"chrome", "node", "docker"} <= {t["id"] for t in r} and next(t for t in r if t["id"] == "rg")["cmd"] and any(t["v"] for t in r), r); ok("unknown tool refused", c.do("tool.install", id="nope")[0] == 400)
# ---------------------------------------------------------------- numbers
time.sleep(1); from importlib import util
dev("cd %s && git commit -q --allow-empty -m 'A small step' " % P); dev("mkdir -p ~/.ws/usage; echo '{\"rate_limits\": {\"five_hour\": {\"used_percentage\": 42.4, \"resets_at\": %d}, \"seven_day\": {\"used_percentage\": 31, \"resets_at\": 100}}}' > ~/.ws/usage/default.json" % (time.time() + 5000))
dev("python3 -c \"import sys; sys.argv=['ws']; import importlib.util as u; s=u.spec_from_file_location('ws','/home/claude/ws/src/ws.py'); m=u.module_from_spec(s); s.loader.exec_module(m); m.stats_update()\""); r = c.get("/api/stats", tz=120)[1]
ok("fourteen days", len(r["days"]) == 14 and sum(d["commits"] for d in r["days"]) >= 1, r["days"]); ok("messages counted", sum(d["msgs"] for d in r["days"]) >= 3, r["days"][-2:]); ok("subscription use", r["usage"][0]["five"]["pct"] == 42.4 and r["usage"][0]["week"] == {"pct": 0, "reset": 0}, r["usage"])
ok("latest work", any(f["k"] == "commit" and f["t"] == "A small step" for f in r["feed"]) and r["last"]["shop"] > time.time() - 600, r["feed"][:3])
n0 = sum(d["msgs"] for d in r["days"]); dev("python3 -c \"import sys; import importlib.util as u; s=u.spec_from_file_location('ws','/home/claude/ws/src/ws.py'); m=u.module_from_spec(s); s.loader.exec_module(m); m.stats_update()\""); ok("counting again adds nothing", sum(d["msgs"] for d in c.get("/api/stats", tz=120)[1]["days"]) == n0)
r = c.get("/api/now", p="shop")[1]; ok("what Claude is doing", r["state"] in ("idle", "ask", "app", "off", "down", "retry", "busy") and "w" in r or r["state"] in ("off", "down"), r)
# ---------------------------------------------------------------- languages
r = c.do("project.up", p="none"); ok("Arabic error", "ما في مشروع" in r[1]["error"], r); C.lang = "en"; r = c.do("project.up", p="none"); ok("English error", "No project" in r[1]["error"], r)
r = c.do("git.fetch", p="shop"); ok("job lines in English", "Done." in r[1]["out"], r[1]); C.lang = "ar"; r = c.do("git.fetch", p="shop"); ok("job lines in Arabic", "تم." in r[1]["out"], r[1]); r = c.get("/api/doctor", fresh=1)[1]; ok("every check in two languages", all(x["en"] and (x["ok"] or (x["do_en"] and x["todo"])) for x in r), r)
# ---------------------------------------------------------------- layout, project fields
ok("layout saved", c.do("desk.set", p="shop", desk={"l": ["claude"], "cur": {"l": "claude"}})[0] == 200 and [p for p in c.get("/api/state")[1]["data"]["projects"] if p["name"] == "shop"][0]["desk"]["l"] == ["claude"]); r = c.do("project.set", p="shop", set={"chrome": True}); ok("Claude may use the browser", r[0] == 200 and c.get("/api/project", p="shop")[1]["chrome"] is True, r)
time.sleep(4); a = dev("tail -3 /tmp/claude-args.log"); ok("and gets it as a tool", "--mcp-config" in a and "chrome" in dev("cat ~/.ws/run/chrome.mcp.json"), a); c.do("project.set", p="shop", set={"chrome": False})
# ---------------------------------------------------------------- the door
def code(secret, at=None):
    h = hmac.new(base64.b32decode(secret), struct.pack(">Q", int((at or time.time()) // 30)), hashlib.sha1).digest(); o = h[-1] & 15; return "%06d" % ((struct.unpack(">I", h[o:o + 4])[0] & 0x7fffffff) % 10 ** 6)
ok("hello says little", C().get("/api/hello") == (200, {"passkey": False})); s = c.get("/api/totp")[1]["secret"]; ok("wrong code refused", c.do("totp.on", secret=s, code="000000")[0] == 400); r = c.do("totp.on", secret=s, code=code(s)); ok("second step on", r[0] == 200 and len(r[1]["codes"]) == 6, r); spare = r[1]["codes"]
d = C(); r = d.post("/api/login", {"password": "panel-pass-1"}); ok("asks for the code", r[0] == 403 and r[1]["need"] == "code", r); r = d.post("/api/login", {"password": "panel-pass-1", "code": code(s)}); ok("a used code does not work twice", r[0] == 403, r)
r = d.post("/api/login", {"password": "panel-pass-1", "code": code(s, time.time() + 30)}); ok("the next one does", r[0] == 200, r); r = C().post("/api/login", {"password": "panel-pass-1", "code": spare[0].upper()}); ok("a spare code gets in", r[0] == 200, r); r = C().post("/api/login", {"password": "panel-pass-1", "code": spare[0]}); ok("once", r[0] == 403, r)
ok("off again", c.do("totp.off")[0] == 200 and C().post("/api/login", {"password": "panel-pass-1"})[0] == 200)
far = lambda ip, pw: C().post("/api/login", {"password": pw}, headers={"X-Forwarded-For": "9.9.9.9, " + ip})[0]
r = [far("203.0.113.7", "bad") for _ in range(6)]; ok("a stranger is stopped after five", r == [403] * 5 + [429], r); ok("you are not", far("198.51.100.4", "panel-pass-1") == 200); ok("the stranger still is", far("203.0.113.7", "panel-pass-1") == 429)
# a passkey login with made-up data must fail
r = C().post("/api/passkey", {}); ok("a number to sign", r[0] == 200 and len(r[1]["challenge"]) == 43 and r[1]["ids"] == [], r); r = C().post("/api/login", {"key": {"id": "x", "client": "e30", "auth": "", "sig": ""}}, headers={"X-Forwarded-For": "203.0.113.99"}); ok("an unknown device is refused", r[0] == 403, r)
print("FAILED:", fails)
