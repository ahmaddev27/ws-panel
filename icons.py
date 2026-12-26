# The app's icon: the workspace itself, a side, a page and the one thing that needs you.
from playwright.sync_api import sync_playwright
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180" width="%d" height="%d"><rect width="180" height="180" fill="#17181b"/><rect x="43" y="47" width="37" height="86" rx="10" fill="#f1f2f4"/><rect x="90" y="47" width="47" height="51" rx="10" fill="#f1f2f4"/><rect x="90" y="108" width="47" height="25" rx="9" fill="#ffbe5c"/></svg>'
with sync_playwright() as pw:
    b = pw.chromium.launch(); p = b.new_page()
    for n in (180, 512):
        p.set_viewport_size({"width": n, "height": n}); p.set_content('<body style="margin:0">' + SVG % (n, n)); p.screenshot(path="src/ui/icon-%d.png" % n)
    b.close()
