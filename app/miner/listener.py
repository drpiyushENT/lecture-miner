"""Second listeners, on the processor. They cross-check the transcript; they do not write it.
parakeet: NVIDIA Parakeet TDT 0.6B v2 (strong on Indian English, judges numbers, sides, negatives and terms).
medasr:   Google MedASR (trained on US doctors' dictation; judges terms and sides only, its numbers were unreliable in tests)."""
import argparse, os, re, sys, time
import numpy as np
from .worker import SR, next_cut, say, speech, collapse
def sentences(tokens, times, off, end):
    out, buf, st = [], "", None
    for i, (k, t) in enumerate(zip(tokens, times)):
        if st is None: st = t
        buf += k; nxt = times[i + 1] if i + 1 < len(times) else end - off
        if (re.search(r"[.?!]$", buf) and (i + 1 == len(tokens) or tokens[i + 1].startswith(" "))) or (nxt - t > 1.2) or (len(buf) > 160 and i + 1 < len(tokens) and tokens[i + 1].startswith(" ")):
            if buf.strip(): out.append([round(off + st, 2), round(min(end, off + min(nxt, t + .6)), 2), collapse(buf.strip())[0]])
            buf, st = "", None
    if buf.strip(): out.append([round(off + st, 2), round(end, 2), collapse(buf.strip())[0]])
    return out
def main():
    p = argparse.ArgumentParser(); [p.add_argument(a, required=True) for a in ("--pcm", "--model", "--kind")]; o = p.parse_args(); t = time.time()
    import sherpa_onnx as S
    f = lambda n: os.path.join(o.model, n); th = max(2, min(4, (os.cpu_count() or 4) // 2))
    if o.kind == "parakeet": r = S.OfflineRecognizer.from_transducer(encoder=f("encoder.int8.onnx"), decoder=f("decoder.int8.onnx"), joiner=f("joiner.int8.onnx"), tokens=f("tokens.txt"), model_type="nemo_transducer", num_threads=th)
    else: r = S.OfflineRecognizer.from_medasr_ctc(model=f("model.int8.onnx"), tokens=f("tokens.txt"), num_threads=th)
    x = np.memmap(o.pcm, dtype="<i2", mode="r"); say(t="ready", load=round(time.time() - t, 1)); a = 0
    while a < len(x):
        b = next_cut(x, a); w = np.asarray(x[a:b]).astype(np.float32) / 32768; txt = ""; segs = []
        if speech(w, .0015):
            s = r.create_stream(); s.accept_waveform(SR, w); r.decode_stream(s); txt = re.sub(r"\[[^\]]*\]?|</?s>", " ", s.result.text).strip()
            if o.kind == "parakeet": segs = sentences(s.result.tokens, s.result.timestamps, a / SR, b / SR)
        say(t="second", start=a / SR, end=b / SR, text=collapse(txt)[0], segs=segs); a = b
    say(t="done")
if __name__ == "__main__":
    try: main()
    except Exception as e: say(t="error", msg=f"{type(e).__name__}: {e}"[:600]); sys.exit(3)
