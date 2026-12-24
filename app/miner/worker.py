"""Separate process that owns the speech model, so a driver crash can never take the app down.
Prints '@@{json}' lines. Resumes from --start seconds."""
import argparse, json, re, sys, time, zlib
import numpy as np
SR = 16000
def say(**k): sys.stdout.write("@@" + json.dumps(k, ensure_ascii=True) + "\n"); sys.stdout.flush()
def load(model, device, cache):
    import openvino_genai as g
    tries = [{"CACHE_DIR": cache}, {}]
    if device == "NPU": tries = [{"CACHE_DIR": cache}, {"CACHE_DIR": cache, "STATIC_PIPELINE": True}, {"STATIC_PIPELINE": True}, {}]
    err = None
    for kw in tries:
        try: return g.WhisperPipeline(model, device, **kw), kw
        except Exception as e: err = e
    raise err
def next_cut(x, a, lo=18.0, hi=28.5):
    """End of the next window: the quietest point between lo and hi seconds."""
    if len(x) - a <= int(hi * SR): return len(x)
    z = x[a + int(lo*SR): a + int(hi*SR)].astype(np.float32); h = SR // 20; k = len(z) // h
    e = np.convolve((z[:k*h].reshape(k, h) ** 2).mean(1), np.ones(6) / 6, "same")
    return a + int(lo*SR) + int(e[3:-3].argmin() + 3) * h
def speech(w, floor):
    h = SR // 50; k = len(w) // h
    if k < 5: return False
    r = np.sqrt((w[:k*h].reshape(k, h) ** 2).mean(1)); return float((r > floor).mean()) > 0.03
def looped(t):
    b = t.encode(); return len(b) > 120 and len(b) / len(zlib.compress(b)) > 2.6
def collapse(t, keep=2):
    """Cut a phrase repeated over and over (a known Whisper fault) down to one copy. Returns (text, was_cut)."""
    w = t.split(); k = [re.sub(r"\W", "", x.lower()) for x in w]; out, i, cut = [], 0, False
    while i < len(w):
        for n in range(1, 13):
            r = 1
            while i + (r + 1) * n <= len(w) and k[i + r*n:i + (r+1)*n] == k[i:i+n]: r += 1
            if r > (keep + 2 if n == 1 else keep) and any(k[i:i+n]): out += w[i:i+n]; i += r * n; cut = True; break
        else: out.append(w[i]); i += 1
    return " ".join(out), cut
COMMON = set("the a an of and or in is are was were to with by for on at this that it be as from may can not no if then has have had we you they i he she its which than lecture discussed discuss today cover covered treated described surgery disease acute".split())
def leaked(text, hint, plain):
    """True if a phrase from the vocabulary hint turned up in text although the same sound, heard without the hint, has nothing like it.
    plain is a function returning the un-hinted transcript; it is only called when a hint phrase is present."""
    import difflib
    tok = lambda t: re.findall(r"[a-z0-9]+", t.lower()); H = tok(hint); T = tok(text)
    grams = {tuple(H[i:i+3]) for i in range(len(H) - 2) if any(w not in COMMON for w in H[i:i+3])}
    hits = [i for i in range(len(T) - 2) if tuple(T[i:i+3]) in grams]
    if not hits: return False
    P = tok(plain())
    for i in hits:
        g = " ".join(T[i:i+3]); best = max((difflib.SequenceMatcher(None, g, " ".join(P[j:j+n])).ratio() for n in (2, 3, 4) for j in range(max(0, i - 25), min(len(P), i + 25))), default=0)
        if best < 0.62: return True
    return False
