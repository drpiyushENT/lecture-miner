"""One validator for every path that can change or restate words: repairs, second passes, captions, models, drafted notes.
A change is 'risky' when it alters, moves, adds or drops a number, a unit, a sign, a side or direction, a negative, a comparison (< >),
an order word (first/second), a strength or frequency word (all/most/must/usually), a timing word, or one of a pair of opposites
(present/absent, pre-/post-, intra-/extra-, common/uncommon).
Risky changes are never applied automatically: a person decides."""
import difflib, functools, os, re
from collections import Counter
from . import glossary as G
_LONG = {"millimeter": "mm", "centimeter": "cm", "meter": "m", "kilometer": "km", "milliliter": "ml", "deciliter": "dl", "liter": "l", "microgram": "mcg", "milligram": "mg", "gram": "g", "kilogram": "kg", "decibel": "db", "hertz": "hz", "kilohertz": "khz", "megahertz": "mhz", "microliter": "\u00b5l", "nanogram": "ng", "millisecond": "ms", "millisievert": "msv", "milligray": "mgy", "gray": "gy", "joule": "j", "watt": "w", "volt": "v"}
UNITS = r"(?:milli|centi|kilo|deci|micro)?(?:met(?:er|re)s?|lit(?:er|re)s?|grams?)|nanograms?|decibels?|(?:kilo|mega)?hertz|milliseconds?|millisieverts?|(?:milli)?grays?|joules?|watts?|volts?|\u00b5l|\u03bcl|ng|j|w|v|mm|cm|m|km|ml|l|dl|mcg|\u00b5g|\u03bcg|ug|mg|g|kg|iu|units?|%|percent|degrees?|\u00b0c?|hours?|hrs?|h|minutes?|mins?|seconds?|secs?|s|ms|days?|weeks?|months?|years?|mgy|msv|gy|hu|kv|kvp|mas|db|hz|khz|mhz|tesla|t|slices?|fold|times|x|\u00d7|cases?|patients?|words?|lines?|runs?|steps?|items?|files?|tools?|dollars?|rupees?"
QTY = re.compile(r"(?<![\w.])([$\u20b9\u00a3\u20ac]?\d[\d,]*(?:\.\d+)?)(?:\s?(-|\u2013|to)\s?(\d[\d,]*(?:\.\d+)?))?(?:\s?(%|\u00d7)|\s?(" + UNITS + r")(?![\w]))?", re.I)
_U = {"percent": "%", "x": "\u00d7", "times": "\u00d7", "fold": "\u00d7", "\u03bcg": "mcg", "\u00b5g": "mcg", "ug": "mcg", "hrs": "hour", "hr": "hour", "h": "hour", "mins": "minute", "min": "minute", "secs": "second", "sec": "second", "s": "second"}
NEG = {"not", "no", "never", "without", "cannot", "cant", "dont", "doesnt", "didnt", "isnt", "arent", "wont", "shouldnt", "mustnt", "avoid", "neither", "nor", "none", "contraindicated", "stop", "non"}
POLAR = {"always", "only", "except", "unless", "before", "after", "above", "below", "more", "less", "greater", "fewer", "increase", "increased", "increases", "decrease", "decreased", "decreases", "higher", "lower", "maximum", "minimum", "at least", "at most", "positive", "negative"}
# Words whose presence changes what a sentence claims. STRONG ones are also checked in drafted text; WEAK ones only when a change touches them.
STRONG = set("""first second third fourth fifth sixth seventh eighth ninth tenth primary secondary tertiary once thrice
all most few every both either must usually rarely seldom often sometimes occasionally frequently
upper lower superficial deep dorsal ventral cranial caudal rostral central peripheral internal external inner outer inside outside ascending descending upward downward
present absent benign malignant acute chronic normal abnormal safe unsafe dangerous common uncommon rare
systolic diastolic afferent efferent abduction adduction flexion extension inspiration expiration inspiratory expiratory sensory motor conductive sensorineural arterial venous artery vein
early late mild moderate severe partial complete incomplete total subtotal major minor septic aseptic""".split())
TIME = set("hour hours minute minutes day days week weeks month months year years night nights dose doses".split())  # critical after 'per', 'every', 'each', 'a': 5 mg per day
WEAK = set("""some many several each should may might commonly generally typically mostly mainly over under high low behind beneath forward backward
open closed rise rises rising fall falls falling raise raised reduce reduced reduces gain loss male female adult adults child children
start begin continue discontinue include exclude including excluding with per daily weekly monthly hourly nightly
large small long short wide narrow thick thin fast slow strong weak full empty good bad poor better worse best worst true false same different
give withhold add remove single""".split())
_PAIR = {"hyper": ("hypo",), "hypo": ("hyper",), "inter": ("intra",), "intra": ("inter", "extra"), "extra": ("intra",), "pre": ("post",), "post": ("pre",), "supra": ("infra", "sub"), "infra": ("supra",), "sub": ("supra", "super"), "super": ("sub", "infra"),
 "brady": ("tachy",), "tachy": ("brady",), "macro": ("micro",), "micro": ("macro",), "endo": ("exo", "ecto"), "exo": ("endo",), "ecto": ("endo",), "ab": ("ad", ""), "ad": ("ab",), "ex": ("in",), "in": ("ex", ""), "im": ("ex", ""),
 "un": ("",), "non": ("",), "dis": ("",), "ir": ("",), "il": ("",), "a": ("",), "an": ("",), "anti": ("",), "mal": ("",), "dys": ("eu", ""), "mono": ("poly", "bi"), "poly": ("mono", "oligo"), "oligo": ("poly",), "uni": ("bi",), "bi": ("uni", "mono"), "ante": ("post", "retro"), "retro": ("ante",)}
