"""The one Download menu: any mix of slides, scan pictures, notes, transcript and self-test, as a PDF, a web page, separate files or plain text.
Everything is first laid out as a simple list of parts, so each format shows the same content."""
import base64, html, io, os, re, tempfile, zipfile
from . import organise as O, textwork as T, notes as N
PARTS = {"slides": "slides", "scans": "scan pictures", "notes": "notes", "transcript": "transcript", "quiz": "questions"}
FMT = {"pdf": ".pdf", "html": ".html", "zip": ".zip", "txt": ".md"}
def pictures(vis, parts):
    return [v for v in vis if ("slides" in parts and v["kind"] in ("slide", "image")) or ("scans" in parts and v["kind"] == "scan" and not v.get("session"))]
def layout(it, vis, lec, clean, parts, path):
    """[(kind, text, time, extra)]: h1, h2, h3, img, li, p, quote, small, qa. path(v) gives the picture file or None."""
    out = []; pics = {v["id"]: v for v in pictures(vis, parts)}; used = set(); add = lambda k, x="", t=None, e=None: out.append((k, x, t, e))
    def pic(v):
        if v["id"] in used: return
        used.add(v["id"]); f = path(v)
        if f: add("img", v["auto"], v["start"], (f, [l for l in (v.get("text") or "").split("\n") if l.strip()]))
    if parts & {"notes", "transcript", "quiz"}:
        add("title", it["title"]); add("small", " · ".join(x for x in (it["credit"], T.fmt(it["dur"]), f"Notes by {lec['engine']}" if lec and "notes" in parts else "") if x))
        add("small", "This records what the speaker said and showed. It is not checked against textbooks. Check numbers, sides and doses against the recording." + (" The transcript was corrected after these notes were written." if lec and lec.get("stale") and "notes" in parts else ""))
        q = sum(x["q"] for p in clean["paras"] for x in p["s"])
        if q: add("small", f"{q} place{'s' if q > 1 else ''} in the transcript still {'have' if q > 1 else 'has'} an open question in Lecture Miner.")
    if "notes" in parts and lec:
        if lec["key"]:
            add("h2", "Key points"); [add("li", p["text"], p["t"]) for p in lec["key"]]
        for s in lec["sections"]:
            B = [b for b in s["blocks"] if b["points"] or b["mine"] or (b["v"] in pics and b["v"] not in used) or (b["slide"] and not b["again"])]
            if not B: continue
            add("h2", s["title"], s["start"])
            for b in B:
                if (b["title"], b["start"]) != (s["title"], s["start"]): add("h3", b["title"], b["start"])  # the slide that names the chapter needs no second heading
                if b["v"] in pics and not b["again"]: pic(pics[b["v"]])
                elif b["slide"] and not b["again"]: [add("li", l) for l in b["slide"]]
                [add("quote", m) for m in b["mine"]]; [add("li", p["text"], p["t"], "check" if p["warn"] else None) for p in b["points"]]
        rest = [v for v in pics.values() if v["id"] not in used]
        if rest: add("h2", "More pictures"); [pic(v) for v in rest]
    elif "transcript" not in parts: [pic(v) for v in pics.values()]
    if "transcript" in parts:
        if "notes" in parts: add("page")
        add("h2", "Transcript"); wait = [] if "notes" in parts else sorted(pics.values(), key=lambda v: v["start"])  # without notes, each picture goes where it was shown
        for p in clean["paras"]:
            if p["title"]: add("h3", p["title"], p["start"])
            cur = []; t = p["start"]
            for x in p["s"]:
                while wait and wait[0]["start"] <= x["t"] + .5:
                    if cur: add("p", " ".join(cur), t); cur = []
                    t = x["t"]; pic(wait.pop(0))
                cur.append(x["text"])
            if cur: add("p", " ".join(cur), t)
        [pic(v) for v in wait]
    if "quiz" in parts and lec and lec["cards"]: add("page"); add("h2", "Questions and answers"); [add("qa", c["q"], c["t"], c["a"]) for c in lec["cards"]]
    return out
