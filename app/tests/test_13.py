"""1.3: complete notes with a completeness audit, automatic repair, YouTube comparison, cloud and local writers (scripted servers), notebook, notes, drawing, links."""
import http.client, http.server, json, os, shutil, sys, tempfile, threading, time, unittest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
SEEN = []
GOOD = {"points": [{"slide": 1, "text": "Slice thickness should be 0.625 mm for the temporal bone.", "src": [1]}, {"slide": 1, "text": "Give 40 mg of prednisolone.", "src": [1]}], "qa": [{"q": "What slice thickness is needed?", "a": "0.625 mm.", "src": [1]}]}
FIX = {"fixes": [{"line": 0, "heard": "coclear", "correct": "cochlear", "why": "sound-alike"}, {"line": 0, "heard": "two", "correct": "three", "why": "number"}, {"line": 999, "heard": "x", "correct": "y", "why": ""}]}
class Srv(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def rep(s, o, code=200): b = json.dumps(o).encode(); s.send_response(code); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_GET(s):
        if s.path.startswith("/api/tags"): return s.rep({"models": [{"name": "gemma4:e2b", "size": 7.2e9}, {"name": "qwen3:4b", "size": 3e9}]})
        if "bad" in (s.headers.get("x-api-key") or s.headers.get("Authorization") or s.headers.get("x-goog-api-key") or ""): return s.rep({"error": {"message": "invalid key sk-bad"}}, 401)
        SEEN.append(("GET", s.path, dict(s.headers)))
        s.rep({"data": [{"id": "claude-test", "created": 2}, {"id": "gpt-test", "created": 1}, {"id": "gpt-audio", "created": 3}], "models": [{"name": "models/gemini-test", "supportedGenerationMethods": ["generateContent"]}]})
    def do_POST(s):
        b = json.loads(s.rfile.read(int(s.headers["Content-Length"]))); SEEN.append(("POST", s.path, dict(s.headers), b)); txt = json.dumps(b); import re; m = re.search(r"TRANSCRIPT:\\n(\d+):", txt); out = json.dumps(GOOD if "study notes" in txt else {"fixes": [dict(f, line=int(m[1]) if m and f["line"] == 0 else f["line"]) for f in FIX["fixes"]]})
        if s.path == "/api/chat": return s.rep({"message": {"content": out}})
        if s.path == "/v1/messages": return s.rep({"content": [{"type": "text", "text": "Here you go:\n" + out}]})
        if s.path == "/v1/responses": return s.rep({"output": [{"type": "reasoning"}, {"type": "message", "content": [{"type": "output_text", "text": out}]}]})
        s.rep({"candidates": [{"content": {"parts": [{"text": "thinking", "thought": True}, {"text": out}]}}]})
class V13(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        c.d = tempfile.mkdtemp(); c.sv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Srv); threading.Thread(target=c.sv.serve_forever, daemon=True).start(); u = f"http://127.0.0.1:{c.sv.server_port}"
        os.environ.update(LM_CLOUD_CLAUDE=u, LM_CLOUD_OPENAI=u, LM_CLOUD_GEMINI=u, LM_OLLAMA=u, LM_MODEL=c.d)
        import miner.app as A, miner.llm as L; L.URL = u; c.A = A; A.Miner.devices = lambda s: [["CPU", "x"]]
        c.m = A.Miner(os.path.join(c.d, "lib")); c.m.st.set("paused", True); s = A.Server(("127.0.0.1", 0), None); c.port = s.server_port; s.RequestHandlerClass = A.make_handler(c.m, c.port); c.s = s; threading.Thread(target=s.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(c): c.m.stop = True; c.s.shutdown(); c.sv.shutdown(); shutil.rmtree(c.d, ignore_errors=True)
    def r(s, meth, p, b=None, raw=False):
        k = http.client.HTTPConnection("127.0.0.1", s.port, timeout=60); k.request(meth, p, b if isinstance(b, (bytes, type(None))) else json.dumps(b), {"X-Lecture-Miner": "1"}); x = k.getresponse(); z = x.read(); return x.status, (z if raw else json.loads(z))
    def lecture(s, lines, slides=()):
        """An item with a transcript and slides already in the library."""
        import cv2, numpy as np
        st = s.m.st; id, _ = st.add(os.path.join(s.d, f"lec{time.time_ns()}.mp4")); st.up(id, status="done", dur=lines[-1][1], video=1, found="Temporal bone imaging"); d = os.path.join(st.dir(id), "visuals"); os.makedirs(d, exist_ok=True)
        with st.lock: st.db.executemany("INSERT INTO seg VALUES(?,?,?,?,?,'')", [(id, a, b, t, t) for a, b, t in lines]); st.db.commit()
        for i, (a, b, title, text) in enumerate(slides, 1):
            f = f"slide{i:04d}.jpg"; cv2.imwrite(os.path.join(d, f), np.full((180, 320, 3), 200, np.uint8)); cv2.imwrite(os.path.join(d, "t_" + f), np.full((90, 160, 3), 200, np.uint8))
            st.x("INSERT INTO visual(item,kind,start,end,at,title,text,file,shown,insets) VALUES(?,'slide',?,?,?,?,?,?,?,'[]')", id, a, b, a, title, title + "\n" + text, f, json.dumps([[a, b]]))
        s.m.outline(id); return id
    def job(s, n=200):
        for _ in range(n):
            j = s.m.job
            if j.get("state") != "running": return j
            time.sleep(.05)
        s.fail("job did not finish")
    L = [(0, 8, "Good morning everyone, can you hear me?"), (8, 20, "The slice thickness should be at least 0.625 mm for the temporal bone."), (20, 30, "Never report a cholesteatoma without looking at the scutum."), (30, 40, "What is the Koerner septum? It is a bony plate dividing the mastoid."),
         (40, 52, "On the next slide we see the coclear aqueduct and the stylo mastered foramen."), (52, 64, "Wait two hours after intratympanic gadolinium, then image with FLAIR at 3 tesla.")]
    SL = [(0, 40, "CT protocol", "Slice thickness 0.625 mm\nBone algorithm\nwww.example-academy.org"), (40, 64, "Inner ear", "Cochlear aqueduct\nwww.example-academy.org")]
    def test_1_rules_notes_lose_nothing(s):
        from miner import notes as N
        id = s.lecture(s.L, s.SL); n = s.m.make_notes(id); a = n["audit"]; txt = json.dumps(n["sections"])
        s.assertEqual(a["covered"], a["facts"]); s.assertEqual(a["left"], []); s.assertGreaterEqual(a["facts"], 8)
        s.assertNotIn("can you hear me", txt); s.assertIn("0.625 mm", [x["value"] for x in n["numbers"]]); s.assertIn("3 tesla", [x["value"] for x in n["numbers"]])
        s.assertTrue(any("Koerner" in q["q"] and "bony plate" in q["a"] for q in n["qa"])); s.assertTrue(any("Never report" in p["text"] for p in n["pitfalls"]))
        s.assertFalse(any("_____" in c["q"] for c in n["cards"])); s.assertEqual(len(n["cards"]), len([q for q in n["qa"] if not q["held"]])); b = n["sections"][0]["blocks"][0]; s.assertIn("Bone algorithm", b["slide"]); s.assertNotIn("CT protocol", b["slide"])
        pg = N.page(n, os.path.join(s.m.st.dir(id), "visuals")); s.assertIn("data:image/jpeg", pg); s.assertIn("Koerner", N.md(n)); s.assertEqual(N.cards_tsv(n).count("\n"), len(n["cards"]))
        for k in ("notes", "notesmd", "cards"): s.assertEqual(s.r("GET", f"/api/export?id={id}&fmt={k}", raw=True)[0], 200)
        root, _, _ = s.m.write_folder(id); s.assertTrue(os.path.exists(os.path.join(root, "3 Notes", "Complete notes.html"))); s.assertTrue(os.path.exists(os.path.join(root, "3 Notes", "Self-test cards (Anki).txt")))
    def test_2_ai_writer_is_checked_and_gaps_are_filled(s):
        id = s.lecture(s.L, s.SL); st, x = s.r("POST", "/api/notes", {"id": id, "engine": "local:gemma4:e2b"}); s.assertEqual(st, 200, x); j = s.job(); s.assertEqual(j["state"], "done", j); n = s.m.lecnote(id); a = n["audit"]
        P = [p for sec in n["sections"] for b in sec["blocks"] for p in b["points"]]; inv = next(p for p in P if "prednisolone" in p["text"]); s.assertTrue(any("40" in w for w in inv["warn"]))  # invented dose is flagged
        s.assertGreater(a["kept"], 0); s.assertEqual(a["covered"], a["facts"]); s.assertTrue(any("gadolinium" in p["text"] and p["by"] == "kept" for p in P))  # what the model skipped came back
        s.assertIn("Local AI (gemma4:e2b)", n["engine"]); s.assertEqual(s.r("POST", "/api/notes", {"id": id, "engine": "local:missing"})[0], 400); s.assertEqual(s.r("POST", "/api/notes", {"id": id, "engine": "claude:claude-test"})[0], 400)  # no key yet
    def test_3_repair_logs_and_undoes(s):
        id = s.lecture(s.L, s.SL); n = s.m.repair(id); t = " ".join(x["text"] for x in s.m.st.segs(id)); s.assertGreaterEqual(n, 2); s.assertIn("stylomastoid foramen", t); s.assertIn("cochlear aqueduct", t); s.assertIn("two hours", t); s.assertIn("0.625", t)
        it = s.r("GET", "/api/item?id=" + id)[1]; c = next(c for c in it["changes"] if c["after"].lower() == "cochlear"); s.assertEqual(c["by"], "Lecture Miner"); s.assertEqual(c["why"], "on the slides")
        s.r("POST", "/api/undo", {"id": id, "c": c["id"]}); s.assertIn("coclear", " ".join(x["text"] for x in s.m.st.segs(id)))
    def test_4_youtube_comparison(s):
        ear = [(i * 10, i * 10 + 9, t) for i, t in enumerate(["We start with the middle ear and the mastoid today in this lecture.", "This is a large cholesterol eroding the scutum and the ossicles here.", "The slice thickness we use is 6 to 5 mm in every such case.", "Then we look at the facial nerve canal in the tympanic segment now."])]
        id = s.lecture(ear); yt = "0:00\nwe start with the middle ear and the mastoid today in this lecture\n0:10\nthis is a large cholesteatoma eroding the scutum and the ossicles here\n0:20\nthe slice thickness we use is 0.625 mm in every such case\n0:30\nthen we look at the facial nerve canal in the tympanic segment now\n0:40\nthank you\n"
        st, r = s.r("POST", "/api/ref", {"id": id, "text": yt}); s.assertEqual(st, 200, r); s.assertGreaterEqual(r["applied"], 1); s.assertGreaterEqual(r["asked"], 1); t = " ".join(x["text"] for x in s.m.st.segs(id)); s.assertIn("cholesteatoma", t); s.assertIn("6 to 5", t)  # the number is asked, never changed
        it = s.r("GET", "/api/item?id=" + id)[1]; s.assertTrue(any(f["by"] == "YouTube captions" and f["kind"] == "number" for f in it["flags"])); s.assertTrue(any(c["by"] == "YouTube comparison" for c in it["changes"])); s.assertGreater(it["cmp"]["agree"], 60)
        s.assertEqual(s.r("POST", "/api/ref", {"id": id, "text": "no times here"})[0], 400)
    def test_5_cloud_three_providers(s):
        from miner import cloud as C
        id = s.lecture([(0, 10, "The coclear aqueduct is seen in two of these cuts today.")], [(0, 10, "Inner ear", "Cochlear aqueduct")])
        s.assertEqual(s.r("POST", "/api/cloudkey", {"who": "claude", "key": "sk-bad"})[0], 400); C.save_key(s.m.root, "claude", "")
        for who, model, hdr, path in (("claude", "claude-test", "x-api-key", "/v1/messages"), ("openai", "gpt-test", "Authorization", "/v1/responses"), ("gemini", "gemini-test", "x-goog-api-key", "/v1beta/models/gemini-test:generateContent")):
            st, r = s.r("POST", "/api/cloudkey", {"who": who, "key": "sk-test-" + who}); s.assertEqual(st, 200, r); s.assertIn(model, r["models"]); s.assertFalse(who == "openai" and "gpt-audio" in r["models"])
            s.m.st.x("UPDATE seg SET text=raw WHERE item=?", id); s.m.st.x("DELETE FROM flag WHERE item=?", id); SEEN.clear(); s.assertEqual(s.r("POST", "/api/cloud", {"id": id, "who": who, "model": model})[0], 200); j = s.job(); s.assertEqual(j["state"], "done", j)
            t = s.m.st.segs(id)[0]["text"]; s.assertIn("cochlear", t); s.assertIn("two", t); s.assertTrue(s.m.st.q("SELECT 1 FROM flag WHERE item=? AND other='three'", id))  # number goes to the user
            p = next(x for x in SEEN if x[0] == "POST"); s.assertEqual(p[1], path); s.assertIn("sk-test-" + who, p[2].get(hdr) or p[2].get(hdr.title()) or str(p[2])); body = json.dumps(p[3]); s.assertIn("SLIDES ON SCREEN", body); s.assertNotIn("sk-test", body)
            if who == "openai": s.assertIs(p[3]["store"], False)
            s.assertEqual(s.r("POST", "/api/notes", {"id": id, "engine": f"{who}:{model}"})[0], 200); s.assertEqual(s.job()["state"], "done"); s.assertIn(C.P[who]["name"], s.m.lecnote(id)["engine"])
        s.assertNotIn("sk-test", json.dumps(s.r("GET", "/api/setup")[1]) + json.dumps(s.r("GET", "/api/item?id=" + id)[1])); s.assertEqual(sorted(s.r("GET", "/api/setup")[1]["cloud"]["have"]), ["claude", "gemini", "openai"])
        s.m.st.x("UPDATE seg SET text=raw WHERE item=?", id); s.assertEqual(s.r("POST", "/api/cloud", {"id": id, "who": "local", "model": "gemma4:e2b"})[0], 200); s.assertEqual(s.job()["state"], "done"); s.assertIn("cochlear", s.m.st.segs(id)[0]["text"])  # the same check with the local model
    def test_6_link_paste_notebook_notes_ink(s):
        import cv2, numpy as np
        st, r = s.r("POST", "/api/link", {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=3s", "title": "Ear CT"}); s.assertEqual(st, 200, r); id = r["id"]; s.assertEqual(s.r("POST", "/api/link", {"url": "https://evil.example/watch?v=dQw4w9WgXcQ"})[0], 400)
        st, r = s.r("POST", "/api/paste", {"id": id, "text": "0:00\nthe stylo mastered foramen is here\n0:12\nthe slice thickness is 0.625 mm\n0:30\nthank you\n"}); s.assertEqual(r["lines"], 3); s.assertGreaterEqual(r["fixed"], 1)
        png = cv2.imencode(".png", np.full((180, 320, 3), 240, np.uint8))[1].tobytes(); st, a = s.r("PUT", f"/api/shot?id={id}&t=0", png); s.assertEqual(st, 200, a); st, b = s.r("PUT", f"/api/shot?id={id}&t=12", png); s.assertEqual(s.r("PUT", f"/api/shot?id={id}&t=1", b"junk")[0], 400)
        n = s.r("POST", "/api/note", {"id": id, "t": 13, "v": b["v"], "text": "Ask for 0.625 in every request"})[1]["n"]; s.r("POST", "/api/note", {"id": id, "t": 2, "text": "general note"})
        s.assertEqual(s.r("POST", "/api/ink", {"id": id, "v": a["v"], "shapes": [{"k": "arrow", "c": "#ff0000", "w": .004, "p": [[.1, .1], [.5, .5]]}, {"k": "text", "c": "#ffffff", "w": .004, "p": [[.2, .2]], "s": "footplate"}, {"k": "evil", "c": "red", "p": [[9, 9]]}]})[1]["n"], 2)
        it = s.r("GET", "/api/item?id=" + id)[1]; bk = it["book"]; s.assertEqual([len(x["lines"]) for x in bk], [1, 2]); s.assertEqual(bk[1]["notes"][0]["text"], "Ask for 0.625 in every request"); s.assertEqual(len(bk[0]["notes"]), 1); s.assertEqual(it["play"], "youtube"); s.assertEqual(it["url"], "dQw4w9WgXcQ")
        s.assertTrue(any(h["src"] == "note" for h in s.r("GET", "/api/search?q=request")[1])); nn = s.m.make_notes(id); s.assertIn("Ask for 0.625 in every request", json.dumps(nn)); s.assertIn("stylomastoid foramen is here", json.dumps(nn)); s.assertEqual(nn["audit"]["left"], [])
        root, ns, _ = s.m.write_folder(id); s.assertEqual(ns, 2); s.assertIn("Ask for 0.625", open(os.path.join(root, "3 Notes", "Notebook.md"), encoding="utf-8").read()); s.assertEqual(s.r("GET", f"/api/export?id={id}&fmt=pdf", raw=True)[0], 200)
        s.r("POST", "/api/note", {"id": id, "n": n, "text": ""}); s.assertEqual(len(s.r("GET", "/api/item?id=" + id)[1]["notes"]), 1); s.assertEqual(s.r("POST", "/api/grab", {"id": id, "t": 1})[0], 400); s.assertEqual(s.r("POST", "/api/retry", {"id": id})[0], 400)
    def test_7_grab_frame_from_a_local_video(s):
        import subprocess
        v = os.path.join(s.d, "v.mp4"); subprocess.run([s.A.media.ffmpeg(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=d=6:s=320x240:r=10", "-pix_fmt", "yuv420p", v], check=True)
        id, _ = s.m.st.add(v); s.m.st.up(id, status="done", video=1, dur=6); st, r = s.r("POST", "/api/grab", {"id": id, "t": 3}); s.assertEqual(st, 200, r); vis = s.m.st.visuals(id); s.assertEqual(len(vis), 1); s.assertEqual(vis[0]["shown"], [[3.0, 4.0]]); s.assertTrue(os.path.exists(os.path.join(s.m.st.dir(id), "visuals", vis[0]["file"])))
if __name__ == "__main__": unittest.main()
class Both(unittest.TestCase):
    """GPU and NPU passes together, combined by rule."""
    def test_two_passes_are_combined(s):
        import miner.app as A, subprocess
        d = tempfile.mkdtemp(); m = A.Miner(os.path.join(d, "lib")); m.st.set("paused", True); m.st.set("device", "BOTH"); m.st.set("second", False); m.st.set("autofolder", False); A.Miner.devices = lambda s_: [["CPU", "x"], ["GPU", "Arc"], ["NPU", "AI Boost"]]
        wav = os.path.join(d, "a.wav"); subprocess.run([A.media.ffmpeg(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=50", wav], check=True)
        G_ = ["We start with the middle ear and the mastoid today in this lecture.", "This is a large cholesterol eroding the scutum and the ossicles here.", "The slice thickness we use is 2 mm in every such case we see.", "The vestibular aqueduct is seen close to the posterior semicircular canal.", "Then we look at the facial nerve canal in the tympanic segment now."]
        N_ = ["We start with the middle ear and the mastoid today in this lecture.", "This is a large cholesteatoma eroding the scutum and the ossicles here.", "The slice thickness we use is 3 mm in every such case we see.", "The vegetable aqueduct is seen close to the posterior semicircular canal.", "Then we look at the facial nerve canal in the tympanic segment now."]
        calls = []
        def fake(args, on, idle=240, first=900, mod="miner.worker", bg=False):
            dev = args[args.index("--device") + 1]; calls.append((dev, bg, args[args.index("--spec") + 1])); on({"t": "ready"})
            if bg: time.sleep(.3)
            for i, t in enumerate(N_ if bg else G_): on({"t": "win", "start": i * 10, "end": i * 10 + 10, "segs": [[i * 10, i * 10 + 9, t]], "flag": "", "speed": 20})
            return True, ""
        m.worker = fake; id, _ = m.st.add(wav); m.process(id); it = m.st.item(id); t = " ".join(x["text"] for x in m.st.segs(id))
        s.assertEqual(sorted(calls), [("GPU", False, calls[0][2] if not calls[0][1] else calls[1][2]), ("NPU", True, "off")]); s.assertEqual(it["status"], "done", it["msg"]); s.assertEqual(it["device"], "GPU")
        s.assertIn("cholesteatoma", t); s.assertIn("vestibular aqueduct", t); s.assertNotIn("vegetable", t); s.assertIn("2 mm", t)  # term taken from the NPU pass, the good word kept, the number left alone
        s.assertTrue(m.st.q("SELECT 1 FROM flag WHERE item=? AND by='NPU pass (no vocabulary)' AND kind='number'", id)); s.assertTrue(m.st.q("SELECT 1 FROM change WHERE item=? AND by='NPU pass'", id)); s.assertEqual(m.st.get("cmp2:" + id)["applied"], 1); s.assertIn("combined", it["msg"])
        from miner import cloud as C
        txt = next(iter(C.batches(m.st.segs(id), [], 9000, [("a second pass", m.st.q("SELECT start,text FROM ref WHERE item=?", id + ":npu")), ("YouTube captions", [])])))[1]; s.assertIn("vegetable aqueduct", txt); s.assertNotIn("YouTube", txt)
        m.st.set("device", "NPU"); calls.clear(); id2, _ = m.st.add(os.path.join(d, "a.wav") + ""); m.stop = True; shutil.rmtree(d, ignore_errors=True)
class Talk(V13):
    """A non-medical talk: sections named from slides, fragments merged, filler, sponsor reads and rhetorical questions kept out."""
    test_1_rules_notes_lose_nothing = None  # inherited checks are not re-run here
    test_2_ai_writer_is_checked_and_gaps_are_filled = None  # inherited checks are not re-run here
    test_3_repair_logs_and_undoes = None  # inherited checks are not re-run here
    test_4_youtube_comparison = None  # inherited checks are not re-run here
    test_5_cloud_three_providers = None  # inherited checks are not re-run here
    test_6_link_paste_notebook_notes_ink = None  # inherited checks are not re-run here
    test_7_grab_frame_from_a_local_video = None  # inherited checks are not re-run here
    def test_8_talk(s):
        L = [(0, 9, "If this episode gets 5,000 likes, comments, and subscribes I will share the doc."), (10, 19, "An agent is a model inside software that gives it a loop and some hands."), (20, 29, "What's the deal with this?"), (30, 39, "It keeps going until the job is done, and Vercel removed 80% of its tools."),
             (40, 49, "This is the model that everyone is talking about, available to subscribers."), (50, 59, "Never give the inbox reading agent the keys to send emails autonomously."), (60, 69, "How should you write a brief for an agent? Write five lines: goal, context, done, avoid, check."), (70, 79, "I don't think that's controversial to say."), (80, 89, "Keep the brief under 300 words so the agent reads all of it.")]
        SL = [(0, 20, "WHAT IS AN AI AGENT?", "A model inside software"), (20, 24, "one step", ""), (24, 40, "WHAT IS AN AI AGENT?", "A model inside software"), (40, 50, "GeminiNeon", "Sponsored by Google\nLimits apply. 18+."), (50, 60, "WHEN ONE AGENT HAS TOO MUCH ACCESS", "Remove one of them"), (60, 90, "WRITE A FIVE-LINE BRIEF", "Goal\nContext\nDone looks like\nAvoid\nCheck your work")] + [(90 + i, 91 + i, f"EXTRA SLIDE {i}", "x y z") for i in range(3)]
        id = s.lecture(L, SL); st = s.m.st; v = st.q("SELECT id FROM visual WHERE item=? ORDER BY start", id); st.x("UPDATE visual SET shown=?,end=40 WHERE id=?", json.dumps([[0, 20], [24, 40]]), v[0]["id"]); st.x("DELETE FROM visual WHERE id=?", v[2]["id"]); s.m.outline(id)
        n = s.m.make_notes(id); B = [b for sec in n["sections"] for b in sec["blocks"]]; t = json.dumps(n); T_ = [b["title"] for b in B]
        s.assertIn("one step", T_); s.assertTrue(next(b for b in B if b["title"] == "one step")["brief"])  # a brief slide keeps its own place
        s.assertNotIn("5,000 likes", t); s.assertEqual(n["sections"][0]["title"], "WHAT IS AN AI AGENT?"); s.assertTrue(next(b for b in B if b["title"] == "GeminiNeon")["ad"])
        s.assertEqual([q["q"][:10] for q in n["qa"]], ["How should"]); s.assertLessEqual(len(n["pitfalls"]), 2); s.assertIn("Never give", n["pitfalls"][0]["text"]); s.assertNotIn("controversial", json.dumps(n["pitfalls"])); s.assertNotIn("controversial", json.dumps(n["key"]))
        s.assertIn("80%", [x["value"] for x in n["numbers"]] + [json.dumps(n["sections"])][0:0] or json.dumps(n["sections"])); s.assertEqual(n["audit"]["left"], []); s.assertIn("300 words", t); s.assertIn("Vercel", t)
class Trust(V13):
    """1.3.3: undo finds the right occurrence, notes never go stale silently, chapters take slide names, held answers stay out of cards."""
    for _n in [n for n in dir(V13) if n.startswith("test_")]: locals()[_n] = None
    def test_a_undo_hits_the_changed_occurrence(s):
        id = s.lecture([(0, 10, "The cochlear duct is normal but the coclear aqueduct is wide on this mastoid scan.")]); s.m.repair(id); t = s.m.st.segs(id)[0]["text"]; s.assertEqual(t.count("cochlear"), 2)
        c = s.m.st.q("SELECT id,pos FROM change WHERE item=?", id)[0]; s.assertGreater(c["pos"], 20); s.m.undo(id, c["id"]); s.assertEqual(s.m.st.segs(id)[0]["text"], "The cochlear duct is normal but the coclear aqueduct is wide on this mastoid scan.")
        s.m.repair(id); c = s.m.st.q("SELECT id FROM change WHERE item=?", id)[0]; g = s.m.st.segs(id)[0]; s.m.st.x("UPDATE seg SET text=? WHERE rowid=?", "Rewritten by hand.", g["id"]); s.assertEqual(s.r("POST", "/api/undo", {"id": id, "c": c["id"]})[0], 400)
    def test_b_notes_follow_the_transcript(s):
        id = s.lecture(V13.L, V13.SL); n = s.m.make_notes(id); s.assertIn("0.625 mm", json.dumps(n)); g = s.m.st.segs(id)[1]; s.m.st.x("UPDATE seg SET text=? WHERE rowid=?", g["text"].replace("0.625 mm", "0.5 mm"), g["id"])
        n2 = s.m.lecnote(id); s.assertIn("0.5 mm", json.dumps(n2["sections"])); s.assertNotIn("0.625 mm for the temporal", json.dumps(n2["sections"]))  # rules notes rewrite themselves
        s.r("POST", "/api/notes", {"id": id, "engine": "local:gemma4:e2b"}); s.job(); g = s.m.st.segs(id)[2]; s.m.st.x("UPDATE seg SET text=? WHERE rowid=?", g["text"] + " Always.", g["id"]); n3 = s.m.lecnote(id); s.assertTrue(n3.get("stale"))
        from miner import notes as N
        s.assertIn("changed after these notes", N.page(n3)); s.assertIn("CHANGED AFTER", N.md(n3))
    def test_c_chapters_named_from_slides(s):
        id = s.lecture(V13.L, V13.SL + [(64, 64.5, "Summary slide", "x")]); t = [c["title"] for c in json.loads(s.m.st.item(id)["chapters"])]; s.assertIn("CT protocol", t)
    def test_d_guard_everywhere(s):
        from miner import guard, glossary as G, cloud as C
        for a, b in (("give 0.5 mg", "give 5 mg"), ("5 mcg", "5 mg"), ("the left ear", "the right ear"), ("is not seen", "is seen"), ("hyperintense on T1", "hypointense on T1"), ("up to 20", "up to 120"), ("can always tell", "can not always tell"), ("3 to 6 questions", "3 questions")):
            s.assertTrue(guard.risky(a, b), (a, b)); s.assertNotEqual(C.judge({"heard": a, "correct": b}, {"text": "we " + a + " here"}, b), "apply")
        for a, b in (("the coclear aqueduct", "the cochlear aqueduct"), ("stylo mastered foramen", "stylomastoid foramen"), ("slice thickness 0.625 mm", "slice thickness 0.625 mm"), ("Two cuts are enough", "two cuts are enough")): s.assertFalse(guard.risky(a, b), (a, b))
        s.assertEqual(G.autofix("A legion of fans waited at the stadium.", (), None)[1], []); s.assertTrue(G.autofix("A legion is seen in the mastoid.", (), None)[1])
