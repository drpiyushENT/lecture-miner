"""Checks this copy of Lecture Miner on this computer. It uses temporary folders only: your lecture library is not opened or changed.
Writes 'Self-test result.txt' beside this file (or in the temp folder if that is not allowed)."""
import hashlib, io, os, platform, sys, tempfile, time, unittest
APP = os.path.dirname(os.path.abspath(__file__)); os.chdir(APP); sys.path.insert(0, APP)
os.environ["LM_HOME"] = tempfile.mkdtemp(prefix="lm-selftest-"); os.environ["LM_NOBROWSER"] = "1"
def main():
    import warnings; warnings.simplefilter("ignore")
    from miner import VERSION
    out = io.StringIO(); t = time.time(); r = unittest.TextTestRunner(stream=out, verbosity=2).run(unittest.defaultTestLoader.discover(os.path.join(APP, "tests")))
    h = hashlib.sha256()
    for d, _, fs in sorted(os.walk(os.path.join(APP, "miner"))):
        for f in sorted(fs):
            if f.endswith((".py", ".html")): h.update(f.encode()); h.update(open(os.path.join(d, f), "rb").read().replace(b"\r\n", b"\n"))
    ok = r.wasSuccessful() and r.testsRun > 0
    head = [f"Lecture Miner {VERSION} self-test: {'PASS' if ok else 'FAIL'}", f"Tests run {r.testsRun}, failed {len(r.failures)}, errors {len(r.errors)}, skipped {len(r.skipped)}, {time.time() - t:.0f} seconds",
            f"When: {time.strftime('%Y-%m-%d %H:%M:%S %z')}", f"System: {platform.platform()} | {platform.machine()}", f"Python: {sys.version.split()[0]} at {sys.executable}", f"Program folder: {APP}", f"Program files fingerprint: {h.hexdigest()}", "Your lecture library was not opened.", ""]
    text = "\n".join(head) + out.getvalue()
    for d in ((APP, tempfile.gettempdir()) if sys.platform != "darwin" else (os.path.expanduser("~/Library/Logs"), tempfile.gettempdir())):  # on a Mac, writing inside the app would break its seal
        try:
            p = os.path.join(d, "Self-test result.txt"); open(p, "w", encoding="utf-8").write(text); break
        except OSError: p = None
    print("\n".join(head)); print("Full result saved to:", p or "(could not be saved)"); return 0 if ok else 1
if __name__ == "__main__": sys.exit(main())
