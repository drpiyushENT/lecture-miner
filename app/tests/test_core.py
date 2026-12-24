import json, os, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from miner import textwork as T, glossary as G, worker as W
from miner.store import Store
class Core(unittest.TestCase):
    def test_check_flags(s):
        src = "Do not use powered instruments medial to the middle turbinate."
        s.assertEqual(T.check("Do not use powered instruments medial to the middle turbinate.", src), [])
        s.assertTrue(any("negative" in w for w in T.check("Use powered instruments medial to the middle turbinate.", src)))
        s.assertTrue(any("Direction" in w for w in T.check("Do not use powered instruments lateral to the middle turbinate.", src)))
        s.assertTrue(any("Number" in w for w in T.check("Do not use powered instruments for 14 days.", src)))
        s.assertTrue(any("Medical term" in w for w in T.check("Do not use powered instruments near the sphenopalatine.", src)))
    def test_number_words(s): s.assertEqual(T.check("Within 60 minutes.", "within sixty minutes"), [])
    def test_doubt(s):
        d = dict(G.doubtful("the interior ethwidal artery and Neukosa near the frontal rhesus"))
        s.assertIn("anterior", d["interior"]); s.assertIn("neukosa", d); s.assertEqual(d["frontal rhesus"], ["frontal recess"]); s.assertIn("ethmoidal", d["ethwidal"])
        s.assertEqual(G.doubtful("The anterior ethmoidal artery crosses the skull base. Hematoma and haematoma, cantholysis, stapes and mucosal grafts."), [])
    def test_windows(s):
        r = np.random.default_rng(0); x = (r.normal(0, 4000, 16000 * 90)).astype(np.int16); x[16000*24:16000*25] = 0
        a = 0; c = []
        while a < len(x): b = W.next_cut(x, a); s.assertGreater(b, a); s.assertLessEqual(b - a, 16000 * 28.5 + 1); c.append(b); a = b
        s.assertTrue(24 <= c[0] / 16000 <= 25); s.assertEqual(c[-1], len(x))
    def test_silence_and_loop(s):
        s.assertFalse(W.speech(np.zeros(16000 * 5, np.float32), .0015)); s.assertTrue(W.looped("sphenatal, " * 60)); s.assertFalse(W.looped("The lateral lamella of the cribriform plate is the thinnest bone of the skull base, and a Keros type 3 fossa is deeper than 7 mm in height."))
    def test_collapse(s):
        s.assertEqual(W.collapse('put them in an array ' + 'put them in an array ' * 6 + 'now'), ('put them in an array now', True)); s.assertFalse(W.collapse('it is very very important, no no no, and 5 5 5 units')[1])
    def test_hint_leak(s):
        h = G.hint("", "general"); s.assertTrue(W.leaked("I will discuss the medial and lateral relations today", h, lambda: "I will discuss the procedure of a circuit today"))
        s.assertFalse(W.leaked("the medial and lateral relations of the gland", h, lambda: "the medial and latral relation of the gland")); s.assertFalse(W.leaked("we clip the duct", h, lambda: 1 / 0))
    def test_store_resume_search(s):
        with tempfile.TemporaryDirectory() as d:
            st = Store(d); i, new = st.add("/x/a_b.mp4"); s.assertTrue(new); s.assertFalse(st.add("/x/a_b.mp4")[1])
            for _ in range(2): st.window(i, 0, 20, [[0, 5, "A cerebrospinal fluid leak needs repair."], [5, 9, "An orbital haematoma is urgent."]], "", 9)
            s.assertEqual(len(st.segs(i)), 2); st.index(i)
            for q in ("csf", "csf leak", "hematoma", "haematoma", "orbit", 'x" OR "', "leak*", "NEAR("): st.search(q)
            for q in ("csf", "hematoma", "orbital"): s.assertTrue(st.search(q), q)
            s.assertEqual(st.search('orbital')[0]['start'], 5); st.db.close()
    def test_specialties(s):
        from miner import specialties as SP
        s.assertGreaterEqual(len(SP.S), 25)
        for k, v in SP.S.items(): s.assertEqual(G.detect(v[0]), k); s.assertLess(len(v[0]), 420, k)
        s.assertIsNone(G.detect("the market rose today and the cat sat down"))
        for bad, good in {"laproscopic": "laparoscopic", "stafilococcus": "staphylococcus", "semaglutied": "semaglutide", "pembrolizumap": "pembrolizumab", "menisectomy": "meniscectomy", "nefrolithotomy": "nephrolithotomy", "chenthotomy": "canthotomy", "neukosa": "mucosa", "tenecteplace": "tenecteplase"}.items(): s.assertFalse(G.known(bad)); s.assertEqual(G.us(G.suggest(bad)[0]), good)
        for w in "haemorrhoidectomy hemorrhoidectomy oesophagectomy anaesthesia phaeochromocytoma tumour ischaemic sugammadex osimertinib teneligliptin paediatric".split(): s.assertTrue(G.known(w), w)
    def test_second_listener(s):
        c = lambda a, b: [(f["heard"], f["other"], f["kind"]) for f in G.compare([(1, a)], b)]
        s.assertEqual(c("the lesion lies on the left side of the larynx today", "the lesion lies on the right side of the larynx today"), [("left", "right", "side or negative")])
        s.assertEqual(c("give fifteen milligrams of ketamine over one hour", "give 50 milligrams of ketamine over one hour"), [("fifteen", "50", "number")])
        s.assertEqual(c("the patient has hypotension after the first dose given", "the patient has hypertension after the first dose given"), [("hypotension", "hypertension", "term")])
        s.assertEqual(c("we do not clamp the artery in this early step", "we do clamp the artery in this early step"), [("not", "", "side or negative")])
        s.assertEqual(c("an orbital haematoma needs sixty minutes of care here", "an orbital hematoma needs 60 minutes of care here"), [])
        s.assertEqual(c("completely different words were spoken in this window", "unrelated noise from another place entirely then left"), [])
    def test_errors_from_a_real_lecture(s):
        d = lambda t: dict(G.doubtful(t))
        s.assertEqual(d("non-ecoplane DWI finds even a small amount of cholesterol, 2 mm")["cholesterol"], ["cholesteatoma"]); s.assertNotIn("cholesterol", d("a cholesterol granuloma of the middle ear")); s.assertNotIn("cholesterol", d("high cholesterol level in blood"))
        s.assertIn("T1 hyperintense", d("cholesterol granuloma is even a hyperidense")["even a hyperidense"]); s.assertEqual(d("the dilated vegetable or aqueduct")["vegetable or aqueduct"], ["vestibular aqueduct"]); s.assertEqual(d("a CP angle legion")["legion"], ["lesion"]); s.assertEqual(d("the infrared temporal fossa")["infrared temporal"], ["infratemporal"])
    def test_structures(s):
        from miner import organise as O
        s.assertEqual(O.structures("We drill the mastoids, then the lateral semicircular canal and Facial Nerves"), ["mastoid", "lateral semicircular canal", "facial nerve"]); s.assertEqual(O.structures("nothing here"), [])
    def test_empty(s): s.assertEqual(T.chapters([]), []); s.assertEqual(T.sentences([]), []); s.assertEqual(T.pearls([]), [])
if __name__ == "__main__": unittest.main()
