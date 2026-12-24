"""Sentences, chapters, pearls, rule-based drafts and the source check. No AI needed here."""
import re, math
from collections import Counter
from . import glossary as G
STOP = set("""a about above after again all also am an and any are as at be because been before being below between both but by can could did do does doing down during each few for from further get gets go goes going
got had has have having he her here hers him his how i if in into is it its just let like ll look make me more most my no nor not now of off on once one only or other our out over own really right same see she so
some such than that the their them then there these they thing things this those through to today too two under until up us use used very want was we well were what when where which while who why will with would yeah
you your okay ok actually basically kind sort know say said come take put lot little much many maybe first second next talk slide""".split())
def fmt(t):
    t = int(max(0, t)); return (f"{t//3600}:{t%3600//60:02d}:{t%60:02d}" if t >= 3600 else f"{t//60:02d}:{t%60:02d}")
def sentences(segs):
    out, buf, st = [], "", None
    for s in segs:
        txt = s["text"].strip()
        if not txt: continue
        n, pos = len(txt), 0
        parts = re.findall(r".+?(?:[.?!]+(?=\s|$)|$)", txt)
        for p in parts:
            a = s["start"] + (s["end"] - s["start"]) * pos / n; pos += len(p)
            b = s["start"] + (s["end"] - s["start"]) * min(pos, n) / n
            if st is None: st = a
            buf = (buf + " " + p.strip()).strip()
            if re.search(r"[.?!]$", buf) or len(buf) > 420:
                out.append({"start": st, "end": b, "text": buf}); buf, st = "", None
    if buf: out.append({"start": st, "end": segs[-1]["end"], "text": buf})
    return out
def toks(t):
    r = []
    for w in re.findall(r"[a-z][a-z\-]{2,}", t.lower()):
        if w in STOP: continue
        r.append(w[:-1] if w.endswith("s") and not w.endswith("ss") and len(w) > 4 and w not in G.WORDS else w)
    return r
def _title(sent, df, n):
    c = Counter()
    for s in sent:
        w = toks(s["text"])
        for x in w: c[x] += 1.0 * (2.2 if x in G.WORDS else 1)
        for a, b in zip(w, w[1:]):
            if re.search(re.escape(a) + r"\s+" + re.escape(b), s["text"].lower()): c[a + " " + b] += 2.0 + 1.6 * ((a in G.WORDS) + (b in G.WORDS))
    best = sorted(c, key=lambda k: -c[k] * math.log(1 + n / (1 + max(df.get(x, 0) for x in k.split()))))
    pick = []
    for k in best:
        if any(set(k.split()) & set(p.split()) for p in pick): continue
        pick.append(k)
        if len(pick) == 2: break
    t = ", ".join(pick)
    return (t[:1].upper() + t[1:]) if t else "Untitled section"
def chapters(sent):
    if not sent: return []
    total = sent[-1]["end"] - sent[0]["start"]; min_len = min(75.0, max(25.0, total / 6))
    V = [Counter(toks(s["text"])) for s in sent]
    df = Counter(w for v in V for w in v); n = len(sent); k = 6
    def cos(a, b):
        d = sum(a[w] * b[w] for w in a if w in b); m = math.sqrt(sum(x*x for x in a.values()) * sum(x*x for x in b.values()))
        return d / m if m else 0.0
    cuts = []
    for i in range(3, n - 2):
        a = sum(V[max(0, i-k):i], Counter()); b = sum(V[i:i+k], Counter())
        cue = 0.12 if re.match(r"(now|next|moving on|let us|let's|so the next|turning to|finally|to summari[sz]e|in summary)\b", sent[i]["text"].lower()) else 0
        gap = min(0.12, max(0, sent[i]["start"] - sent[i-1]["end"]) * 0.04)
        cuts.append((cos(a, b) - cue - gap, i))
    want = min(24, max(round(total / 240), min(3, int(total / 50))))
    chosen = []
    for sc, i in sorted(cuts):
        if len(chosen) >= want: break
        t = sent[i]["start"]
        if t - sent[0]["start"] < min_len or sent[-1]["end"] - t < min_len: continue
        if all(abs(t - sent[j]["start"]) >= min_len for j in chosen): chosen.append(i)
    b = [0] + sorted(chosen) + [n]
    return [{"start": sent[x]["start"], "end": sent[y-1]["end"], "title": _title(sent[x:y], df, n)} for x, y in zip(b, b[1:])]
