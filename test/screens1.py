import sys; sys.path.insert(0, "/home/claude/ws/test/rig"); import guard
import time, sys, json, subprocess
from playwright.sync_api import sync_playwright
U = "http://127.0.0.1:8787/"; ok = bad = 0; dev = lambda cmd: subprocess.run(["/home/claude/ws/test/rig/as-dev.sh", "bash", "-lc", cmd], capture_output=True, text=True).stdout
def t(name, f):
    global ok, bad
    try:
        r = f(); assert r is not False, "false"; ok += 1
    except Exception as e: bad += 1; print("FAIL", name, str(e).split("\n")[0][:260]); p.screenshot(path="/tmp/wg-%d.png" % bad)
with sync_playwright() as pw:
    b = pw.chromium.launch(); errs = set()
    for w, h, lang, theme in ((390, 844, "en", "light"), (390, 844, "ar", "dark"), (1440, 900, "en", "dark"), (1440, 900, "ar", "light")):
        phone = w < 700; c = b.new_context(viewport={"width": w, "height": h}, has_touch=phone, is_mobile=phone, storage_state="/tmp/ws-state.json", color_scheme=theme); p = c.new_page(); p.set_default_timeout(7000)
        p.on("pageerror", lambda e: errs.add((e.stack or str(e))[:400])); p.on("console", lambda m: m.type in ("error", "warning") and errs.add(m.text[:400])); p.add_init_script("localStorage.setItem('ws.lang','%s')" % lang)
        for x in ["#/", "#//projects", "#//tasks", "#//monitor", "#//settings", "#//store", "#//servers", "#/shop", "#/shop/claude", "#/shop/git", "#/shop/ci", "#/shop/memory", "#/shop/info", "#/shop/files", "#/shop/term", "#/shop/tasks", "#/shop/code"]:
            p.goto(U + x); time.sleep(1.1 if "store" not in x else 2)
            r = p.evaluate("""() => { const w = innerWidth, out = []; for (const e of document.querySelectorAll('body *')) { if (e.closest('.barmain,.keys,.links,.term,.cm-editor,.pick,pre,.cmd,.files,.steps,.away,svg')) continue; const b = e.getBoundingClientRect(); if (b.width && b.height && (b.right > w + 1 || b.left < -1)) out.push(e.tagName + '.' + e.className); } return [out.slice(0, 3), document.querySelectorAll('.problem').length, document.querySelectorAll('.wait').length]; }""")
            t("%d %s %s" % (w, lang, x), lambda: (not r[0] and not r[1]) or (_ for _ in ()).throw(AssertionError(str(r))))
            p.screenshot(path="/tmp/real/%d-%s-%s.png" % (w, lang, x.replace("#/", "").replace("/", "_") or "home"))
        c.close()
    # ---- the editor against real files, on a phone
    c = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, storage_state="/tmp/ws-state.json"); p = c.new_page(); p.set_default_timeout(7000); p.on("pageerror", lambda e: errs.add((e.stack or str(e))[:400])); p.on("console", lambda m: m.type in ("error", "warning") and errs.add(m.text[:400]))
    p.goto(U + "#/shop/files"); time.sleep(1.2)
    t("open a file", lambda: (p.locator(".flist").get_by_text("src", exact=True).tap(), time.sleep(.6), p.locator(".flist").get_by_text("total.js").tap(), p.locator(".cm-content").wait_for(), "exports.total" in p.locator(".cm-content").inner_text())[-1])
    t("editor is styled", lambda: p.evaluate("getComputedStyle(document.querySelector('.cm-scroller')).display") == "flex" and p.evaluate("getComputedStyle(document.querySelector('.cm-gutters')).position") != "static" or p.evaluate("getComputedStyle(document.querySelector('.cm-scroller')).lineHeight") != "normal")
    p.screenshot(path="/tmp/real/editor.png")
    t("type and save", lambda: (p.locator(".cm-content").tap(), p.keyboard.press("Control+End"), p.keyboard.type("// saved from a phone"), p.get_by_role("button", name="Save").tap(), p.get_by_text("Saved").wait_for(), "saved from a phone" in dev("cat ~/projects/shop/src/total.js"))[-1])
    t("Claude changes it meanwhile", lambda: (dev("echo '// by claude' >> ~/projects/shop/src/total.js"), time.sleep(4), "by claude" in p.locator(".cm-content").inner_text())[-1])
    t("both change it", lambda: (p.locator(".cm-content").tap(), p.keyboard.type(" mine"), dev("echo '// again' >> ~/projects/shop/src/total.js"), p.locator(".clash").wait_for(timeout=8000), p.screenshot(path="/tmp/real/clash.png"), p.get_by_role("button", name="Compare").tap(), p.locator(".cmp .cm-mergeView, .cmp .cm-editor").first.wait_for(), time.sleep(.4), p.screenshot(path="/tmp/real/compare.png"), p.locator(".sheet header .ibtn").tap(), p.get_by_role("button", name="Take theirs").tap(), time.sleep(.8), "again" in p.locator(".cm-content").inner_text())[-1])
    dev("cd ~/projects/shop && git checkout src/total.js")
    print("ok", ok, "bad", bad); print("\n".join(sorted(errs)) or "no page errors"); b.close()
