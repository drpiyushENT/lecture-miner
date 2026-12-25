import ctypes, http.server, json, mimetypes, os, re, shutil, socketserver, subprocess, sys, threading, time, traceback, urllib.parse, webbrowser, html, queue
from . import VERSION, media, models, llm, textwork as T, glossary as G, specialties as SP, organise as O, cloud as C, notes as N, guard, clean as K, export as X
from .store import Store
HERE = os.path.dirname(os.path.abspath(__file__)); APP = os.path.dirname(HERE)
from .specialties import TERMS as SP_MED
def default_root(): return os.environ.get("LM_HOME") or os.path.join(os.path.expanduser("~"), "Lecture Miner Library")
class Halted(media.MediaError): pass
def everywhere(heard, other):
    """A misheard term may be changed in the whole lecture at once only if it is long and touches no number, side or negative."""
    return len(heard) >= 8 and len(other) >= 8 and not guard.critical(heard) and not guard.critical(other) and not guard.risky(heard, other)
class Miner:
    def __init__(s, root):
        s.halt = False; s.root = root; s.st = Store(root); s.inbox = os.path.join(root, "Inbox"); os.makedirs(s.inbox, exist_ok=True); s.wake = threading.Event(); s.proc = None; s.cur = None; s.stage = ""
        s.dl = {}; s.job = {}; s.bench = {"state": "idle", "rows": []}; s.cancel = set(); s.busy = threading.Lock(); s.stop = False; s.seen = {}
        s.st.x("UPDATE item SET status='queued',msg='Resumed after a restart' WHERE status='working'")
        threading.Thread(target=s.loop, daemon=True).start(); threading.Thread(target=s.watch, daemon=True).start()
    def model_dir(s):
        if os.environ.get("LM_MODEL"): return os.environ["LM_MODEL"], os.path.basename(os.environ["LM_MODEL"])
        k = s.st.get("model", "small")
        if models.ready(s.root, k): return models.folder(s.root, k), k
        for j in ("small", "base", "turbo"):
            if models.ready(s.root, j): return models.folder(s.root, j), j
        return None, None
    def devices(s):
        if not hasattr(s, "_dev"):
            try:
                r = subprocess.run([sys.executable, "-c", "import openvino as o,json;c=o.Core();print('@@'+json.dumps([[d,c.get_property(d,'FULL_DEVICE_NAME')] for d in c.available_devices]))"], capture_output=True, text=True, timeout=90, **media.NOWIN)
                s._dev = json.loads(re.search(r"@@(.*)", r.stdout)[1])
            except Exception: s._dev = [["CPU", "Processor"]]
        return s._dev
    def order(s):
        have = [d[0].split(".")[0] for d in s.devices()]; p = s.st.get("device", "AUTO")
        # The NPU cannot take vocabulary hints (found on a Core Ultra 7 256V), so accuracy-first order is GPU, processor, NPU.
        o = (["GPU", "CPU", "NPU"] if s.st.get("hints", True) or p == "BOTH" else ["NPU", "GPU", "CPU"]) if p in ("AUTO", "BOTH") else [p, "GPU", "CPU", "NPU"]
        return [d for d in dict.fromkeys(o) if d in have]
    def worker(s, args, on, idle=240, first=900, mod="miner.worker", bg=False):
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONPATH=APP); log = open(os.path.join(s.root, "engine.log"), "ab")
        p = subprocess.Popen([sys.executable, "-m", mod, *args], cwd=APP, env=env, stdout=subprocess.PIPE, stderr=log, **media.NOWIN); q = queue.Queue()
        if not bg: s.proc = p
        def rd():
            for l in p.stdout: q.put(l)
            q.put(None)
        threading.Thread(target=rd, daemon=True).start(); lim, last, err, ok = first, time.time(), "", False
        try:
            while True:
                try: l = q.get(timeout=1)
                except queue.Empty:
                    if time.time() - last > lim: err = "The engine stopped responding."; break
                    continue
                if l is None: break
                last = time.time(); m = re.match(r".*?@@(\{.*\})\s*$", l.decode("utf-8", "replace"))
                if not m: continue
                e = json.loads(m[1])
                if e["t"] == "ready": lim = idle
                if e["t"] == "error": err = e["msg"]
                if e["t"] in ("done", "bench"): ok = True
                if on(e) is False: err = "cancelled"; break
        finally:
            if p.poll() is None and (err or not ok): p.kill()
            try: code = p.wait(20)
            except Exception: p.kill(); code = -1
            log.close()
            if not bg: s.proc = None
        return ok, err or ("" if ok else f"The engine closed unexpectedly (code {code}).")
    def awake(s, on):
        if sys.platform == "win32":
            try: ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)
            except Exception: pass
        elif sys.platform == "darwin":
            c = getattr(s, "_caf", None); s._caf = None
            if c: c.terminate(); c.wait()
            if on:
                try: s._caf = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
                except OSError: pass
    def loop(s):
        while not s.stop:
            r = s.st.q("SELECT id FROM item WHERE status='queued' AND hidden=0 ORDER BY added LIMIT 1")
            if not r or not s.model_dir()[0] or s.st.get("paused", False) or s.bench["state"] == "running": s.wake.wait(2); s.wake.clear(); continue
            with s.busy:
                s.cur = r[0]["id"]; s.awake(True)
                try: s.process(s.cur)
                except media.MediaError as e: s.st.up(s.cur, status="error", msg=str(e))
                except Exception as e: s.st.up(s.cur, status="error", msg=f"{type(e).__name__}: {e}"[:300]); traceback.print_exc()
                finally: s.awake(False); s.cur = None; s.stage = ""
    def process(s, id):
        it = s.st.item(id); st = s.st; d = st.dir(id)
        if not os.path.exists(it["path"]): raise media.MediaError("The original file is no longer at its saved place.")
        st.up(id, status="working", msg=""); s.stage = "Reading file"; info = media.probe(it["path"])
        if not info["audio"]: raise media.MediaError("This file has no sound track to transcribe.")
        pcm = os.path.join(d, "audio.pcm"); fresh = not (it["pos"] > 0 and os.path.exists(pcm)); st.up(id, video=int(bool(info["video"])), dur=info["duration"])
        if fresh: s.stage = "Extracting sound"; st.up(id, pos=0, found=""); st.x("DELETE FROM seg WHERE item=?", id); media.to_pcm(it["path"], pcm)
        dur = os.path.getsize(pcm) / 32000; st.up(id, dur=dur)
        if info["video"] and (fresh or not st.q("SELECT 1 FROM visual WHERE item=? LIMIT 1", id)):
            r = s.look(id, notes0 := [])
            if r is False: return
        else: notes0 = []
        slide_words = ", ".join(O.slide_terms([v for v in st.visuals(id) if v["kind"] == "slide"]))
        mdir, mkey = s.model_dir(); notes = notes0; done = False
        order = s.order(); both = st.get("device", "AUTO") == "BOTH"; tw = {"segs": [], "th": None, "ok": False, "end": False}
        def twin():  # second pass on the NPU, same model, no vocabulary: it errs in different places, so the two can be combined
            def ont(e):
                if id in s.cancel or s.stop or tw["end"]: return False
                if e["t"] == "win": tw["segs"] += [tuple(x[:3]) for x in e["segs"]]
            tw["ok"], tw["err"] = s.worker(["--pcm", pcm, "--model", mdir, "--device", "NPU", "--cache", os.path.join(s.root, "cache"), "--start", "0", "--spec", "off", "--words", "", "--lang", st.get("lang", "en")], ont, bg=True)
        for dev in order:
            s.stage = f"Starting the speech engine on {dev}"
            spec = "off" if not st.get("hints", True) else it["spec"] if it["spec"] != "auto" else st.item(id)["found"] or "auto"
            def on(e, dev=dev):
                if id in s.cancel or s.stop: return False
                if e["t"] == "ready":
                    s.stage = f"Transcribing on {dev}" + (" and NPU" if both and dev != "NPU" and "NPU" in order else ""); st.up(id, device=dev, model=mkey)
                    if both and dev != "NPU" and "NPU" in order and not tw["th"]: tw["th"] = threading.Thread(target=twin, daemon=True); tw["th"].start()
                if e["t"] == "spec": st.up(id, found=e["name"])
                if e["t"] == "note": notes.append(e["msg"])
                if e["t"] == "win": st.window(id, e["start"], e["end"], e["segs"], e["flag"], e["speed"])
            ok, err = s.worker(["--pcm", pcm, "--model", mdir, "--device", dev, "--cache", os.path.join(s.root, "cache"), "--start", str(st.item(id)["pos"]), "--spec", spec, "--words", ", ".join(x for x in (it["words"], slide_words) if x), "--lang", st.get("lang", "en")] + (["--need-hints"] if st.get("device", "AUTO") in ("AUTO", "BOTH") and dev != order[-1] else []), on)
            if ok: done = True; break
            if s.stop: st.up(id, status="queued"); return
            if err == "cancelled": tw["end"] = True; s.cancel.discard(id); st.up(id, status="stopped", msg="Stopped. Press Continue to carry on from here."); return
            notes.append(f"{dev} was skipped: it cannot use the medical vocabulary." if "NOHINT" in err else f"{dev} did not work: {err}")
        if not done: tw["end"] = True; raise RuntimeError(" ".join(notes)[:280])
        st.x("DELETE FROM ref WHERE item=?", id + ":npu"); st.set("cmp2:" + id, None)
        if both and not tw["th"]: notes.append("The NPU pass was not run: " + ("the main pass itself ran on the NPU." if st.item(id)["device"] == "NPU" else "no NPU was found."))
        if tw["th"]:
            s.stage = "The NPU is finishing its pass"; tw["th"].join()
            if s.stop: st.up(id, status="queued"); return
            if tw["ok"] and tw["segs"]:
                with st.lock: st.db.executemany("INSERT INTO ref VALUES(?,?,?,?)", [(id + ":npu", a, b, t) for a, b, t in tw["segs"]]); st.db.commit()
            else: notes.append("The NPU pass did not finish" + (": " + tw.get("err", "")[:120] if tw.get("err") else "."))
        if it["spec"] in ("auto", ""):  # the opening minutes are often greetings: decide the specialty again from the whole lecture and its slides
            sp2 = G.detect(" ".join(x["text"] for x in st.segs(id)) + " " + " ".join(v["text"] for v in st.visuals(id)))
            if sp2: st.up(id, found=sp2)
        fx = s.repair(id)
        if fx: notes.append(f"{fx} known mis-hearings corrected (see Changes to undo).")
        if st.q("SELECT 1 FROM ref WHERE item=? LIMIT 1", id + ":npu"):
            try: c2 = s.compare(id, "npu"); notes.append(f"GPU and NPU passes combined: {c2['applied']} words taken from the NPU pass, {c2['asked']} for you to decide.")
            except Exception: traceback.print_exc()
        ears = [k for k in models.LISTENERS if models.listener_ready(s.root, k)] if st.get("second", True) and st.get("lang", "en") == "en" else []
        g = st.segs(id); used = []
        for k in ears:
            nm = models.LISTENERS[k]["name"]; s.stage = f"{nm} is cross-checking"; fl = []; alt = []; ag = []
            def on2(e, k=k):
                if id in s.cancel or s.stop: return False
                if e["t"] == "second":
                    w = [(x["id"], x["text"]) for x in g if e["start"] - .01 <= x["start"] < e["end"] - .01]; fl.extend(G.compare(w, e["text"], numbers=k == "parakeet") if w else []); alt.extend(e.get("segs", []))
                    if w or e["text"]: n = max(1, len(e["text"].split())); ag.append((G.agree(" ".join(t for _, t in w), e["text"]) * n, n))
            ok, err = s.worker(["--pcm", pcm, "--model", models.listener_dir(s.root, k), "--kind", k], on2, mod="miner.listener")
            if s.stop: st.up(id, status="queued"); return
            if not ok: s.cancel.discard(id); notes.append(f"{nm} did not finish its check; questions from earlier checks are kept."); continue
            # this listener's results replace only its own earlier ones, in one step; other sources' questions are never touched
            used.append(nm); seen = {(f["seg"], f["heard"], f["other"]) for f in st.q("SELECT seg,heard,other FROM flag WHERE item=? AND by<>?", id, nm)}
            with st.lock:
                st.db.execute("DELETE FROM flag WHERE item=? AND by=?", (id, nm))
                st.db.executemany("INSERT INTO flag(item,seg,heard,other,kind,by) VALUES(?,?,?,?,?,?)", [(id, f["seg"], f["heard"], f["other"], f["kind"], nm) for f in fl if (f["seg"], f["heard"], f["other"]) not in seen])
                if k == "parakeet": st.db.execute("DELETE FROM alt WHERE item=?", (id,)); st.db.executemany("INSERT INTO alt VALUES(?,?,?,?)", [(id, *z) for z in alt])
                st.db.commit()
            if k == "parakeet":
                if ag: st.up(id, agree=str(round(100 * sum(x for x, _ in ag) / sum(n for _, n in ag))))
        st.up(id, checked=" and ".join(used))
        s.stage = "Finding chapters"; s.outline(id)
        if media.web_ready(it["path"], info): st.up(id, play="original")
        else:
            s.stage = "Making a playable preview"
            try: media.proxy(it["path"], os.path.join(d, "preview.mp4"), info); st.up(id, play="preview")
            except Exception: notes.append("No in-app playback for this format.")
        os.remove(pcm); st.up(id, pos=dur)
        cl = st.get("cloud", {}); eng = s.engine()[0] if s.auto() else "rules"
        if eng == "rules" and cl.get("auto") and cl.get("model") and cl.get("who") in C.has(s.root):
            try: s.stage = "Checking with " + C.P[cl["who"]]["name"]; n = s.correct(id, cl["who"], cl["model"]); notes.append(f"{C.P[cl['who']]['name']}: {n[0]} words corrected, {n[1]} for you to decide.")
            except C.CloudError as e: notes.append(f"Cloud check skipped: {e}")
        if st.q("SELECT 1 FROM ref WHERE item=? LIMIT 1", id):
            try: s.compare(id)
            except Exception: traceback.print_exc()
        done_ai = False
        if eng != "rules":
            def tk(msg, x=None):
                s.stage = msg
                if s.stop or id in s.cancel: raise Halted("AI notes were stopped.")
            try: notes.append(s.ai_run(id, eng, tk)["msg"]); done_ai = True
            except Exception as e: isinstance(e, (C.CloudError, media.MediaError)) or traceback.print_exc(); s.cancel.discard(id); notes.append(f"AI notes were not made: {str(e)[:160]} Open the lecture and press the button to try again.")
        try: s.stage = "Writing complete notes"; done_ai or s.make_notes(id, "rules")
        except Exception: traceback.print_exc(); notes.append("Complete notes could not be written.")
        if st.get("autofolder", True):
            s.stage = "Saving the organised folder"
            try: s.write_folder(id); s.finished(id)
            except Exception as e: traceback.print_exc(); notes.append("The organised folder could not be saved.")
        st.up(id, status="done", msg=" ".join(notes)[:400])
    def look(s, id, notes):
        """Slides, surgical footage and speaker shots. Returns False if the user stopped it."""
        st = s.st; it = st.item(id); out = os.path.join(st.dir(id), "visuals"); s.stage = "Looking through the video"; s.share = 0
        def on(e):
            if id in s.cancel or s.stop: return False
            if e["t"] == "prog": s.stage = f"{e['msg']} ({round(100 * e['share'])}%)"
            if e["t"] == "note": notes.append(e["msg"])
        ok, err = s.worker(["--video", it["path"], "--out", out, "--dur", str(it["dur"])], on, mod="miner.visuals", idle=600)
        if s.stop: st.up(id, status="queued"); return False
        if err == "cancelled": s.cancel.discard(id); st.up(id, status="stopped", msg="Stopped. Press Continue to carry on from here."); return False
        if not ok: notes.append("Slides and clips could not be found in this video."); return True
        st.x("DELETE FROM visual WHERE item=?", id)
        for v in json.load(open(os.path.join(out, "visuals.json"), encoding="utf-8")): st.x("INSERT INTO visual(item,kind,start,end,at,title,text,file,shown,insets,session) VALUES(?,?,?,?,?,?,?,?,?,?,?)", id, v["kind"], v["start"], v["end"], v["at"], v["title"], v["text"], v["file"], json.dumps(v["shown"]), json.dumps(v["insets"]), int(bool(v.get("session"))))
        return True
    def view(s, id): v = O.enrich(s.st.visuals(id), g := s.st.segs(id)); return v, O.anatomy(v, g)
    def look_again(s, id):
        if not s.busy.acquire(blocking=False): raise media.MediaError("Wait for the current lecture to finish first.")
        s.job = {"item": id, "state": "running", "msg": "Looking through the video"}
        def go():
            s.cur = id
            try: n = []; s.look(id, n); s.st.index(id); s.st.up(id, status="done", msg=" ".join(n)); s.job = {"item": id, "state": "done", "msg": "Slides and clips are ready"}
            except Exception as e: s.job = {"item": id, "state": "error", "msg": str(e)[:200]}
            finally: s.cur = None; s.stage = ""; s.busy.release(); s.wake.set()
        threading.Thread(target=go, daemon=True).start()
    def tidy(s, id):
        if not s.st.segs(id) and not s.st.visuals(id) and not s.notes(id): raise media.MediaError("There is nothing to save yet.")
        def f(): root, n, c = s.write_folder(id, lambda m, x: s.job.update(msg=m)); return {"msg": f"Saved {n} slides and {c} surgery and scan clips", "path": root}
        s.background(id, "Starting", f)
    def spec_of(s, id): it = s.st.item(id); return it["spec"] if it["spec"] not in ("auto", "") else it["found"] or None
    def log(s, id, seg, before, after, why, by, pos=-1):
        """Records a change with where in the line it was made, so undo can find this exact occurrence later."""
        s.st.x("INSERT INTO change(item,seg,before,after,why,by,pos) VALUES(?,?,?,?,?,?,?)", id, seg, before, after, str(why)[:120], by, pos)
    def undo(s, id, cid):
        c = s.st.q("SELECT * FROM change WHERE id=? AND item=?", cid, id)
        if not c: raise media.MediaError("That change is no longer listed.")
        c = c[0]; r = s.st.q("SELECT text FROM seg WHERE rowid=?", c["seg"])
        if not r: s.st.x("DELETE FROM change WHERE id=?", cid); raise media.MediaError("That line was replaced since; there is nothing to put back.")
        t = r[0]["text"]; at = [m.start() for m in re.finditer(re.escape(c["after"]), t)]
        if not at: raise media.MediaError("That word was edited afterwards, so it cannot be put back automatically. Edit the line by hand.")
        i = min(at, key=lambda p: abs(p - c["pos"])) if c["pos"] >= 0 else at[0]
        s.st.x("UPDATE seg SET text=? WHERE rowid=?", t[:i] + c["before"] + t[i + len(c["after"]):], c["seg"]); s.st.x("DELETE FROM change WHERE id=?", cid); s.st.index(id)
    def srchash(s, id):
        import hashlib
        return hashlib.sha256(("\n".join(x["text"] for x in s.st.segs(id)) + "|" + "\n".join(n["text"] for n in s.notes(id))).encode()).hexdigest()[:16]
    def repair(s, id):
        """Known mis-hearings and near-misses of words printed on the slides. Each change is logged and can be undone; numbers, sides and negatives are never touched."""
        st = s.st; sw = O.slide_terms([v for v in st.visuals(id) if v["kind"] in ("slide", "image")], 400); sp = s.spec_of(id); n = 0
        st.x("DELETE FROM flag WHERE item=? AND by='Lecture Miner rule'", id)
        for x in st.segs(id):
            if sp in SP_MED or G.CUES & set(re.findall(r"[a-z]+", x["text"].lower())):
                for b, a_ in G.held_repairs(x["text"], sw, sp): st.x("INSERT INTO flag(item,seg,heard,other,kind,by) VALUES(?,?,?,?,?,?)", id, x["id"], b, a_, "side or negative", "Lecture Miner rule")
            t, ch = G.autofix(x["text"], sw, sp)
            if t != x["text"] and ch:
                st.x("UPDATE seg SET text=? WHERE rowid=?", t, x["id"]); n += len(ch)
                w = x["text"]; cur = 0
                for b, a, why in ch:
                    i = w.find(b, cur); i = w.find(b) if i < 0 else i
                    if i >= 0: w = w[:i] + a + w[i + len(b):]; cur = i + len(a)
                    s.log(id, x["id"], b, a, why, "Lecture Miner", i)
        return n
    def set_ref(s, id, text):
        g = T.parse_transcript(text)
        if len(g) < 5: raise media.MediaError("No timed lines were found. Copy YouTube's transcript with its times showing.")
        s.st.x("DELETE FROM ref WHERE item=?", id)
        with s.st.lock: s.st.db.executemany("INSERT INTO ref VALUES(?,?,?,?)", [(id, a, b, t) for a, b, t in g]); s.st.db.commit()
        return s.compare(id)
    def compare(s, id, src="yt"):
        """This transcript against another of the same audio (YouTube's captions, or the NPU pass): clear sound-alike wins are applied (logged), open questions become choices, the rest is noise."""
        npu = src == "npu"; who = "NPU pass (no vocabulary)" if npu else "YouTube captions"
        st = s.st; segs = st.segs(id); sp = s.spec_of(id); ref = [dict(r, text=G.autofix(r["text"], (), sp)[0]) for r in st.q("SELECT start,end,text FROM ref WHERE item=? ORDER BY start", id + ":npu" if npu else id)]
        if not segs or not ref: raise media.MediaError("Both transcripts are needed: this lecture's own and YouTube's.")
        fl, sm = G.compare_ref(segs, ref); by = {x["id"]: x for x in segs}; ear = sp in ("ENT and head-neck", "Temporal bone imaging"); ap = ak = 0
        st.x("DELETE FROM flag WHERE item=? AND by=?", id, who)
        for f in map(G.trim, fl):
            j = G.settle(f, ear); x = by.get(f["seg"])
            if not j or not x: continue
            rx = r"(?<!\w)" + r"\W+".join(map(re.escape, f["heard"].split())) + r"(?!\w)" if f["heard"] else None
            if j == "apply" and guard.risky(f["heard"], f["other"]): j = "ask"
            m = re.search(rx, x["text"], re.I) if j == "apply" and rx else None; to = (f["other"].capitalize() if m[0][0].isupper() else f["other"]) if m else ""
            if m and guard.risky(x["text"], x["text"][:m.start()] + to + x["text"][m.end():]): j, m = "ask", None  # judged again inside its whole line
            if j == "apply" and m:
                x["text"] = x["text"][:m.start()] + to + x["text"][m.end():]; st.x("UPDATE seg SET text=? WHERE rowid=?", x["text"], x["id"]); s.log(id, x["id"], m[0], to, "the NPU pass had the medical term" if npu else "YouTube's captions had the medical term", "NPU pass" if npu else "YouTube comparison", m.start()); ap += 1
            elif not st.q("SELECT 1 FROM flag WHERE item=? AND seg=? AND heard=? AND other=?", id, f["seg"], f["heard"], f["other"]): st.x("INSERT INTO flag(item,seg,heard,other,kind,by) VALUES(?,?,?,?,?,?)", id, f["seg"], f["heard"], f["other"], f["kind"], who); ak += 1
        sm.update(applied=ap, asked=ak, noise=len(fl) - ap - ak, when=time.time()); st.set(("cmp2:" if npu else "cmp:") + id, sm); s.outline(id); return sm
    def writer(s, engine):
        """(name, ask function, text size per request) for a notes or correction engine: 'rules', 'local:<model>' or '<provider>:<model>'."""
        if engine == "rules": return "Rules (the speaker's own sentences)", None, 7000
        who, _, model = engine.partition(":")
        if who == "local":
            if model not in llm.models(): raise media.MediaError("That local model is not running. Open Ollama, or choose another writer.")
            return f"Local AI ({model})", (lambda sy, tx, sc: llm.chat(model, sy, tx, sc)), 3800
        if who not in C.P or who not in C.has(s.root): raise media.MediaError("Add your key first, in Settings.")
        return f"{C.P[who]['name']} ({model})", (lambda sy, tx, sc: C.chat(s.root, who, model, sy, tx, sc, "notes", 16000)), 12000
    def make_notes(s, id, engine="rules", tick=lambda m, x: None):
        it = s.st.item(id); v, _ = s.view(id); g = s.st.segs(id)
        if not g and not v: raise media.MediaError("There is nothing to write notes from yet.")
        name, ask, size = s.writer(engine); n = N.build(it, v, g, s.notes(id), name, ask, size, tick); n["src"] = s.srchash(id); n["writer"] = engine
        s.st.x("INSERT INTO lecnote VALUES(?,?,?,?) ON CONFLICT(item) DO UPDATE SET made=excluded.made,engine=excluded.engine,data=excluded.data", id, n["made"], name, json.dumps(n)); return n
    def lecnote(s, id):
        """The saved notes. If the transcript or my notes changed since: rules notes are rewritten at once; AI-written notes are marked out of date."""
        r = s.st.q("SELECT data FROM lecnote WHERE item=?", id)
        if not r: return None
        n = json.loads(r[0]["data"])
        if n.get("src") and n["src"] != s.srchash(id):
            if n.get("writer", "rules") == "rules": return s.make_notes(id, "rules")
            n["stale"] = True
        return n
    # ---- one click: wording, clean transcript, structured notes
    def engines(s):
        """The AIs that can be used now: [{key, name, cloud}]. The user's cloud model first, then local models."""
        c = s.st.get("cloud", {}); out = []
        if c.get("who") in C.has(s.root) and c.get("model"): out.append({"key": f"{c['who']}:{c['model']}", "name": f"{C.P[c['who']]['name']}: {c['model']}", "cloud": True})
        return out + [{"key": "local:" + m, "name": "On this laptop: " + m, "cloud": False} for m in llm.models()]
    def engine(s):
        """(chosen engine, all engines). The last choice if it still works, otherwise the first available, otherwise rules."""
        E = s.engines(); k = s.st.get("ai", ""); keys = [e["key"] for e in E]
        return (k if k in keys or k == "rules" else keys[0] if keys else "rules"), E
    def auto(s):
        """AI notes for every new lecture? Until the user has chosen: yes for a free model on this laptop, no for a model that bills a key."""
        v = s.st.get("ai_auto"); return s.engine()[0].startswith("local:") if v is None else bool(v)
    def ai_state(s):
        k, E = s.engine(); return {"engine": k, "engines": E, "auto": s.auto(), "ask": s.st.get("ai_auto") is None and any(e["key"] == k and e["cloud"] for e in E)}
    def download(s, id, parts, fmt):
        """The Download menu: any mix of parts in one format."""
        if fmt not in X.FMT or not parts & set(X.PARTS): raise media.MediaError("Choose at least one thing to download.")
        it = s.st.item(id); v, _ = s.view(id); lec = s.lecnote(id) if parts & {"notes", "quiz"} else None
        if parts & {"notes", "quiz"} and not lec: lec = s.make_notes(id, "rules")
        r = X.make(it, v, lec, s.cleaned(id), s.ink(id), os.path.join(s.st.dir(id), "visuals"), parts, fmt, re.sub(r"[^\w .\-]+", "", it["title"]).strip()[:80] or "lecture")
        if not r: raise media.MediaError("This lecture has none of that yet.")
        return r
    # ---- library: delete, restore, erase
    def busy_with(s, id): return s.cur == id or (s.job.get("state") == "running" and s.job.get("item") == id)
    def own_copy(s, path): return bool(path) and os.path.dirname(os.path.abspath(path)) == os.path.abspath(s.inbox) and os.path.isfile(path)
    def bin(s): return [dict({k: x[k] for k in ("id", "title", "dur")}, copy=os.path.getsize(x["path"]) if s.own_copy(x["path"]) else 0) for x in s.st.q("SELECT id,title,dur,path FROM item WHERE hidden=1 ORDER BY added DESC")]
    def erase(s, id, video=False):
        """Deletes a lecture for good: its transcript, notes and pictures in the library. The original video stays, unless it is the copy in the Inbox and the user asked."""
        it = s.st.item(id)
        if not it or not it["hidden"]: raise media.MediaError("Move the lecture to Recently deleted first.")
        if s.busy_with(id): raise media.MediaError("Wait until this lecture has finished.")
        p = it["path"]
        if video and s.own_copy(p): os.remove(p)
        elif os.path.exists(p): s.st.set("gone", (s.st.get("gone", []) + [p])[-2000:])  # still in a watched folder: do not bring it back
        with s.st.lock:
            for t in ("seg", "draft", "visual", "note", "ink", "change", "lecnote", "alt", "flag", "clean", "fts"): s.st.db.execute(f"DELETE FROM {t} WHERE item=?", (id,))
            s.st.db.execute("DELETE FROM ref WHERE item IN (?,?)", (id, id + ":npu")); s.st.db.execute("DELETE FROM setting WHERE k IN (?,?,?)", ("cmp:" + id, "cmp2:" + id, "aifix:" + id)); s.st.db.execute("DELETE FROM item WHERE id=?", (id,)); s.st.db.commit()
        shutil.rmtree(os.path.join(s.root, "items", id), ignore_errors=True)
    def cleaned(s, id):
        have = {r["src"]: (r["text"], r["ai"]) for r in s.st.q("SELECT src,text,ai FROM clean WHERE item=?", id)}
        return K.document(s.st.segs(id), json.loads(s.st.item(id)["chapters"]), have, s.st.q("SELECT seg FROM flag WHERE item=?", id))
    def ai_run(s, id, eng, tick):
        """Everything the one button does. Each step keeps what it finished, so a second press carries on instead of paying twice."""
        st = s.st; it = st.item(id); who, _, model = eng.partition(":"); fixed = asked = 0
        if not st.segs(id): raise media.MediaError("There is no transcript yet.")
        if it["spec"] in ("auto", ""):
            sp = G.detect(" ".join(x["text"] for x in st.segs(id)) + " " + " ".join(v["text"] for v in st.visuals(id)))
            if sp and sp != it["found"]: st.up(id, found=sp)
        name, ask, size = s.writer(eng)
        if ask:
            nm = f"Local AI ({model})" if who == "local" else C.P[who]["name"]
            if st.get("aifix:" + id) != eng and (st.get("aifix:" + id) == "part" or not st.q("SELECT 1 FROM change WHERE item=? AND by=? UNION SELECT 1 FROM flag WHERE item=? AND by=? LIMIT 1", id, nm, id, nm)):
                st.set("aifix:" + id, "part")  # unfinished until every part has been sent
                fixed, asked = s.correct(id, who, model, lambda i, n: tick(f"Step 1 of 3: fixing misheard words ({i + 1} of {n})"))
            st.set("aifix:" + id, eng); have = {r["src"] for r in st.q("SELECT src FROM clean WHERE item=? AND ai=1", id)}
            K.run([x["text"] for x in T.sentences(st.segs(id)) if x["text"] not in have], ask, min(size, 3000 if who == "local" else 9000), lambda a, b, ok: st.x("INSERT INTO clean VALUES(?,?,?,?) ON CONFLICT(item,src) DO UPDATE SET text=excluded.text,ai=excluded.ai", id, a, b, ok), lambda i, n: tick(f"Step 2 of 3: cleaning the transcript ({i + 1} of {n})"))
        s.outline(id); tick("Step 3 of 3: writing the notes")
        n = s.make_notes(id, eng, lambda m, x: tick("Step 3 of 3: " + m[:1].lower() + m[1:])); d = it["folder"] and os.path.join(it["folder"], "3 Notes")
        if d and os.path.isdir(d):
            for k, f in (("notes", "Complete notes.html"), ("clean", "Clean transcript.txt")): open(os.path.join(d, f), "w", encoding="utf-8").write(s.export(id, k)[1])
            try: s.finished(id)
            except Exception: traceback.print_exc()
        q = len(st.q("SELECT 1 FROM flag WHERE item=?", id)); bad = n["audit"]["failed"]
        return {"msg": f"Notes and clean transcript are ready" + (f" ({name})" if ask else " (no AI)") + "." + (f" {bad} part(s) use the speaker's own sentences because the AI's reply could not be used." if bad else "") + (f" {q} question{'s' if q != 1 else ''} left for you." if q else "")}
    def grab(s, id, t):
        from . import visuals as V
        it = s.st.item(id)
        if it["url"] or not it["video"] or not os.path.exists(it["path"]): raise media.MediaError("A frame can only be captured from a video file on this computer.")
        d = os.path.join(s.st.dir(id), "grab.jpg"); im = V.grab(it["path"], float(t), d)
        if im is None: raise media.MediaError("That moment could not be read from the video.")
        v = O.add_shot(s.st, id, open(d, "rb").read(), float(t), span=False); os.remove(d); s.st.index(id); return {"v": v}
    def correct(s, id, who, model, tick=lambda a, b: None):
        """Cloud suggestions: safe sound-alike fixes are applied (and can be undone); anything touching numbers, sides or negatives is asked."""
        st = s.st; segs = st.segs(id); vis = [v for v in st.visuals(id)]; ref = [("a second pass of the same speech model on another chip, without the medical vocabulary", st.q("SELECT start,text FROM ref WHERE item=? ORDER BY start", id + ":npu")), ("YouTube captions, often wrong on medical terms", st.q("SELECT start,text FROM ref WHERE item=? ORDER BY start", id))]; loc = who == "local"; B = list(C.batches(segs, vis, 3000 if loc else 9000, ref)); done = asked = 0; nm = f"Local AI ({model})" if loc else C.P[who]["name"]
        if loc and model not in llm.models(): raise media.MediaError("That local model is not running. Open Ollama first.")
        for i, (part, text) in enumerate(B):
            tick(i, len(B)); by = {x["id"]: x for x in part}; low = " ".join(v["text"] for v in vis).lower()
            try: F = [f for f in llm.chat(model, C.SYS, text, C.SCHEMA).get("fixes", []) if isinstance(f, dict)] if loc else C.ask(s.root, who, model, text)
            except C.ReplyError: continue
            except C.CloudError: raise
            except Exception:
                if loc: continue
                raise
            for f in F:
                x = by.get(f.get("line"))
                if not x: continue
                j = C.judge(f, x, low); h, c = str(f["heard"]).strip() if j else "", str(f["correct"]).strip() if j else ""
                if j == "apply":
                    new = re.sub(r"(?<!\w)" + re.escape(h) + r"(?!\w)", lambda m: c, x["text"], count=1, flags=re.I); s.log(id, x["id"], h, c, f.get("why", ""), nm, (re.search(r"(?<!\w)" + re.escape(h) + r"(?!\w)", x["text"], re.I) or re.search("", "")).start()); st.x("UPDATE seg SET text=? WHERE rowid=?", new, x["id"]); x["text"] = new; done += 1
                elif j == "ask" and not st.q("SELECT 1 FROM flag WHERE item=? AND seg=? AND heard=?", id, x["id"], h): st.x("INSERT INTO flag(item,seg,heard,other,kind,by) VALUES(?,?,?,?,?,?)", id, x["id"], h, c, "check", nm); asked += 1
        st.index(id); return done, asked
    def write_folder(s, id, tick=lambda m, x: None):
        it = s.st.item(id); v, a = s.view(id); sent = T.sentences(s.st.segs(id)); pe = T.pearls(sent, 15); old = it["folder"] if it["folder"] and os.path.isdir(it["folder"]) else None
        root, n, c = O.folder(it, v, a, os.path.join(s.st.dir(id), "visuals"), os.path.join(s.root, "Organised"), pe, [s.export(id, k) for k in ("txt", "md", "srt")] + [("Clean transcript.txt", s.export(id, "clean")[1])], tick, notes=s.notes(id), ink=s.ink(id), old=old, segs=s.st.segs(id), lec=s.lecnote(id)); s.st.up(id, folder=root); O.index(os.path.join(s.root, "Organised"), s.st.q("SELECT * FROM item WHERE folder!='' AND hidden=0 ORDER BY title")); return root, n, c
    def notes(s, id): return s.st.q("SELECT * FROM note WHERE item=? ORDER BY t,id", id)
    def ink(s, id): return {x["visual"]: json.loads(x["shapes"]) for x in s.st.q("SELECT * FROM ink WHERE item=?", id)}
    def finished(s, id):
        """The ready-made file at the top of the organised folder."""
        d = s.st.item(id)["folder"]
        if not d or not os.path.isdir(d): return
        n, b = s.download(id, {"slides", "notes", "transcript"}, "pdf")
        with open(os.path.join(d, "Slides, notes and transcript.pdf"), "wb") as f: f.write(b)
    def background(s, id, msg, f):
        if s.job.get("state") == "running": raise media.MediaError("Another job is still running.")
        s.job = {"item": id, "state": "running", "msg": msg}
        def go():
            try: s.job = {"item": id, "state": "done", **f()}
            except (C.CloudError, media.MediaError) as e: s.job = {"item": id, "state": "error", "msg": str(e)}
            except Exception as e: traceback.print_exc(); s.job = {"item": id, "state": "error", "msg": f"Could not finish: {e}"[:250]}
        threading.Thread(target=go, daemon=True).start()
    def link(s, url, title="", credit=""):
        m = re.search(r"(?:youtu\.be/|v=|/embed/|/shorts/|/live/)([\w-]{11})(?![\w-])", url)
        if not m or not re.match(r"(https?://)?([\w-]+\.)?(youtube(-nocookie)?\.com|youtu\.be)/", url.strip()): raise media.MediaError("That is not a YouTube video link.")
        id, new = s.st.add("https://www.youtube.com/watch?v=" + m[1]); s.st.up(id, status="done", url=m[1], play="youtube", video=1, credit=credit)
        if new: s.st.up(id, title=title.strip() or "YouTube " + m[1])
        return {"id": id}
    def paste(s, id, text):
        """Transcript copied from YouTube's own panel, or SRT/VTT."""
        g = T.parse_transcript(text)
        if not g: raise media.MediaError("No timed lines were found. Copy the transcript with its times showing.")
        s.st.x("DELETE FROM seg WHERE item=?", id); s.st.x("DELETE FROM flag WHERE item=?", id)
        with s.st.lock: s.st.db.executemany("INSERT INTO seg VALUES(?,?,?,?,?,'')", [(id, a, b, t, t) for a, b, t in g]); s.st.db.commit()
        s.st.up(id, dur=max(s.st.item(id)["dur"], g[-1][1]), found=G.detect(" ".join(t for _, _, t in g)) or "general"); fx = s.repair(id); s.outline(id); return {"lines": len(g), "fixed": fx}
    def outline(s, id):
        ch = T.chapters(T.sentences(s.st.segs(id))); S = [v for v in s.st.visuals(id) if v["kind"] == "slide" and len(v["title"]) > 3 and not v.get("session")]
        if len(S) >= 3:  # a chapter is called what the first slide inside it is called; keyword titles are the fallback
            for c in ch:
                t = next((v["title"] for v in S if any(c["start"] - 1 <= a < c["end"] for a, _ in v["shown"])), None)
                if t: c["title"] = t if not t.isupper() else t.capitalize()
        s.st.up(id, chapters=json.dumps(ch)); s.st.index(id)
    def watch(s):
        while not s.stop:
            for d in [s.inbox] + ([s.st.get("watch")] if s.st.get("watch") else []):
                try:
                    for e in os.scandir(d):
                        if e.is_file() and os.path.splitext(e.name)[1].lower() in media.VIDEO | media.AUDIO:
                            z = (e.stat().st_size, e.stat().st_mtime)
                            if s.seen.get(e.path) == z and not s.st.q("SELECT 1 FROM item WHERE path=?", e.path) and e.path not in s.st.get("gone", []): s.st.add(e.path); s.wake.set()
                            s.seen[e.path] = z
                except OSError: pass
            time.sleep(4)
    def add(s, p, credit="", words=""):
        p = os.path.abspath(os.path.expanduser(p.strip().strip('"'))); ex = media.VIDEO | media.AUDIO
        if os.path.isdir(p): fs = sorted(os.path.join(r, f) for r, _, z in os.walk(p) for f in z if os.path.splitext(f)[1].lower() in ex)[:500]
        elif os.path.isfile(p) and os.path.splitext(p)[1].lower() in ex: fs = [p]
        else: raise media.MediaError("No video or audio file was found there.")
        n = sum(s.st.add(f, credit, words)[1] for f in fs); s.wake.set(); return {"added": n, "already": len(fs) - n}
    def fetch_listener(s, k):
        if s.dl.get("state") == "running": return
        s.dl = {"state": "running", "key": k, "done": 0, "total": 1}
        def go():
            try: models.get_listener(s.root, k, lambda a, b: s.dl.update(done=a, total=b)); s.dl = {"state": "done", "key": k}
            except Exception as e: s.dl = {"state": "error", "key": k, "msg": f"Download stopped: {e}. Press again to retry."[:300]}
        threading.Thread(target=go, daemon=True).start()
    def install(s, keys):
        """First-run setup: downloads the chosen engines one after another. 'small' and friends are speech models, the rest are second listeners."""
        keys = [k for k in keys if (k in models.CHOICES and not models.ready(s.root, k)) or (k in models.LISTENERS and not models.listener_ready(s.root, k))]
        if s.dl.get("state") == "running" or not keys: return
        need = sum(models.CHOICES[k][2] * 1e6 if k in models.CHOICES else models.LISTENERS[k]["size"] * 2.5 for k in keys)
        if shutil.disk_usage(s.root).free < need + 1e9: raise media.MediaError(f"This needs about {need / 1e9 + 1:.0f} GB of free disk space.")
        s.dl = {"state": "running", "key": keys[0], "done": 0, "total": 1, "left": len(keys) - 1}
        def go():
            for i, k in enumerate(keys):
                s.dl = {"state": "running", "key": k, "done": 0, "total": 1, "left": len(keys) - 1 - i}
                try:
                    up = lambda a, b: s.dl.update(done=a, total=b)
                    if k in models.CHOICES: models.download(s.root, k, up); s.st.set("model", k); s.wake.set()
                    else: models.get_listener(s.root, k, up)
                except Exception as e: s.dl = {"state": "error", "key": k, "msg": f"Download stopped: {e}. Press again to resume."[:300], "keys": keys[i:]}; return
            s.dl = {"state": "done", "key": keys[-1]}
        threading.Thread(target=go, daemon=True).start()
    def fetch(s, key):
        if s.dl.get("state") == "running": return
        s.dl = {"state": "running", "key": key, "done": 0, "total": 1}
        def go():
            try: models.download(s.root, key, lambda a, b: s.dl.update(done=a, total=b)); s.dl = {"state": "done", "key": key}; s.st.set("model", key); s.wake.set()
            except Exception as e: s.dl = {"state": "error", "key": key, "msg": f"Download stopped: {e}. Press again to resume."[:300]}
        threading.Thread(target=go, daemon=True).start()
    def run_bench(s):
        if s.bench["state"] == "running": return
        md, k = s.model_dir()
        if not md: raise media.MediaError("Download a speech model first.")
        if not s.busy.acquire(blocking=False): raise media.MediaError("Wait for the current lecture to finish, or stop it first.")
        s.bench = {"state": "running", "rows": [], "model": k}
        def go():
            try:
                pcm = os.path.join(s.root, "bench.pcm"); media.to_pcm(os.path.join(APP, "sample.wav"), pcm)
                for d in s.devices():
                    dev = d[0]; row = {"device": dev, "name": d[1], "state": "running"}; s.bench["rows"].append(row)
                    def on(e, row=row):
                        if e["t"] == "ready": row["load"] = e["load"]
                        if e["t"] == "bench": row.update(speed=round(e["speed"], 1), text=e["text"])
                    ok, err = s.worker(["--pcm", pcm, "--model", md, "--device", dev, "--cache", os.path.join(s.root, "cache"), "--lang", "en", "--bench"], on); row.update(state="ok" if ok else "failed", msg=err)
                s.st.set("bench", {"rows": s.bench["rows"], "model": k, "when": time.time()})
            except Exception as e: s.bench["msg"] = str(e)[:200]
            finally: s.bench["state"] = "done"; s.busy.release(); s.wake.set()
        threading.Thread(target=go, daemon=True).start()
    def draft(s, id, kind, limit, n, engine, chapter=None):
        it = s.st.item(id); sent = T.sentences(s.st.segs(id)); ch = json.loads(it["chapters"]); limit = max(100, min(4000, int(limit))); n = max(2, min(24, int(n))); room = limit - (7 if kind == "thread" else 0)
        rng = [ch[chapter]] if chapter is not None else ch; idx = lambda c: [i for i, x in enumerate(sent) if c["start"] - .01 <= x["start"] < c["end"]]; note = ""
        if engine == "rules":
            pool = [i for c in rng for i in idx(c)]; sub = [sent[i] for i in pool]
            ps = [{"text": p["text"], "src": [pool[j] for j in p["src"]]} for p in T.rule_posts(sub, room, n)]; name = "Rules (speaker's own words)"
        else:
            if engine not in llm.models(): raise media.MediaError("That local writing model is not running. Open Ollama, or use the rules option.")
            ps = []; use = rng if len(rng) <= n else sorted(sorted(rng, key=lambda c: -sum(p["score"] for p in T.pearls([sent[i] for i in idx(c)], 3)))[:n], key=lambda c: c["start"]); left = n
            for k, c in enumerate(use):
                want = max(1, round(left / (len(use) - k))); ids = idx(c)
                while sum(len(sent[i]["text"]) for i in ids) > 14000:
                    best = {p["idx"] for p in T.pearls([sent[i] for i in ids], max(4, len(ids) // 2))}; new = [i for j, i in enumerate(ids) if j in best]
                    ids = new if 0 < len(new) < len(ids) else ids[:len(ids) // 2]
                if not ids: continue
                try: got = llm.posts(engine, sent, ids, want, room, c["title"])
                except Exception as e: got = []; note = "One section could not be drafted."
                ps += got; left -= len(got)
            name = engine
        if not ps: raise media.MediaError("Nothing strong enough to post was found here. Try the whole lecture, or a different section.")
        tm = {x["id"]: x["start"] for x in s.st.segs(id)}; fl = [(tm[f["seg"]], f) for f in s.st.q("SELECT * FROM flag WHERE item=?", id) if f["seg"] in tm]
        out = T.finish(ps, sent, limit, it["credit"], kind, fl); did = s.st.x("INSERT INTO draft(item,made,kind,engine,posts) VALUES(?,?,?,?,?)", id, time.time(), kind, name, json.dumps(out)); return {"id": did, "posts": out, "engine": name, "note": note}
    def srt(s, id, a=0, b=1e12, vtt=False):
        def f(t): t = max(0, t); m = int(round(t * 1000)); z = f"{m//3600000:02d}:{m//60000%60:02d}:{m//1000%60:02d},{m%1000:03d}"; return z.replace(",", ".") if vtt else z
        g = [x for x in s.st.segs(id) if x["end"] > a and x["start"] < b]; o = [f"{'' if vtt else str(i) + chr(10)}{f(max(x['start'], a) - a)} --> {f(min(x['end'], b) - a)}\n{x['text']}\n" for i, x in enumerate(g, 1)]
        return ("WEBVTT\n\n" if vtt else "") + "\n".join(o)
    def export(s, id, k):
        it = s.st.item(id); g = s.st.segs(id); ch = json.loads(it["chapters"]); name = re.sub(r"[^\w .\-]+", "", it["title"]).strip()[:80] or "lecture"
        if k == "srt": return name + ".srt", s.srt(id)
        if k == "vtt": return name + ".vtt", s.srt(id, vtt=True)
        if k == "json": return name + ".json", json.dumps({"title": it["title"], "credit": it["credit"], "duration": it["dur"], "device": it["device"], "model": it["model"], "chapters": ch, "segments": g}, ensure_ascii=False, indent=1)
        sent = T.sentences(g); pe = T.pearls(sent, 15); by = lambda c: [x for x in sent if c["start"] - .01 <= x["start"] < c["end"]]
        if k == "txt": return name + ".txt", "\n\n".join(f"[{T.fmt(c['start'])}] {c['title'].upper()}\n" + " ".join(x["text"] for x in by(c)) for c in ch)
        if k == "md": return name + ".md", f"---\ntitle: {json.dumps(it['title'], ensure_ascii=False)}\nspeaker: {json.dumps(it['credit'], ensure_ascii=False)}\nlength: {T.fmt(it['dur'])}\ntags: [lecture]\n---\n\n> Machine transcript. Check names, numbers and drug doses against the recording.\n\n## High-yield lines\n\n" + "\n".join(f"- {p['text']} `{T.fmt(p['start'])}`" for p in pe) + "\n\n" + "\n\n".join(f"## {c['title']} `{T.fmt(c['start'])}`\n\n" + " ".join(x["text"] for x in by(c)) for c in ch) + "\n"
        if k == "html":
            e = html.escape; body = "".join(f"<h2 id=c{i}>{e(c['title'])}<time>{T.fmt(c['start'])}</time></h2><p>{e(' '.join(x['text'] for x in by(c)))}</p>" for i, c in enumerate(ch))
            return name + ".html", f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>{e(it['title'])}</title><style>body{{background:#101312;color:#e6ebe8;font:17px/1.65 system-ui;max-width:44rem;margin:3rem auto;padding:0 1.2rem}}h1{{font-size:1.9rem;line-height:1.2}}h2{{font-size:1.15rem;margin-top:2.4rem}}time{{color:#7fb8a4;font:.8rem ui-monospace,monospace;margin-left:.7rem}}a{{color:#9fd3c1}}aside{{color:#9aa5a0;font-size:.9rem}}</style><h1>{e(it['title'])}</h1><aside>{e(it['credit'])} · {T.fmt(it['dur'])} · Machine transcript: check names, numbers and doses against the recording.</aside><h2>High-yield lines</h2><ul>" + "".join(f"<li>{e(p['text'])}<time>{T.fmt(p['start'])}</time></li>" for p in pe) + "</ul>" + body
        if k == "clean": return name + " - clean transcript.txt", K.plain(s.cleaned(id), it["title"], True)
        if k in ("notes", "notesmd", "cards"):
            n = s.lecnote(id)
            if not n: raise media.MediaError("Write the complete notes first.")
            return {"notes": (name + " - complete notes.html", N.page(n, os.path.join(s.st.dir(id), "visuals"), clean=s.cleaned(id))), "notesmd": (name + " - complete notes.md", N.md(n)), "cards": (name + " - self-test cards.txt", N.cards_tsv(n))}[k]
        if k == "pack": v, a = s.view(id); return name + " - study pack.html", O.pack(it, v, a, os.path.join(s.st.dir(id), "visuals"), pe, s.notes(id), s.ink(id), g)
        if k == "pdf":
            v, a = s.view(id)
            if not any(x["kind"] in ("slide", "image") for x in v): raise media.MediaError("There are no slides in this lecture.")
            f = os.path.join(s.st.dir(id), "slides.pdf"); O.pdf(it, v, os.path.join(s.st.dir(id), "visuals"), f, s.notes(id), s.ink(id)); return name + " - slides with notes.pdf", open(f, "rb").read()
        raise media.MediaError("Unknown format")
def make_handler(m, port):
    ui = os.path.join(HERE, "ui.html"); hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(s, *a): pass
        def out(s, b, ct="application/json", code=200, extra=()):
            if not isinstance(b, bytes): b = (b if isinstance(b, str) else json.dumps(b)).encode("utf-8")
            s.send_response(code); s.send_header("Content-Type", ct); s.send_header("Content-Length", str(len(b))); s.send_header("Cache-Control", "no-store"); s.send_header("X-Content-Type-Options", "nosniff")
            for k, v in extra: s.send_header(k, v)
            s.end_headers()
            if s.command != "HEAD": s.wfile.write(b)
        def drain(s, most=1 << 20):
            """Reads what the browser is still sending before a refusal: on Windows, closing earlier can wipe out the answer."""
            s.close_connection = True; n = min(most, int(s.headers.get("Content-Length") or 0))
            try:
                while n > 0 and (z := s.rfile.read(min(1 << 20, n))): n -= len(z)
            except (OSError, ValueError): pass
        def guard(s, write=False):
            og = s.headers.get("Origin")
            if s.headers.get("Host") not in hosts or (og and og.split("//")[-1] not in hosts) or (write and s.headers.get("X-Lecture-Miner") != "1"): s.drain(); s.out({"error": "Refused"}, code=403); return False
            return True
        def file(s, p):
            if not os.path.isfile(p): return s.out({"error": "File not found"}, code=404)
            n = os.path.getsize(p); a, b, code = 0, n - 1, 200; r = re.match(r"bytes=(\d*)-(\d*)$", s.headers.get("Range", ""))
            if r and (r[1] or r[2]):
                if r[1]: a = int(r[1]); b = min(int(r[2]) if r[2] else n - 1, n - 1)
                else: a = max(0, n - int(r[2]))
                if a > b: return s.out(b"", code=416, extra=[("Content-Range", f"bytes */{n}")])
                code = 206
            ct = {".m4v": "video/mp4", ".mov": "video/mp4", ".m4a": "audio/mp4", ".vtt": "text/vtt"}.get(os.path.splitext(p)[1].lower()) or mimetypes.guess_type(p)[0] or "application/octet-stream"
            s.send_response(code); s.send_header("Content-Type", ct); s.send_header("Accept-Ranges", "bytes"); s.send_header("Content-Length", str(b - a + 1)); 
            if code == 206: s.send_header("Content-Range", f"bytes {a}-{b}/{n}")
            s.end_headers()
            if s.command == "HEAD": return
            try:
                with open(p, "rb") as f:
                    f.seek(a); left = b - a + 1
                    while left > 0:
                        z = f.read(min(1 << 18, left))
                        if not z: break
                        s.wfile.write(z); left -= len(z)
            except (ConnectionError, OSError): s.close_connection = True
        def do_HEAD(s): s.do_GET()
        def do_GET(s):
            if not s.guard(): return
            u = urllib.parse.urlparse(s.path); q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}; id = q.get("id", "")
            try:
                if u.path == "/": return s.out(open(ui, "rb").read(), "text/html; charset=utf-8", extra=[("Referrer-Policy", "strict-origin-when-cross-origin"), ("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; frame-src https://www.youtube-nocookie.com https://www.youtube.com; script-src 'self' 'unsafe-inline' https://www.youtube.com;  img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")])
                if u.path == "/api/state":
                    md, mk = m.model_dir()
                    return s.out({"app": "lecture-miner", "version": VERSION, "mac": sys.platform == "darwin", "items": m.st.q("SELECT id,title,credit,status,msg,dur,pos,video,device,speed,added,found,url,(SELECT file FROM visual v JOIN item i ON i.id=v.item WHERE v.item=item.id AND v.hidden=0 AND v.kind!='speaker' ORDER BY v.kind!='slide',v.start<i.dur*0.04,v.start LIMIT 1) AS cover,(SELECT count(*) FROM visual v WHERE v.item=item.id AND v.hidden=0 AND v.kind IN ('slide','image')) AS nslides,(SELECT engine FROM lecnote l WHERE l.item=item.id) AS writer FROM item WHERE hidden=0 ORDER BY added DESC"), "current": m.cur, "stage": m.stage, "model": mk, "root": m.root, "inbox": m.inbox, "download": m.dl, "job": m.job, "paused": m.st.get("paused", False), "ai": m.ai_state(), "welcome": not m.st.get("welcomed") and not m.st.q("SELECT 1 FROM item LIMIT 1"), "nbin": len(m.st.q("SELECT 1 FROM item WHERE hidden=1")), "dl": m.st.get("dl", {})})
                if u.path == "/api/setup":
                    return s.out({"devices": m.devices(), "writers": llm.models(), "bench": m.bench if m.bench["state"] != "idle" else dict(m.st.get("bench", {"rows": []}), state="saved"), "cloud": {"have": C.has(m.root), "set": m.st.get("cloud", {}), "all": [{"key": k, "name": v["name"], "url": v["keys"]} for k, v in C.P.items()]}, "specialties": list(SP.S), "listeners": [{"key": k, "name": v["name"], "ready": models.listener_ready(m.root, k), "terms": v["terms"], "accept": v["accept"], "mb": round(v["size"] / 1e6)} for k, v in models.LISTENERS.items()], "choices": [{"key": k, "name": v[1], "mb": v[2], "ready": models.ready(m.root, k)} for k, v in models.CHOICES.items()], "settings": {k: m.st.get(k, d) for k, d in (("model", "small"), ("device", "AUTO"), ("lang", "en"), ("hints", True), ("second", True), ("watch", ""), ("autofolder", True))}})
                if u.path == "/api/bin": return s.out(m.bin())
                if u.path == "/api/search": return s.out(m.st.search(q.get("q", ""), id or None))
                it = m.st.item(id) if re.fullmatch(r"[0-9a-f]{10}", id) else None
                if not it: return s.out({"error": "Not found"}, code=404)
                if u.path == "/api/item":
                    vis, anat = m.view(id); sw = O.slide_terms(vis, 200); g = m.st.segs(id); ear = it["found"] in ("ENT and head-neck", "Temporal bone imaging") or len(G._EAR.findall(" ".join(x["text"] for x in g))) > 12; sent = T.sentences(g); db = [dict(id=x["id"], heard=h, options=o) for x in g for h, o in G.doubtful(x["text"], sw, ear)]
                    return s.out({**it, "chapters": json.loads(it["chapters"]), "slides": json.loads(it["slides"]), "segs": g, "visuals": vis, "anatomy": anat, "notes": m.notes(id), "ink": m.ink(id), "book": O.notebook(vis, g, m.notes(id)), "changes": m.st.q("SELECT c.*,s.start FROM change c JOIN seg s ON s.rowid=c.seg WHERE c.item=? ORDER BY s.start", id), "cover": O.coverage(it, vis, g), "lec": m.lecnote(id), "clean": m.cleaned(id), "cmp": m.st.get("cmp:" + id), "cmp2": (lambda c2: c2 and dict(c2, open=len(m.st.q("SELECT 1 FROM flag WHERE item=? AND by='NPU pass (no vocabulary)'", id))))(m.st.get("cmp2:" + id)), "hasref": bool(m.st.q("SELECT 1 FROM ref WHERE item=? LIMIT 1", id)), "writers": llm.models(), "cloud": m.st.get("cloud", {}), "cloudkeys": C.has(m.root), "doubt": db, "hasalt": bool(m.st.q("SELECT 1 FROM alt WHERE item=? LIMIT 1", id)), "flags": m.st.q("SELECT f.* FROM flag f JOIN seg s ON s.rowid=f.seg WHERE f.item=? ORDER BY s.start", id), "specialties": list(SP.S), "pearls": T.pearls(sent, 15), "drafts": [dict(x, posts=json.loads(x["posts"])) for x in m.st.q("SELECT * FROM draft WHERE item=? ORDER BY id DESC LIMIT 10", id)], "clips": sorted(f for f in os.listdir(os.path.join(m.st.dir(id), "clips"))) if os.path.isdir(os.path.join(m.st.dir(id), "clips")) else []})
                if u.path == "/api/media": return s.file(it["path"] if it["play"] == "original" else os.path.join(m.st.dir(id), "preview.mp4"))
                if u.path == "/api/vtt": return s.out(m.srt(id, vtt=True), "text/vtt; charset=utf-8")
                if u.path == "/api/slide" and re.fullmatch(r"f\d{4}\.jpg", q.get("f", "")): return s.file(os.path.join(m.st.dir(id), "slides", q["f"]))
                if u.path == "/api/visual" and re.fullmatch(r"(t_)?[a-z]+\d{4}\.jpg", q.get("f", "")): return s.file(os.path.join(m.st.dir(id), "visuals", q["f"]))
                if u.path == "/api/clip" and re.fullmatch(r"clip_[\d\-]+\.(mp4|m4a)", q.get("f", "")): return s.file(os.path.join(m.st.dir(id), "clips", q["f"]))
                if u.path == "/api/download":
                    P = set(q.get("parts", "").split(",")) & set(X.PARTS); n, b = m.download(id, P, q.get("fmt", "pdf")); q.get("keep") == "1" and m.st.set("dl", {"parts": sorted(P), "fmt": q.get("fmt", "pdf")})
                    if q.get("page") == "1": return s.out(b, "application/x-lecture-miner", extra=[("X-Name", urllib.parse.quote(n)), ("X-Size", str(len(b)))])  # fetched by the page: download managers take over anything that looks like a file and leave the page empty-handed
                    return s.out(b, "application/octet-stream", extra=[("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(n))])
                if u.path == "/api/export":
                    n, b = m.export(id, q.get("fmt", "")); b = b if isinstance(b, bytes) else b.encode("utf-8")
                    if q.get("page") == "1": return s.out(b, "application/x-lecture-miner", extra=[("X-Name", urllib.parse.quote(n)), ("X-Size", str(len(b)))])
                    return s.out(b, "application/octet-stream", extra=[("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(n))])
                s.out({"error": "Not found"}, code=404)
            except media.MediaError as e: s.out({"error": str(e)}, code=400)
            except ConnectionError: s.close_connection = True
            except Exception as e: traceback.print_exc(); s.out({"error": f"{type(e).__name__}: {e}"[:300]}, code=500)
        def do_PUT(s):
            if not s.guard(True): return
            q = urllib.parse.parse_qs(urllib.parse.urlparse(s.path).query); n = int(s.headers.get("Content-Length", 0)); name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", os.path.basename(q.get("name", [""])[0])).strip(". ")
            if urllib.parse.urlparse(s.path).path == "/api/shot":
                id = q.get("id", [""])[0]; it = m.st.item(id) if re.fullmatch(r"[0-9a-f]{10}", id) else None
                if not it or not 0 < n < 30_000_000: s.drain(1 << 26); return s.out({"error": "That picture could not be added."}, code=400)
                try: v = O.add_shot(m.st, id, s.rfile.read(n), float(q.get("t", ["0"])[0])); m.st.index(id); return s.out({"v": v})
                except Exception as e: return s.out({"error": f"That picture could not be read: {e}"[:200]}, code=400)
            if os.path.splitext(name)[1].lower() not in media.VIDEO | media.AUDIO or n <= 0: s.drain(1 << 26); return s.out({"error": f"{name or 'This file'} is not a video or audio file."}, code=400)
            if shutil.disk_usage(m.inbox).free < n * 1.2 + 5e8: s.close_connection = True; return s.out({"error": "Not enough free disk space."}, code=400)
            p = os.path.join(m.inbox, name); b, e = os.path.splitext(p); i = 2
            while os.path.exists(p): p = f"{b} ({i}){e}"; i += 1
            tmp = p + ".part"; left = n
            try:
                with open(tmp, "wb") as f:
                    while left > 0:
                        z = s.rfile.read(min(1 << 20, left))
                        if not z: raise ConnectionError
                        f.write(z); left -= len(z)
                os.replace(tmp, p); s.out(m.add(p, q.get("credit", [""])[0], q.get("words", [""])[0]))
            except ConnectionError:
                s.close_connection = True
                if os.path.exists(tmp): os.remove(tmp)
        def do_POST(s):
            if not s.guard(True): return
            try:
                n = int(s.headers.get("Content-Length", 0))
                if n > 2_000_000: s.drain(1 << 26); return s.out({"error": "Too large"}, code=413)
                b = json.loads(s.rfile.read(n) or b"{}"); a = s.path[5:]; id = b.get("id", ""); it = m.st.item(id) if id else None
                if a == "add": return s.out(m.add(b["path"], b.get("credit", ""), b.get("words", "")))
                if a == "model" and b["key"] in models.CHOICES: m.fetch(b["key"]); return s.out({})
                if a == "listener":
                    if b.get("key") not in models.LISTENERS: return s.out({"error": "Not found"}, code=404)
                    if models.LISTENERS[b["key"]]["accept"] and b.get("accept") is not True: raise media.MediaError("Please read and accept the terms first.")
                    m.fetch_listener(b["key"]); return s.out({})
                if a == "link": return s.out(m.link(b["url"], b.get("title", ""), b.get("credit", "")))
                if a == "cloudkey":
                    if b["who"] not in C.P: return s.out({"error": "Not found"}, code=404)
                    old = C._all(m.root).get(b["who"]); C.save_key(m.root, b["who"], str(b["key"]))
                    try: L = C.models(m.root, b["who"]) if b["key"].strip() else []
                    except Exception: C.put_back(m.root, b["who"], old); raise  # a key that does not work is not kept, and does not replace one that did
                    return s.out({"models": L})
                if a == "cloudmodels": return s.out({"models": C.models(m.root, b["who"])})
                if a == "cloudset": m.st.set("cloud", {"who": b["who"], "model": str(b["model"])[:100], "auto": bool(b.get("auto"))}); return s.out({})
                if a == "install":
                    K_ = [str(k) for k in b.get("keys", [])]
                    if any(k in models.LISTENERS and models.LISTENERS[k]["accept"] for k in K_) and b.get("accept") is not True: raise media.MediaError("Please read and accept Google's terms first.")
                    m.install(K_); return s.out({})
                if a == "welcomed": m.st.set("welcomed", True); return s.out({})
                if a == "aiset":
                    if "engine" in b:
                        if b["engine"] != "rules" and b["engine"] not in [e["key"] for e in m.engines()]: raise media.MediaError("That AI is not available now.")
                        m.st.set("ai", b["engine"])
                    if "auto" in b: m.st.set("ai_auto", bool(b["auto"]))
                    return s.out({})
                if a == "aistop": m.halt = True; return s.out({})
                if a == "folderall":
                    ids = [x["id"] for x in m.st.q("SELECT id FROM item WHERE status='done' AND hidden=0")]
                    def fa():
                        for i, x in enumerate(ids, 1): m.job.update(msg=f"Saving folder {i} of {len(ids)}"); m.write_folder(x)
                        return {"msg": f"{len(ids)} lecture folders saved", "path": os.path.join(m.root, "Organised")}
                    m.background("", "Starting", fa); return s.out({})
                if a == "bench": m.run_bench(); return s.out({})
                if a == "set":
                    for k, v in b.items():
                        if k in ("model", "device", "lang", "hints", "second", "autofolder", "watch", "paused"):
                            if k == "watch" and v and not os.path.isdir(v): raise media.MediaError("That folder does not exist.")
                            m.st.set(k, v)
                    m.wake.set(); return s.out({})
                if a == "reveal":
                    p = os.path.join(m.root, "Organised") if b.get("what") == "organised" else m.inbox if b.get("what") == "inbox" else os.path.join(m.st.dir(id), "clips") if it else m.root
                    if sys.platform == "win32": os.startfile(p)
                    elif sys.platform == "darwin": subprocess.run(["/usr/bin/open", p])
                    return s.out({"path": p})
                if a == "quit":
                    s.out({}); m.stop = True
                    if m.proc: m.proc.kill()
                    threading.Thread(target=s.server.shutdown, daemon=True).start(); return
                if not it: return s.out({"error": "Not found"}, code=404)
                if a == "meta": m.st.up(id, **{k: str(b[k])[:500] for k in ("title", "credit", "words", "spec") if k in b}); return s.out({})
                if a == "edit":
                    r = m.st.q("SELECT text FROM seg WHERE rowid=? AND item=?", b["seg"], id)
                    if not r: return s.out({"error": "Not found"}, code=404)
                    t = b["text"] if "text" in b else re.sub(guard.whole(b["heard"]), lambda z: b["to"].capitalize() if z[0][0].isupper() else b["to"], r[0]["text"], flags=re.I)
                    m.st.x("UPDATE seg SET text=? WHERE rowid=? AND item=?", str(t).strip(), b["seg"], id); m.st.index(id); return s.out({"text": str(t).strip()})
                if a == "flag":
                    f = m.st.q("SELECT * FROM flag WHERE id=? AND item=?", b["flag"], id)
                    if not f: return s.out({"error": "Not found"}, code=404)
                    if b.get("use") and f[0]["heard"] and f[0]["other"]:
                        t = m.st.q("SELECT text FROM seg WHERE rowid=?", f[0]["seg"])[0]["text"]; rx = guard.whole(f[0]["heard"])
                        if len(re.findall(rx, t, re.I)) > 1 and (guard.critical(f[0]["heard"]) or guard.critical(f[0]["other"])): raise media.MediaError("That number or side is said more than once in this line, so the app cannot tell which one you mean. Please edit the line directly.")
                        n = re.sub(rx, lambda z: f[0]["other"].capitalize() if z[0][0].isupper() else f[0]["other"], t, count=1, flags=re.I)
                        if n == t: raise media.MediaError("That wording has changed since. Please edit the line directly.")
                        m.st.x("UPDATE seg SET text=? WHERE rowid=?", n, f[0]["seg"]); m.st.index(id)
                    m.st.x("DELETE FROM flag WHERE id=?", b["flag"])
                    more = sum(len(re.findall(guard.whole(f[0]["heard"]), x["text"], re.I)) for x in m.st.segs(id)) if b.get("use") and everywhere(f[0]["heard"], f[0]["other"]) else 0
                    return s.out({"more": more, "heard": f[0]["heard"], "other": f[0]["other"]})
                if a == "sameword":  # after the same answer once: every other place in this lecture with the same misheard term
                    w, o = str(b.get("heard", "")), str(b.get("other", ""))
                    if not everywhere(w, o): raise media.MediaError("Only medical terms can be changed everywhere. Numbers, sides and short words are asked one by one.")
                    k = 0
                    for x in m.st.segs(id):
                        n, c = re.subn(guard.whole(w), lambda z: o.capitalize() if z[0][0].isupper() else o, x["text"], flags=re.I)
                        if c: m.st.x("UPDATE seg SET text=? WHERE rowid=?", n, x["id"]); k += c
                    m.st.x("DELETE FROM flag WHERE item=? AND lower(heard)=lower(?) AND lower(other)=lower(?)", id, w, o); m.st.index(id); return s.out({"changed": k})
                if a == "visual":
                    if not m.st.q("SELECT 1 FROM visual WHERE id=? AND item=?", b["v"], id): return s.out({"error": "Not found"}, code=404)
                    if b.get("kind") in ("slide", "surgery", "speaker", "footage", "image", "scan"): m.st.x("UPDATE visual SET kind=? WHERE id=?", b["kind"], b["v"])
                    if "title" in b: m.st.x("UPDATE visual SET title=? WHERE id=?", str(b["title"])[:120], b["v"])
                    if b.get("hide"): m.st.x("UPDATE visual SET hidden=1 WHERE id=?", b["v"])
                    m.st.index(id); return s.out({})
                if a == "note":
                    if b.get("n"):
                        if str(b.get("text", "")).strip(): m.st.x("UPDATE note SET text=? WHERE id=? AND item=?", str(b["text"])[:20000], b["n"], id)
                        else: m.st.x("DELETE FROM note WHERE id=? AND item=?", b["n"], id)
                        n = b["n"]
                    else: n = m.st.x("INSERT INTO note(item,t,visual,text,made) VALUES(?,?,?,?,?)", id, float(b.get("t", 0)), b.get("v"), str(b.get("text", ""))[:20000], time.time())
                    m.st.index(id); return s.out({"n": n})
                if a == "ink":
                    if not m.st.q("SELECT 1 FROM visual WHERE id=? AND item=?", b["v"], id): return s.out({"error": "Not found"}, code=404)
                    sh = O.clean_ink(b["shapes"]); m.st.x("DELETE FROM ink WHERE visual=?", b["v"])
                    if sh: m.st.x("INSERT INTO ink VALUES(?,?,?)", b["v"], id, json.dumps(sh))
                    return s.out({"n": len(sh)})
                if a == "paste": return s.out(m.paste(id, str(b["text"])))
                if a == "ref": return s.out(m.set_ref(id, str(b["text"])))
                if a == "grab": return s.out(m.grab(id, b["t"]))
                if a == "repair":
                    if it["spec"] in ("auto", ""):
                        sp2 = G.detect(" ".join(x["text"] for x in m.st.segs(id)) + " " + " ".join(v["text"] for v in m.st.visuals(id)))
                        if sp2: m.st.up(id, found=sp2)
                    n = m.repair(id); m.outline(id); return s.out({"fixed": n, "spec": m.st.item(id)["found"]})
                if a == "notes":
                    eng = str(b.get("engine", "rules")); m.writer(eng)
                    def fn(): n = m.make_notes(id, eng, lambda msg, x: m.job.update(msg=msg)); a_ = n["audit"]; return {"msg": f"Notes ready: {a_['points']} points, {a_['covered']} of {a_['facts']} numbers and terms covered"}
                    m.background(id, "Writing notes", fn); return s.out({})
                if a == "ai":
                    if m.cur == id: raise media.MediaError("Wait until this lecture has finished.")
                    eng = str(b.get("engine") or m.engine()[0]); m.writer(eng); m.halt = False
                    def tk(msg, x=None):
                        m.job.update(msg=msg)
                        if m.halt or m.stop: raise Halted("Stopped. What was finished is kept; press the button to carry on.")
                    m.background(id, "Starting", lambda: m.ai_run(id, eng, tk)); return s.out({})
                if a == "dur": m.st.up(id, dur=max(0, min(200000, float(b["dur"])))); return s.out({})
                if a == "undo": m.undo(id, b["c"]); return s.out({})
                if a == "cloud":
                    who, mod = b["who"], str(b["model"])
                    if who != "local" and who not in C.has(m.root): raise media.MediaError("Add your key first, in Settings.")
                    if not m.st.segs(id): raise media.MediaError("There is no transcript to correct yet.")
                    def fc(): d, q = m.correct(id, who, mod, lambda i, n: m.job.update(msg=f"Part {i + 1} of {n} with {'the local model' if who == 'local' else C.P[who]['name']}")); return {"msg": f"{d} words corrected, {q} for you to decide"}
                    m.background(id, "Sending text", fc); return s.out({})
                if a == "look": m.look_again(id); return s.out({})
                if a == "tidy": m.tidy(id); return s.out({})
                if a == "swap":
                    if m.cur == id: raise media.MediaError("Wait until this lecture has finished.")
                    z = m.st.q("SELECT start,end,text FROM alt WHERE item=? ORDER BY start", id); o = m.st.segs(id)
                    if not z: raise media.MediaError("There is no second transcript for this lecture.")
                    m.st.x("DELETE FROM alt WHERE item=?", id); m.st.x("DELETE FROM seg WHERE item=?", id); m.st.x("DELETE FROM flag WHERE item=?", id)
                    for x in o: m.st.x("INSERT INTO alt VALUES(?,?,?,?)", id, x["start"], x["end"], x["text"])
                    for x in z: m.st.x("INSERT INTO seg VALUES(?,?,?,?,?,'')", id, x["start"], x["end"], x["text"], x["text"])
                    m.outline(id); return s.out({})
                if a == "outline": m.outline(id); return s.out({})
                if a == "stop":
                    if m.cur == id: m.cancel.add(id)
                    else: m.st.up(id, status="stopped", msg="Stopped.")
                    return s.out({})
                if a == "retry":
                    if it["url"]: raise media.MediaError("A YouTube link has no file to transcribe. Paste its transcript instead.")
                    if m.cur == id: raise media.MediaError("This lecture is being processed now.")
                    if b.get("fresh"): m.st.up(id, pos=0, found="", checked="")
                    m.st.up(id, status="queued", msg=""); m.wake.set(); return s.out({})
                if a == "remove":
                    if m.busy_with(id): raise media.MediaError("This lecture is being worked on. Stop it first.")
                    m.st.up(id, hidden=1); return s.out({})
                if a == "restore": m.st.up(id, hidden=0); m.wake.set(); return s.out({})
                if a == "erase": m.erase(id, b.get("video") is True); return s.out({})
                if a == "draft": return s.out(m.draft(id, b.get("kind", "thread"), b.get("limit", 280), b.get("n", 8), b.get("engine", "rules"), b.get("chapter")))
                if a == "clip":
                    x, y = float(b["start"]), float(b["end"]); y = min(y, it["dur"] or y)
                    if not (0 <= x < y) or y - x > 1800: raise media.MediaError("Choose an end after the start, up to 30 minutes.")
                    d = os.path.join(m.st.dir(id), "clips"); os.makedirs(d, exist_ok=True); f = f"clip_{int(x)}-{int(y)}.{'mp4' if it['video'] else 'm4a'}"
                    media.clip(it["path"], x, y, os.path.join(d, f), m.srt(id, x, y) if b.get("subs") else None, bool(it["video"])); return s.out({"file": f, "path": os.path.join(d, f)})
                s.out({"error": "Not found"}, code=404)
            except (media.MediaError, C.CloudError) as e: s.out({"error": str(e)}, code=400)
            except (KeyError, ValueError, TypeError) as e: s.out({"error": f"Bad request: {e}"[:200]}, code=400)
            except ConnectionError: s.close_connection = True
            except Exception as e: traceback.print_exc(); s.out({"error": f"{type(e).__name__}: {e}"[:300]}, code=500)
    return H
class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True; allow_reuse_address = sys.platform != "win32"
    def handle_error(s, request, addr):  # the browser closing a connection early is normal, not an error to print
        if not isinstance(sys.exc_info()[1], ConnectionError): super().handle_error(request, addr)
def main(port=int(os.environ.get("LM_PORT", 8765)), browser=not os.environ.get("LM_NOBROWSER")):
    url = f"http://127.0.0.1:{port}/"
    try:
        import urllib.request
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url + "api/state", timeout=1) as r:
            if json.load(r).get("app") == "lecture-miner":
                print("Lecture Miner is already running."); browser and webbrowser.open(url); return
    except Exception: pass
    os.makedirs(default_root(), exist_ok=True); m = Miner(default_root())
    srv = Server(("127.0.0.1", port), make_handler(m, port)); print(f"\n  Lecture Miner {VERSION} is running at {url}\n  Library: {m.root}\n  Keep this window open. Close it to stop; unfinished lectures resume next time.\n", flush=True)
    if browser: webbrowser.open(url)
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    m.stop = True
    if m.proc: m.proc.kill()
if __name__ == "__main__": main()
