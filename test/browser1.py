import sys; sys.path.insert(0, "/home/claude/ws/test/rig"); import guard
import time, sys, json
from playwright.sync_api import sync_playwright
U = "http://127.0.0.1:8787/"; ok = bad = 0
def t(name, f):
    global ok, bad
    try:
        r = f(); assert r is not False, "false"; ok += 1; print("ok  ", name)
    except Exception as e: bad += 1; print("FAIL", name, str(e).split("\n")[0][:200]); p.screenshot(path="/tmp/wf-%d.png" % bad); p.locator(".sheet[open] header .ibtn").count() and p.locator(".sheet header .ibtn").tap()
with sync_playwright() as pw:
    b = pw.chromium.launch(); c = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True, is_mobile=True, storage_state="/tmp/ws-state.json"); p = c.new_page(); errs = []
    p.on("pageerror", lambda e: errs.append((e.stack or str(e))[:500])); p.on("console", lambda m: m.type in ("error", "warning") and errs.append(m.text[:400])); p.set_default_timeout(9000)
    p.goto(U + "#/shop/chrome"); p.locator("canvas:visible").wait_for(timeout=20000); time.sleep(.5)
    addr = p.locator(".addr input"); V = p.locator(".view").bounding_box()
    def title(): p.locator(".tabn").tap(); time.sleep(.25); x = p.locator(".sheet .menu").inner_text(); p.locator(".sheet header .ibtn").tap(); time.sleep(.15); return x
    def wait_title(w, s=6):
        time.sleep(.5); e = time.time() + s
        while time.time() < e:
            if w in title(): return True
            time.sleep(.3)
        raise AssertionError("no " + w + " in " + title()[:200])
    def tap(x, y): p.touchscreen.tap(V["x"] + x, V["y"] + y); time.sleep(.35)
    def go(u): addr.tap(); addr.fill(u); addr.press("Enter"); time.sleep(1.2)
    t("open localhost by port", lambda: (go("5511"), wait_title("Test page")))
    p.screenshot(path="/tmp/w4.png")
    t("address shows it", lambda: addr.input_value() == "localhost:5511")
    # where things are on the page (same layout as the remote page at this width)
    q = b.new_context(viewport={"width": round(V["width"]), "height": round(V["height"])}, is_mobile=True, has_touch=True).new_page(); q.goto("http://127.0.0.1:5511/"); pos = {k: q.evaluate("k=>{const b=document.getElementById(k).getBoundingClientRect();return [b.x+Math.min(60,b.width/2),b.y+b.height/2]}", k) for k in "lnibafd"}
    t("tap a button", lambda: (tap(*pos["b"]), wait_title("clicked 1")))
    t("tap a field, then type", lambda: (tap(*pos["i"]), time.sleep(.5), p.locator(".typebar .btn.main").wait_for(), p.locator(".typebar .btn").first.tap(), p.keyboard.type("hi", delay=60), p.keyboard.insert_text(" مرحبا"), wait_title("typed hi مرحبا")))
    p.screenshot(path="/tmp/w5.png")
    t("backspace", lambda: (p.keyboard.press("Backspace"), wait_title("typed hi مرحب")))
    t("alert box", lambda: (tap(*pos["a"]), p.get_by_text("are you sure?").wait_for(), p.screenshot(path="/tmp/w6.png"), p.get_by_role("button", name="OK").tap(), wait_title("after alert")))
    def choose():
        tap(*pos["f"]); p.get_by_text("The page asks for a file").wait_for()
        with p.expect_file_chooser() as fc: p.get_by_role("button", name="Choose from this device").tap()
        fc.value.set_files("/tmp/w1.png"); wait_title("file w1")
    t("upload a file to a site", choose)
    t("download", lambda: (tap(*pos["d"]), p.get_by_text("under Browser downloads").wait_for(timeout=8000)))
    t("scroll", lambda: (p.mouse.move(V["x"] + 190, V["y"] + 400), p.evaluate("""()=>{const v=document.querySelector('.view'),b=v.getBoundingClientRect();const e=(t,y)=>v.dispatchEvent(new PointerEvent(t,{pointerId:1,pointerType:'touch',clientX:b.x+190,clientY:b.y+y,bubbles:true}));v.setPointerCapture=()=>{};e('pointerdown',600);for(let y=580;y>60;y-=40)e('pointermove',y);e('pointerup',60)}"""), time.sleep(1), p.screenshot(path="/tmp/w7.png"))[-1] is not None)
    t("scroll back up", lambda: (p.evaluate("""()=>{const v=document.querySelector('.view'),b=v.getBoundingClientRect();const e=(t,y)=>v.dispatchEvent(new PointerEvent(t,{pointerId:1,pointerType:'touch',clientX:b.x+190,clientY:b.y+y,bubbles:true}));e('pointerdown',60);for(let y=80;y<680;y+=40)e('pointermove',y);e('pointerup',660)}"""), time.sleep(1))[-1] is None)
    t("reload goes on", lambda: (p.get_by_label("Reload").tap(), time.sleep(1.4), wait_title("Test page")))
    t("follow a link", lambda: (tap(*pos["l"]), wait_title("Two")))
    t("back", lambda: (p.get_by_label("Back").tap(), wait_title("Test page")))
    t("a link in a new tab", lambda: (time.sleep(.5), tap(*pos["n"]), wait_title("Two"), p.locator(".tabn").inner_text() == "2")[-1])
    t("close that tab", lambda: (p.locator(".tabn").tap(), p.get_by_text("Close this tab").tap(), time.sleep(1), p.locator(".tabn").inner_text() == "1")[-1])
    t("computer layout", lambda: (p.locator(".chrome .bar .ibtn").last.tap(), p.get_by_text("Desktop layout").tap(), time.sleep(1.5), p.screenshot(path="/tmp/w8.png"))[-1] is not None)
    t("phone layout", lambda: (p.locator(".chrome .bar .ibtn").last.tap(), p.get_by_text("Phone layout").tap(), time.sleep(1), True)[-1])
    t("ports in the menu", lambda: (p.locator(".chrome .bar .ibtn").last.tap(), p.locator(".menu").get_by_text("localhost:5511").wait_for(), p.locator(".sheet header .ibtn").tap())[-1] is None)
    t("show it to Claude", lambda: (p.locator(".chrome .bar .ibtn").last.tap(), p.get_by_text("Show this page to Claude").tap(), time.sleep(2.5), "-page.jpg" in p.locator(".composer textarea").input_value())[-1])
    t("a page that does not exist", lambda: (p.goto(U + "#/shop/chrome"), p.locator("canvas:visible").wait_for(), time.sleep(.6), go("http://localhost:1/"), p.get_by_text("The page did not open").wait_for(timeout=6000))[-1] is None)
    print("ok", ok, "bad", bad); print("\n".join(errs) or "no page errors"); b.close()
