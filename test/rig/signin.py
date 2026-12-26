# sign in again and keep the session for the screen tests
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(); c=b.new_context(); p=c.new_page(); p.goto("http://127.0.0.1:8787/"); p.locator("input[type=password]").fill("panel-pass-1"); p.keyboard.press("Enter"); p.locator("nav, .side").first.wait_for(timeout=9000); c.storage_state(path="/tmp/ws-state.json"); b.close(); print("signed in")
