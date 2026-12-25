"""Puts pictures and words together: what was said over each slide and clip, spoken steps, an anatomy index, and exports."""
import base64, html, json, os, re
from . import textwork as T, glossary as G, media
ANATOMY = """anterior ethmoidal artery|posterior ethmoidal artery|sphenopalatine artery|internal carotid artery|external carotid artery|common carotid artery|internal jugular vein|sigmoid sinus|jugular bulb|cavernous sinus|frontal recess|frontal sinus|maxillary sinus|sphenoid sinus|ethmoid sinus|agger nasi|uncinate process|bulla ethmoidalis|ethmoid bulla|hiatus semilunaris|infundibulum|basal lamella|middle turbinate|inferior turbinate|superior turbinate|lamina papyracea|cribriform plate|fovea ethmoidalis|lateral lamella|skull base|optic nerve|onodi cell|haller cell|sella|clivus|vidian nerve|nasal septum|orbit|periorbita|nasolacrimal duct|nasopharynx|eustachian tube|fossa of rosenmuller
tympanic membrane|pars flaccida|pars tensa|attic|scutum|epitympanum|mesotympanum|hypotympanum|sinus tympani|facial recess|malleus|incus|stapes|footplate|oval window|round window|promontory|cochlea|cochleariform process|lateral semicircular canal|posterior semicircular canal|superior semicircular canal|semicircular canal|labyrinth|vestibule|internal auditory canal|facial nerve|chorda tympani|geniculate ganglion|facial ridge|mastoid antrum|mastoid|antrum|aditus|tegmen|tegmen tympani|dura|digastric ridge|stylomastoid foramen|external auditory canal|ear canal|ossicular chain|tensor tympani|stapedius
vocal fold|vocal cord|arytenoid|epiglottis|aryepiglottic fold|vallecula|pyriform sinus|piriform fossa|subglottis|glottis|supraglottis|trachea|cricoid|thyroid cartilage|cricothyroid membrane|hyoid|recurrent laryngeal nerve|superior laryngeal nerve|ligament of berry|parathyroid|thyroid isthmus|thyroid gland|vagus nerve|accessory nerve|hypoglossal nerve|marginal mandibular nerve|lingual nerve|parotid|submandibular gland|sternocleidomastoid|digastric|tonsil|soft palate|hard palate|uvula|base of tongue|thoracic duct|oesophagus|phrenic nerve|brachial plexus
gallbladder|cystic duct|cystic artery|common bile duct|calot triangle|hepatic artery|portal vein|liver|pancreas|spleen|stomach|duodenum|jejunum|ileum|appendix|caecum|colon|sigmoid colon|rectum|mesentery|mesorectum|omentum|inferior vena cava|aorta|superior mesenteric artery|inferior mesenteric artery|diaphragm|inguinal canal|inguinal ligament|spermatic cord|inferior epigastric vessels|peritoneum
kidney|ureter|bladder|urethra|prostate|renal artery|renal vein|testis|uterus|fallopian tube|ovary|cervix|uterine artery|broad ligament|adrenal gland|obturator nerve
femoral head|femoral neck|acetabulum|femur|tibia|fibula|patella|meniscus|anterior cruciate ligament|posterior cruciate ligament|rotator cuff|humerus|radius|ulna|scaphoid|median nerve|ulnar nerve|radial nerve|sciatic nerve|femoral artery|femoral nerve|popliteal artery|achilles tendon|vertebral body|lamina|pedicle|spinal cord|ligamentum flavum|intervertebral disc|cauda equina
sylvian fissure|middle cerebral artery|anterior cerebral artery|basilar artery|optic chiasm|pituitary|brainstem|cerebellum|cerebellopontine angle|trigeminal nerve|abducens nerve|oculomotor nerve|tentorium|falx|arachnoid|lateral ventricle
left atrium|right atrium|left ventricle|right ventricle|mitral valve|aortic valve|tricuspid valve|left main|left anterior descending artery|circumflex artery|right coronary artery|pericardium|pulmonary artery|pulmonary vein|saphenous vein|internal mammary artery|pleura|bronchus|lung
cornea|iris|lens|anterior chamber|posterior capsule|vitreous|retina|macula|optic disc|trabecular meshwork|conjunctiva|sclera"""
_A = sorted({x.strip() for l in ANATOMY.split("\n") for x in l.split("|") if x.strip()}, key=lambda x: -len(x))
_AMB = {"orbit", "lens", "iris", "attic", "radius", "colon", "appendix", "left main", "labyrinth", "vestibule", "antrum", "cervix", "lung", "sella", "lamina", "mastoid", "dura", "tonsil"}
_canon = lambda t: " ".join(G.us(w) for w in re.findall(r"[a-z]+", t.lower()))
_R = re.compile(r"\b(" + "|".join(re.escape(_canon(a)) + r"s?" for a in _A) + r")\b"); _B = {_canon(a): a for a in _A}
def structures(text):
    out = []
    for m in _R.finditer(_canon(text)):
        k = m[1] if m[1] in _B else m[1][:-1]
        if k in _B and _B[k] not in out: out.append(_B[k])
    return out