@functools.lru_cache(100000)
def twins(w):
    """Other real words that differ from this one only by an opposite prefix: preoperative/postoperative, common/uncommon, intracranial/extracranial."""
    out = set()
    for p, alts in _PAIR.items():
        rest = w[len(p):]
        if w.startswith(p) and len(rest) >= (7 if p in ("a", "an") else 5 if "" in alts else 4):
            out |= {q + rest for q in alts if q + rest != w and G.known(q + rest) and (q or rest in G.english() or G.us(rest) in G.medical())}
    return frozenset(out)
@functools.lru_cache(100000)
def cls(w):
    """The critical token for a word, or '' when the word carries no direction, order, strength, timing or opposite."""
    if w in NEG or w in POLAR or w in G.DIRECTION or w in STRONG or w in WEAK or w.startswith(("hyper", "hypo")): return w
    if w.endswith("ly") and (w[:-2] in G.DIRECTION or w[:-2] in STRONG or w[:-2] in WEAK): return w[:-2]
    return w if twins(w) else ""
def strong(tok):
    """Tokens a drafted sentence may not introduce unless the cited words have them."""
    return tok[:1] in "<>\u2264\u2265\u00b1" or tok in G.DIRECTION or tok in STRONG or tok in POLAR or tok.startswith(("hyper", "hypo"))
def variant(a, b):
    """Two forms of one word (plural, tense, adjective), not two different words."""
    a, b = G.us(a), G.us(b)
    if a == b: return True
    s, l = sorted((a, b), key=len)
    if l.startswith(s) and l[len(s):] in ("s", "es", "d", "ed", "ing", "ly", "al", "ally", "n"): return True
    n = len(os.path.commonprefix([a, b]))
    return len(s) >= 5 and n >= max(4, 0.7 * len(s)) and len(s) / len(l) >= 0.6 and not (cls(a) or cls(b))
_JOIN = re.compile(r"\b(infra|supra|inter|intra|extra|hyper|hypo|pre|post|sub|non|anti|peri|para|endo|trans|retro|micro|macro)[ -]([a-z]{4,})")
def _expand(t):
    t = re.sub(r"\b(can|do|does|did|is|are|was|were|wo|should|must|could|would|has|have)n'?t\b", r"\1 not", t.lower().replace("\u2019", "'")).replace("cannot", "can not")
    return _JOIN.sub(lambda m: m[1] + m[2] if cls(m[2]) == "" and G.known(m[1] + m[2]) else m[0], t)
def unit(u):
    u = (u or "").lower(); u = re.sub(r"(met|lit)res?$", r"\1er", u); u = _U.get(u, u); u = u[:-1] if len(u) > 3 and u.endswith("s") else u; return _LONG.get(u, u)
_SAYN = dict(G._N, thirteen="13", fourteen="14", sixteen="16", seventeen="17", eighteen="18", nineteen="19", hundred="100", thousand="1000", half="0.5", twice="2", double="2", triple="3")
_WORDN = re.compile(r"\b(" + "|".join(sorted(_SAYN, key=len, reverse=True)) + r")\b(?=\s?(?:%|(?:" + UNITS + r")\b))", re.I)
def digits(text, every=False):
    """'five mm' -> '5 mm'. With every=True, all spelled numbers, whether or not a unit follows."""
    return re.sub(r"\b(" + "|".join(sorted(_SAYN, key=len, reverse=True)) + r")\b", lambda m: _SAYN[m[1].lower()], text, flags=re.I) if every else _WORDN.sub(lambda m: _SAYN[m[1].lower()], text)
