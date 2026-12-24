"""1.3.4: a number, side, sign or negative must stay with the words it belongs to. F11-F15 are the critic's counterexamples."""
import unittest
from miner import cloud as C, glossary as G, guard, textwork as T
PAIRS = {
 "F11 negative moved": ("Do not move the blue marker but move the red marker.", "Move the blue marker but do not move the red marker."),
 "F12 sign": ("The temperature is -5 degrees.", "The temperature is 5 degrees."),
 "F13 subjects swapped": ("The blue marker is 5 mm and the red marker is 6 mm.", "The red marker is 5 mm and the blue marker is 6 mm."),
 "F14 sides swapped": ("The left marker is blue and the right marker is red.", "The left marker is red and the right marker is blue."),
 "unicode minus": ("The reading is \u22125 units.", "The reading is 5 units."),
 "spoken minus": ("The reading is minus five units.", "The reading is five units."),
 "long unit": ("Give 5 milligrams of the dye.", "Give 5 micrograms of the dye."),
 "spelled number, unit": ("The gap is five cm.", "The gap is five mm."),
 "comma list": ("Blue is 5 mm, red is 6 mm.", "Red is 5 mm, blue is 6 mm."),
 "positive/negative": ("The first test was positive.", "The first test was negative."),
 "qualifier": ("Only the blue marker moves and the red marker stays.", "Only the red marker moves and the blue marker stays."),
}
class Guard(unittest.TestCase):
    def test_pairs_both_ways(self):
        for name, p in PAIRS.items():
            for a, b in (p, p[::-1]):
                with self.subTest(name, a=a):
                    self.assertTrue(guard.risky(a, b)); self.assertEqual("ask", C.judge({"heard": a, "correct": b}, {"text": a}, b.lower())); self.assertTrue(T.check(b, a))
    def test_f15_unit_added_or_dropped(self):
        for a, b in (("The blue mark measures 5.", "The blue mark measures 5 mm."), ("The blue mark measures five.", "The blue mark measures 5 mm.")):
            self.assertTrue(T.check(a, b), (a, b)); self.assertTrue(T.check(b, a), (b, a))
    def test_single_word_swaps_near_a_number_are_asked(self):
        s = "The blue marker is 5 mm and the red marker is 6 mm."
        for h, c in (("blue", "red"), ("red", "blue"), ("blue marker is", "red marker is"), ("5 mm", "5"), ("6", "-6")):
            self.assertNotEqual("apply", C.judge({"heard": h, "correct": c}, {"text": s}, "the red marker and the blue marker"), (h, c))
    def test_listener_keeps_the_sign(self):
        a = "the density of this lesion measured on the scan is -50 units in the first region"
        for x, y in ((a, a.replace("-50", "50")), (a.replace("-50", "50"), a)):
            f = G.compare([(1, x)], y); self.assertTrue(f); self.assertEqual("ask", G.settle(f[0]))
        self.assertFalse(G.compare([(1, a)], a))
    def test_ranges_and_names_are_not_negative(self):
        for t in ("3-6 mm", "3 \u2013 6 mm", "L4-5", "COVID-19", "step (3)-4"): self.assertFalse([q for q in guard.quantities(t) if q["num"].startswith("-")], t)
    def test_clean_controls(self):
        for s in [x for p in PAIRS.values() for x in p] + ["The canal is 5.5 mm wide on the left.", "Cut 5 and 6 mm grafts.", "The drop is 3-6 dB."]:
            self.assertEqual("", guard.risky(s, s)); self.assertFalse(T.check(s, s), s)
        for new, src in (("The canal is 5 mm wide.", "So the canal is five mm wide."), ("The canal is 5 mm wide.", "The canal is 5 millimetres wide."), ("Cut 5 mm and 6 mm grafts.", "Cut 5 and 6 mm grafts."),
                         ("The left marker is blue.", "The left marker is blue and the right marker is red."), ("The blue marker is 5 mm.", "The blue marker is 5 mm and the red marker is 6 mm."),
                         ("The red marker is 6 mm. The blue marker is 5 mm.", "The blue marker is 5 mm and the red marker is 6 mm."), ("Do not open the sac.", "Don't open the sac.")):
            self.assertFalse(T.check(new, src), (new, src, T.check(new, src)))
    def test_correct_facts_in_another_order(self):
        self.assertFalse(T.check("The red marker lies left and the blue marker lies right.", "The blue marker lies right and the red marker lies left."))
        self.assertTrue(T.check("Use 5 mm for the red and 6 mm for the blue.", "Use 5 mm for the blue and 6 mm for the red."))
    def test_accepting_a_question_changes_the_right_number(self):
        import re
        for heard, line, n in (("-5", "It reads -5 units.", 1), ("5", "It reads -5 units.", 0), ("5", "It is 5.5 mm.", 0), ("80%", "Success was 80% here.", 1), ("5", "It is 5.", 1), ("left", "The left, not right.", 1), ("5", "3-5 mm", 0)):
            self.assertEqual(n, len(re.findall(guard.whole(heard), line)), (heard, line))
    def test_a_signed_reading_survives_the_unit_repair(self):
        t, ch = G.autofix("The density is -50 household units on the left side.", (), "Temporal bone imaging"); self.assertIn("-50 Hounsfield unit", t); self.assertTrue(ch)
        self.assertTrue(guard.risky("It measures -50 Hounsfield units.", "It measures 50 Hounsfield units."))
    def test_sound_alikes_still_repaired(self):
        s = "The colesteatoma on the left is 5 mm."
        self.assertEqual("apply", C.judge({"heard": "colesteatoma", "correct": "cholesteatoma"}, {"text": s}, ""))
        self.assertIn("Hounsfield unit", G.autofix("The lesion is 40 household units on the left side.", (), "Temporal bone imaging")[0])
if __name__ == "__main__": unittest.main()
