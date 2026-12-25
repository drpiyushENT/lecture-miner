"""First run: makes a private Python environment, installs three packages, then starts the app."""
import os, subprocess, sys, venv
APP = os.path.dirname(os.path.abspath(__file__)); PK = ["openvino-genai==2026.5.1.0", "openvino==2026.5.1", "openvino-tokenizers==2026.5.1.0", "numpy>=2,<3", "imageio-ffmpeg==0.8.2", "sherpa-onnx==2.0.4", "rapidocr==3.10.1", "opencv-python-headless==5.1.0.95", "fpdf2>=2.8,<3"]
def main():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/Library/Application Support" if sys.platform == "darwin" else "~/.local/share"); env = os.path.join(base, "LectureMiner", "env"); py = os.path.join(env, "Scripts" if os.name == "nt" else "bin", "python" + (".exe" if os.name == "nt" else "")); mark = os.path.join(env, ".ready"); want = "|".join(PK)
    if sys.version_info < (3, 10) or sys.maxsize < 2**32: sys.exit("Lecture Miner needs 64-bit Python 3.10 or newer.")
    if not (os.path.exists(mark) and open(mark).read() == want and os.path.exists(py)):
        print("  First start: installing the speech engine (about 300 MB). This happens once.\n", flush=True); 
        try: venv.create(env, with_pip=True, clear=True)
        except PermissionError:
            print("  Another Lecture Miner is still running, so its engine cannot be replaced.\n  Close the other Lecture Miner window (or restart the computer), then start this again.\n", flush=True); sys.exit(1)
        if subprocess.call([py, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:", *PK]): sys.exit("\n  Installation failed. Check the internet connection and start again.")
        subprocess.call([py, "-m", "pip", "uninstall", "-y", "-q", "openvino-telemetry"])  # Intel usage statistics: not wanted, not needed
        open(mark, "w").write(want)
    if "--install-only" in sys.argv: return
    sys.exit(subprocess.call([py, "-m", "miner.app"], cwd=APP))
main()