def sign(text, i):
    """'-' when the number starting at i is written or spoken as negative (-5, minus 5, negative 5); a range or a hyphenated name is not."""
    if i and text[i - 1] in "-\u2212\u2013" and (i == 1 or not re.match(r"[\w)\]%\u00b0]", text[i - 2])): return "-"
    return "-" if re.search(r"\b(?:minus|negative)\s+$", text[:i], re.I) else ""
def quantities(text):
    """Every number as it occurs: {'value' (as written), 'num', 'to' (range end), 'unit' (normalised), 'at' (position)}."""
    out = []
    for m in QTY.finditer(text):
        u = unit(m[4] or m[5]); out.append({"value": sign(text, m.start()) + re.sub(r"\s+", " ", m[0]).strip(), "num": sign(text, m.start()) + m[1].replace(",", "").lstrip("$\u20b9\u00a3\u20ac"), "to": (m[3] or "").replace(",", ""), "unit": u, "money": m[1][0] in "$\u20b9\u00a3\u20ac", "at": m.start()})
    return out
def critical(text):
    """The meaning-bearing tokens of a passage, in order, with sentence breaks kept so that a moved negative shows."""
    t = digits(_expand(text))
    out = []; q = {m.start(): m for m in QTY.finditer(t)}; i = 0
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?|[a-z]+(?:'[a-z]+)?|[.;!?]|[<>\u2264\u2265\u00b1]", t):
        if m.start() < i: continue
        w = m[0]
        if m.start() in q:
            x = q[m.start()]; out.append("#" + sign(t, x.start()) + x[1].replace(",", "") + ("-" + x[3] if x[3] else "") + unit(x[4] or x[5])); i = x.end(); continue
        if w in ".;!?":
            if out and out[-1] != "|": out.append("|")
        elif w in _SAYN: out.append("#" + sign(t, m.start()) + _SAYN[w])
        elif w == "negative" and re.match(r"\s+(?:\d|(?:" + "|".join(_SAYN) + r")\b)", t[m.end():]): continue  # part of the number that follows
        elif w in "<>\u2264\u2265\u00b1": out.append(w)
        elif (c := cls(w)): out.append(c)
        elif w in TIME and re.search(r"\b(?:per|every|each|a|an)\s+$", t[:m.start()]): out.append(w)
    while out and out[-1] == "|": out.pop()
    return out
_ART = {"a", "an", "the", "um", "uh", "so", "well"}
def whole(heard):
    """Pattern for this exact wording in a line: '5' is not found inside '5.5', '-5' or '3-5', and '-5' and '80%' are found at all."""
    w = heard.split(); num = w[0][:1].isdigit()
    return (r"(?<![\w.\-\u2212\u2013])" if num else r"(?<!\w)") + r"\W+".join(map(re.escape, w)) + r"(?!\w|\.\d)"
def words(text):
    return [G.us(w) for w in re.findall(r"[a-z]+|\d+(?:\.\d+)?|[<>\u2264\u2265\u00b1]", _expand(text))]
def relocated(before, after):
    """Words taken out of one place and put back in another: the sign that a number, side or negative now belongs to something else."""
    a, b = words(before), words(after); out, inn = Counter(), Counter()
    for op, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal": out.update(a[i:j]); inn.update(b[k:l])
    return sorted(w for w in out & inn if w not in _ART)
def risky(before, after):
    """'' when every critical token stays where it was and keeps the words it belongs to, else a short reason."""
    a, b = critical(before), critical(after)
    if a == b: return f"moves words around a number, side or negative ({', '.join(m[:4])})" if a and (m := relocated(before, after)) else ""
    A, B = [x for x in a if x != "|"], [x for x in b if x != "|"]
    if sorted(A) != sorted(B):
        d = sorted(set(A) ^ set(B)) or sorted(A)
        kind = "a number or unit" if any(x[0] == "#" for x in d) else "a negative" if any(x in NEG for x in d) else "a side or direction" if any(x in G.DIRECTION for x in d) else "a word that changes the meaning"
        return f"changes {kind} ({', '.join(x.lstrip('#') for x in d[:4])})"
    return "moves a number, side or negative to a different place"
def clauses(text): return [c for c in re.split(r"(?:[;!?]|\.(?!\d))+", text.lower().replace("\u2019", "'")) if re.search(r"[a-z0-9]", c)]
def _toks(c):
    c = re.sub(r"\b(can|do|does|did|is|are|was|were|wo|should|must|could|would)n'?t\b", r"\1 not", c).replace("cannot", "can not"); w = re.findall(r"[a-z0-9]+", c)
    return {x for x in w if x not in NEG and x not in ("do", "does", "did", "can", "the", "to", "is", "are")}, any(x in NEG for x in w)
_SKIP = _ART | {"to", "is", "are", "was", "were", "be", "do", "does", "did", "can", "of", "in", "on", "at", "for", "with", "that", "this", "it", "its", "has", "have", "then", "there"}
def parts(text):
    """Each statement in a passage as (its subject words, the numbers/sides/strength words said about them, whether it is negated)."""
    out = []; t = digits(text.lower().replace("\u2019", "'"))
    for c in re.split(r"(?:[;!?:]|[.,](?!\d))+|\b(?:and|but|while|whereas|or|though|although)\b", t):
        k = [x for x in critical(c) if x != "|"]; w = re.findall(r"[a-z]+", QTY.sub(" ", " ".join(re.sub(r"\b(can|do|does|did|is|are|was|were|wo|should|must|could|would|has|have)n'?t\b", r"\1 not", c).replace("cannot", "can not").split())))
        body = {G.us(x) for x in w if x not in _SKIP and x not in NEG and x not in POLAR and x not in G.DIRECTION and x not in STRONG and x not in WEAK and x not in _SAYN and x != "minus"}
        if body: out.append((frozenset(body), frozenset(x for x in k if x not in NEG), any(x in NEG for x in k)))
    return out
def _listed(q, text):
    """In '5 and 6 mm' the first number shares the unit of the second."""
    for x, y in zip(reversed(q[:-1]), reversed(q[1:])):
        gap = text[x["at"] + len(x["value"].lstrip("-")):y["at"]]
        if not x["unit"] and y["unit"] and re.fullmatch(r"\s*(?:,|and|or|to|by|,\s*and|,\s*or)\s*", gap, re.I): x["unit"] = y["unit"]
    return q
def restated(text, src):
    """Warnings for a drafted sentence checked against the exact words it cites: changed units or signs, and numbers, sides or negatives that now belong to something else."""
    f = []; td, sd = re.sub(r"\b(" + "|".join(k for k in _SAYN if k not in ("one", "half", "twice", "double", "triple")) + r")\b", lambda m: _SAYN[m[1].lower()], digits(text), flags=re.I), digits(src, True); S = _listed(quantities(sd), sd)
    for x in _listed(quantities(td), td):
        same = [y for y in S if y["num"] == x["num"] and y["to"] == x["to"]]; flip = [y for y in S if y["num"].lstrip("-") == x["num"].lstrip("-") and y["to"] == x["to"]]
        if same and all(y["unit"] != x["unit"] for y in same): f.append(f"Unit differs from the cited words: {x['value']} (source: {same[0]['value']})")
        elif flip and not same: f.append(f"Plus or minus sign differs from the cited words: {x['value']} (source: {flip[0]['value']})")
    C, sc = clauses(src), [_toks(c) for c in clauses(src)]
    for c in clauses(text):
        t, n = _toks(c)
        if not t or not sc: continue
        best = max(sc, key=lambda y: len(t & y[0]) / max(1, len(t | y[0])))
        if len(t & best[0]) / max(1, len(t | best[0])) >= 0.6 and best[1] != n and not any(y[0] == best[0] and y[1] == n for y in sc): f.append("A negative sits on a different statement than in the cited words: \u201c" + c.strip()[:60] + "\u201d"); break
    P = parts(src); everywhere = {k for _, ks, _ in P for k in ks}; moved = ""
    for body, crit, neg in parts(text):
        if not P: break
        top = max(len(body & p[0]) / len(body) for p in P)
        if top < 0.6: continue
        near = [p for p in P if len(body & p[0]) / len(body) == top]
        if any(crit <= p[1] and neg == p[2] for p in near): continue
        x = sorted((crit - near[0][1]) & everywhere)
        if x or (len(body) > 1 and all(neg != p[2] for p in near)): moved = ", ".join(v.lstrip("#") for v in x) or "not"; break
    if not moved:
        for c in clauses(text):
            a = Counter(words(c))
            if not critical(c) or any(words(c) == words(s) for s in C): continue
            q = parts(c)  # two or more statements, each with one number or side and each found as said: the order may differ
            if len(q) > 1 and all(len(k) <= 1 and any(b <= p[0] and k <= p[1] and g == p[2] for p in P) for b, k, g in q): continue
            for s in C + [x for s in C for x in re.split(r",|\b(?:and|but|while|whereas|or|though|although)\b", s) if x.strip() and x != s]:
                b = Counter(words(s))
                if sum((a & b).values()) / max(1, sum((a | b).values())) >= 0.85 and (r := relocated(s, c)) and not _harmless(s, c, r): moved = ", ".join(r[:4]); break
            if moved: break
    if moved: f.append(f"A number, side or negative may be attached to something else than in the cited words ({moved})")
    if (d := differs(text, src)): f.append("Wording differs from the cited words: " + d)
    return f
_REL = {"than", "to", "from", "by", "versus", "vs", "between", "against", "into", "over", "under", "with", "without", "per", "do", "does", "did", "even", "just"}
def _harmless(s, c, moved):
    """One statement said again with a phrase moved to the other end, nothing it could re-attach to: 'On the left the canal is open' / 'The canal is open on the left'."""
    if len(parts(s)) != 1 or len(parts(c)) != 1: return False
    rel = lambda w: w in NEG or w in POLAR or w in G.DIRECTION or w in _REL or w[:1].isdigit() or w in _SAYN
    if any((w in NEG or w in POLAR or w in _REL) for w in moved) or sum(1 for w in moved if cls(w)) > 1: return False
    return not any(rel(w) for w in words(c) if w not in moved)
QUAL = {"always", "only", "never", "not", "no", "except", "unless", "must", "all", "every", "both", "without", "before", "after", "at", "per", "non"}
def _weighty(w): return bool(cls(w)) or w in TIME or w[:1].isdigit() or (len(w) > 3 and G.us(w) in G.medical())
def differs(text, src):
    """Where a drafted sentence follows a cited sentence closely but a word that matters was swapped, added or dropped."""
    raw = lambda c: re.findall(r"[a-z]+|\d+(?:\.\d+)?|[<>\u2264\u2265\u00b1]", _expand(digits(c, True))); S = [raw(s) for s in clauses(src)]; key = lambda r: [G.us(w) for w in r]
    for c in clauses(text):
        a = raw(c)
        if len(a) < 3 or not S: continue
        best = max(S, key=lambda s: difflib.SequenceMatcher(None, key(s), key(a), autojunk=False).ratio()); m = difflib.SequenceMatcher(None, key(best), key(a), autojunk=False)
        if m.ratio() < 0.6:  # the same words in another order: anything that matters and is new replaced something
            x, y = Counter(key(a)), Counter(key(best)); bag = max(S, key=lambda s: sum((x & Counter(key(s))).values()) / max(1, sum((x | Counter(key(s))).values()))); y = Counter(key(bag))
            new = [w for w in a if G.us(w) not in y and _weighty(w) and not any(variant(w, z) for z in bag)]
            if new and sum((x & y).values()) / max(1, sum((x | y).values())) >= 0.7: return "added \u201c" + " ".join(new) + "\u201d"
            continue
        for op, i, j, k, l in m.get_opcodes():
            if op == "equal": continue
            out, inn = best[i:j], a[k:l]
            if op == "delete":
                d = [w for w in out if w in QUAL and w not in a]
                if d and 0 < i and j < len(best): return "left out \u201c" + " ".join(d) + "\u201d"
                continue
            new = [w for w in inn if not any(variant(w, x) for x in best) and (_weighty(w) or (op == "replace" and m.ratio() >= 0.75 and len(w) > 3 and w not in _SKIP))]
            if new: return ("\u201c" + " ".join(out) + "\u201d became " if out else "added ") + "\u201c" + " ".join(inn) + "\u201d"
    return ""
_BREAK = r"\b(?:but|however|although|though|while|whereas|yet|except|unless)\b"
def _units(text):
    """(words, negated) for each statement; a negative carries over 'and', 'or' and commas until the sentence ends or turns on 'but'."""
    out = []
    for sent in re.split(r"(?:[;!?:]|\.(?!\d))+", _expand(text)):
        for seg in re.split(_BREAK, sent):
            neg = False
            for part in re.split(r",|\b(?:and|or|then)\b", seg):
                w = re.findall(r"[a-z]+|\d+(?:\.\d+)?", part); neg = neg or any(x in NEG for x in w); body = {G.us(x) for x in w if x not in NEG and x not in _SKIP}
                if body: out.append((body, neg))
    return out
def polarity_ok(text, src):
    """True only when every statement in the draft is found in the cited words with the same yes/no sense, and nowhere with the opposite sense."""
    U, D = _units(src), _units(text)
    if not U or not D: return False
    for body, neg in D:
        hit = [n for b, n in U if len(body & b) / len(body) >= 0.8]
        if not hit or any(n != neg for n in hit): return False
    return True