CUES = [(r"\b(never|always|must|do not|don't|avoid|beware|danger|dangerous)\b", 4), (r"\b(remember|key|important|crucial|critical|pearl|pitfall|mistake|tip|trick|take.?home)\b", 3),
 (r"\b(landmark|first step|injury|risk|complication|sign|indication|contraindicat\w+|identify|preserve)\b", 2), (r"\b(should be|must be|within \w+ (minutes|hours|days)|gold standard|first line)\b", 2), (r"\b(because|therefore|which means|the reason)\b", 1), (r"\d", 1)]
def pearls(sent, n=12):
    r = []
    for i, s in enumerate(sent):
        t = s["text"]; w = len(t.split())
        if w < 6 or w > 48 or t.endswith("?"): continue
        sc = sum(p for rx, p in CUES if re.search(rx, t.lower())) + min(1.5, 0.5 * len({x for x in toks(t) if x in G.WORDS}))
        if re.match(r"(and|so|but|this|that|it|they|he|she)\b", t.lower()): sc -= 1.5
        if re.search(r"\b(thank you|subscribe|welcome|good (morning|evening|afternoon)|can you hear)\b", t.lower()): sc -= 6
        if re.search(r"\b(today|this (lecture|talk|video)|we (will )?(discuss|cover)|next slide|move to|moving on)\b", t.lower()): sc -= 4
        if sc >= 2.5: r.append((sc, i))
    r = sorted(r, key=lambda x: (-x[0], x[1]))[:n]
    return [dict(sent[i], idx=i, score=sc) for sc, i in sorted(r, key=lambda x: x[1])]
_NUM = {"one":"1","two":"2","three":"3","four":"4","five":"5","six":"6","seven":"7","eight":"8","nine":"9","ten":"10","twelve":"12","fifteen":"15","twenty":"20","thirty":"30","forty":"40","fifty":"50","sixty":"60","seventy":"70","eighty":"80","ninety":"90","hundred":"100"}
def _nums(t):
    t = t.lower().replace(",", ""); s = set(re.findall(r"\d+(?:\.\d+)?", t)); return s | {_NUM[w] for w in re.findall(r"[a-z]+", t) if w in _NUM}
def _canon(w): return G.us(w)
def check(text, src):
    """Compare a drafted post with the exact words it cites. Returns a list of plain-language warnings."""
    f = []; body = re.sub(r"^\s*\d+/\d*\s*", "", text)
    from . import guard
    said = _nums(src) | set(re.findall(r"\d+(?:\.\d+)?", guard.digits(src.lower().replace(",", ""), True)))
    miss = sorted(x for x in set(re.findall(r"\d+(?:\.\d+)?", body.lower().replace(",", ""))) | {guard._SAYN[w] for w in re.findall(r"[a-z]+", body.lower()) if w in guard._SAYN and w not in ("one", "half", "double", "twice", "triple")} if x not in said)
    if miss: f.append("Number not in the cited words: " + ", ".join(miss))
    a = set(re.findall(r"[a-z]+", body.lower())); b = set(re.findall(r"[a-z]+", src.lower()))
    neg = {"never","not","no","avoid","contraindicated","don","cannot","without"}
    cs = set(guard.critical(src)); sw = {G.us(w) for w in b}
    d = sorted({w for w in guard.critical(body) if w not in cs and w not in neg and w not in guard.NEG and (guard.strong(w) or guard.twins(w) & sw)} | {w for w in a - b if any(w in guard.twins(x) for x in b)})
    if d: f.append("Direction or strength word not in the cited words: " + ", ".join(d))
    if bool(a & neg) != bool(b & neg) and not guard.polarity_ok(body, src): f.append("The post and the cited words differ on a negative (not / never / avoid)")
    cb = {_canon(w) for w in b}
    t = sorted(w for w in a if (w in G.WORDS or G.is_medical(w)) and len(w) > 4 and w not in d and w not in guard.NEG and not any(guard.variant(w, x) for x in b))
    if t: f.append("Medical term not in the cited words: " + ", ".join(t))
    f += guard.restated(body, src)
    if G.doubtful(src): f.append("Source contains a doubtful word: " + ", ".join(h for h, _ in G.doubtful(src)))
    return f