STEP = re.compile(r"\b(incis\w+|elevat\w+|rais\w+ (a|the|this)|dissect\w*|drill\w*|remov\w+|excis\w+|identif\w+|expos\w+|open\w*|enter\w*|divid\w+|ligat\w+|clip\w*|cut\w*|cauteri\w+|coagulat\w+|retract\w*|mobili[sz]\w+|preserv\w+|place\w*|insert\w*|sutur\w+|clos\w+|graft\w*|pack\w*|irrigat\w+|resect\w*|lower\w*|widen\w*|follow\w*|separat\w+|peel\w*|anastomos\w+)\b", re.I)
def said(sent, spans, pad=0.0):
    out = []
    for s in sent:
        ov = max((min(s["end"], b + pad) - max(s["start"], a - pad) for a, b in spans), default=0)
        if ov > 0 and (ov >= 0.5 * max(0.1, s["end"] - s["start"]) or ov >= 3.5): out.append(s)
    return out
def slide_terms(vis, n=16):
    """Medical terms printed on the slides: handed to the speech model as words to expect."""
    c = {}
    for v in vis:
        for w in set(re.findall(r"[A-Za-z]{6,}", v["text"])):
            k = w.lower()
            if G.is_medical(k) and G.known(k): c[k] = c.get(k, 0) + 1 + (k not in G.english()) * 2
    return sorted(c, key=lambda k: -c[k])[:n]
def enrich(vis, segs):
    sent = T.sentences(segs); df = {}; k = {"slide": 0, "surgery": 0}; Q = {}; got = set()
    span = lambda v: v["shown"] if v["kind"] == "slide" else [[v["start"], v["end"]]]
    for v in vis: Q[id(v)] = said(sent, span(v)); got |= {id(s) for s in Q[id(v)]}
    for s in sent:  # a sentence that straddles two pictures belongs to the one it overlaps most, never to neither
        if id(s) in got or not vis: continue
        ov = lambda v: max((min(s["end"], b) - max(s["start"], a) for a, b in span(v)), default=0); v = max(vis, key=ov)
        if ov(v) > 0: Q[id(v)].append(s); Q[id(v)].sort(key=lambda x: x["start"])
    for v in vis:
        sp = span(v); q = Q[id(v)]; v["said"] = " ".join(s["text"] for s in q); v["anatomy"] = structures(v["text"] + " . " + v["said"])
        v["steps"] = [{"t": max(s["start"], sp[0][0]), "text": s["text"]} for s in q if STEP.search(s["text"]) and len(s["text"].split()) >= 4][:12] if v["kind"] == "surgery" or v["insets"] else []
        v["n"] = k[v["kind"]] = k.get(v["kind"], 0) + 1
        names = structures(v["said"])[:2] if v["kind"] in ("surgery", "scan") else []
        v["auto"] = v["title"] or (", ".join(names).capitalize() if names else "") or (T._title(q, df, max(1, len(q))) if q and v["kind"] != "speaker" else "") or {"slide": "Slide", "surgery": "Surgical footage", "speaker": "Speaker", "footage": "Other video", "image": "Still picture", "scan": "Scan on screen"}[v["kind"]]
        if v["auto"] == "Untitled section": v["auto"] = "Surgical footage" if v["kind"] == "surgery" else "Slide"
    return vis
