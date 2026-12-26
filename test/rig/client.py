import guard
# small HTTP client for the panel, used by the tests
import json, urllib.request, urllib.parse, urllib.error, http.cookiejar, time
class C:
    lang = "ar"
    def __init__(s, base="http://127.0.0.1:8787"):
        s.b = base; s.jar = http.cookiejar.CookieJar(); s.o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(s.jar))
    def _r(s, req):
        try:
            with s.o.open(req, timeout=40) as r: b = r.read(); code = r.status
        except urllib.error.HTTPError as e: b = e.read(); code = e.code
        try: return code, json.loads(b)
        except ValueError: return code, b
    def get(s, _path, **q): return s._r(urllib.request.Request(s.b + _path + ("?" + urllib.parse.urlencode(q) if q else ""), headers={"X-Lang": s.lang}))
    def post(s, p, d=None, headers=None, raw=None):
        h = {"X-WS": "1", "X-Lang": s.lang, "Content-Type": "application/json"}; h.update(headers or {})
        return s._r(urllib.request.Request(s.b + p, data=raw if raw is not None else json.dumps(d or {}).encode(), headers={k: v for k, v in h.items() if v is not None}))
    def do(s, op, **d):
        code, r = s.post("/api/do", dict(d, op=op))
        if code == 200 and "job" in r:
            while True:
                c2, j = s.get("/api/job", id=r["job"])
                if j.get("done"): return (200 if j["ok"] else 400), j
                time.sleep(0.3)
        return code, r
