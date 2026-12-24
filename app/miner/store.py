import json, os, re, sqlite3, threading, time, uuid
from . import textwork as T, glossary as G
class Store:
    def __init__(s, root):
        s.root = root; os.makedirs(os.path.join(root, "items"), exist_ok=True); s.lock = threading.RLock()
        s.db = sqlite3.connect(os.path.join(root, "library.db"), check_same_thread=False); s.db.row_factory = sqlite3.Row
        s.db.executescript("""PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS item(id TEXT PRIMARY KEY,path TEXT,title TEXT,credit TEXT DEFAULT '',words TEXT DEFAULT '',added REAL,status TEXT,msg TEXT DEFAULT '',dur REAL DEFAULT 0,pos REAL DEFAULT 0,video INT DEFAULT 0,device TEXT DEFAULT '',speed REAL DEFAULT 0,play TEXT DEFAULT '',chapters TEXT DEFAULT '[]',slides TEXT DEFAULT '[]',hidden INT DEFAULT 0,model TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS seg(item TEXT,start REAL,end REAL,text TEXT,raw TEXT,flag TEXT DEFAULT '');
        CREATE INDEX IF NOT EXISTS segi ON seg(item,start);
        CREATE TABLE IF NOT EXISTS setting(k TEXT PRIMARY KEY,v TEXT);
        CREATE TABLE IF NOT EXISTS draft(id INTEGER PRIMARY KEY,item TEXT,made REAL,kind TEXT,engine TEXT,posts TEXT);
        CREATE TABLE IF NOT EXISTS visual(id INTEGER PRIMARY KEY,item TEXT,kind TEXT,start REAL,end REAL,at REAL,title TEXT,text TEXT,file TEXT,shown TEXT,insets TEXT,hidden INT DEFAULT 0);
        CREATE TABLE IF NOT EXISTS note(id INTEGER PRIMARY KEY,item TEXT,t REAL,visual INT,text TEXT,made REAL);
        CREATE TABLE IF NOT EXISTS ink(visual INTEGER PRIMARY KEY,item TEXT,shapes TEXT);
        CREATE TABLE IF NOT EXISTS change(id INTEGER PRIMARY KEY,item TEXT,seg INT,before TEXT,after TEXT,why TEXT,by TEXT);
        CREATE TABLE IF NOT EXISTS ref(item TEXT,start REAL,end REAL,text TEXT);
        CREATE TABLE IF NOT EXISTS lecnote(item TEXT PRIMARY KEY,made REAL,engine TEXT,data TEXT);
        CREATE TABLE IF NOT EXISTS clean(item TEXT,src TEXT,text TEXT,ai INT,PRIMARY KEY(item,src));
        CREATE TABLE IF NOT EXISTS alt(item TEXT,start REAL,end REAL,text TEXT);
        CREATE TABLE IF NOT EXISTS flag(id INTEGER PRIMARY KEY,item TEXT,seg INT,heard TEXT,other TEXT,kind TEXT,by TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(text,item UNINDEXED,start UNINDEXED,src UNINDEXED,tokenize='porter unicode61');"""); s.db.commit()
        have = {r["name"] for r in s.db.execute("PRAGMA table_info(item)")}
        for c, d in (("spec", "'auto'"), ("found", "''"), ("checked", "''"), ("agree", "''"), ("url", "''"), ("folder", "''")):
            if c not in have: s.db.execute(f"ALTER TABLE item ADD COLUMN {c} TEXT DEFAULT {d}")
        if "pos" not in {r["name"] for r in s.db.execute("PRAGMA table_info(change)")}: s.db.execute("ALTER TABLE change ADD COLUMN pos INT DEFAULT -1")
        if "session" not in {r["name"] for r in s.db.execute("PRAGMA table_info(visual)")}: s.db.execute("ALTER TABLE visual ADD COLUMN session INT DEFAULT 0")
        if "src" not in [r["name"] for r in s.db.execute("PRAGMA table_info(fts)")]:  # library made by an older version
            s.db.execute("DROP TABLE fts"); s.db.execute("CREATE VIRTUAL TABLE fts USING fts5(text,item UNINDEXED,start UNINDEXED,src UNINDEXED,tokenize='porter unicode61')"); s.db.commit()
            for r in s.db.execute("SELECT id FROM item").fetchall(): s.index(r["id"])
        s.db.commit()
    def visuals(s, id):
        return [dict(r, shown=json.loads(r["shown"]), insets=json.loads(r["insets"])) for r in s.q("SELECT * FROM visual WHERE item=? AND hidden=0 ORDER BY start", id)]
    def q(s, sql, *a):
        with s.lock: return [dict(r) for r in s.db.execute(sql, a).fetchall()]
    def x(s, sql, *a):
        with s.lock: c = s.db.execute(sql, a); s.db.commit(); return c.lastrowid
    def get(s, k, d=None): r = s.q("SELECT v FROM setting WHERE k=?", k); return json.loads(r[0]["v"]) if r else d
    def set(s, k, v): s.x("INSERT INTO setting VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", k, json.dumps(v))
    def dir(s, id): d = os.path.join(s.root, "items", id); os.makedirs(d, exist_ok=True); return d
    def add(s, path, credit="", words="", spec="auto"):
        r = s.q("SELECT id,hidden FROM item WHERE path=?", path)
        if r:
            if r[0]["hidden"]: s.up(r[0]["id"], hidden=0)
            return r[0]["id"], False
        id = uuid.uuid4().hex[:10]; t = re.sub(r"[_]+", " ", os.path.splitext(os.path.basename(path))[0]).strip()
        s.x("INSERT INTO item(id,path,title,credit,words,added,status,spec) VALUES(?,?,?,?,?,?,'queued',?)", id, path, t, credit, words, time.time(), spec); return id, True
    def up(s, id, **k): s.x(f"UPDATE item SET {','.join(a+'=?' for a in k)} WHERE id=?", *k.values(), id)
    def item(s, id): r = s.q("SELECT * FROM item WHERE id=?", id); return r[0] if r else None
    def segs(s, id): return s.q("SELECT rowid AS id,start,end,text,raw,flag FROM seg WHERE item=? ORDER BY start,rowid", id)
    def window(s, id, a, b, segs, flag, speed):
        with s.lock:
            s.db.execute("DELETE FROM seg WHERE item=? AND start>=? AND start<?", (id, a, b))
            s.db.executemany("INSERT INTO seg VALUES(?,?,?,?,?,?)", [(id, x[0], x[1], x[2], x[2], flag) for x in segs])
            s.db.execute("UPDATE item SET pos=?,speed=? WHERE id=?", (b, speed, id)); s.db.commit()
    def index(s, id):
        g = s.segs(id); s.db.execute("DELETE FROM flag WHERE item=? AND seg NOT IN (SELECT rowid FROM seg WHERE item=?)", (id, id)); rows = [(n["text"], id, n["t"], "note") for n in s.q("SELECT * FROM note WHERE item=?", id) if n["text"].strip()] + [(v["title"] + "\n" + v["text"], id, v["start"], "slide") for v in s.visuals(id) if v["text"].strip()]; buf = []; n = 0
        for x in g:
            buf.append(x); n += len(x["text"].split())
            if n >= 40: rows.append((" ".join(y["text"] for y in buf), id, buf[0]["start"], "said")); buf = buf[-1:] if len(buf) > 1 else []; n = sum(len(y["text"].split()) for y in buf)
        if buf: rows.append((" ".join(y["text"] for y in buf), id, buf[0]["start"], "said"))
        with s.lock: s.db.execute("DELETE FROM fts WHERE item=?", (id,)); s.db.executemany("INSERT INTO fts VALUES(?,?,?,?)", rows); s.db.commit()
    def search(s, text, item=None, n=60):
        w = re.findall(r"[a-z0-9]+", text.lower())[:12]
        if not w: return []
        def alt(t):
            a = [t] + G.SYN.get(t, []) + ([G.us(t)] if G.us(t) != t else []) + [k for k in G.WORDS if k != t and G.us(k) == t]
            return "(" + " OR ".join('"' + z + '"' for z in dict.fromkeys(a)) + (f" OR {t}*" if len(t) > 3 else "") + ")"
        full = " ".join(w); back = [k for k, v in G.SYN.items() if full in v]
        exprs = [" AND ".join(map(alt, w)) + "".join(f' OR "{k}"' for k in back)]
        if len(w) > 1: exprs.append(" OR ".join(alt(t) for t in w if t not in T.STOP) or alt(w[0]))
        for i, e in enumerate(exprs):
            r = s.q("SELECT snippet(fts,0,'\x01','\x02',' … ',34) AS snip,fts.item,fts.start,fts.src,i.title FROM fts JOIN item i ON i.id=fts.item WHERE fts MATCH ? AND i.hidden=0 AND (? IS NULL OR fts.item=?) ORDER BY rank LIMIT ?", e, item, item, n)
            for x in [z for z in r if z["src"] == "said"]:  # land on the line that holds most of the matched words, not on the passage start
                hit = {z.lower() for z in re.findall('\x01(.*?)\x02', x["snip"])}
                g = s.q("SELECT start,text FROM seg WHERE item=? AND start>=? ORDER BY start LIMIT 12", x["item"], x["start"] - .01)
                if hit and g: x["start"] = max(g, key=lambda y: (sum(z in y["text"].lower() for z in hit), -y["start"]))["start"]
            if r: return [dict(x, loose=i > 0) for x in r]
        return []