def anatomy(vis, segs):
    """structure -> moments, with where it came from. It lists mentions; it does not claim to see the structure."""
    d = {}
    def add(a, t, src, v=None):
        L = d.setdefault(a, [])
        if not any(x["src"] == src and abs(x["t"] - t) < (20 if src == "said" else .1) for x in L): L.append({"t": t, "src": src, "file": v["file"] if v else None})
    at = lambda t: next((v for v in vis if v["kind"] in ("surgery", "scan") and v["start"] <= t < v["end"]), None) or next((v for v in vis if v["kind"] == "slide" and any(a <= t < b for a, b in v["insets"])), None)
    for v in vis:
        if v["kind"] in ("slide", "image"): [add(a, v["shown"][0][0], "slide", v) for a in structures(v["text"])]
    for s in segs:
        low = _canon(s["text"])
        for a in structures(s["text"]):
            t = s["start"] + (s["end"] - s["start"]) * max(0, low.find(_canon(a))) / max(1, len(low)); v = at(t); add(a, round(t, 1), ("scan" if v["kind"] == "scan" else "surgery") if v else "said", v)
    return [{"name": k, "moments": sorted(v, key=lambda x: x["t"])} for k, v in sorted(d.items(), key=lambda x: (-any(m["src"] in ("surgery", "scan") for m in x[1]), -len(x[1]), x[0]))]
clean = lambda t, n=60: re.sub(r"\s+", " ", re.sub(r"[^\w .\-]+", " ", t)).strip(" .")[:n].strip() or "untitled"
stamp = lambda t: f"{int(t)//3600:02d}-{int(t)%3600//60:02d}-{int(t)%60:02d}"
def pack(it, vis, anat, folder, pearls, notes=(), ink={}, segs=()):
    """One offline HTML file: slides with what was said, operations with steps, anatomy index."""
    e = html.escape
    def img(f):
        p = os.path.join(folder, f); v = next((x for x in vis if x["file"] == f), None)
        if v and ink.get(v["id"]) and os.path.exists(p): draw(p, ink[v["id"]], p + ".ink.jpg"); p += ".ink.jpg"
        return "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode() if os.path.exists(p) else ""
    nn = lambda v: "".join(f"<blockquote>{e(n['text'])}<time>{T.fmt(n['t'])}</time></blockquote>" for n in notes if n["visual"] == v["id"])
    S = [v for v in vis if v["kind"] in ("slide", "image")]; C = [v for v in vis if v["kind"] in ("surgery", "scan")]; h = []
    for v in S: h.append(f"<section id='{v['file'][:-4]}'><img alt='{e(v['auto'], True)}' src='{img(v['file'])}'><h3>{e(v['auto'])}<time>{', '.join(T.fmt(a) for a, _ in v['shown'][:6])}</time></h3>{nn(v)}<p>{e(v['said']) or '<i>No narration confidently aligned to this slide.</i>'}</p></section>")
    g = [f"<section id='{v['file'][:-4]}'><img alt='' src='{img('t_' + v['file'])}' style='max-width:400px'><h3>{e(v['auto'])}<time>{T.fmt(v['start'])} to {T.fmt(v['end'])}</time></h3>" + ("<ol>" + "".join(f"<li>{e(s['text'])} <time>{T.fmt(s['t'])}</time></li>" for s in v["steps"]) + "</ol>" if v["steps"] else f"<p>{e(v['said'])}</p>") + "</section>" for v in C]
    lab = {"slide": "slide", "surgery": "said during surgery", "scan": "said while showing a scan", "said": "said"}
    a = "".join(f"<tr><th>{e(x['name'].capitalize())}</th><td>" + ", ".join((f"<a href='#{m['file'][:-4]}'>{T.fmt(m['t'])}</a>" if m["file"] else T.fmt(m["t"])) + f" <small>{lab[m['src']]}</small>" for m in x["moments"][:14]) + "</td></tr>" for x in anat)
    css = "body{background:#101312;color:#e6ebe8;font:16px/1.6 system-ui,sans-serif;max-width:60rem;margin:0 auto;padding:1.5rem}nav{display:flex;gap:1.2rem;position:sticky;top:0;background:#101312;padding:.7rem 0;border-bottom:1px solid #2a322f}a{color:#86cdb3}h1{font-size:1.7rem;line-height:1.2}h2{margin-top:3rem}section{margin:2rem 0;scroll-margin-top:4rem}blockquote{margin:.6rem 0;padding:.6rem .9rem;background:#2b2614;color:#ffe3a3;border-radius:8px;white-space:pre-line}img{max-width:100%;border-radius:8px;display:block}h3{margin:.8rem 0 .2rem}time,small{color:#9ba8a2;font-size:.82rem;margin-left:.6rem;font-weight:400}th{text-align:left;vertical-align:top;padding:.4rem 1rem .4rem 0;white-space:nowrap}td{padding:.4rem 0}@media print{body{background:#fff;color:#111;max-width:none}nav{display:none}section{break-inside:avoid}img{max-height:11cm}}"
    return f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'><title>{e(it['title'])}</title><style>{css}</style><h1>{e(it['title'])}</h1><p><small style='margin:0'>{e(it['credit'])} · {T.fmt(it['dur'])} · Machine-made from the recording. Check terms, numbers, sides and doses against it.</small></p><nav><a href='#hy'>High-yield</a><a href='#sl'>Slides ({len(S)})</a><a href='#op'>Surgery and scans ({len(C)})</a><a href='#an'>Anatomy ({len(anat)})</a></nav><h2 id=hy>High-yield lines</h2><ul>" + "".join(f"<li>{e(p['text'])}<time>{T.fmt(p['start'])}</time></li>" for p in pearls) + f"</ul>{('<h2>My notes</h2>' + ''.join(f'<blockquote>{e(n['text'])}<time>{T.fmt(n['t'])}</time></blockquote>' for n in notes if not n['visual'])) if any(not n['visual'] for n in notes) else ''}<h2 id=sl>Slides</h2>{''.join(h)}<h2 id=op>Surgery and scans</h2>{''.join(g)}<h2 id=an>Anatomy index</h2><p><small style='margin:0'>Where each structure was named or written. The software does not recognise anatomy in the picture.</small></p><table>{a}</table>" + ("<h2>Full transcript, slide by slide</h2>" + "".join(f"<h3>{e(b['title'])}<time>{T.fmt(b['start'])}</time></h3><p>{e(' '.join(x['text'] for x in b['lines']))}</p>" for b in notebook(vis, list(segs), []) if b["lines"]) if segs else "") + "</html>"
