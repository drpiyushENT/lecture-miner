"""Public 1.0: contractions are not disagreements, and one answer can correct a misheard term everywhere. The sentences are invented."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_14 as T4
from miner import glossary as G
class Same(unittest.TestCase):
    setUpClass = classmethod(lambda c: T4.One.setUpClass.__func__(c)); tearDownClass = classmethod(lambda c: T4.One.tearDownClass.__func__(c)); setUp = T4.One.setUp; r = T4.One.r; item = T4.One.item
    def test_contractions_are_not_a_disagreement(s):
        a = "the exact mechanism isn't well understood and the folds don't develop so we can't see the airway here"
        for b in ("the exact mechanism is not well understood and the folds do not develop so we cannot see the airway here", "the exact mechanism isn t well understood and the folds don t develop so we can't see the airway here"): s.assertEqual(G.compare([(1, a)], b), [], b)
    def test_a_real_lost_negative_is_still_asked(s):
        for a, b in (("the mechanism isn't well understood in most of these children", "the mechanism is well understood in most of these children"), ("you should not drill near the canal at this point", "you should drill near the canal at this point"), ("you shouldn't drill near the canal at this point", "you should drill near the canal at this point")):
            s.assertIn("side or negative", [x["kind"] for x in G.compare([(1, a)], b)], a); s.assertIn("side or negative", [x["kind"] for x in G.compare([(1, b)], a)], b)
    def test_remarks_about_an_empty_slide_are_not_notes(s):
        from miner import notes as N
        for t in ("No content provided on this slide.", "No text is visible on the slide.", "There is no information available for this slide."): s.assertTrue(N.about_nothing(t, "The vein is preserved."), t)
        for t in ("No residual bleeding was seen on the screen.", "No contrast is given in pregnancy.", "The slide shows no contrast uptake."): s.assertFalse(N.about_nothing(t, "x"), t)
        s.assertFalse(N.about_nothing("No information is available on recurrence.", "Sadly no information is available on recurrence in children"))
    def test_every_export_reaches_the_page_without_looking_like_a_download(s):
        import http.client
        id = s.lec(["The cochlea is seen here in the basal turn.", "The facial nerve lies above it."])
        for f in ("srt", "txt", "json", "clean"):
            k = http.client.HTTPConnection("127.0.0.1", s.port, timeout=60); k.request("GET", f"/api/export?id={id}&fmt={f}&page=1"); x = k.getresponse(); b = x.read()
            s.assertEqual((x.status, x.getheader("Content-Disposition"), int(x.getheader("X-Size"))), (200, None, len(b)), f); s.assertTrue(x.getheader("X-Name"))
    def test_mussel_tone(s):
        s.assertEqual(G.autofix("Low laryngeal mussel tone changes the voice.")[0], "Low laryngeal muscle tone changes the voice."); s.assertIn("mussel", G.autofix("They ate a mussel by the sea near the larynx clinic.")[0])
    def test_neurosurgical_mishearings(s):
        f = lambda t: G.autofix(t, (), "Neurosurgery")[0]
        d = "We draw the flap and the dura is in size linearly after the bone comes off."; s.assertEqual(f(d), d); s.assertIn(("in size", "incised"), [tuple(x[:2]) for x in G.held_repairs(d, (), None)])  # incised and excised are opposites: asked, never changed silently
        s.assertIn("massa intermedia", f("A large masa intermedia can narrow the third ventricle.")); s.assertIn("quadrigeminal", f("The trochlear nerve leaves below the quadrageminal plate of the midbrain.")); s.assertIn("choroid", f("The coroid plexus lies in the roof of the third ventricle."))
        s.assertIn("in size", f("The tumour of the parotid gland is 3 cm in size and mobile."))
    def lec(s, lines):
        st = s.m.st; id, _ = st.add(os.path.join(s.d, f"s{len(lines)}{id_()}.mp4")); st.up(id, status="done", dur=60)
        with st.lock: st.db.executemany("INSERT INTO seg VALUES(?,?,?,?,?,'')", [(id, i * 9, i * 9 + 8, t, t) for i, t in enumerate(lines)]); st.db.commit()
        return id
    def flag(s, id, k, h, o, kind="term"): return s.m.st.x("INSERT INTO flag(item,seg,heard,other,kind,by) VALUES(?,?,?,?,?,?)", id, s.m.st.segs(id)[k]["id"], h, o, kind, "x")
    def test_one_answer_then_change_all(s):
        id = s.lec(["So laryngeal malacia is a condition.", "In laryngeal malacia the folds are short.", "Laryngeal malacia resolves with time.", "The laryngeal nerve is spared."]); f = s.flag(id, 0, "laryngeal malacia", "laryngomalacia"); s.flag(id, 1, "laryngeal malacia", "laryngomalacia")
        _, r = s.r("flag", {"id": id, "flag": f, "use": True}); T = [x["text"] for x in s.m.st.segs(id)]; s.assertEqual(r["more"], 2); s.assertIn("laryngeal malacia", T[1])  # nothing else changes until asked
        s.assertEqual(s.r("sameword", {"id": id, "heard": "laryngeal malacia", "other": "laryngomalacia"})[1]["changed"], 2)
        s.assertEqual([x["text"] for x in s.m.st.segs(id)], ["So laryngomalacia is a condition.", "In laryngomalacia the folds are short.", "Laryngomalacia resolves with time.", "The laryngeal nerve is spared."]); s.assertEqual(s.item(id)["flags"], [])
    def test_numbers_sides_and_negatives_are_never_changed_everywhere(s):
        id = s.lec(["The left facial nerve lies here.", "The left facial nerve is safe.", "Give 50 milligrams now.", "This is hypotension again."])
        for h, o in (("left facial nerve", "right facial nerve"), ("50 milligrams", "15 milligrams"), ("hypotension", "hypertension"), ("is safe to cut", "is not safe to cut"), ("nerve", "nerves")): s.assertEqual(s.r("sameword", {"id": id, "heard": h, "other": o})[0], 400, h)
        f = s.flag(id, 0, "left", "right", "side or negative"); s.assertEqual(s.r("flag", {"id": id, "flag": f, "use": True})[1]["more"], 0)
def id_(n=[0]): n[0] += 1; return n[0]

class Listener(unittest.TestCase):
    def test_parakeet_comes_in_checked_parts_and_resumes(s):
        import hashlib, io, tempfile
        from unittest.mock import patch
        from miner import models as M
        root = tempfile.mkdtemp(); fs = {"encoder.int8.onnx": b"e" * 3000, "tokens.txt": b"abc"}; asked = []
        L = {"parakeet": dict(M.LISTENERS["parakeet"], url="http://x/", size=3003, parts={k: (len(v), hashlib.sha256(v).hexdigest()) for k, v in fs.items()})}
        def get(url, h=None):
            a = int(h["Range"][6:-1]) if h else 0; asked.append((url, a)); r = io.BytesIO(fs[url.split("/")[-1]][a:]); r.status = 206 if a else 200; return r
        d = os.path.join(root, "models", "parakeet"); os.makedirs(d); open(os.path.join(d, "encoder.int8.onnx.part"), "wb").write(b"e" * 1000); seen = []
        with patch.dict(os.environ), patch.object(M, "LISTENERS", L), patch.object(M, "_get", get):
            os.environ.pop("LM_LISTENERS", None); M.get_listener(root, "parakeet", lambda a, b: seen.append((a, b)))
            s.assertTrue(M.listener_ready(root, "parakeet")); s.assertEqual(asked[0], ("http://x/encoder.int8.onnx", 1000)); s.assertEqual(seen[-1], (3003, 3003)); s.assertEqual(open(os.path.join(d, "encoder.int8.onnx"), "rb").read(), fs["encoder.int8.onnx"])
            os.remove(os.path.join(d, ".complete")); os.remove(os.path.join(d, "tokens.txt")); fs["tokens.txt"] = b"abX"  # swapped at the source: refused
            with s.assertRaises(RuntimeError): M.get_listener(root, "parakeet")
            s.assertFalse(M.listener_ready(root, "parakeet"))
        for k, (n, h) in M.LISTENERS["parakeet"]["parts"].items(): s.assertEqual(len(h), 64)
        s.assertEqual(sum(n for n, _ in M.LISTENERS["parakeet"]["parts"].values()), M.LISTENERS["parakeet"]["size"])

class Private(unittest.TestCase):
    def test_no_usage_reports(s):
        import os, subprocess, sys, miner
        s.assertEqual(os.environ.get("OPENVINO_TELEMETRY_OPTOUT"), "1")
        try: from openvino_telemetry import Telemetry
        except ImportError: return
        s.assertTrue(Telemetry.opted_out_by_env())
        s.assertEqual(subprocess.run([sys.executable, "-c", "import os;print(os.environ.get('OPENVINO_TELEMETRY_OPTOUT'))"], capture_output=True, text=True).stdout.strip(), "1")

if __name__ == "__main__": unittest.main()


class Structured(unittest.TestCase):
    """From a real run: a small local model put a whole slide into one point. The lecture was made for this app."""
    S = [{"id": i, "start": a, "end": a + 3.5, "text": x} for i, (a, x) in enumerate([(16, "Check one. How deep is the olfactory fossa?"), (20, "Look at the coronal scan and measure the height of the lateral lamella."), (24, "Keros type 1 is 1 to 3 mm."), (28, "Type 2 is 4 to 7 mm."), (32, "Type 3 is 8 to 16 mm."), (44, "Check four. Look for an Onodi cell."), (48, "The optic nerve can run in its wall."), (52, "So do not look for the sphenoid sinus by pushing upwards."), (56, "It lies below and medial to the Onodi cell.")], 1)]
    V = [dict(id=1, item="x", kind="slide", start=16, end=20, at=18, title="How deep is the olfactory fossa?", auto="How deep is the olfactory fossa?", text="How deep is the olfactory fossa?", file="a.jpg", shown=[[16, 20]], insets=[], hidden=0), dict(id=2, item="x", kind="slide", start=20, end=43, at=40, title="How deep is the olfactory fossa?", auto="How deep is the olfactory fossa?", text="How deep is the olfactory fossa?\nKeros type 1\n1 to 3 mm", file="b.jpg", shown=[[20, 43]], insets=[], hidden=0), dict(id=3, item="x", kind="slide", start=43, end=60, at=55, title="Look for an Onodi cell", auto="Look for an Onodi cell", text="Look for an Onodi cell", file="c.jpg", shown=[[43, 60]], insets=[], hidden=0)]
    def build(s):
        from miner import notes as N
        def ask(system, text, schema):
            return {"qa": [], "points": [{"slide": 1, "src": [1, 2, 3, 4, 5, 6], "text": "Measure the height of the lateral lamella on the coronal scan. Keros type 1: 1 to 3 mm. Keros type 2: 4 to 7 mm. Keros type 3: 8 to 16 mm."}, {"slide": 2, "src": [7, 8, 9, 10], "text": "Look for an Onodi cell. The optic nerve can run in its wall. So do not look for the sphenoid sinus by pushing upwards. It lies below and medial to the Onodi cell."}]}
        return N.build({"title": "x", "credit": "", "chapters": "[]", "dur": 60}, s.V, s.S, [], "t", ask)
    def test_a_paragraph_becomes_points_with_their_own_times(s):
        n = s.build(); B = [b for x in n["sections"] for b in x["blocks"]]; P = [p for b in B for p in b["points"]]; T_ = {p["text"]: p["t"] for p in P}
        s.assertEqual(round(T_["Keros type 2: 4 to 7 mm."]), 28); s.assertEqual(round(T_["Keros type 3: 8 to 16 mm."]), 32)
        lean = next(p for p in P if "pushing upwards" in p["text"]); s.assertIn("It lies below and medial", lean["text"])
        s.assertEqual(n["audit"]["covered"], n["audit"]["facts"]); s.assertFalse(any("negative" in w for p in P if "Onodi cell." == p["text"][-11:] and "not" not in p["text"] for w in p["warn"]), P)
    def test_a_lost_not_is_still_caught_after_splitting(s):
        from miner import notes as N
        L = s.S; ask = lambda *a: {"qa": [], "points": [{"slide": 2, "src": [7, 8, 9, 10], "text": "Look for an Onodi cell. The optic nerve can run in its wall. Look for the sphenoid sinus by pushing upwards. It lies below and medial to the Onodi cell."}]}
        n = N.build({"title": "x", "credit": "", "chapters": "[]", "dur": 60}, s.V, L, [], "t", ask); P = [p for x in n["sections"] for b in x["blocks"] for p in b["points"]]
        s.assertTrue(any("negative" in w for p in P if "pushing upwards" in p["text"] for w in p["warn"]), P)
    def test_a_slide_that_fills_up_is_one_slide(s):
        B = [b for x in s.build()["sections"] for b in x["blocks"]]; s.assertEqual([b["file"] for b in B], ["b.jpg", "c.jpg"])
    def test_each_measurement_is_listed_once_with_its_meaning(s):
        N = s.build()["numbers"]; s.assertEqual(sorted(x["value"] for x in N), ["1 to 3 mm", "4 to 7 mm", "8 to 16 mm"]); s.assertTrue(all("Keros" in x["text"] for x in N))
    def test_units_and_teens_spelled_out_are_not_a_disagreement(s):
        a = "type three is 8 to 16 mm in depth and the bone is thin here"; b = "type three is eight to sixteen millimeters in depth and the bone is thin here"
        s.assertEqual(G.compare([(1, a)], b), []); s.assertTrue(G.compare([(1, a)], b.replace("sixteen", "sixty")))
        s.assertEqual(G.compare([(1, "this is check one look at the scan first")], "this is check I look at the scan first"), [])
