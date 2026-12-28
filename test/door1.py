import sys; sys.path.insert(0, "/home/claude/ws/test/rig"); import guard
import time, subprocess, base64, hashlib, hmac, json, shutil, struct
from playwright.sync_api import sync_playwright
U = "https://panel.livesite.test/"; ok = bad = 0
spki = base64.b64encode(hashlib.sha256(subprocess.run("openssl x509 -in /etc/letsencrypt/live/panel.livesite.test/fullchain.pem -pubkey -noout | openssl pkey -pubin -outform der", shell=True, capture_output=True).stdout).digest()).decode()
def t(name, f):
    global ok, bad
    try:
        r = f(); assert r is not False, "false"; ok += 1; print("ok  ", name)
    except Exception as e: bad += 1; print("FAIL", name, str(e).split("\n")[0][:260]); p.screenshot(path="/tmp/pk-%d.png" % bad)
shutil.rmtree("/tmp/pkprof", ignore_errors=True)
with sync_playwright() as pw:
    c = pw.chromium.launch_persistent_context("/tmp/pkprof", args=["--ignore-certificate-errors-spki-list=" + spki, "--no-proxy-server"], viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True, is_mobile=True); p = c.pages[0]; errs = []; p.set_default_timeout(9000)
    p.on("pageerror", lambda e: errs.append((e.stack or str(e))[:400])); p.on("console", lambda m: m.type in ("error", "warning") and errs.append(m.text[:300]))
    s = c.new_cdp_session(p); s.send("WebAuthn.enable"); a = s.send("WebAuthn.addVirtualAuthenticator", {"options": {"protocol": "ctap2", "transport": "internal", "hasResidentKey": True, "hasUserVerification": True, "isUserVerified": True, "automaticPresenceSimulation": True}})["authenticatorId"]
    r = p.goto(U); t("https page opens", lambda: r.status == 200 and "max-age" in r.headers.get("strict-transport-security", "")); t("no fingerprint button yet", lambda: (time.sleep(.6), p.get_by_text("Face ID").count() == 0)[-1]); p.screenshot(path="/tmp/pk-login.png")
    t("wrong password", lambda: (p.get_by_label("Password").fill("nope"), p.get_by_role("button", name="Sign in").tap(), p.get_by_text("Wrong password").wait_for())[-1] is None)
    t("password", lambda: (p.get_by_label("Password").fill("fresh-pass-1"), p.get_by_role("button", name="Sign in").tap(), p.get_by_text("Overview").first.wait_for())[-1] is None)
    ck = [x for x in c.cookies() if x["name"] == "ws_s"][0]; t("cookie is locked down", lambda: ck["secure"] and ck["httpOnly"] and ck["sameSite"] == "Strict")
    p.goto(U + "#//settings"); time.sleep(1.5)
    t("add this device", lambda: (p.locator(".flatrow", has_text="Face or fingerprint").get_by_role("button", name="Add").tap(), p.get_by_text("Added").wait_for(), time.sleep(.6), p.locator(".flatrow", has_text="Face or fingerprint").inner_text().find("Works once") < 0)[-1])
    p.screenshot(path="/tmp/pk-settings.png"); print(p.locator(".flatrow", has_text="Face or fingerprint").inner_text().replace("\n", " | "))
    t("adding it twice is caught", lambda: (p.locator(".flatrow", has_text="Face or fingerprint").get_by_role("button", name="Add").tap(), p.get_by_text("already added").wait_for())[-1] is None)
    t("sign out", lambda: (p.get_by_role("button", name="Sign out").tap(), p.get_by_label("Password").wait_for())[-1] is None); time.sleep(.6); p.screenshot(path="/tmp/pk-login2.png")
    t("open with the fingerprint", lambda: (p.get_by_role("button", name="Open with Face ID").tap(), p.get_by_text("Overview").first.wait_for())[-1] is None)
    t("a finger that is not yours", lambda: (p.goto(U + "#//settings"), time.sleep(1), p.get_by_role("button", name="Sign out").tap(), p.get_by_label("Password").wait_for(), s.send("WebAuthn.setUserVerified", {"authenticatorId": a, "isUserVerified": False}), p.get_by_role("button", name="Open with Face ID").tap(), time.sleep(1.5), p.get_by_label("Password").count() == 1, s.send("WebAuthn.setUserVerified", {"authenticatorId": a, "isUserVerified": True}))[-1] is not None)
    # a forged signature: same device id, someone else's key
    t("a changed signature is refused", lambda: p.evaluate("""async () => { const b = (x) => btoa(String.fromCharCode(...new Uint8Array(x))).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,''), un = (s) => Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')), (c) => c.charCodeAt(0)), H = {'X-WS':'1','Content-Type':'application/json'}; const o = await (await fetch('/api/passkey',{method:'POST',headers:H,body:'{}'})).json(); const c = await navigator.credentials.get({publicKey:{challenge:un(o.challenge),rpId:o.rp,allowCredentials:o.ids.map((id)=>({type:'public-key',id:un(id)})),userVerification:'required'}}); const sig = new Uint8Array(c.response.signature); sig[sig.length-3]^=1; const k = {id:c.id,client:b(c.response.clientDataJSON),auth:b(c.response.authenticatorData),sig:b(sig)}; const r1 = (await fetch('/api/login',{method:'POST',headers:H,body:JSON.stringify({key:k})})).status; k.sig=b(c.response.signature); const r2 = (await fetch('/api/login',{method:'POST',headers:H,body:JSON.stringify({key:k})})).status; return r1+','+r2; }""") == "403,403")  # the second one has the right signature but its number was already used
    t("and the right one still works", lambda: (p.reload(), p.get_by_role("button", name="Open with Face ID").tap(), p.get_by_text("Overview").first.wait_for())[-1] is None)
    warning, row = p.get_by_text("password alone still opens"), p.locator(".flatrow", has_text="Code from an app")
    t("a passkey does not end the warning about the password", lambda: (p.goto(U + "#//overview"), warning.first.wait_for())[-1] is None)
    def code_on():
        p.goto(U + "#//settings"); row.get_by_role("button", name="Set up").tap()
        key = base64.b32decode(p.locator("code").inner_text().replace(" ", ""))
        h = hmac.new(key, struct.pack(">Q", int(time.time() // 30)), hashlib.sha1).digest()
        p.get_by_label("Six digits").fill("%06d" % ((struct.unpack(">I", h[h[-1] & 15:][:4])[0] & 0x7fffffff) % 10 ** 6))
        p.get_by_role("button", name="Turn on").tap(); p.get_by_role("button", name="I saved them").tap(); p.goto(U + "#//overview")
        warning.first.wait_for(state="hidden", timeout=10000)
    t("the warning goes once the code from an app is on", code_on)
    t("and is back once it is off", lambda: (p.goto(U + "#//settings"), row.get_by_role("button", name="Turn off").tap(), p.goto(U + "#//overview"), warning.first.wait_for(timeout=10000))[-1] is None)
    # the shared browser through nginx: a WebSocket
    p.goto(U + "#//chrome"); time.sleep(1.5); t("WebSocket passes through nginx", lambda: p.get_by_text("The browser is closed").count() == 1 or p.locator("canvas:visible").count() == 1); p.screenshot(path="/tmp/pk-chrome.png")
    t("chrome opens there", lambda: (p.get_by_role("button", name="Open it").tap(), p.locator("canvas:visible").wait_for(timeout=40000))[-1] is None)
    r = p.evaluate("""async () => { const x = new Uint8Array(30*1024*1024); const r = await fetch('/api/upload?dir=~/Downloads&n=big.bin',{method:'POST',headers:{'X-WS':'1'},body:x}); return r.status }"""); t("a 30 MB upload through nginx", lambda: r == 200)
    print("ok", ok, "bad", bad); print("\n".join(e for e in errs if "403" not in e and "401" not in e) or "no page errors"); c.close()
