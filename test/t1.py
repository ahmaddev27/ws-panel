import sys, time, json; sys.path.insert(0, "/home/claude/ws/test/rig"); from client import C
c = C(); ok = lambda n, v, x="": print(("PASS " if v else "FAIL ") + n, "" if v else x)
# --- the door
r = c.post("/api/login", {"password": "wrong"}); ok("wrong password refused", r[0] == 403, r)
r = c.post("/api/do", {"op": "project.stop", "p": "shop"}); ok("no action without sign-in", r[0] == 401, r)
r = c.post("/api/login", {"password": "panel-pass-1"}, headers={"X-WS": None}); ok("login needs our header", r[0] == 403, r)
r = c.post("/api/login", {"password": "panel-pass-1"}, headers={"Origin": "https://evil.example"}); ok("cross-site refused", r[0] == 403, r)
r = c.post("/api/login", {"password": "panel-pass-1"}); ok("right password", r[0] == 200, r)
# --- state
r = c.get("/api/state")[1]; d = r["data"]; print(json.dumps(d["projects"][-1], ensure_ascii=False)); ok("two projects", [p["name"] for p in d["projects"]] == ["clinic.site", "shop"], d["projects"])
ok("state unchanged is short", c.get("/api/state", h=r["h"])[1]["data"] is None)
# --- trust question through the panel
s = c.get("/api/chat", p="shop", w="claude")[1]; print(json.dumps(s["now"], ensure_ascii=False)[:500])
ok("trust question seen", s["now"]["state"] == "ask" and [o["t"] for o in s["now"]["opts"]] == ["No, exit", "Yes, I trust this folder"], s)
r = c.post("/api/choose", {"p": "shop", "w": "claude", "id": "0000", "i": 1}); ok("stale answer refused", r[0] == 400, r)
r = c.post("/api/say", {"p": "shop", "w": "claude", "text": "hi"}); ok("cannot chat over a question", r[0] == 400 and "جاوبه" in r[1]["error"], r)
r = c.post("/api/choose", {"p": "shop", "w": "claude", "id": s["now"]["id"], "i": 1}); ok("answered yes", r[0] == 200, r)
time.sleep(5); s = c.get("/api/chat", p="shop", w="claude")[1]; print(s["now"]); ok("ready", s["now"]["state"] == "idle", s["now"])
# --- chat, Arabic, several lines
r = c.post("/api/say", {"p": "shop", "w": "claude", "text": "مرحبا، اعطيني table\nسطر ثاني \"مع\" $HOME `x`"}); ok("message sent", r[0] == 200, r)
sid, off, h, items = s["sid"], s["off"], s["h"], []
t0 = time.time()
while time.time() - t0 < 12 and not any(i["k"] == "ai" for i in items):
    x = c.get("/api/chat", p="shop", w="claude", sid=sid, off=off, h=h, wait=1)[1]; sid, off, h = x["sid"], x["off"], x["h"]; items += x["items"]
for i in items: print("  ", json.dumps(i, ensure_ascii=False)[:230])
ok("my message arrived whole", any(i["k"] == "me" and i["t"] == "مرحبا، اعطيني table\nسطر ثاني \"مع\" $HOME `x`" for i in items), items)
ok("answer arrived", any(i["k"] == "ai" and "CREATE INDEX" in i["t"] for i in items))
# --- a remote command must ask, even in auto mode
c.post("/api/say", {"p": "shop", "w": "claude", "text": "runcmd please"}); time.sleep(4)
s = c.get("/api/chat", p="shop", w="claude", sid=sid, off=off)[1]; print(json.dumps(s["now"], ensure_ascii=False)); ok("ssh asks first", s["now"]["state"] == "ask" and s["now"]["opts"][0]["t"] == "Yes", s["now"])
ok("state shows it", [p for p in c.get("/api/state")[1]["data"]["projects"] if p["name"] == "shop"][0]["state"] == "ask")
r = c.post("/api/choose", {"p": "shop", "w": "claude", "id": s["now"]["id"], "i": 1}); time.sleep(3)
s2 = c.get("/api/chat", p="shop", w="claude", sid=s["sid"], off=s["off"])[1]; print("  ", json.dumps(s2["items"], ensure_ascii=False)[:600], s2["now"]); ok("said no", s2["now"]["state"] == "idle")
# --- busy, interrupt, leftovers
c.post("/api/say", {"p": "shop", "w": "claude", "text": "hello again"}); time.sleep(4)  # the stand-in API answers "slow" slowly only after a normal turn
c.post("/api/say", {"p": "shop", "w": "claude", "text": "slow job"}); time.sleep(3); s = c.get("/api/chat", p="shop", w="claude", sid=s2["sid"], off=s2["off"])[1]; print("  ", s["now"]); ok("busy", s["now"]["state"] == "busy")
c.post("/api/keys", {"p": "shop", "w": "claude", "key": "Escape"}); time.sleep(2); s = c.get("/api/chat", p="shop", w="claude", sid=s2["sid"], off=s2["off"])[1]; print("  ", s["now"]); ok("interrupted", s["now"]["state"] == "idle", s["now"])
c.post("/api/say", {"p": "shop", "w": "claude", "text": "after the stop"}); time.sleep(4); s = c.get("/api/chat", p="shop", w="claude", sid=s2["sid"], off=s2["off"])[1]
ok("leftover text was cleared", any(i["k"] == "me" and i["t"] == "after the stop" for i in s["items"]), [i for i in s["items"] if i["k"] == "me"])