def pdf(it, vis, folder, out, notes=(), ink={}):
    from fpdf import FPDF
    L = lambda t: t.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"').replace("\u2013", "-").replace("\u2014", "-").replace("\u2026", "...").encode("latin-1", "replace").decode("latin-1")
    p = FPDF("P", "mm", "A4"); p.set_auto_page_break(True, 15); p.set_title(L(it["title"]))
    for v in [x for x in vis if x["kind"] in ("slide", "image")]:
        f = os.path.join(folder, v["file"])
        if not os.path.exists(f): continue
        if ink.get(v["id"]): draw(f, ink[v["id"]], f + ".ink.jpg"); f += ".ink.jpg"
        p.add_page(); p.image(f, x=15, y=15, w=180, h=101, keep_aspect_ratio=True); p.set_xy(15, 121); p.set_font("Helvetica", "B", 13); p.multi_cell(180, 6.5, L(v["auto"]), new_x="LMARGIN", new_y="NEXT"); p.set_x(15); p.set_font("Helvetica", "", 9); p.set_text_color(100); p.multi_cell(180, 5, L("Shown at " + ", ".join(T.fmt(a) for a, _ in v["shown"][:8])), new_x="LMARGIN", new_y="NEXT"); p.set_text_color(0); p.ln(1); p.set_x(15); p.set_font("Helvetica", "", 11); p.set_left_margin(15); p.set_right_margin(15); [p.multi_cell(180, 5.6, L("NOTE  " + n["text"]), new_x="LMARGIN", new_y="NEXT", border="L") for n in notes if n["visual"] == v["id"]]; p.ln(1); p.multi_cell(180, 5.6, L(v["said"] or "(No narration confidently aligned to this slide.)"), new_x="LMARGIN", new_y="NEXT")
    p.output(out)
