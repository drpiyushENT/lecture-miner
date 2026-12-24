"""Slide, scan and surgery sorting on a small drawn video (no patient footage is shipped)."""
import os, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2, numpy as np
from miner import visuals as V, media
W, H, F = 480, 270, 10
def slide(t, b):
    im = np.full((H, W, 3), 250, np.uint8); cv2.putText(im, t, (15, 40), cv2.FONT_HERSHEY_DUPLEX, .9, (90, 30, 10), 1, cv2.LINE_AA)
    for i, x in enumerate(b): cv2.putText(im, x, (25, 95 + 38 * i), cv2.FONT_HERSHEY_SIMPLEX, .65, (20, 20, 20), 1, cv2.LINE_AA)
    return im
def moving(tint, secs):
    r = np.random.default_rng(1); a = cv2.GaussianBlur(r.random((500, 800)).astype(np.float32), (0, 0), 9); a = (a - a.min()) / (a.max() - a.min())
    for i in range(int(secs * F)): x, y = int(120 + 100 * np.sin(i / 7)), int(90 + 70 * np.cos(i / 5)); z = a[y:y + H, x:x + W, None]; yield np.clip(z * np.array(tint) + 25, 0, 255).astype(np.uint8)
class Visuals(unittest.TestCase):
    def test_sorting(s):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "v.mp4"); p = subprocess.Popen([media.ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(F), "-i", "-", "-pix_fmt", "yuv420p", f], stdin=subprocess.PIPE); B = ["Tegmen tympani", "Sigmoid sinus", "Facial nerve"]
            for im, n in ((slide("Surgical Landmarks", B[:1]), 20), (slide("Surgical Landmarks", B[:2]), 20), (slide("Surgical Landmarks", B), 20)): [p.stdin.write(im.tobytes()) for _ in range(n)]
            [p.stdin.write(x.tobytes()) for x in moving((60, 70, 210), 8)]; [p.stdin.write(slide("Complications", ["Dead ear", "Vertigo"]).tobytes()) for _ in range(30)]; [p.stdin.write(slide("Surgical Landmarks", B).tobytes()) for _ in range(30)]
            p.stdin.close(); p.wait(); r = V.analyse(f, os.path.join(d, "o"), 22); s.assertEqual([x["kind"] for x in r], ["slide", "surgery", "slide"]); s.assertEqual([x["title"] for x in r if x["title"]], ["Surgical Landmarks", "Complications"]); s.assertIn("Facial nerve", r[0]["text"]); s.assertEqual(len(r[0]["shown"]), 2)
            for x in r: s.assertTrue(os.path.getsize(os.path.join(d, "o", x["file"])) > 500)
if __name__ == "__main__": unittest.main()
