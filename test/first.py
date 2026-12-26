# The very first run, from the packed file: old Python, old tmux, no UTF-8 on the server. Then the same things a person does, from a phone.
import sys; sys.path.insert(0, "/home/claude/ws/test/rig"); import guard
import pexpect, subprocess, sys, time, os
from playwright.sync_api import sync_playwright
PY, TM = (sys.argv + ["/opt/py38/bin/python3.8", "/opt/tmux-3.0a/bin/tmux"])[1:3]
subprocess.run(["bash", "/home/claude/ws/test/rig/fresh-reset.sh", TM]); subprocess.run("cp /home/claude/ws/test/rig/claude /home/fresh/bin/claude; chown fresh /home/fresh/bin/claude; install -o fresh -g fresh -m 644 /home/claude/ws/dist/ws.py /home/fresh/ws.py; rm -f /home/fresh/.local/bin/ws; ln -sfn %s /home/fresh/bin/python3" % PY, shell=True)
ok = bad = 0
def t(name, f):
    global ok, bad
    try:
        r = f(); assert r is not False, "false"; ok += 1; print("ok  ", name)
    except Exception as e:
        bad += 1; print("FAIL", name, str(e).split("\n")[0][:260])
        try: p.screenshot(path="/tmp/first-%d.png" % bad)
        except Exception: pass
c = pexpect.spawn("/home/claude/ws/test/rig/fresh.sh", ["python3", "/home/fresh/ws.py", "setup"], timeout=90, encoding="utf-8", dimensions=(60, 150)); c.logfile_read = open("/tmp/first.log", "w"); n = 0
while True:
    i = c.expect([r"Choose a password.*: ", r"Again: ", r"apt now\? \[Y/n\] ", r"installer now\? \[Y/n\] ", r"every 5 minutes\? \[Y/n\] ", r"Address: ", pexpect.EOF, pexpect.TIMEOUT])
    if i in (0, 1): n += 1; c.sendline("short" if n < 3 else "fresh-pass-1")
    elif i in (2, 3): c.sendline("n")
    elif i == 4: c.sendline("y")
    elif i == 5: c.sendline("no")
    else: break