def folder(it, vis, anat, src, dest, pearls, exports, tick=lambda m, x: None, notes=(), ink={}, old=None, segs=(), lec=None):
    """A tidy folder: 1 Slides, 2 Surgical clips, 3 Notes."""
    import shutil
    if old and os.path.dirname(os.path.abspath(old)) == os.path.abspath(dest):  # saved before: refresh what the app made, leave the user's own files
        for r, _, z in os.walk(old):
            for f in z:
                if os.path.basename(r) in ("1 Slides", "2 Surgery and scan clips") and re.match(r"(scan )?\d{2,3} \d\d-\d\d-\d\d ", f): os.remove(os.path.join(r, f))
    root = old or os.path.join(dest, clean(it["title"], 80)); n = 2
    while not old and os.path.exists(root): root = os.path.join(dest, f"{clean(it['title'], 80)} {n}"); n += 1
    A, B, C = [os.path.join(root, x) for x in ("1 Slides", "2 Surgery and scan clips", "3 Notes")]; [os.makedirs(x, exist_ok=True) for x in (A, B, C)]
    S = [v for v in vis if v["kind"] in ("slide", "image")]; stills = [v for v in vis if v["kind"] == "scan" and not v.get("session")]; ops = [(v["start"], v["end"], v["auto"]) for v in vis if v["kind"] == "surgery" or (v["kind"] in ("scan", "footage") and v.get("session"))] + [(a, b, v["auto"] + " (inside slide)") for v in vis if v["kind"] == "slide" for a, b in v["insets"]]; ops.sort()
    pics = {}
    for i, v in enumerate(S, 1):
        o = os.path.join(A, f"{i:03d} {stamp(v['start'])} {clean(v['auto'])}.jpg"); pics[v["id"]] = "../1 Slides/" + os.path.basename(o)
        draw(os.path.join(src, v["file"]), ink[v["id"]], o) if ink.get(v["id"]) else shutil.copy(os.path.join(src, v["file"]), o)
    for i, v in enumerate(stills, 1):  # a scan slice the speaker rested on is kept as a picture, not re-cut as video
        o = os.path.join(B, f"scan {i:03d} {stamp(v['start'])} {clean(v['auto'])}.jpg"); pics[v["id"]] = "../2 Surgery and scan clips/" + os.path.basename(o)
        draw(os.path.join(src, v["file"]), ink[v["id"]], o) if ink.get(v["id"]) else shutil.copy(os.path.join(src, v["file"]), o)
    long = [x for x in ops if x[1] - x[0] > 1200]; ops = [x for x in ops if x[1] - x[0] <= 1200]
    if long: open(os.path.join(B, "Long sessions not re-cut.txt"), "w", encoding="utf-8").write("These stretches run over 20 minutes, so they were not copied out as clips. Play them from the original video, or cut a shorter piece in the app under Clips.\n\n" + "\n".join(f"{T.fmt(a)} to {T.fmt(b)}  {t}" for a, b, t in long) + "\n")
    for i, (a, b, t) in enumerate(ops, 1):
        if it["url"]: break
        tick(f"Cutting clip {i} of {len(ops)}", i / max(1, len(ops)) * .9); f = os.path.join(B, f"{i:02d} {stamp(a)} {clean(t)}.mp4"); media.clip(it["path"], a, b, f, None, True)
    tick("Writing notes", .95); open(os.path.join(C, "Study pack.html"), "w", encoding="utf-8").write(pack(it, vis, anat, src, pearls, notes, ink, segs))
    if S: pdf(it, vis, src, os.path.join(C, "Slides with notes.pdf"), notes, ink)
    bk = notebook(vis, list(segs), notes); [b.update(pic=pics.get(b["v"])) for b in bk]; open(os.path.join(C, "Notebook.md"), "w", encoding="utf-8").write(notebook_md(it, bk))
    for name, body in exports: open(os.path.join(C, name), "w", encoding="utf-8").write(body)
    if lec:
        from . import notes as N
        open(os.path.join(C, "Complete notes.html"), "w", encoding="utf-8").write(N.page(lec, src)); open(os.path.join(C, "Complete notes.md"), "w", encoding="utf-8").write(N.md(lec, pics)); open(os.path.join(C, "Self-test cards (Anki).txt"), "w", encoding="utf-8").write(N.cards_tsv(lec))
    return root, len(S), len(ops) + len(stills)