def main():
    p = argparse.ArgumentParser()
    for a in ("--pcm", "--model", "--device", "--cache"): p.add_argument(a, required=True)
    p.add_argument("--start", type=float, default=0); p.add_argument("--hot", default=""); p.add_argument("--lang", default=""); p.add_argument("--bench", action="store_true"); p.add_argument("--need-hints", action="store_true"); p.add_argument("--spec", default=""); p.add_argument("--words", default="")
    o = p.parse_args(); t0 = time.time()
    x = np.memmap(o.pcm, dtype="<i2", mode="r"); pipe, kw = load(o.model, o.device, o.cache); say(t="ready", load=round(time.time() - t0, 1), opts=sorted(kw))
    c = pipe.get_generation_config(); c.return_timestamps = True; c.max_new_tokens = 440
    if o.lang and c.is_multilingual: c.language = f"<|{o.lang}|>"; c.task = "transcribe"
    s = np.sqrt((np.asarray(x[:len(x)//800*800]).astype(np.float32).reshape(-1, 800) / 32768) ** 2).mean(1)
    floor = max(0.0015, min(0.01, 0.12 * float(np.percentile(s, 95)))); hot = o.hot.strip()
    if o.spec:  # specialty name, "off", "general" or "auto" (listen to a few spread-out windows first, without hints)
        from . import glossary as G
        spec = o.spec
        if spec == "auto":
            got = []
            for f in np.linspace(0.05, 0.85, 6 if len(x) > 600 * SR else 3):
                z = np.asarray(x[int(f * len(x)):int(f * len(x)) + 28 * SR]).astype(np.float32) / 32768
                if len(z) > SR and speech(z, floor):
                    q = pipe.generate(z, c).texts[0]
                    if not looped(q): got.append(q)
            smp = " ".join(got); spec = G.detect(smp) or ("general" if len({w for w in re.findall(r"[a-z]{5,}", smp.lower()) if G.is_medical(w)}) >= 5 else "off")
        say(t="spec", name=spec); hot = G.hint(o.words, spec)
    if o.bench:
        w = np.asarray(x[:30*SR]).astype(np.float32) / 32768; pipe.generate(w, c); n = 4; t = time.time()
        for _ in range(n): r = pipe.generate(w, c)
        dt = (time.time() - t) / n; say(t="bench", secs=dt, speed=len(w) / SR / dt, text=str(r.texts[0])[:300]); return
    a = int(o.start * SR); t1 = time.time(); a0 = a
    while a < len(x):
        b = next_cut(x, a); w = np.asarray(x[a:b]).astype(np.float32) / 32768; segs = []; flag = ""
        if speech(w, floor):
            def go(h):
                c.hotwords = h or None; return pipe.generate(w, c)
            try: r = go(hot)
            except Exception as e:
                if not hot: raise
                if o.need_hints: raise RuntimeError("NOHINT " + str(e)[:200])
                say(t="note", msg=f"{o.device} cannot use the medical vocabulary, so this transcript was made without it. In Engine, choose Best accuracy and transcribe again."); hot = ""; r = go("")
            if hot and (looped(r.texts[0]) or collapse(r.texts[0])[1]): r = go("")
            if hot:
                box = []
                def plain(): box.append(go("")); return box[0].texts[0]
                if leaked(r.texts[0], hot, plain): r = box[0]
            if looped(r.texts[0]) or collapse(r.texts[0])[1]: flag = "loop"
            dur = len(w) / SR
            for k in (r.chunks or []):
                s0 = min(dur, max(0, k.start_ts)); e0 = k.end_ts if k.end_ts > 0 else dur
                txt = collapse(re.sub(r"\[[^\]]*\]?", " ", k.text).strip())[0]
                if txt and not (len(segs) > 1 and segs[-1][2] == segs[-2][2] == txt): segs.append([round(a/SR + s0, 2), round(a/SR + min(dur, max(e0, s0 + .1)), 2), txt])
            if not r.chunks and r.texts[0].strip(): segs = [[a/SR, b/SR, collapse(r.texts[0].strip())[0]]]
        el = time.time() - t1
        say(t="win", start=a/SR, end=b/SR, segs=segs, flag=flag, speed=round((b - a0) / SR / el, 1) if el > 0 else 0); a = b
    say(t="done")
if __name__ == "__main__":
    try: main()
    except Exception as e: say(t="error", msg=f"{type(e).__name__}: {e}"[:600]); sys.exit(3)