def _font(p):
    w = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts"); d = "/usr/share/fonts/truetype/dejavu"; m = "/System/Library/Fonts/Supplemental"
    for a, b in ((os.path.join(w, "segoeui.ttf"), os.path.join(w, "segoeuib.ttf")), (os.path.join(w, "arial.ttf"), os.path.join(w, "arialbd.ttf")), (m + "/Arial.ttf", m + "/Arial Bold.ttf"), (d + "/DejaVuSans.ttf", d + "/DejaVuSans-Bold.ttf")):
        if os.path.exists(a) and os.path.exists(b): p.add_font("T", "", a); p.add_font("T", "B", b); return "T", lambda t: t
    return "Helvetica", lambda t: t.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"').replace("\u2013", "-").replace("\u2014", "-").replace("\u2026", "...").encode("latin-1", "replace").decode("latin-1")
def pdf(rows, title):
    from fpdf import FPDF
    from PIL import Image
    import logging; logging.getLogger("fontTools").setLevel(logging.ERROR)
    if all(r[0] == "img" for r in rows):  # pictures only: a clean deck, one per page, edge to edge
        p = FPDF(unit="mm"); p.set_margin(0); p.set_auto_page_break(False); p.set_title(title)
        for _, _, _, (f, _) in rows:
            w, h = Image.open(f).size; H = 254 * h / w; p.add_page(orientation="P", format=(254, H)); p.image(f, 0, 0, 254, H)
        return bytes(p.output())
    p = FPDF(unit="mm", format="A4"); F, L = _font(p); p.set_margins(16, 15, 16); p.set_auto_page_break(True, 16); p.set_title(L(title)); W = 178
    def footer(): p.set_y(-11); p.set_font(F, "", 8); p.set_text_color(130); p.cell(0, 5, str(p.page_no()), align="C"); p.set_text_color(20)
    p.footer = footer; p.add_page(); p.set_text_color(20)
    def text(x, size, style="", col=20, indent=0, gap=0, lh=.5): p.set_font(F, style, size); p.set_text_color(*(col if isinstance(col, tuple) else (col,) * 3)); p.set_x(16 + indent); p.multi_cell(W - indent, size * lh, L(x), new_x="LMARGIN", new_y="NEXT", align="L"); p.ln(gap)
    room = lambda h: p.get_y() + h > 281 and p.add_page()
    for i, (k, x, t, e) in enumerate(rows):
        tm = f"  {T.fmt(t)}" if t is not None else ""
        if k == "title": text(x, 19, "B", gap=1)
        elif k == "small": text(x, 8.5, "", 105, gap=.8)
        elif k == "page": p.get_y() > 30 and i + 1 < len(rows) and p.add_page()
        elif k == "h2": room(32); p.ln(5); p.start_section(L(x), strict=False); text(x + tm, 14.5, "B", (20, 95, 75), gap=1.5)
        elif k == "h3":
            nx = rows[i + 1] if i + 1 < len(rows) else None; room(100 if nx and nx[0] == "img" else 20); p.ln(2.5); text(x + tm, 11.5, "B", gap=1)
        elif k == "img":
            w, h = Image.open(e[0]).size; ww = min(W, 100 * w / h); hh = ww * h / w; room(hh + 4); p.image(e[0], 16, p.get_y(), ww, hh); p.set_y(p.get_y() + hh + 3)
        elif k == "li": room(8); p.set_font(F, "", 10.5); p.set_text_color(20); p.set_x(17); p.cell(4, 5.3, "\u2022" if F == "T" else "-"); text(x + tm + ("  [check]" if e else ""), 10.5, "", indent=5, gap=.7)
        elif k == "p": text((f"[{T.fmt(t)}] " if t is not None else "") + x, 10.5, "", gap=2)
        elif k == "quote": text("My note: " + x, 10.5, "B", (120, 85, 0), indent=4, gap=1)
        elif k == "qa": room(18); text(x + tm, 10.5, "B", gap=.4); text(e, 10.5, "", indent=4, gap=2.5)
    return bytes(p.output())
