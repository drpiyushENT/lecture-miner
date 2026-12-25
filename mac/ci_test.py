"""Drives the installed Mac app the way a person would, then checks what it made. Runs on GitHub's Macs; needs the app already open."""
import json, os, re, subprocess, sys, time, urllib.parse, urllib.request
U = "http://127.0.0.1:8765/api/"; out = os.environ["OUT"]; op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def call(p, b=None, raw=False, method=None, data=None):
    r = urllib.request.Request(U + p, data if data is not None else json.dumps(b).encode() if b is not None else None, {"X-Lecture-Miner": "1"}, method=method)
    try:
        with op.open(r, timeout=600) as x: z = x.read()
    except urllib.error.HTTPError as e: raise SystemExit(f"{p}: {e.code} {e.read()[:400]}")
    return z if raw else json.loads(z)
def need(ok, what): print(("PASS  " if ok else "FAIL  ") + what, flush=True); bad.append(what) if not ok else None
bad = []; t0 = time.time()
s = call("state"); need(s["mac"] and s["welcome"], f"app answers, version {s['version']}, first-run setup is offered")
print("devices", call("setup")["devices"])
call("install", {"keys": ["small", "parakeet"]})
while (d := call("state")["download"]).get("state") == "running" and time.time() - t0 < 1500: time.sleep(3)
need(d.get("state") == "done", f"speech engines downloaded ({time.time() - t0:.0f} s) {d}")
call("welcomed", {}); call("aiset", {"engine": "rules", "auto": False})
v = "app/demo/Before sinus surgery - four checks (demo).mp4"; t1 = time.time()
r = call("upload?name=" + urllib.parse.quote(os.path.basename(v)), method="PUT", data=open(v, "rb").read()); print("added", r)
last = ""; awake = False
while time.time() - t1 < 1500:
    x = call("state"); it = x["items"][0]
    if x["stage"] and x["stage"] != last: last = x["stage"]; print(f"  {time.time() - t1:5.0f} s  {last}", flush=True)
    awake = awake or subprocess.run(["pgrep", "-x", "caffeinate"], capture_output=True).returncode == 0
    if it["status"] in ("done", "error", "stopped"): break
    time.sleep(1)
need(it["status"] == "done", f"demo lecture ({it['dur']:.0f} s) finished in {time.time() - t1:.0f} s on {it['device']}: {it['msg']}")
need(awake, "the Mac was kept awake while working")
need(subprocess.run(["pgrep", "-x", "caffeinate"], capture_output=True).returncode != 0, "and may sleep again afterwards")
i = call("item?id=" + it["id"]); text = " ".join(z["text"] for z in i["segs"]); print("\nTRANSCRIPT\n" + text + "\n")
for w in ("optic nerve", "ethmoid", "sphenoid sinus", "4 to 7", "olfactory fossa"): need(re.search(w, text, re.I), "transcript has: " + w)
sl = [z for z in i["visuals"] if z["kind"] == "slide"]; need(len(sl) >= 3, f"{len(sl)} slides found"); print([z["title"] for z in sl])
need(sum(len(z["text"]) for z in sl) > 80, "slide text was read"); need("Parakeet" in (i["checked"] or ""), f"second listener ran, agreement {i['agree']}%"); need(i["lec"], "structured notes written")
for f in ("pdf", "html", "zip", "md"):
    if f"{f}" == "md": b = call(f"export?id={it['id']}&fmt=srt", raw=True); f = "srt"
    else: b = call(f"download?id={it['id']}&parts=slides,notes,transcript&fmt={f}", raw=True)
    open(os.path.join(out, "demo." + f), "wb").write(b); need(len(b) > 500, f"{f} export, {len(b)} bytes")
pdf = open(os.path.join(out, "demo.pdf"), "rb").read(); need(pdf[:5] == b"%PDF-" and b"Arial" in pdf, "PDF is valid and uses the Mac's Arial")
c = call("clip", {"id": it["id"], "start": 5, "end": 12, "subs": True}); need(os.path.getsize(c["path"]) > 10000, "clip with burned-in subtitles")
need(call("search?q=" + urllib.parse.quote("optic nerve")), "library search")
r = op.open(urllib.request.Request(U + "media?id=" + it["id"], headers={"Range": "bytes=0-99"})); need(r.status == 206 and len(r.read()) == 100, "video plays in parts, as Safari requires")
need(call("reveal", {"what": "organised"})["path"], "folder opens in Finder")
print("\n%d problems" % len(bad)); sys.exit(bool(bad))
