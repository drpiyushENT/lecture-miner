"""1.4: one button gives a clean transcript and structured notes. A stand-in for the cloud AI records what it was sent. Every lecture here is invented."""
import http.client, http.server, json, os, re, shutil, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest.mock import patch
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
SENT = []; MODE = {"bad": False, "fail": None, "slow": 0}
class Srv(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def rep(s, o, code=200): b = json.dumps(o).encode(); s.send_response(code); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_GET(s): s.rep({"data": [{"id": "claude-test"}]} if "/v1/models" in s.path else {"models": [{"name": "gemma4:e2b", "size": 2e9}]})
    def do_POST(s):
        b = json.loads(s.rfile.read(int(s.headers["Content-Length"]))); local = "chat" in s.path; sy = b["messages"][0]["content"] if local else b["system"]; tx = b["messages"][-1]["content"]; time.sleep(MODE["slow"])
        kind = "clean" if sy.startswith("You tidy") else "fix" if sy.startswith("You correct") else "notes"; SENT.append((kind, tx, local))
        if MODE["fail"] == kind: return s.rep({"error": {"message": "credit"}}, 429)
        L = [(int(n), x) for n, x in re.findall(r"^\[?(\d+)\]?:? (.*)$", tx, re.M)]
        if kind == "clean":
            o = {"lines": [{"n": n, "text": x.replace("left", "right").replace(" not ", " ") if MODE["bad"] else re.sub(r"\b(So basically|you know,?|um,?) ?", "", x)} for n, x in L]}
        elif kind == "fix": o = {"fixes": [{"line": n, "heard": "colesteatoma", "correct": "cholesteatoma", "why": "term"} for n, x in L if "colesteatoma" in x]}
        else: o = {"points": [{"text": x, "src": [n], "slide": 0} for n, x in L], "qa": []}
        t = json.dumps(o); s.rep({"message": {"content": t}} if local else {"content": [{"type": "text", "text": t}]})
L = [(0, 9, "So basically the colesteatoma sits in the attic, you know, and it erodes the scutum in most of the patients that we see here in the clinic every single week."),
     (9, 20, "Um, do not drill on the left side near the facial nerve because, you know, the canal is only 2 mm away there and the bone is really thin in that place."),
     (20, 30, "The density is 40 Hounsfield units."), (30, 40, "The the middle ear is opened last, right?")]
class One(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        c.d = tempfile.mkdtemp(); c.sv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Srv); threading.Thread(target=c.sv.serve_forever, daemon=True).start(); u = f"http://127.0.0.1:{c.sv.server_port}"
        c.env = patch.dict(os.environ, {"LM_CLOUD_CLAUDE": u, "LM_MODEL": c.d}); c.env.start()
        import miner.app as A, miner.llm as Q; c.A = A; c.Q = Q; c.url = Q.URL; Q.URL = u; c.dev = A.Miner.devices; A.Miner.devices = lambda s: [["CPU", "x"]]
        c.m = A.Miner(os.path.join(c.d, "lib")); c.m.st.set("paused", True); s = A.Server(("127.0.0.1", 0), None); c.port = s.server_port; s.RequestHandlerClass = A.make_handler(c.m, c.port); c.s = s; threading.Thread(target=s.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(c): c.m.stop = True; c.s.shutdown(); c.sv.shutdown(); c.Q.URL = c.url; c.A.Miner.devices = c.dev; c.env.stop(); shutil.rmtree(c.d, ignore_errors=True)
    def setUp(s): SENT.clear(); MODE.update(bad=False, fail=None, slow=0); s.r("cloudkey", {"who": "claude", "key": "sk-x"}); s.r("cloudset", {"who": "claude", "model": "claude-test"}); s.r("aiset", {"engine": "claude:claude-test", "auto": False}); SENT.clear()
    def r(s, p, b=None):
        k = http.client.HTTPConnection("127.0.0.1", s.port, timeout=60); k.request("GET" if b is None else "POST", "/api/" + p, None if b is None else json.dumps(b), {"X-Lecture-Miner": "1"}); x = k.getresponse(); z = x.read(); return x.status, (json.loads(z) if z[:1] in b"{[" else z.decode())
    def lecture(s):
        st = s.m.st; id, _ = st.add(os.path.join(s.d, f"l{time.time_ns()}.mp4")); st.up(id, status="done", dur=40)
        with st.lock: st.db.executemany("INSERT INTO seg VALUES(?,?,?,?,?,'')", [(id, a, b, t, t) for a, b, t in L]); st.db.commit()
        s.m.outline(id); return id
    def job(s):
        for _ in range(400):
            if s.m.job.get("state") != "running": return s.m.job
            time.sleep(.03)
        s.fail("job did not finish")
    def press(s, id, **k): st, r = s.r("ai", {"id": id, **k}); s.assertEqual(st, 200, r); return s.job()
    def item(s, id): return s.r("item?id=" + id)[1]
    def text(s, it): return " ".join(x["text"] for p in it["clean"]["paras"] for x in p["s"])
    def test_one_press(s):
        id = s.lecture(); j = s.press(id); s.assertEqual(j["state"], "done", j); it = s.item(id); t = s.text(it)
        s.assertIn("cholesteatoma sits in the attic", t); s.assertNotIn("you know", t); s.assertNotIn("basically", t.lower()); s.assertIn("The middle ear is opened last.", t)
        s.assertIn("do not drill on the left side", t.lower()); s.assertIn("2 mm", t); s.assertEqual(it["lec"]["writer"], "claude:claude-test"); s.assertFalse(it["lec"].get("stale")); s.assertEqual(it["segs"][3]["text"], L[3][2])  # the original line is untouched
        s.assertEqual({k for k, _, _ in SENT}, {"fix", "clean", "notes"}); h = s.r(f"export?id={id}&fmt=notes")[1]; s.assertIn("Transcript</label>", h); s.assertIn("2 mm", s.r(f"export?id={id}&fmt=clean")[1])
    def test_second_press_does_not_pay_again(s):
        id = s.lecture(); s.press(id); SENT.clear(); s.press(id); s.assertEqual({k for k, _, _ in SENT}, {"notes"})
    def test_a_reply_that_changes_the_meaning_is_not_used(s):
        MODE["bad"] = True; id = s.lecture(); s.press(id); t = s.text(s.item(id)); s.assertIn("do not drill on the left side", t.lower()); s.assertNotIn("right side", t)
    def test_answering_a_question_updates_both(s):
        id = s.lecture(); s.press(id); g = s.m.st.segs(id)[1]; f = s.m.st.x("INSERT INTO flag(item,seg,heard,other,kind,by) VALUES(?,?,?,?,?,?)", id, g["id"], "2", "3", "number", "x")
        s.assertEqual(sum(x["q"] for p in s.item(id)["clean"]["paras"] for x in p["s"]), 1); s.r("flag", {"id": id, "flag": f, "use": True}); it = s.item(id); s.assertIn("3 mm", s.text(it)); s.assertTrue(it["lec"]["stale"])
        SENT.clear(); s.press(id); c = [x for k, x, _ in SENT if k == "clean"]; s.assertEqual(len(c), 1); s.assertEqual(len(c[0].split("\n")), 1); s.assertFalse(s.item(id)["lec"].get("stale"))
    def test_no_credit_keeps_what_was_done(s):
        MODE["fail"] = "notes"; id = s.lecture(); j = s.press(id); s.assertEqual(j["state"], "error"); s.assertIn("credit", j["msg"]); MODE["fail"] = None; SENT.clear(); s.assertEqual(s.press(id)["state"], "done"); s.assertEqual({k for k, _, _ in SENT}, {"notes"})
    def test_unfinished_correction_is_finished_next_time(s):
        MODE["fail"] = "clean"; id = s.lecture(); s.press(id); s.assertEqual(s.m.st.get("aifix:" + id), "claude:claude-test"); s.m.st.set("aifix:" + id, "part"); MODE["fail"] = None; SENT.clear(); s.press(id); s.assertIn("fix", {k for k, _, _ in SENT})
    def test_earlier_correction_is_not_repeated(s):
        id = s.lecture(); g = s.m.st.segs(id)[0]; s.m.log(id, g["id"], "a", "b", "", "Claude (Anthropic)"); s.press(id); s.assertNotIn("fix", {k for k, _, _ in SENT})
    def test_stop(s):
        MODE["slow"] = .3; id = s.lecture(); s.r("ai", {"id": id}); time.sleep(.1); s.r("aistop", {}); j = s.job(); s.assertIn("Stopped", j["msg"]); s.assertIsNone(s.item(id)["lec"])
    def test_local_and_none(s):
        id = s.lecture(); s.assertEqual(s.press(id, engine="local:gemma4:e2b")["state"], "done"); s.assertTrue(SENT and all(x[2] for x in SENT))
        SENT.clear(); id = s.lecture(); s.assertEqual(s.press(id, engine="rules")["state"], "done"); s.assertEqual(SENT, []); s.assertIn("The middle ear is opened last.", s.text(s.item(id)))
    def test_a_refusal_always_arrives(s):
        for _ in range(40):
            k = http.client.HTTPConnection("127.0.0.1", s.port, timeout=20); k.request("POST", "/api/add", json.dumps({"path": "/" * 5000}), {}); s.assertEqual(k.getresponse().status, 403); k.close()
            k = http.client.HTTPConnection("127.0.0.1", s.port, timeout=20); k.request("PUT", "/api/upload?name=a.pdf", b"x" * 300000, {"X-Lecture-Miner": "1"}); s.assertEqual(k.getresponse().status, 400); k.close()
    def test_choice_is_kept_and_checked(s):
        s.assertEqual(s.r("aiset", {"engine": "openai:x"})[0], 400); s.r("aiset", {"engine": "local:gemma4:e2b", "auto": True}); a = s.r("state")[1]["ai"]; s.assertEqual((a["engine"], a["auto"]), ("local:gemma4:e2b", True)); s.assertEqual([e["cloud"] for e in a["engines"]], [True, False])
    def auto(s, on):
        A = s.A; tmp = tempfile.mkdtemp(dir=s.d); m = A.Miner.__new__(A.Miner); m.root = tmp; m.st = A.Store(tmp); m.stop = False; m.halt = False; m.cancel = set(); m._dev = [["CPU", "x"]]; m.model_dir = lambda: (tmp, "x"); m.st.set("second", False); m.st.set("autofolder", False)
        A.C.save_key(tmp, "claude", "sk-x"); m.st.set("cloud", {"who": "claude", "model": "claude-test", "auto": False}); m.st.set("ai_auto", on); f = Path(tmp) / "a.wav"; f.touch(); id, _ = m.st.add(str(f))
        def fake(args, cb, **k): cb({"t": "ready"}); cb({"t": "win", "start": 0, "end": 40, "segs": [list(x) for x in L], "flag": "", "speed": 9}); return True, ""
        m.worker = fake
        with patch.object(A.media, "probe", return_value={"duration": 40, "audio": "pcm", "video": None}), patch.object(A.media, "to_pcm", side_effect=lambda a, b: Path(b).write_bytes(bytes(40 * 32000))): m.process(id)
        it = m.st.item(id); n = m.lecnote(id); m.st.db.close(); return it, n
    def test_automatic(s):
        it, n = s.auto(True); s.assertEqual(it["status"], "done"); s.assertEqual(n["writer"], "claude:claude-test"); s.assertIn("ready", it["msg"])
    def test_off_sends_nothing(s):
        it, n = s.auto(False); s.assertEqual(SENT, []); s.assertEqual(n["writer"], "rules")
    def test_automatic_failure_still_finishes(s):
        MODE["fail"] = "fix"; it, n = s.auto(True); s.assertEqual(it["status"], "done"); s.assertEqual(n["writer"], "rules"); s.assertIn("not made", it["msg"])
class Rules(unittest.TestCase):
    def test_faithful(s):
        from miner import clean as K
        S = "So basically what we do is we open the agger nasi, you know, we open the agger nasi cell and then we do not touch the left lamella because it is 5 mm deep."; ok = "We open the agger nasi cell and then we do not touch the left lamella because it is 5 mm deep."
        s.assertTrue(K.faithful(S, "What we do is " + ok[0].lower() + ok[1:]))
        for a, b in (("not ", ""), ("left", "right"), ("5 mm", "6 mm"), ("5 mm", "5 cm"), (" because it is 5 mm deep", ""), ("cell", "cell carefully"), ("agger", "haller"), ("do not touch", "avoid")): s.assertFalse(K.faithful(S, "What we do is we" + ok[2:].replace(a, b)), (a, b))
        s.assertFalse(K.faithful(S, "")); s.assertTrue(K.faithful("Can you hear me?", ""))
    def test_tidy_keeps_meaning(s):
        from miner import clean as K, guard
        for a in ("Okay, so um the the canal is, you know, 5 mm, right?", "The left, the left side is not open.", "It reads -5, um, not 5.", "The gap is 5 mm, no, it is 6 mm.", "Turn right, then left."):
            s.assertEqual([x for i, x in enumerate(guard.critical(K.tidy(a))) if x[0] == "#"], [x for x in guard.critical(a) if x[0] == "#"], a); s.assertEqual("not" in a, "not" in K.tidy(a))
        s.assertEqual(K.tidy("Turn right, then left."), "Turn right, then left.")
    def test_sinus_lecture_is_not_temporal_bone(s):
        from miner import glossary as G
        s.assertEqual(G.detect("the frontal sinus and frontal recess the agger nasi uncinate process bulla ethmoid on axial coronal and sagittal ct the carotid artery temporal pterygoid eustachian sigmoid lateral lamella endoscopic draf procedure mucocele"), "ENT and head-neck")
        s.assertEqual(G.detect("the malleus incus and stapes the cochlea the mastoid antrum scutum axial coronal facial nerve geniculate"), "Temporal bone imaging")
if __name__ == "__main__": unittest.main()
