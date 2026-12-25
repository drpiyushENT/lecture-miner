"""The page itself in WebKit, the engine of Safari: opens the finished lecture, plays it and presses Download."""
import os, sys
from playwright.sync_api import sync_playwright
out = os.environ["OUT"]; errs = []
with sync_playwright() as p:
    b = p.webkit.launch(); c = b.new_context(viewport={"width": 1280, "height": 860}, accept_downloads=True); g = c.new_page()
    g.on("pageerror", lambda e: errs.append(str(e))); g.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    g.goto("http://127.0.0.1:8765/"); g.wait_for_timeout(2500); g.screenshot(path=out + "/webkit-library.png")
    g.get_by_text("Before sinus surgery", exact=False).first.click(); g.wait_for_timeout(2500); g.screenshot(path=out + "/webkit-lecture.png")
    with g.expect_download(timeout=90000) as d: g.get_by_role("button", name="Download").first.click()
    f = out + "/from-the-button.pdf"; d.value.save_as(f); print("button gave", d.value.suggested_filename, os.path.getsize(f)); assert open(f, "rb").read(5) == b"%PDF-"
    g.get_by_role("button", name="Settings").first.click(); g.wait_for_timeout(2500); g.screenshot(path=out + "/webkit-settings.png", full_page=True)
    t = g.locator("body").inner_text(); assert "Windows" not in t and "Galaxy" not in t, "Windows wording is showing on a Mac"
    b.close()
print("page errors:", errs); sys.exit(bool(errs))