def web(rows, title):
    from PIL import Image
    e_ = html.escape; o = []; ul = False
    for k, x, t, e in rows:
        tm = f"<time>{T.fmt(t)}</time>" if t is not None else ""
        if (k == "li") != ul: o.append("<ul>" if k == "li" else "</ul>"); ul = k == "li"
        if k == "title": o.append(f"<h1>{e_(x)}</h1>")
        elif k == "small": o.append(f"<p class=s>{e_(x)}</p>")
        elif k in ("h2", "h3"): o.append(f"<{k}>{e_(x)}{tm}</{k}>")
        elif k == "img":
            im = Image.open(e[0]).convert("RGB"); im.thumbnail((1280, 1280)); b = io.BytesIO(); im.save(b, "JPEG", quality=82); o.append(f"<img alt='{e_(x, quote=True)}' loading=lazy src='data:image/jpeg;base64,{base64.b64encode(b.getvalue()).decode()}'>")
        elif k == "li": o.append(f"<li>{e_(x)}{tm}{'<i>check</i>' if e else ''}</li>")
        elif k == "p": o.append(f"<p>{tm} {e_(x)}</p>")
        elif k == "quote": o.append(f"<blockquote>{e_(x)}</blockquote>")
        elif k == "qa": o.append(f"<details><summary>{e_(x)}</summary><p>{e_(e)}{tm}</p></details>")
    css = "body{background:#101312;color:#e6ebe8;font:17px/1.65 system-ui,'Segoe UI',sans-serif;max-width:52rem;margin:0 auto;padding:2rem 1.2rem}h1{line-height:1.2}h2{margin-top:2.6rem;border-top:1px solid #2a322f;padding-top:1.2rem;color:#86cdb3}h3{margin:1.8rem 0 .5rem}img{max-width:100%;border-radius:8px;display:block;margin:.6rem 0}time{color:#9ba8a2;font:.78rem ui-monospace,Consolas,monospace;margin:0 .5rem}.s{color:#9ba8a2;font-size:.88rem;margin:.3rem 0}li{margin:.4rem 0}i{font:.72rem system-ui;color:#e9b866;border:1px solid #5a4a22;border-radius:99px;padding:0 .5rem}blockquote{background:#2b2614;color:#ffe3a3;margin:.6rem 0;padding:.6rem .9rem;border-radius:8px;white-space:pre-line}summary{cursor:pointer;font-weight:600}details{border-top:1px solid #2a322f;padding:.6rem 0}@media print{body{background:#fff;color:#111}h2{color:#145f4b}img{break-inside:avoid}}"
    return f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>{e_(title)}</title><style>{css}</style>" + "".join(o) + ("</ul>" if ul else "") + "</html>"
def plain(rows):
    o = []
    for k, x, t, e in rows:
        tm = f" [{T.fmt(t)}]" if t is not None else ""
        if k == "title": o += ["# " + x, ""]
        elif k == "small": o += ["> " + x]
        elif k in ("h2", "h3"): o += ["", ("## " if k == "h2" else "### ") + x + tm, ""]
        elif k == "img": o += [f"Slide{tm}: {x}"] + ["  | " + l for l in e[1]] + [""]
        elif k == "li": o += [f"- {x}{tm}" + (" (check against the recording)" if e else "")]
        elif k == "p": o += [(f"[{T.fmt(t)}] " if t is not None else "") + x, ""]
        elif k == "quote": o += ["> My note: " + x, ""]
        elif k == "qa": o += [f"**{x}**{tm}", e, ""]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(o)).strip() + "\n"
def make(it, vis, lec, clean, ink, folder, parts, fmt, name):
    """(file name, bytes)."""
    parts = {p for p in parts if p in PARTS}
    with tempfile.TemporaryDirectory() as tmp:
        def path(v):
            f = os.path.join(folder, v["file"])
            if not os.path.exists(f): return None
            if ink.get(v["id"]): g = os.path.join(tmp, v["file"]); O.draw(f, ink[v["id"]], g); return g
            return f
        lay = lambda P: layout(it, vis, lec, clean, P, path)
        label = ", ".join(v for k, v in PARTS.items() if k in parts); base = f"{name} - {label}"
        if fmt == "zip":
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
                for k, d in (("slides", "Slides"), ("scans", "Scan pictures")):
                    L = [v for v in pictures(vis, parts & {k}) if path(v)]
                    for i, v in enumerate(L, 1): z.write(path(v), f"{d}/{i:03d} {O.stamp(v['start'])} {O.clean(v['auto'])}.jpg")
                    if L and k == "slides": z.writestr("Slides.pdf", pdf(lay({k}), it["title"]))
                for k, d in (("notes", "Notes"), ("transcript", "Transcript"), ("quiz", "Questions")):
                    if k in parts: z.writestr(d + ".pdf", pdf(lay({k} | ({"slides"} if k == "notes" and "slides" in parts else set())), it["title"]))
            return base + ".zip", b.getvalue()
        rows = lay(parts)
        if not any(r[0] in ("img", "li", "p", "qa") for r in rows): return None
        return base + FMT[fmt], pdf(rows, it["title"]) if fmt == "pdf" else (web(rows, it["title"]) if fmt == "html" else plain(rows)).encode()
