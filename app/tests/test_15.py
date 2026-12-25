"""1.5: the download menu, deleting and restoring lectures, and first-run setup. Every lecture here is invented."""
import io, json, os, re, sys, time, unittest, urllib.parse, zipfile, http.client
from unittest.mock import patch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_14 as T4
from PIL import Image
class Five(unittest.TestCase):
    setUpClass = classmethod(lambda c: T4.One.setUpClass.__func__(c)); tearDownClass = classmethod(lambda c: T4.One.tearDownClass.__func__(c))
    setUp = T4.One.setUp; r = T4.One.r; lecture = T4.One.lecture; job = T4.One.job; press = T4.One.press; item = T4.One.item
    def raw(s, p, method="GET", body=None):
        k = http.client.HTTPConnection("127.0.0.1", s.port, timeout=60); k.request(method, "/api/" + p, body, {"X-Lecture-Miner": "1"}); x = k.getresponse(); return x.status, x.getheader("Content-Disposition") or "", x.read()
    def full(s, real=False):
        id = s.lecture(); v = os.path.join(s.m.st.dir(id), "visuals"); os.makedirs(v, exist_ok=True)
        for i, k in enumerate(("slide", "slide", "scan")):
            f = f"slide{i}.jpg"; Image.new("RGB", (640, 360), (40 * i, 90, 60)).save(v + "/" + f); Image.new("RGB", (160, 90)).save(v + "/t_" + f)
            s.m.st.x("INSERT INTO visual(item,kind,start,end,at,title,text,file,shown,insets) VALUES(?,?,?,?,?,?,?,?,?,'[]')", id, k, i * 10, i * 10 + 10, i * 10, f"Picture {i}", "words", f, json.dumps([[i * 10, i * 10 + 10]]))
        s.m.make_notes(id, "rules"); return id
    def txt(s, id, parts, fmt="txt"): c, _, b = s.raw(f"download?id={id}&parts={parts}&fmt={fmt}"); s.assertEqual(c, 200); return b.decode()
    def pages(s, id, parts): b = s.raw(f"download?id={id}&parts={parts}&fmt=pdf")[2]; s.assertEqual(b[:5], b"%PDF-"); return len(re.findall(rb"/Type /Page\b", b)), len(re.findall(rb"/Subtype /Image\b", b))
    def test_every_mix_gives_exactly_what_was_ticked(s):
        id = s.full()
        s.assertEqual(s.pages(id, "slides"), (2, 2)); s.assertEqual(s.pages(id, "slides,scans"), (3, 3)); s.assertEqual(s.pages(id, "notes")[1], 0); s.assertEqual(s.pages(id, "slides,notes,transcript")[1], 2)  # the deck alone: one page a slide
        for f in ("txt", "html"):
            t = s.txt(id, "notes", f); s.assertIn("Key points", t); s.assertNotIn("Transcript", t)
            t = s.txt(id, "transcript", f); s.assertIn("Transcript", t); s.assertNotIn("Key points", t); s.assertIn("do not drill on the left side", t.lower())
            t = s.txt(id, "slides,notes,transcript", f); s.assertIn("Key points", t); s.assertIn("Transcript", t)
        z = zipfile.ZipFile(io.BytesIO(s.raw(f"download?id={id}&parts=slides,scans,notes,transcript,quiz&fmt=zip")[2])).namelist(); s.assertEqual(sum(x.startswith("Slides/") for x in z), 2); s.assertTrue({"Slides.pdf", "Notes.pdf", "Transcript.pdf"} <= set(z))
        h = s.raw(f"download?id={id}&parts=slides,notes&fmt=html")[2].decode(); s.assertEqual(h.count("data:image/jpeg"), 2); s.assertNotIn("http://", h); s.assertNotIn("<script", h)
        s.assertIn("2 mm", s.raw(f"download?id={id}&parts=notes&fmt=txt")[2].decode())
        for bad in ("parts=&fmt=pdf", "parts=slides&fmt=exe"): s.assertNotEqual(s.raw(f"download?id={id}&{bad}")[0], 200, bad)
    def test_download_button_changes_only_when_asked(s):
        id = s.full(); s.raw(f"download?id={id}&parts=slides&fmt=pdf"); s.assertNotEqual((s.r("state")[1]["dl"] or {}).get("parts"), ["slides"])
        s.raw(f"download?id={id}&parts=notes&fmt=html&keep=1"); s.assertEqual(s.r("state")[1]["dl"], {"parts": ["notes"], "fmt": "html"})
    def test_the_page_gets_the_file_without_looking_like_a_download(s):  # a download manager on the test laptop swallowed the PDF and left the page with nothing
        id = s.full(); k = http.client.HTTPConnection("127.0.0.1", s.port, timeout=60); k.request("GET", f"/api/download?id={id}&parts=notes&fmt=pdf&page=1"); x = k.getresponse(); b = x.read()
        s.assertIsNone(x.getheader("Content-Disposition")); s.assertEqual(x.getheader("Content-Type"), "application/x-lecture-miner"); s.assertEqual(int(x.getheader("X-Size")), len(b)); s.assertTrue(x.getheader("X-Name").endswith(".pdf")); s.assertEqual(b[:5], b"%PDF-")
    def test_corrected_notes_are_what_is_downloaded(s):
        id = s.full(); s.press(id); t = s.txt(id, "notes,transcript"); s.assertGreater(s.pages(id, "notes,transcript")[0], 0); s.assertIn("cholesteatoma", t); s.assertNotIn("colesteatoma", t.replace("cholesteatoma", ""))
    def test_a_long_or_odd_title_still_downloads(s):
        id = s.full(); s.m.st.up(id, title='Ear: "why?" / 中文 ' + "long " * 60); c, n, b = s.raw(f"download?id={id}&parts=notes&fmt=pdf"); s.assertEqual(c, 200); f = urllib.parse.unquote(n.split("''")[1]); s.assertFalse(set('\\/:*?"<>|') & set(f)); s.assertLess(len(f), 180)
    def test_delete_undo_and_delete_for_good(s):
        id = s.full(); st = s.m.st; p = st.item(id)["path"]; open(p, "wb").write(b"video"); fold = st.dir(id); has = lambda: id in [x["id"] for x in s.r("state")[1]["items"]]
        s.assertEqual(s.r("erase", {"id": id})[0], 400); s.assertTrue(os.path.isdir(fold))  # never straight from the library
        s.r("remove", {"id": id}); s.assertFalse(has()); s.assertIn(id, [x["id"] for x in s.r("bin")[1]]); s.r("restore", {"id": id}); s.assertTrue(has()); s.assertEqual(len(s.item(id)["segs"]), 4)
        s.r("remove", {"id": id}); s.assertEqual(s.r("erase", {"id": id, "video": True})[0], 200); s.assertEqual(open(p, "rb").read(), b"video")  # his own file is never deleted, even if asked
        s.assertFalse(os.path.exists(fold)); s.assertNotIn(id, [x["id"] for x in s.r("bin")[1]])
        for t in ("seg", "visual", "lecnote", "clean", "fts"): s.assertEqual(st.q(f"SELECT count(*) n FROM {t} WHERE item=?", id)[0]["n"], 0, t)
        s.assertEqual(s.r("add", {"path": p})[1]["added"], 1)  # adding it by hand still works
    def test_inbox_copy_goes_only_when_ticked_and_the_name_can_be_used_again(s):
        for tick in (False, True):
            nm = f"talk{tick}.mp4"; c, _, b = s.raw("upload?name=" + nm, "PUT", b"abc" * 9); s.assertEqual(c, 200, b); p = os.path.join(s.m.inbox, nm); id = s.m.st.q("SELECT id FROM item WHERE path=?", p)[0]["id"]
            s.m.st.up(id, status="done"); s.r("remove", {"id": id}); s.assertGreater([x["copy"] for x in s.r("bin")[1] if x["id"] == id][0], 0); s.r("erase", {"id": id, "video": tick}); s.assertEqual(os.path.exists(p), not tick)
            s.assertEqual(s.raw("upload?name=" + nm, "PUT", b"new" * 9)[0], 200); s.assertTrue(s.m.st.q("SELECT 1 FROM item WHERE path LIKE ? AND hidden=0", "%" + nm[:-4] + "%"))
    def test_adding_a_deleted_lecture_brings_it_back(s):
        id = s.full(); p = s.m.st.item(id)["path"]; open(p, "wb").write(b"video"); s.r("remove", {"id": id}); s.r("add", {"path": p}); s.assertIn(id, [x["id"] for x in s.r("state")[1]["items"]])
    def test_a_lecture_being_worked_on_cannot_be_deleted(s):
        id = s.lecture(); T4.MODE["slow"] = .3; s.r("ai", {"id": id}); s.assertEqual(s.r("remove", {"id": id})[0], 400); s.job(); s.assertEqual(s.r("remove", {"id": id})[0], 200)
    def test_a_key_that_does_not_work_is_not_kept(s):
        import miner.cloud as C; old = C.load_key(s.m.root, "claude") if hasattr(C, "load_key") else None
        with patch.object(C, "models", side_effect=C.CloudError("bad key") if hasattr(C, "CloudError") else RuntimeError("bad key")):
            s.assertNotEqual(s.r("cloudkey", {"who": "openai", "key": "sk-wrong"})[0], 200); s.assertNotEqual(s.r("cloudkey", {"who": "claude", "key": "sk-wrong"})[0], 200)
        s.assertEqual(C.has(s.m.root), ["claude"])  # nothing new, and the one that worked is still there
        id = s.lecture(); s.assertEqual(s.press(id)["state"], "done")
        for f in os.listdir(s.m.root):
            f = os.path.join(s.m.root, f)
            if os.path.isfile(f) and sys.platform in ("win32", "darwin"):
                b = open(f, "rb").read(); s.assertNotIn(b"sk-x", b); s.assertNotIn(b"c2st", b)  # neither plain nor base64
        s.assertNotIn("sk-x", json.dumps([s.r("state")[1], s.r("setup")[1]]))
    def test_setup_installs_one_after_another(s):
        import miner.models as M; got = []
        def dl(root, k, cb): cb(1, 2); time.sleep(.05); got.append(k); f = M.folder(root, k); os.makedirs(f, exist_ok=True); open(os.path.join(f, ".complete"), "w").write("x")
        s.assertEqual(s.r("install", {"keys": ["medasr"]})[0], 400)  # Google's terms come first
        with patch.object(M, "download", dl), patch.object(M, "get_listener", lambda root, k, cb: got.append(k)), patch.object(M, "ready", lambda root, k: False), patch.object(M, "listener_ready", lambda root, k: False):
            s.assertEqual(s.r("install", {"keys": ["small", "parakeet", "nonsense"]})[0], 200)
            for _ in range(100):
                if s.m.dl["state"] != "running": break
                time.sleep(.02)
        s.assertEqual((got, s.m.dl["state"], s.m.st.get("model")), (["small", "parakeet"], "done", "small"))
    def test_setup_is_shown_once_and_never_over_a_library(s):
        with patch.object(s.m.st, "q", side_effect=lambda q, *a, f=s.m.st.q: [] if q.startswith("SELECT 1 FROM item LIMIT") else f(q, *a)): s.assertTrue(s.r("state")[1]["welcome"]); s.r("welcomed", {}); s.assertFalse(s.r("state")[1]["welcome"])
        s.lecture(); s.m.st.set("welcomed", False); s.assertFalse(s.r("state")[1]["welcome"])
if __name__ == "__main__": unittest.main()
