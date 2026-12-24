"""Speech model download from Intel's OpenVINO page on Hugging Face, size- and SHA-256-checked, resumable."""
import hashlib, json, os, urllib.request
HF = "https://huggingface.co"
CHOICES = {"base": ("OpenVINO/whisper-base-fp16-ov", "Fastest, least accurate", 160), "small": ("OpenVINO/whisper-small-fp16-ov", "Balanced (recommended)", 500),
           "turbo": ("OpenVINO/whisper-large-v3-turbo-int8-ov", "Larger and slower; not better on Indian lecturers in our test", 830)}
_R = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
LISTENERS = {
 "parakeet": {"name": "NVIDIA Parakeet", "url": _R + "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2", "size": 482440461, "sha": "6fc4426b54aa549a0019b8a75b8dea59164e71790a37ac56a045ad57f915f714",
   "files": ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt", "README.md"), "terms": "https://creativecommons.org/licenses/by/4.0/", "accept": False},
 "medasr": {"name": "Google MedASR", "url": _R + "sherpa-onnx-medasr-ctc-en-int8-2025-12-25.tar.bz2", "size": 131831040, "sha": "71eea1debeedce91d7d2c56bafd26c7c765aa26fdfeeb8786a2ec321eaac0241",
   "files": ("model.int8.onnx", "tokens.txt", "README.md"), "terms": "https://developers.google.com/health-ai-developer-foundations/terms", "accept": True}}
def listener_dir(root, k): return os.path.join(os.environ.get("LM_LISTENERS") or os.path.join(root, "models"), k)
def listener_ready(root, k): return os.path.exists(os.path.join(listener_dir(root, k), ".complete"))
def get_listener(root, k, progress=lambda d, t: None):
    import tarfile
    L = LISTENERS[k]; d = listener_dir(root, k); os.makedirs(d, exist_ok=True); tmp = os.path.join(d, "download.part"); h = hashlib.sha256(); n = 0
    with _get(L["url"]) as r, open(tmp, "wb") as f:
        for b in iter(lambda: r.read(1 << 20), b""): f.write(b); h.update(b); n += len(b); progress(n, L["size"])
    if h.hexdigest() != L["sha"]: os.remove(tmp); raise RuntimeError("the file failed its checksum")
    with tarfile.open(tmp, "r:bz2") as t:
        for m in t:
            q = os.path.basename(m.name)
            if m.isfile() and q in L["files"] and "test_wavs" not in m.name:
                with t.extractfile(m) as a, open(os.path.join(d, q), "wb") as b:
                    for z in iter(lambda: a.read(1 << 20), b""): b.write(z)
    os.remove(tmp); open(os.path.join(d, ".complete"), "w").write(k)
def folder(root, key): return os.path.join(root, "models", CHOICES[key][0].split("/")[1])
def ready(root, key): return os.path.exists(os.path.join(folder(root, key), ".complete"))
def _get(url, headers=None): return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "LectureMiner", **(headers or {})}), timeout=60)
def download(root, key, progress=lambda d, t: None):
    repo = CHOICES[key][0]; d = folder(root, key); os.makedirs(d, exist_ok=True)
    with _get(f"{HF}/api/models/{repo}/tree/main") as r: files = json.load(r)
    files = [f for f in files if f.get("type") == "file" and f["path"].rsplit(".", 1)[-1] in ("bin", "xml", "json", "txt") and "/" not in f["path"]]
    if not any(f["path"] == "openvino_encoder_model.bin" for f in files): raise RuntimeError("The model page has changed; expected files are missing.")
    total = sum(f["size"] for f in files); done = 0
    for f in files:
        out = os.path.join(d, f["path"]); part = out + ".part"; want = f["size"]; sha = (f.get("lfs") or {}).get("oid")
        if os.path.exists(out) and os.path.getsize(out) == want: done += want; progress(done, total); continue
        for attempt in range(4):
            have = os.path.getsize(part) if os.path.exists(part) else 0
            if have > want: os.remove(part); have = 0
            try:
                if have < want:
                    with _get(f"{HF}/{repo}/resolve/main/{f['path']}", {"Range": f"bytes={have}-"} if have else None) as r:
                        if have and r.status != 206: have = 0
                        with open(part, "ab" if have else "wb") as w:
                            while True:
                                b = r.read(1 << 20)
                                if not b: break
                                w.write(b); have += len(b); progress(done + have, total)
                if os.path.getsize(part) != want: raise RuntimeError("incomplete download")
                if sha:
                    h = hashlib.sha256()
                    with open(part, "rb") as r:
                        for b in iter(lambda: r.read(1 << 20), b""): h.update(b)
                    if h.hexdigest() != sha: os.remove(part); raise RuntimeError(f"{f['path']} failed its checksum")
                os.replace(part, out); break
            except Exception:
                if attempt == 3: raise
        done += want
    open(os.path.join(d, ".complete"), "w").write(repo)
