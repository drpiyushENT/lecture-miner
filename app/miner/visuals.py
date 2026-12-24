"""What was on screen: splits a lecture video into slides, surgical footage, speaker shots and other footage. Separate process.
It says what kind of picture something is. It does NOT name anatomy: published models are not reliable enough for that."""
import argparse, json, os, re, subprocess, sys, time
import numpy as np
from .worker import say
W, H, BX, BY, FPS = 320, 180, 20, 12, 2.0
PAUSE = 4.0  # seconds the speaker must rest on a scan slice for it to be kept as a picture
def frames(path):
    from . import media
    cmd = [media.ffmpeg(), "-hide_banner", "-nostdin", "-loglevel", "error", "-i", path, "-an", "-sn", "-vf", f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=decrease:flags=area,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **media.NOWIN); n = W * H * 3
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n: break
            yield np.frombuffer(b, np.uint8).reshape(H, W, 3)
    finally: p.kill(); p.wait()
def blocks(a): return a.reshape(BY, H // BY, BX, W // BX).mean((1, 3))
def describe(f):
    """Per-frame picture statistics on a small RGB frame."""
    import cv2
    hsv = cv2.cvtColor(f, cv2.COLOR_RGB2HSV); g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY); h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    tissue = (((h <= 22) | (h >= 165)) & (s > 45) & (v > 45)).astype(np.float32)
    gx = np.abs(np.diff(g.astype(np.int16), axis=1, prepend=0)); gy = np.abs(np.diff(g.astype(np.int16), axis=0, prepend=0)); flat = ((gx + gy) <= 3).astype(np.float32)
    q = np.bincount(((f[..., 0] >> 4).astype(np.int32) * 256 + (f[..., 1] >> 4) * 16 + (f[..., 2] >> 4)).ravel(), minlength=4096); lit = v > 28
    sat = (s < 38) | (v < 40); mid = (v > 45) & (v < 215)
    return {"gray": float(sat.mean()), "mid": float((mid & sat).mean()), "dark": float((v < 28).mean()), "tb": blocks(tissue), "fb": blocks(flat), "vb": blocks(v.astype(np.float32)), "g": blocks(g.astype(np.float32)), "flat": float(flat[lit].mean()) if lit.any() else 1.0, "top": float(np.sort(q)[-3:].sum() / q.sum()), "lit": float(lit.mean())}
def scan(path, progress=lambda t: None):
    G, S, D, small = [], [], [], []
    prev = None
    for i, f in enumerate(frames(path)):
        import cv2
        d = describe(f); g = cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), (3, 3), 0).astype(np.int16)
        D.append(np.zeros((BY, BX), np.float32) if prev is None else blocks((np.abs(g - prev) > 14).astype(np.float32))); prev = g; S.append(d); small.append(cv2.resize(g.astype(np.uint8), (80, 45), interpolation=cv2.INTER_AREA))
        if i % 120 == 0: progress(i / FPS)
    return S, (np.stack(D) if D else np.zeros((0, BY, BX))), small
def cuts(D):
    """Indices where the picture changes to something else. Regions that move all the time (a speaker window, an embedded video) are ignored."""
    n = len(D); M = D > 0.05; out = [0]; k = 5
    for i in range(1, n):
        a = M[max(0, i - k):i]; b = M[i + 1:i + 1 + k]
        busy = (a.mean(0) > 0.45) if len(a) else np.zeros((BY, BX), bool)
        after = (b.mean(0) > 0.45) if len(b) else busy
        quiet = ~(busy | after); ch = M[i] & quiet; big = D[i] > 0.12
        whole = (D[i] > 0.12).mean(); typical = np.median([(D[j] > 0.12).mean() for j in range(max(0, i - k), i)]) if i > 1 else 0
        turned = (busy != after).mean() > 0.30 and whole > 0.2
        if ch.sum() >= 2 and (big & quiet).sum() >= 1 or (whole > 0.45 and whole > 2.2 * typical + 0.1) or turned:
            if i - out[-1] >= 1: out.append(i)
    keep = [0]; act = M.mean((1, 2))
    for i in out[1:]:
        a, b = act[max(0, i - 6):i], act[i + 1:i + 7]
        if len(a) and len(b) and np.median(a) > 0.3 and np.median(b) > 0.3 and act[i] < 1.6 * max(np.median(a), np.median(b)) and (D[i] > 0.12).mean() < 0.85: continue
        keep.append(i)
    return keep + [n]