# ---------------------------------------------------------------- notebook: every word, under the slide it belongs to
def notebook(vis, segs, notes):
    """Blocks in time order. Each transcript line lands in exactly one block, so nothing said is lost."""
    bl = []
    for v in vis:
        if v["kind"] == "speaker": continue
        for a, b in (v["shown"] if v["kind"] in ("slide", "image") else [[v["start"], v["end"]]]): bl.append({"start": a, "end": b, "v": v["id"], "file": v["file"], "kind": v["kind"], "title": v["auto"], "lines": [], "notes": []})
    bl.sort(key=lambda x: x["start"])
    for x, y in zip(bl, bl[1:]): x["again"] = False
    seen = set()
    for x in bl: x["again"] = x["v"] in seen; seen.add(x["v"])
    if not bl or (segs and segs[0]["start"] < bl[0]["start"] - 2):
        if segs or notes: bl.insert(0, {"start": 0.0, "end": bl[0]["start"] if bl else (segs[-1]["end"] if segs else 0.0), "v": None, "file": None, "kind": "talk", "title": "Before the first slide" if bl else "Notes", "lines": [], "notes": [], "again": False})
    st = [x["start"] for x in bl]; import bisect
    for s in segs:
        i = max(0, bisect.bisect_right(st, (s["start"] + min(s["end"], s["start"] + 6)) / 2) - 1); bl[i]["lines"].append({"id": s["id"], "t": s["start"], "text": s["text"]})
    for n in notes:
        k = next((x for x in bl if n["visual"] and x["v"] == n["visual"] and x["start"] - 1 <= n["t"] <= x["end"] + 1), None) or next((x for x in bl if n["visual"] and x["v"] == n["visual"]), None) or bl[max(0, bisect.bisect_right(st, n["t"]) - 1)]; k["notes"].append(n)
    return bl
def notebook_md(it, book):
    o = [f"# {it['title']}", "", f"{it['credit']}  " if it["credit"] else "", "> Machine transcript. Check terms, numbers, sides and doses against the recording.", ""]
    for i, b in enumerate(book, 1):
        o += [f"## {T.fmt(b['start'])} {b['title']}" + (" (shown again)" if b["again"] else ""), ""]
        if b.get("pic"): o += [f"![{b['title']}](<{b['pic']}>)", ""]
        o += [f"> **Note {T.fmt(n['t'])}:** " + n["text"].replace("\n", "\n> ") + "\n" for n in b["notes"]]
        if b["lines"]: o += [" ".join(x["text"] for x in b["lines"]), ""]
    return "\n".join(o)
def coverage(it, vis, segs):
    """What the extraction did and did not account for, so a gap is visible instead of silent."""
    d = it["dur"] or 0; iv = sorted([a, b] for v in vis for a, b in (v["shown"] if v["kind"] in ("slide", "image") else [[v["start"], v["end"]]])); m = []
    for a, b in iv:
        if m and a <= m[-1][1] + 1.0: m[-1][1] = max(m[-1][1], b)
        else: m.append([a, b])
    gaps = []; p = 0.0
    for a, b in m + [[d, d]]:
        if a - p > 3 and vis: gaps.append([round(p), round(a)])
        p = max(p, b)
    quiet = [[round(x["end"]), round(y["start"])] for x, y in zip(segs, segs[1:]) if y["start"] - x["end"] > 20]
    return {"picture": round(100 * sum(b - a for a, b in m) / d) if d and vis else None, "gaps": gaps[:30], "quiet": quiet[:30], "lines": len(segs)}
def clean_ink(shapes):
    out = []
    for s in (shapes or [])[:400]:
        if s.get("k") not in ("pen", "mark", "arrow", "box", "text") or not re.fullmatch(r"#[0-9a-fA-F]{6}", str(s.get("c", ""))): continue
        p = [[min(1.0, max(0.0, float(x))), min(1.0, max(0.0, float(y)))] for x, y in s.get("p", [])[:3000]]
        if p: out.append({"k": s["k"], "c": s["c"], "w": min(0.05, max(0.001, float(s.get("w", .004)))), "p": p, **({"s": str(s.get("s", ""))[:300]} if s["k"] == "text" else {})})
    return out
