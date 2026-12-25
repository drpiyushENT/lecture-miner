"""Real Safari, driven through Apple's safaridriver: reads the page, presses its buttons and keeps pictures."""
import os, subprocess, sys, time
from selenium import webdriver
from selenium.webdriver.common.by import By
out, when = os.environ["OUT"], sys.argv[1]
def desk(n): subprocess.run(["screencapture", "-x", f"{out}/safari-{when}-{n}-desktop.png"])
d = webdriver.Safari(); d.set_window_size(1000, 640); bad = 0
def look(n, *need):
    global bad
    time.sleep(3); t = d.find_element(By.TAG_NAME, "body").text; d.save_screenshot(f"{out}/safari-{when}-{n}.png"); desk(n)
    for w in need: ok = w in t; bad += not ok; print("PASS " if ok else "FAIL ", f"Safari {d.capabilities['browserVersion']} shows on {n}: {w}", flush=True)
try:
    d.get("https://example.com/"); look("control", "Example Domain")  # an ordinary page: if this one is not drawn on the desktop either, the test Mac's screen is the cause
    d.get("http://127.0.0.1:8765/")
    if when == "setup":
        look("setup", "Turn lectures into slides, notes and a transcript", "Second listener", "Install and continue")
        b = d.find_elements(By.CSS_SELECTOR, ".pick input"); print("ticked:", [x.is_selected() for x in b], "size:", [x.size for x in b])
    else:
        look("library", "Before sinus surgery"); d.find_element(By.XPATH, "//*[contains(text(),'Before sinus surgery')]").click(); look("lecture", "Key points", "Download")
        v = d.execute_async_script("const f=arguments[0],v=document.querySelector('video');v.muted=true;v.currentTime=30;v.play().then(()=>setTimeout(()=>f([v.currentTime,v.videoWidth,v.error&&v.error.code]),2500),e=>f(String(e)))"); print("video:", v); ok = isinstance(v, list) and v[0] > 30.5 and v[1] > 0; bad += not ok; print("PASS " if ok else "FAIL ", "Safari plays the lecture video"); look("playing")
        [x for x in d.find_elements(By.TAG_NAME, "button") if x.text == "Download"][0].click(); time.sleep(12); f = [x for x in os.listdir(os.path.expanduser("~/Downloads")) if x.startswith("Before sinus")]; print("Downloads folder:", f); look("downloaded")
        ok = any(x.endswith(".pdf") for x in f); bad += not ok; print("PASS " if ok else "FAIL ", "Safari saved the PDF")
finally: d.quit()
sys.exit(bool(bad))