print(open("/tmp/first.log").read()[-2600:])
sh = lambda x: subprocess.run(["/home/claude/ws/test/rig/fresh.sh", "bash", "-lc", x], capture_output=True, text=True).stdout
print("python", sh("python3 --version").strip(), "|", sh("tmux -V").strip(), "| cron:", subprocess.run("crontab -u fresh -l | grep -c ws", shell=True, capture_output=True, text=True).stdout.strip())
with sync_playwright() as pw:
    b = pw.chromium.launch(); x = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True, is_mobile=True, locale="ar", timezone_id="Asia/Gaza"); p = x.new_page(); errs = set(); p.set_default_timeout(9000); S = 0
    p.on("pageerror", lambda e: errs.add((e.stack or str(e))[:400])); p.on("console", lambda m: m.type in ("error", "warning") and "403" not in m.text and errs.add(m.text[:300])); U = "http://127.0.0.1:8791/"
    def snap(n): p.screenshot(path="/tmp/first/%s.png" % n)
    os.makedirs("/tmp/first", exist_ok=True)
    def go(h, w=1.0): p.goto(U + h); time.sleep(w)
    def see(x): p.get_by_text(x).first.wait_for(state="visible"); return True
    go(""); snap("01-login")
    t("wrong password", lambda: (p.locator("input[type=password]").fill("nope-nope"), p.keyboard.press("Enter"), time.sleep(1.2), snap("02-wrong"), p.locator("[role=alert], .err, .problem, form p").first.is_visible())[-1])
    t("sign in", lambda: (p.locator("input[type=password]").fill("fresh-pass-1"), p.keyboard.press("Enter"), p.locator("nav").first.wait_for(), time.sleep(2.5), snap("03-first"))[-1] is None)
    B = lambda n, **k: p.get_by_role("button", name=n, **k)
    t("switch to Arabic", lambda: (p.get_by_label("Look and language").first.tap(), p.get_by_role("radio", name="العربية").tap(), time.sleep(.7), p.locator("[aria-label='سكّر']").first.tap(), time.sleep(.3), snap("04-arabic"), p.evaluate("document.documentElement.dir") == "rtl")[-1])
    t("name from GitHub", lambda: (p.locator("text=حط اسمك وإيميلك").first.wait_for(), p.locator("li:has-text('حط اسمك وإيميلك') button, div:has-text('حط اسمك وإيميلك') > button").first.tap(), time.sleep(2.5), "@" in sh("git config --global user.email"))[-1])
    t("a new empty project", lambda: (B("مشروع جديد").first.tap(), time.sleep(.4), p.get_by_role("radio", name="فاضي").tap(), p.locator(".sheet input[placeholder='shop-api']").fill("py38-bot"), p.locator(".sheet input[placeholder='اختياري']").first.fill("بوت عمر"), snap("05-new"), B("افتح المشروع").tap(), p.wait_for_url("**/py38-bot/claude", timeout=20000))[-1] is None)
    t("trust the folder", lambda: (p.locator(".ask").first.wait_for(timeout=30000), time.sleep(.4), snap("06-trust"), p.locator(".ask button", has_text="نعم").first.tap(), p.locator(".ask").wait_for(state="detached", timeout=20000), time.sleep(1.5), snap("07-hello"))[-1] is None)
    say = lambda m: (p.locator(".composer textarea").fill(m), p.locator(".composer .send").tap())
    t("an answer with a table", lambda: (say("مرحبا، اعطيني table"), p.locator(".md table, table").first.wait_for(timeout=25000), time.sleep(.8), snap("08-answer"), p.get_by_text("مرحبا، اعطيني table", exact=True).count() == 1)[-1])
    t("a photo", lambda: (p.locator(".composer input[type=file]").first.set_input_files("/home/claude/cc/proj/shot.png"), time.sleep(1.5), say("شوف هالصورة"), p.locator(".chat img, .me img, .bubble img").first.wait_for(timeout=15000), time.sleep(1.2), snap("09-photo"), p.evaluate("[...document.querySelectorAll('img')].some(i=>i.naturalWidth===60)"))[-1])
    t("a server question", lambda: (time.sleep(3), say("runcmd هلأ"), p.locator(".ask").first.wait_for(timeout=25000), time.sleep(.4), snap("10-ssh"), p.locator(".ask button", has_text="لا").first.tap(), p.locator(".ask").wait_for(state="detached", timeout=15000))[-1] is None)
    def term():
        go("#/py38-bot/term", 2.6); snap("11-term"); w = p.evaluate("(e=>e.scrollWidth-e.clientWidth)(document.querySelector('.term'))"); assert w <= 1, "too wide: %s" % w
        p.locator(".barmain button, .wins button", has_text="Shell").or_(p.locator(".barmain button", has_text="shell")).first.tap(); time.sleep(1.5); p.locator(".line input").fill("echo سلام > hi.txt && ls -la && git status --short"); p.locator(".line .send").tap(); time.sleep(1.8); snap("12-shell"); return "hi.txt" in p.locator(".term").inner_text()
    t("terminal", term)
    t("git: commit", lambda: (go("#/py38-bot/git", 1.6), snap("13-git"), p.locator(".changes li").count() == 1 or (_ for _ in ()).throw(AssertionError(p.locator(".changes").inner_text())), p.locator(".pad input[type=text], .pad textarea, .commit input, .commit textarea").first.fill("أول ملف"), B("Commit", exact=True).or_(B("احفظ", exact=True)).first.tap(), time.sleep(3), snap("14-commit"), "أول ملف" in sh("git -C ~/projects/py38-bot log -1 --format=%s"))[-1])
    t("write a file in the editor", lambda: (go("#/py38-bot/files", 1.4), p.locator(".flist").get_by_text("hi.txt").tap(), p.locator(".cm-content").wait_for(), p.locator(".cm-content").tap(), p.keyboard.type("من الهاتف "), time.sleep(.2), B("احفظ").first.tap(), time.sleep(1.5), snap("15-code"), "من الهاتف" in open("/home/fresh/projects/py38-bot/hi.txt").read())[-1])
    t("a task", lambda: (go("#/py38-bot/tasks", 1.2), p.locator("form input:visible").first.fill("جرّب الهاتف"), p.keyboard.press("Enter"), time.sleep(1.2), snap("16-tasks"), p.get_by_text("جرّب الهاتف").first.is_visible())[-1])
    t("servers, store, monitor, settings", lambda: [(go("#//" + a, 2.2), snap("17-" + a), p.locator(".problem").count() == 0 or (_ for _ in ()).throw(AssertionError(a + p.locator(".problem").first.inner_text()))) for a in ("servers", "store", "monitor", "settings")] and True)
    t("home", lambda: (go("#/", 2), snap("18-home"), p.get_by_text("بوت عمر").first.is_visible())[-1])
    t("panel restarts and the session stays", lambda: (sh("ws web restart"), time.sleep(1), go("#/py38-bot/claude", 2.5), snap("19-after"), p.locator(".composer textarea").is_visible())[-1])
    t("the server restarts: everything comes back by itself", lambda: (sh("tmux kill-server; sleep 1; ws up"), time.sleep(9), go("#/py38-bot/claude", 3), snap("20-reboot"), "table" in p.locator("#app, body").first.inner_text() and "py38" in sh("tmux ls"))[-1])
    print("ok", ok, "bad", bad); print("\n".join(errs) or "no page errors"); x.storage_state(path="/tmp/first-state.json"); b.close()