def draw(path, shapes, out):
    """Burns the drawing into a copy of the picture."""
    from PIL import Image, ImageDraw, ImageFont
    import math
    im = Image.open(path).convert("RGB"); W, H = im.size
    for s in shapes:
        lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay); c = tuple(int(s["c"][i:i+2], 16) for i in (1, 3, 5)) + ((95,) if s["k"] == "mark" else (255,)); w = max(2, int(s["w"] * W * (3.5 if s["k"] == "mark" else 1))); p = [(x * W, y * H) for x, y in s["p"]]
        if s["k"] in ("pen", "mark"): d.line(p if len(p) > 1 else p * 2, fill=c, width=w, joint="curve")
        elif s["k"] == "box": (a, b), (e, f) = p[0], p[-1]; d.rectangle([min(a, e), min(b, f), max(a, e), max(b, f)], outline=c, width=w)
        elif s["k"] == "arrow":
            (a, b), (e, f) = p[0], p[-1]; d.line([(a, b), (e, f)], fill=c, width=w); t = math.atan2(f - b, e - a); L = max(12, w * 5); d.polygon([(e, f)] + [(e - L * math.cos(t + k), f - L * math.sin(t + k)) for k in (.45, -.45)], fill=c)
        else:
            size = max(14, int(s["w"] * W * 7)); font = None
            for n in ("segoeui.ttf", "arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf", "DejaVuSans.ttf"):
                try: font = ImageFont.truetype(n, size); break
                except OSError: pass
            d.multiline_text(p[0], s["s"], fill=c, font=font or ImageFont.load_default(size))
        im = Image.alpha_composite(im.convert("RGBA"), lay).convert("RGB")
    im.save(out, quality=93)
def add_shot(st, id, data, t, span=True):
    """A pasted screenshot becomes a slide at that moment (used for YouTube links)."""
    import cv2, numpy as np
    im = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if im is None: raise ValueError("not a picture")
    d = os.path.join(st.dir(id), "visuals"); os.makedirs(d, exist_ok=True); n = 1 + max([int(m[1]) for f in os.listdir(d) for m in [re.match(r"shot(\d+)\.jpg", f)] if m], default=0); f = f"shot{n:04d}.jpg"
    cv2.imwrite(os.path.join(d, f), im, [cv2.IMWRITE_JPEG_QUALITY, 93]); k = 400 / im.shape[1]; cv2.imwrite(os.path.join(d, "t_" + f), cv2.resize(im, (400, max(2, int(im.shape[0] * k))), interpolation=cv2.INTER_AREA))
    from . import visuals as V
    L = V.Reader().read(im); v = st.x("INSERT INTO visual(item,kind,start,end,at,title,text,file,shown,insets) VALUES(?,'slide',?,?,?,?,?,?,?,'[]')", id, t, t + 1, t, V.title(L), "\n".join(x[0] for x in L), f, json.dumps([[t, t + 1]]))
    if not span: return v
    q = st.q("SELECT id,start,shown,file FROM visual WHERE item=? AND file LIKE 'shot%' ORDER BY start", id)  # each pasted picture lasts until the next one
    dur = st.item(id)["dur"] or 0
    for a, b in zip(q, q[1:] + [None]):
        e = b["start"] if b else max(dur, a["start"] + 1); st.x("UPDATE visual SET end=?,shown=? WHERE id=?", e, json.dumps([[a["start"], e]]), a["id"])
    return v
def index(dest, items):
    """One page that opens every organised lecture."""
    from urllib.parse import quote
    r = []
    for x in items:
        if not os.path.isdir(x["folder"]): continue
        b = os.path.basename(x["folder"]); ct = lambda s: len(os.listdir(os.path.join(x["folder"], s))) if os.path.isdir(os.path.join(x["folder"], s)) else 0
        r.append(f"<tr><td><a href='{quote(b)}/3%20Notes/Study%20pack.html'>{html.escape(x['title'])}</a><td>{html.escape(x['credit'])}<td>{T.fmt(x['dur'])}<td>{ct('1 Slides')}<td>{ct('2 Surgery and scan clips')}")
    open(os.path.join(dest, "Index.html"), "w", encoding="utf-8").write("<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Lectures</title><style>body{background:#101312;color:#e6ebe8;font:16px/1.6 system-ui;max-width:64rem;margin:2rem auto;padding:0 1rem}a{color:#86cdb3}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.6rem .8rem .6rem 0;border-top:1px solid #2a322f}</style><h1>Lectures</h1><table><tr><th>Lecture<th>Speaker<th>Length<th>Slides<th>Clips" + "".join(r) + "</table></html>")