def rule_posts(sent, limit, n):
    out = []
    for p in pearls(sent, n):
        t = re.sub(r"^(and|so|but|now|okay|remember that|remember)[, ]+", "", p["text"], flags=re.I); t = t[:1].upper() + t[1:]
        out.append({"text": t, "src": [p["idx"]]})
    return out
def finish(posts, sent, limit, credit, kind, flags=()):
    res = []; n = len(posts) + 1
    for i, p in enumerate(posts, 1):
        ids = [x for x in p.get("src", []) if isinstance(x, int) and 0 <= x < len(sent)]
        txt = re.sub(r"\s+", " ", str(p.get("text", ""))).strip()
        if kind == "thread": txt = f"{i}/{n} {txt}"
        w = check(txt, " ".join(sent[x]["text"] for x in ids)) if ids else ["No source line given: treat as unverified"]
        for x in ids:
            for t, f in flags:
                if sent[x]["start"] - 8 <= t <= sent[x]["end"] and f["heard"].split(" ")[0] in sent[x]["text"].lower(): w.append(f"The second listener heard \"{f['other'] or 'nothing'}\" where the transcript says \"{f['heard'] or 'nothing'}\"")
        if limit and len(txt) > limit: w.append(f"{len(txt)} characters, over the {limit} limit")
        res.append({"text": txt, "t": sent[ids[0]]["start"] if ids else None, "source": " ".join(sent[x]["text"] for x in ids), "warn": w})
    last = f"Source: {credit}" if credit else "Source: [add speaker and lecture]"
    last = (f"{n}/{n} " if kind == "thread" else "") + last + " #ENTwithPiyush"
    res.append({"text": last, "t": None, "source": "", "warn": [] if credit else ["Add who gave this lecture before posting"]})
    return res
_TS = r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:[.,]\d+)?"
def parse_transcript(text):
    """[(start, end, text)] from YouTube's transcript panel (time and words on one line or alternating), SRT or VTT."""
    out, t = [], None
    sec = lambda m: int(m[1] or 0) * 3600 + int(m[2]) * 60 + int(m[3])
    for l in text.replace("\r", "").split("\n"):
        l = l.strip()
        if not l or l == "WEBVTT": continue
        m = re.match(_TS + r"\s*-->", l)
        if m: t = sec(m); out.append([t, ""]); continue
        m = re.match(r"\[?" + _TS + r"\]?(?:\s*(?:\d+ (?:hours?|minutes?|seconds?),? ?)+)?\s*(.*)$", l)
        if m: t = sec(m); out.append([t, m[4]]); continue
        if t is None or re.fullmatch(r"\d+", l) and out and out[-1][1]: continue
        if out: out[-1][1] = (out[-1][1] + " " + re.sub(r"<[^>]+>", "", l)).strip()
    out = [x for x in out if x[1].strip() and not re.fullmatch(r"\[[^\]]*\]", x[1].strip())]
    if len(out) < 2: return []
    r = []
    for i, (a, w) in enumerate(out): b = out[i + 1][0] if i + 1 < len(out) else a + max(2, len(w.split()) / 2.5); r.append((float(a), float(min(max(b, a + .5), a + 30)), w))
    return r
