"""End-to-end checks against a running server with a scripted speech worker and a scripted local writer."""
import http.client, http.server, json, os, shutil, subprocess, sys, tempfile, threading, time, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
FAKE = '''
import sys, json, os, time
sys.path.insert(0, %r)
a = dict(zip(sys.argv[1::2], sys.argv[2::2])); d = a["--device"]; say = lambda **k: print("driver noise@@" + json.dumps(k), flush=True)
open(os.environ["LM_TRACE"], "a").write(d + " " + a["--start"] + "\\n")
if d == "NPU": say(t="ready", load=1, opts=[]); say(t="win", start=0, end=20, segs=[[0, 9, "Never cut the facial nerve."]], flag="", speed=50); os._exit(139)
if d == "GPU": say(t="error", msg="RuntimeError: no driver"); sys.exit(3)
say(t="ready", load=1, opts=[]); t = float(a["--start"])
while t < 60: time.sleep(float(os.environ.get("LM_SLOW", "0"))); say(t="win", start=t, end=t + 20, segs=[[t, t + 9, "Always identify the stapes at %%d minutes." %% t]], flag="", speed=20); t += 20
say(t="done")
''' % R
class Oll(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def rep(s, o): b = json.dumps(o).encode(); s.send_response(200); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_GET(s): s.rep({"models": [{"name": "nomic-embed-text", "size": 3e8}, {"name": "qwen3-vl:4b-instruct", "size": 3.3e9}, {"name": "huge:70b", "size": 4e10}]})
    def do_POST(s):
        s.rfile.read(int(s.headers["Content-Length"]))
        s.rep({"message": {"content": json.dumps({"posts": [{"text": "Always identify the stapes at 20 minutes.", "src": [1]}, {"text": "Give 40 mg of prednisolone.", "src": [1]}, {"text": "Invented.", "src": [999]}]})}})
class App(unittest.TestCase):
    VS = """import sys,json,os; o=sys.argv[1]; os.makedirs(o,exist_ok=True)
v=[dict(kind='slide',start=0,end=20,at=10,title='Stapes surgery',text='Stapes surgery\\nIdentify the facial nerve',shown=[[0,20]],inset=None,insets=[],file='slide0001.jpg'),dict(kind='surgery',start=20,end=45,at=30,title='',text='',shown=[[20,45]],inset=None,insets=[],file='surgery0001.jpg')]
import cv2,numpy as np
for x in v: im=np.full((90,160,3),90,np.uint8); cv2.imwrite(o+'/'+x['file'],im); cv2.imwrite(o+'/t_'+x['file'],im)
json.dump(v,open(o+'/visuals.json','w')); print('@@'+json.dumps({'t':'ready'})); print('@@'+json.dumps({'t':'done','n':2}))"""
    LS = "import json; [print('@@' + json.dumps(d)) for d in ({'t': 'ready'}, {'t': 'second', 'start': 0, 'end': 20, 'text': 'never cut the facial nerve', 'segs': [[0, 9, 'Never cut the facial nerve.']]}, {'t': 'second', 'start': 20, 'end': 40, 'text': 'always identify the stapes at 30 minutes'}, {'t': 'done'})]"
    @classmethod
    def setUpClass(c):
        c.d = tempfile.mkdtemp(); c.fk = os.path.join(c.d, "fake.py"); open(c.fk, "w").write(FAKE); c.ol = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Oll); threading.Thread(target=c.ol.serve_forever, daemon=True).start()
        os.environ.update(LM_MODEL=c.d, LM_LISTENERS=os.path.join(c.d, 'ears'), LM_TRACE=os.path.join(c.d, "trace"), LM_OLLAMA=f"http://127.0.0.1:{c.ol.server_port}")
        os.makedirs(os.path.join(c.d, 'ears', 'parakeet')); open(os.path.join(c.d, 'ears', 'parakeet', '.complete'), 'w').close()
        import miner.app as A, miner.llm as L; L.URL = os.environ["LM_OLLAMA"]; c.A = A; ff = A.media.ffmpeg()
        c.vid = os.path.join(c.d, "Ear & nose – 1.mp4"); subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=d=60:s=320x240:r=10", "-f", "lavfi", "-i", "sine=d=60", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-shortest", c.vid], check=True)
        c.mute = os.path.join(c.d, "mute.mp4"); subprocess.run([ff, "-y", "-loglevel", "error", "-i", c.vid, "-an", "-c", "copy", c.mute], check=True)
        real = subprocess.Popen; fk = c.fk
        class P(real):
            def __init__(s, a, *x, **k):
                if "miner.worker" in a: a = [sys.executable, fk, *a[3:]]
                elif "miner.listener" in a: a = [sys.executable, "-c", c.LS]
                elif "miner.visuals" in a: a = [sys.executable, "-c", c.VS, a[a.index("--out") + 1]]
                super().__init__(a, *x, **k)
        A.subprocess.Popen = P; c.real = real; A.Miner.devices = lambda s: [["CPU", "x"], ["GPU", "x"], ["NPU", "x"]]
        c.m = A.Miner(os.path.join(c.d, "lib")); c.m.st.set("hints", False); s = A.Server(("127.0.0.1", 0), None); c.port = s.server_port; s.RequestHandlerClass = A.make_handler(c.m, c.port); c.s = s; threading.Thread(target=s.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(c): c.m.stop = True; c.s.shutdown(); c.A.subprocess.Popen = c.real; shutil.rmtree(c.d, ignore_errors=True)
    def r(s, meth, p, b=None, h=None, raw=False):
        k = http.client.HTTPConnection("127.0.0.1", s.port, timeout=60); hd = {"X-Lecture-Miner": "1"} if h is None else h
        k.request(meth, p, b if isinstance(b, (bytes, type(None))) else json.dumps(b), hd); x = k.getresponse(); z = x.read(); return x.status, (z if raw else json.loads(z)), x
    def wait(s, id, st, n=60):
        for _ in range(n * 10):
            i = s.m.st.item(id)
            if i["status"] == st: return i
            time.sleep(.1)
        s.fail(f"{i['status']} {i['msg']}, wanted {st}")
    def test_1_crash_falls_through_and_resumes(s):
        c, j, _ = s.r("POST", "/api/add", {"path": f'"{s.vid}"', "credit": "Dr Test"}); s.assertEqual((c, j["added"]), (200, 1)); id = s.m.st.q("SELECT id FROM item WHERE path=?", s.vid)[0]["id"]; i = s.wait(id, "done")
        s.assertEqual(i["device"], "CPU"); s.assertIn("NPU did not work", i["msg"]); tr = open(os.environ["LM_TRACE"]).read().split("\n")[:3]; s.assertEqual([t.split()[0] for t in tr], ["NPU", "GPU", "CPU"]); s.assertEqual(float(tr[2].split()[1]), 20.0)
        s.assertEqual([x["start"] for x in s.m.st.segs(id)], [0, 20, 40]); type(s).id = id
        c, j, _ = s.r("GET", f"/api/item?id={id}"); s.assertEqual([(f["heard"], f["other"], f["kind"]) for f in j["flags"]], [("20", "30", "number")]); s.assertEqual(i["checked"], "NVIDIA Parakeet"); s.assertTrue(0 < int(i["agree"]) < 100); s.assertIn("General surgery", j["specialties"])
    def test_2_llm_drafts_are_checked(s):
        c, st, _ = s.r("GET", "/api/setup"); s.assertEqual(st["writers"], ["qwen3-vl:4b-instruct"])
        c, d, _ = s.r("POST", "/api/draft", {"id": s.id, "engine": "qwen3-vl:4b-instruct", "n": 3, "limit": 280}); s.assertEqual(c, 200, d); w = {p["text"][4:]: p["warn"] for p in d["posts"]}
        s.assertTrue(any("second listener heard" in x for x in w["Always identify the stapes at 20 minutes."])); s.assertTrue(any("40" in x for x in w["Give 40 mg of prednisolone."])); s.assertTrue(w["Invented."]); s.assertIn("Dr Test", d["posts"][-1]["text"])
    def test_2b_flag_choice(s):
        f = s.m.st.q("SELECT * FROM flag WHERE item=?", s.id)[0]; s.assertEqual(s.r("POST", "/api/flag", {"id": s.id, "flag": f["id"], "use": True})[0], 200); g = s.m.st.segs(s.id)[1]
        s.assertIn("30 minutes", g["text"]); s.assertIn("20 minutes", g["raw"]); s.assertEqual(s.m.st.q("SELECT 1 FROM flag WHERE item=?", s.id), []); s.assertEqual(s.r("POST", "/api/listener", {"key": "medasr"})[0], 400)
        n = [x["text"] for x in s.m.st.segs(s.id)]; s.r("POST", "/api/swap", {"id": s.id}); s.assertEqual(len(s.m.st.segs(s.id)), 1); s.r("POST", "/api/swap", {"id": s.id}); s.assertEqual([x["text"] for x in s.m.st.segs(s.id)], n)
    def test_3_range_clip_export_edit(s):
        c, b, x = s.r("GET", f"/api/media?id={s.id}", h={"Range": "bytes=10-19"}, raw=True); s.assertEqual((c, len(b)), (206, 10)); c, b, x = s.r("GET", f"/api/media?id={s.id}", h={"Range": "bytes=-5"}, raw=True); s.assertEqual(len(b), 5)
        c, j, _ = s.r("POST", "/api/clip", {"id": s.id, "start": 5, "end": 12, "subs": True}); s.assertEqual(c, 200, j); s.assertAlmostEqual(s.A.media.probe(j["path"])["duration"], 7, delta=.3); s.assertEqual(s.r("POST", "/api/clip", {"id": s.id, "start": 9, "end": 5})[0], 400)
        for f in ("txt", "srt", "vtt", "md", "json", "html"): c, b, x = s.r("GET", f"/api/export?id={s.id}&fmt={f}", raw=True); s.assertEqual(c, 200); s.assertIn(b"stapes", b)
        g = s.m.st.segs(s.id)[1]; s.r("POST", "/api/edit", {"id": s.id, "seg": g["id"], "text": "Corrected cholesteatoma line."}); n = s.m.st.segs(s.id)[1]; s.assertEqual(n["raw"], g["raw"]); s.assertTrue(s.m.st.search("cholesteatoma"))
    def test_3b_slides_surgery_anatomy_folder(s):
        c, j, _ = s.r("GET", f"/api/item?id={s.id}"); v = {x["kind"]: x for x in j["visuals"]}; s.assertEqual(v["slide"]["auto"], "Stapes surgery"); s.assertTrue(v["surgery"]["steps"]); a = {x["name"]: {m["src"] for m in x["moments"]} for x in j["anatomy"]}; s.assertEqual(a["facial nerve"], {"slide", "said"}); s.assertIn("surgery", a["stapes"])
        s.assertEqual(s.r("GET", f"/api/visual?id={s.id}&f=t_slide0001.jpg", raw=True)[0], 200); s.assertEqual(s.r("GET", f"/api/visual?id={s.id}&f=../x.jpg")[0], 404); s.assertTrue(any(x["src"] == "slide" for x in s.m.st.search("facial nerve")))
        for f, k in (("pack", b"Anatomy index"), ("pdf", b"%PDF")): c, b, x = s.r("GET", f"/api/export?id={s.id}&fmt={f}", raw=True); s.assertEqual(c, 200); s.assertIn(k, b)
        s.r("POST", "/api/tidy", {"id": s.id})
        for _ in range(200):
            if s.m.job.get("state") != "running": break
            time.sleep(.1)
        s.assertEqual(s.m.job["state"], "done", s.m.job); f = sorted(os.path.relpath(os.path.join(r, x), s.m.job["path"]) for r, _, z in os.walk(s.m.job["path"]) for x in z); s.assertEqual(sum(x.endswith(".jpg") for x in f), 1); s.assertEqual(sum(x.endswith(".mp4") for x in f), 1); s.assertTrue(any("Slides with notes.pdf" in x for x in f))
        n = s.r("GET", f"/api/item?id={s.id}")[1]["visuals"][1]["id"]; s.r("POST", "/api/visual", {"id": s.id, "v": n, "kind": "speaker"}); s.assertEqual([x["kind"] for x in s.m.st.visuals(s.id)], ["slide", "speaker"]); s.r("POST", "/api/visual", {"id": s.id, "v": n, "hide": True}); s.assertEqual(len(s.m.st.visuals(s.id)), 1)
    def test_3c_order_prefers_vocabulary(s):
        s.m.st.set("hints", True); s.assertEqual(s.m.order(), ["GPU", "CPU", "NPU"]); s.m.st.set("hints", False); s.assertEqual(s.m.order()[0], "NPU")
    def test_4_refuses_other_sites(s):
        s.assertEqual(s.r("GET", "/api/state", h={"Host": "evil.com"})[0], 403); s.assertEqual(s.r("POST", "/api/add", {"path": "/"}, h={})[0], 403); s.assertEqual(s.r("GET", "/api/state", h={"Origin": "http://evil.com"})[0], 403)
        for p in ("/api/slide?id=%s&f=../../library.db" % s.id, "/api/clip?id=%s&f=..%%2Fx.mp4" % s.id, "/api/item?id=../x"): s.assertEqual(s.r("GET", p)[0], 404)
    def test_5_upload_and_bad_files(s):
        c, j, _ = s.r("PUT", "/api/upload?name=..%2F..%2Fbad.exe", b"abc"); s.assertEqual(c, 400); c, j, _ = s.r("PUT", "/api/upload?name=..%2Fmute.mp4", open(s.mute, "rb").read()); s.assertEqual(c, 200, j)
        id = s.m.st.q("SELECT id,path FROM item WHERE path LIKE '%mute.mp4'")[0]; s.assertEqual(os.path.dirname(id["path"]), s.m.inbox); s.assertIn("no sound", s.wait(id["id"], "error")["msg"])
        c, j, _ = s.r("PUT", "/api/upload?name=broken.mp4", b"not a video" * 50); i = s.m.st.q("SELECT id FROM item WHERE path LIKE '%broken.mp4'")[0]["id"]; s.assertIn("could not be read", s.wait(i, "error")["msg"])
    def test_6_stop_and_continue(s):
        os.environ["LM_SLOW"] = "1.2"; s.m.st.set("device", "CPU"); s.r("POST", "/api/retry", {"id": s.id, "fresh": True})
        for _ in range(100):
            if s.m.st.item(s.id)["pos"] >= 20 and s.m.cur == s.id: break
            time.sleep(.1)
        s.r("POST", "/api/stop", {"id": s.id}); i = s.wait(s.id, "stopped"); p = i["pos"]; s.assertGreaterEqual(p, 20); os.environ["LM_SLOW"] = "0"; s.r("POST", "/api/retry", {"id": s.id}); s.wait(s.id, "done")
        s.assertEqual(float(open(os.environ["LM_TRACE"]).read().split("\n")[-2].split()[1]), p); s.assertEqual([x["start"] for x in s.m.st.segs(s.id)], [0, 20, 40])
    def test_7_watch_folder(s):
        shutil.copy(s.vid, os.path.join(s.m.inbox, "dropped.mp4"))
        for _ in range(150):
            r = s.m.st.q("SELECT id FROM item WHERE path LIKE '%dropped.mp4'")
            if r: break
            time.sleep(.1)
        s.assertTrue(r); s.wait(r[0]["id"], "done")
class Download(unittest.TestCase):
    def test_resume_and_checksum(s):
        import hashlib; from miner import models as M; big = os.urandom(3_000_000); fs = {"openvino_encoder_model.bin": big, "config.json": b"{}"}; hits = []; bad = {"v": False}
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(s, *a): pass
            def do_GET(s):
                if "/api/" in s.path: b = json.dumps([{"type": "file", "path": k, "size": len(v), **({"lfs": {"oid": ("0" * 64 if bad["v"] else hashlib.sha256(v).hexdigest())}} if k.endswith("bin") else {})} for k, v in fs.items()]).encode(); s.send_response(200)
                else:
                    b = fs[s.path.split("/")[-1]]; g = s.headers.get("Range"); hits.append(g); a = int(g[6:-1]) if g else 0; b = b[a:]; s.send_response(206 if g else 200)
                s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
        v = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=v.serve_forever, daemon=True).start(); old = M.HF; M.HF = f"http://127.0.0.1:{v.server_port}"
        op = M.urllib.request.build_opener(M.urllib.request.ProxyHandler({})); o2 = M.urllib.request.urlopen; M.urllib.request.urlopen = lambda r, timeout=0: op.open(r, timeout=timeout)
        try:
            with tempfile.TemporaryDirectory() as d:
                f = M.folder(d, "small"); os.makedirs(f); open(os.path.join(f, "openvino_encoder_model.bin.part"), "wb").write(big[:1000]); M.download(d, "small"); s.assertTrue(M.ready(d, "small")); s.assertIn("bytes=1000-", hits); s.assertEqual(open(os.path.join(f, "openvino_encoder_model.bin"), "rb").read(), big)
            with tempfile.TemporaryDirectory() as d:
                bad["v"] = True; s.assertRaises(RuntimeError, M.download, d, "small"); s.assertFalse(M.ready(d, "small"))
        finally: M.HF = old; M.urllib.request.urlopen = o2; v.shutdown()
if __name__ == "__main__": unittest.main()