def tissue_frame(d, mask=None):
    v = d["vb"] > 30; m = v if mask is None else (v & mask)
    return float(d["tb"][m].mean()) if m.sum() >= 4 else 0.0
class Faces:
    def __init__(s):
        import cv2; s.cv = cv2
        try: s.n = cv2.FaceDetectorYN.create(os.path.join(os.path.dirname(__file__), "face_yunet.onnx"), "", (640, 360), 0.8)
        except Exception: s.n = None
    def share(s, im):
        if s.n is None or im is None: return 0.0
        h, w = im.shape[:2]; k = 640 / max(h, w); z = s.cv.resize(im, (int(w * k), int(h * k))); s.n.setInputSize((z.shape[1], z.shape[0])); r = s.n.detect(z)[1]
        return 0.0 if r is None else float(max(x[2] * x[3] for x in r) / (z.shape[0] * z.shape[1]))
def grab(path, t, out=None):
    import cv2
    from . import media
    r = media.run(["-loglevel", "error", "-ss", f"{max(0, t):.2f}", "-i", path, "-frames:v", "1", "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "2", "-"]).stdout
    if not r: return None
    if out: open(out, "wb").write(r)
    return cv2.imdecode(np.frombuffer(r, np.uint8), cv2.IMREAD_COLOR)
class Reader:
    def __init__(s):
        import cv2; s.cv = cv2; s.e = None
        try:
            import logging; logging.disable(logging.WARNING)
            from rapidocr import RapidOCR, EngineType
            s.e = RapidOCR(params={"Det.engine_type": EngineType.OPENVINO, "Cls.engine_type": EngineType.OPENVINO, "Rec.engine_type": EngineType.OPENVINO, "Global.use_cls": False, "Global.log_level": "critical"})
        except Exception as x: say(t="note", msg=f"Slide text could not be read: {x}"[:200])
    def read(s, im):
        """[(text, x, y, height)] top to bottom, coordinates as shares of the picture."""
        if s.e is None or im is None: return []
        if im.shape[1] > 1400: im = s.cv.resize(im, (1280, int(im.shape[0] * 1280 / im.shape[1])), interpolation=s.cv.INTER_AREA)
        r = s.e(im); h, w = im.shape[:2]
        if r is None or r.txts is None: return []
        L = [(t.strip(), float(b[:, 0].min() / w), float(b[:, 1].min() / h), float((b[:, 1].max() - b[:, 1].min()) / h)) for t, b, c in zip(r.txts, np.asarray(r.boxes), r.scores) if c > 0.6 and (len(re.findall(r"[A-Za-z0-9]", t)) >= 2 or (re.fullmatch(r"\s*\d\s*", t) and c > 0.8 and (b[:, 1].max() - b[:, 1].min()) / h > 0.045))]  # a large lone digit is a label, not noise
        return sorted(L, key=lambda x: (round(x[2] / 0.03), x[1]))
def words(L): return re.findall(r"[a-z0-9]{2,}", " ".join(x[0] for x in L).lower())
def title(L):
    c = [x for x in L if x[2] < 0.42 and len(re.findall(r"[A-Za-z]", x[0])) >= 4]
    if not c: return ""
    hh = max(x[3] for x in c); i = next(k for k, x in enumerate(c) if x[3] >= 0.8 * hh); top = [c[i]] + [x for x in c[i+1:i+2] if x[3] >= 0.88 * c[i][3] and x[2] - c[i][2] < 1.7 * c[i][3] and not re.match(r"[-\u2022*\d]", x[0])]
    return re.sub(r"\s+", " ", " ".join(x[0] for x in top)).strip()[:110]
def grid(L, st):
    """A wall of name tiles (a meeting's gallery view): dark grey, short labels spread over four or more columns and rows, no sentence anywhere."""
    if len(L) < 12 or st["gray"] < 0.9 or st["mid"] > 0.5: return False
    short = sum(len(x[0].split()) <= 3 for x in L) / len(L); cols = {}; rows = {round(x[2] / 0.08) for x in L}
    for x in L: cols[round(x[1] / 0.12)] = cols.get(round(x[1] / 0.12), 0) + 1
    return short >= 0.85 and sum(1 for v in cols.values() if v >= 2) >= 4 and len(rows) >= 4
def same(a, b, ga, gb):
    """(duplicate, b_is_later_build_of_a) for two slides, from words and picture."""
    pic = float(np.abs(ga.astype(np.int16) - gb.astype(np.int16)).mean())
    A, B = set(a), set(b)
    if len(A) >= 3 and len(B) >= 3:
        j = len(A & B) / len(A | B); return (j > 0.88 and pic < 14) or (j > 0.75 and pic < 4), len(A & B) / len(A) > 0.86 and len(B) > len(A) and pic < 30
    return pic < 2.5, False
def analyse(path, outdir, dur, progress=lambda m, x: None, scanned=None):
    S, D, small = scanned or scan(path, lambda t: progress("Looking through the video", t / max(1, dur) * 0.6)); n = len(S)
    if not n: return []
    os.makedirs(outdir, exist_ok=True)
    for f in os.listdir(outdir): os.remove(os.path.join(outdir, f))
    C = cuts(D); segs = []; M = D > 0.05
    for a, b in zip(C, C[1:]):
        m = M[a + 1:b] if b - a > 3 else M[max(0, a - 2):b + 2]; act = m.mean(0) if len(m) else np.zeros((BY, BX)); mov = act > 0.4
        mid = S[a:b]; share = float(mov.mean()); pick = mid[:: max(1, len(mid) // 8)]
        tis = float(np.median([tissue_frame(d) for d in pick])); flat = float(np.median([d["flat"] for d in pick])); top = float(np.median([d["top"] for d in pick])); lit = float(np.median([d["lit"] for d in pick]))
        tm = float(np.median([tissue_frame(d, mov) for d in pick])) if share > 0.04 else 0.0
        gr, md, dk = [float(np.median([d[z] for d in pick])) for z in ("gray", "mid", "dark")]
        segs.append(dict(gray=gr, mid=md, dark=dk, a=a, b=b, move=share, tissue=tis, tmove=tm, flat=flat, top=top, lit=lit, mov=mov, busy=float(np.median([(D[j] > 0.05).mean() for j in range(max(0, a - 2), min(n, b + 2))]))))
    for s in segs:
        s["kind"] = first_guess(s); n_ = s["b"] - s["a"]
        s["keys"] = [(s["a"], s["b"])] if s["kind"] == "scan" and n_ >= PAUSE * FPS and (s["move"] < 0.16 or (s["flat"] > 0.55 and s["move"] < 0.45)) else []
    # A live screen (a scan being scrolled, a software demo, a whiteboard filling up) changes every second or two for minutes.
    # Those flickers are one session, not thousands of pictures; what the speaker rests on (PAUSE seconds) is still kept as its own picture.
    st_ = np.array([s["a"] for s in segs if s["kind"] != "surgery"]); sessions = []
    for s in segs:
        near = np.searchsorted(st_, s["a"] + 30 * FPS) - np.searchsorted(st_, s["a"] - 30 * FPS)
        s["churn"] = s["kind"] != "surgery" and s["b"] - s["a"] < (1.0 if s["kind"] == "still" and s["flat"] > 0.62 and s["top"] > 0.74 else PAUSE) * FPS and near >= 10  # a quick text slide (flat, few colours) is still kept
    for s in [x for x in segs if x["churn"]]:
        if sessions and s["a"] - sessions[-1][-1]["b"] < 30 * FPS: sessions[-1].append(s)
        else: sessions.append([s])
    segs = [s for s in segs if not s["churn"]]
    # one operation is often cut up by fast camera movement: join neighbouring footage of the same kind
    def join(segs, gap=2):
        out = []
        for s in segs:
            p = out[-1] if out else None
            if p and s["kind"] == p["kind"] and s["kind"] in ("surgery", "footage", "scan"):
                w = (p["b"] - p["a"], s["b"] - s["a"]); p["keys"] = p["keys"] + s["keys"]; p.update(b=s["b"], tissue=(p["tissue"] * w[0] + s["tissue"] * w[1]) / sum(w), move=max(p["move"], s["move"]))
            else: out.append(s)
        return out
    segs = join(segs)
    for i in range(1, len(segs) - 1):  # a flash of under 2 s inside an operation belongs to it (light flare, blood on the lens)
        s = segs[i]
        if segs[i-1]["kind"] == segs[i+1]["kind"] == "surgery" and s["b"] - s["a"] <= 2 * FPS and s["kind"] != "still": s["kind"] = "surgery"
        if segs[i-1]["kind"] == segs[i+1]["kind"] == "scan" and s["b"] - s["a"] <= 2 * FPS and s["kind"] != "scan": s["kind"] = "scan"; s["keys"] = []  # a blur while scrolling through slices
    segs = join(segs); face = Faces(); read = Reader(); items = []; work = []
    for g in sessions:
        sc = sum((x["b"] - x["a"]) for x in g if scanlike(x)) >= 0.5 * sum(x["b"] - x["a"] for x in g)
        big = max([x for x in g if scanlike(x)] if sc else g, key=lambda x: x["b"] - x["a"])
        if g[-1]["b"] - g[0]["a"] >= 6 * FPS: work.append((dict(big, a=g[0]["a"], b=g[-1]["b"], kind="scan" if sc else "footage", session=True, keys=[], pict=(big["a"] + big["b"]) / 2 / FPS), g[0]["a"] / FPS, g[-1]["b"] / FPS, False))
    for s in segs:  # every slice or screen the speaker stopped on becomes its own picture
        if s["kind"] == "scan" and s["keys"]: work += [(s, a / FPS, b / FPS, True) for a, b in s["keys"]]
        else: work.append((s, s["a"] / FPS, s["b"] / FPS, False))
    work.sort(key=lambda x: (x[1], -x[2])); recent = []
    for k, (s, t0, t1, key) in enumerate(work):
        progress("Reading slides and sorting footage", 0.6 + 0.4 * k / len(work))
        if t1 - t0 < 0.9 and s["kind"] != "still": continue
        t = s["pict"] if s.get("pict") else max(t0 + 0.15, t1 - 0.6) if s["kind"] == "still" or key else (t0 + t1) / 2
        ses = bool(s.get("session")); gt = small[min(n - 1, int(t * FPS))].astype(np.int16)
        hit = None if ses or s["kind"] == "surgery" else next((c for c in recent if float(np.abs(c[0] - gt).mean()) < 1.0), None)  # the same picture again (a pointer moved): no need to read it twice
        if hit: _, im, L, fs = hit
        else:
            im = grab(path, t)
            if im is None: im = grab(path, (t0 + t1) / 2)
            if im is None: continue
            L = read.read(im) if not ses and (s["kind"] != "surgery" or s["tissue"] < 0.45) else []; fs = 0.0 if ses else face.share(im)
            if not ses and s["kind"] != "surgery": recent.append((gt, im, L, fs)); del recent[:-6]
        w = words(L); kind = s["kind"]
        if grid(L, s): kind = "speaker"; L = []; w = []  # attendee name tiles are not lecture content and are not kept as text
        elif kind == "scan":
            if len(w) >= 40 or (title(L) and len(w) >= 12 and max(x[3] for x in L) > 0.045): kind = "slide"  # a slide that happens to carry a scan picture
            else: L = []; w = []  # viewer overlays can carry patient details: not kept as text
        elif kind == "still":
            if fs > 0.03 and len(w) < 12: kind = "speaker"
            elif s["lit"] < 0.05 and not w: continue
            elif scanlike(s) and len(w) < 25 and not (title(L) and len(w) >= 12): kind = "scan"; L = []; w = []
            else: kind = "slide" if len(w) >= 2 or s["flat"] > 0.45 or s["top"] > 0.3 else "image"
        elif kind == "footage":
            if fs > 0.012 and s["tissue"] < 0.75: kind = "speaker"
            elif len(w) >= 5 and s["flat"] > 0.3 and not scanlike(s): kind = "slide"
            elif scanlike(s): kind = "scan"; L = []; w = []
        elif kind == "surgery" and fs > 0.04: kind = "speaker"
        inset = None
        if kind == "slide" and s["move"] > 0.05 and t1 - t0 >= 3 and s["mov"].any() and not ses:  # a video playing inside a slide
            ys, xs = np.where(s["mov"]); box = (xs.min() / BX, ys.min() / BY, (xs.max() + 1) / BX, (ys.max() + 1) / BY); h_, w_ = im.shape[:2]
            cut = im[int(box[1]*h_):int(box[3]*h_), int(box[0]*w_):int(box[2]*w_)]; f2 = face.share(cut) if min(cut.shape[:2]) > 30 else 0
            if s["tmove"] > 0.42 and f2 < 0.05 and fs < 0.01 and (box[2]-box[0]) * (box[3]-box[1]) > 0.06: inset = [round(float(z), 3) for z in box]
        items.append(dict(kind=kind, start=round(t0, 2), end=round(t1, 2), at=round(t, 2), words=w, title=title(L), text="\n".join(x[0] for x in L), L=L, g=small[min(n - 1, int(t * FPS))], im=read.cv.imencode(".jpg", im, [read.cv.IMWRITE_JPEG_QUALITY, 93])[1].tobytes(), inset=inset, mov=s["mov"], move=s["move"], session=ses, gray=s["gray"], mid=s["mid"]))
    # screen furniture: a name tag, logo or watermark that sits on most pictures is not slide content
    cnt = {}; texty = [x for x in items if x["L"]]
    for x in texty:
        for l in {z[0].strip().lower() for z in x["L"]}: cnt[l] = cnt.get(l, 0) + 1
    furn = {l for l, c in cnt.items() if len(texty) >= 8 and c >= max(6, 0.3 * len(texty))}
    for x in items:
        if furn and x["L"]:
            L = [z for z in x["L"] if z[0].strip().lower() not in furn]; x.update(L=L, words=words(L), title=title(L), text="\n".join(z[0] for z in L))
            if x["kind"] == "slide" and len(x["words"]) < 2 and not x["session"]: x["kind"] = "image"
        if x["kind"] in ("slide", "image") and x["gray"] > 0.8 and x["mid"] > 0.25 and len(x["words"]) < 8: x.update(kind="scan", L=[], words=[], title="", text="")  # a grey picture with next to no words is a scan, not a slide
    # a live-screen session that is already covered by the pictures taken inside it adds nothing
    def cov(x): return sum(max(0, min(x["end"], y["end"]) - max(x["start"], y["start"])) for y in items if y is not x and not y["session"]) / max(1, x["end"] - x["start"])
    items = [x for x in items if not (x["session"] and x["kind"] == "footage" and cov(x) > 0.5)]
    # slides: keep the fullest version of a slide that builds up, and one copy of a slide shown again
    out = []
    for x in items:
        if x["kind"] == "slide":
            hit = None
            for y in [z for z in out if z["kind"] == "slide"][::-1][:60]:
                keep = np.kron(~(y["mov"] | x["mov"]), np.ones((45 // BY + 1, 80 // BX), bool))[:45, :80] if x["mov"].any() or y["mov"].any() else np.ones((45, 80), bool); ga, gb = (y["g"][keep], x["g"][keep]) if keep.sum() > 400 else (y["g"], x["g"]); dup, build = same(y["words"], x["words"], ga, gb); back = not dup and not build and same(x["words"], y["words"], gb, ga)[1]; near = y is out[-1] or x["start"] - y["end"] < 1.5
                if dup or (near and (build or back)): hit = (y, build); break
            if hit:
                y, build = hit; near = x["start"] - y["shown"][-1][1] < 1.5
                if near: y["shown"][-1][1] = x["end"]
                else: y["shown"].append([x["start"], x["end"]])
                if build or (len(x["words"]) > len(y["words"])): y.update({k: x[k] for k in ("words", "title", "text", "g", "im", "at")})
                y["inset"] = y["inset"] or x["inset"]; y["insets"] += [[x["start"], x["end"]]] if x["inset"] else []; y["end"] = max(y["end"], x["end"]) if near else y["end"]; continue
        elif out and out[-1]["kind"] == x["kind"] and not x["session"] and not out[-1]["session"] and 0 <= x["start"] - out[-1]["end"] < 1.5 and (x["kind"] not in ("image", "scan") or float(np.abs(x["g"].astype(np.int16) - out[-1]["g"].astype(np.int16)).mean()) < (12 if x["kind"] == "image" else 3.5)):
            y = out[-1]; big = x["end"] - x["start"] > y["end"] - y["start"]; y["end"] = x["end"]; y["shown"][-1][1] = x["end"]
            if big: y.update({k: x[k] for k in ("im", "g", "at", "title", "text", "words")})
            continue
        x["shown"] = [[x["start"], x["end"]]]; x["insets"] = [[x["start"], x["end"]]] if x["inset"] else []; out.append(x)
    import cv2
    res = []; c = {"slide": 0, "surgery": 0, "speaker": 0, "footage": 0, "image": 0, "scan": 0}
    for x in out:
        c[x["kind"]] += 1; f = f"{x['kind']}{c[x['kind']]:04d}.jpg"; open(os.path.join(outdir, f), "wb").write(x["im"]); th = cv2.imdecode(np.frombuffer(x["im"], np.uint8), cv2.IMREAD_COLOR); k = 400 / th.shape[1]; cv2.imwrite(os.path.join(outdir, "t_" + f), cv2.resize(th, (400, max(2, int(th.shape[0] * k))), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 80])
        res.append({k: x[k] for k in ("kind", "start", "end", "at", "title", "text", "shown", "inset", "insets", "session")} | {"file": f})
    return res
def scanlike(s):  # CT, MRI or a viewer window: grey with many mid tones, either with a dark surround or zoomed in to fill the screen
    return s["gray"] > 0.8 and ((s["mid"] > 0.14 and s["dark"] > 0.12) or (s["mid"] > 0.4 and s["top"] < 0.75 and s["flat"] < 0.75))
def first_guess(s):
    if scanlike(s): return "scan"
    if s["b"] - s["a"] <= 3 and s["busy"] > 0.3: return "surgery" if s["tissue"] > 0.45 else "footage"
    if s["move"] < 0.16 and not (s["tissue"] > 0.6 and s["flat"] < 0.35 and s["move"] > 0.08): return "still"
    if s["flat"] > 0.55 and s["move"] < 0.45: return "still"
    return "surgery" if s["tissue"] > 0.45 or s["tmove"] > 0.55 else "footage"
def main():
    p = argparse.ArgumentParser(); [p.add_argument(a, required=True) for a in ("--video", "--out")]; p.add_argument("--dur", type=float, default=0); o = p.parse_args(); say(t="ready"); last = [0]
    def pr(m, x):
        if time.time() - last[0] > 1: last[0] = time.time(); say(t="prog", msg=m, share=round(min(1, x), 3))
    r = analyse(o.video, o.out, o.dur, pr); json.dump(r, open(os.path.join(o.out, "visuals.json"), "w", encoding="utf-8")); say(t="done", n=len(r))
if __name__ == "__main__":
    try: main()
    except Exception as e: import traceback; traceback.print_exc(); say(t="error", msg=f"{type(e).__name__}: {e}"[:600]); sys.exit(3)
