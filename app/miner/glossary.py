"""Medical vocabulary: speech hints, doubtful-term checks, titles and search synonyms. ENT list here, other specialties in specialties.py."""
import difflib, functools, gzip, os, re
from . import specialties as SP
TERMS = """adenoidectomy adenoid tonsillectomy tonsil peritonsillar parapharyngeal retropharyngeal quinsy palatine uvula velopharyngeal
turbinate septoplasty septum rhinoplasty rhinosinusitis sinusitis polyposis polyp ethmoid ethmoidal ethmoidectomy sphenoid sphenoidal sphenoidotomy
maxillary antrostomy uncinate uncinectomy infundibulum ostiomeatal frontal recess agger nasi bulla suprabullar cribriform fovea ethmoidalis olfactory keros transferrin mesentery fossa
lamina papyracea orbital orbit periorbita haematoma canthotomy cantholysis epistaxis sphenopalatine anterior posterior inferior superior onodi haller
endoscopic endoscopy endoscope mucosa mucosal mucoperiosteal mucoperichondrial cerebrospinal rhinorrhoea fluorescein nasoseptal meningocele encephalocele
clivus sella carotid cavernous pterygopalatine infratemporal angiofibroma juvenile inverted papilloma nasopharyngeal carcinoma nasopharynx
otitis media externa cholesteatoma tympanoplasty myringotomy myringoplasty tympanic membrane mastoidectomy mastoid antrum ossicle ossicular ossiculoplasty
malleus incus stapes stapedectomy stapedotomy otosclerosis footplate promontory cochlea cochlear cochleostomy vestibular schwannoma labyrinthine labyrinthitis
semicircular canal dehiscence tegmen sigmoid facial nerve chorda tympani geniculate ganglion epitympanum mesotympanum hypotympanum sinus retraction
eustachian audiogram audiometry tympanometry sensorineural conductive tinnitus vertigo nystagmus meniere benign paroxysmal positional epley
larynx laryngeal laryngoscopy laryngectomy laryngotracheal supraglottic glottic subglottic stenosis stridor epiglottis epiglottitis arytenoid vocal fold cord paralysis
microlaryngoscopy thyroplasty dysphonia hoarseness videostroboscopy tracheostomy tracheotomy cricothyroid cricothyroidotomy cricoid thyroid thyroidectomy hemithyroidectomy
parathyroid recurrent laryngeal goitre neck dissection lymphadenopathy sternocleidomastoid jugular hypoglossal parotid parotidectomy submandibular sialolithiasis
sialendoscopy pleomorphic adenoma marginal mandibular buccal squamous glossectomy mandibulectomy maxillectomy chemoradiotherapy oropharynx hypopharynx oesophagoscopy
apnoea hypopnoea polysomnography uvulopalatopharyngoplasty expansion pharyngoplasty hyoid drug induced sleep obstructive retrognathia
haemorrhage haemostasis diathermy bipolar microdebrider coblation debrider lignocaine adrenaline xylometazoline tranexamic dexamethasone amoxicillin clavulanate
mucormycosis amphotericin aspergillus granulomatosis sarcoidosis allergic fungal immunotherapy biologics dupilumab laryngopharyngeal reflux dysphagia odynophagia""".split()
def hint(words, spec=None):
    """Vocabulary hint for the speech model. spec is a specialty name, None for general, or 'off'."""
    base = "" if spec == "off" else SP.S[spec][0] if spec in SP.S else SP.GENERAL
    w = ", ".join(x.strip() for x in re.split(r"[,;\n]", words or "") if x.strip())
    return " ".join(x for x in [base, f"Today we cover {w[:300]}." if w else ""] if x)
_NOSE = set("ethmoid ethmoidal sphenoid uncinate turbinate turbinates agger bulla frontal maxillary sinusitis rhinosinusitis nasal septum polyps polyp mucocele ostium endoscopic draf lamella olfactory papyracea larynx laryngeal vocal thyroid parotid tonsil adenoid airway".split())
_TB = set("stylomastoid malleus incus stapes crura scutum cochlea cochlear vestibular vestibule geniculate modiolus semicircular labyrinthine otosclerosis epitympanum mastoid promontory".split())
def detect(text):
    """Best-matching specialty, or None if the evidence is thin."""
    w = [us(x) for x in re.findall(r"[a-z]{4,}", text.lower())]; c = {}
    for k, v in SP.TERMS.items():
        t = {us(x) for x in v} | (_NOSE if k == "ENT and head-neck" else set()); hit = {x for x in w if x in t}; c[k] = sum(1 / OWN.get(x, 1) for x in hit) + 0.15 * sum(1 / OWN.get(x, 1) for x in w if x in t)
        if k == "Temporal bone imaging" and len(hit & _TB) < 3: c[k] = 0  # axial, coronal, carotid and sigmoid are said in every sinus and skull-base talk
    r = sorted(c.items(), key=lambda x: -x[1])
    return r[0][0] if r[0][1] >= 1.8 and r[0][1] > 1.25 * r[1][1] else None
SYN = {"fess": ["functional endoscopic sinus surgery", "endoscopic sinus surgery"], "csf": ["cerebrospinal fluid"], "osa": ["obstructive sleep apnoea", "obstructive sleep apnea"],
 "bppv": ["benign paroxysmal positional vertigo"], "snhl": ["sensorineural hearing loss"], "chl": ["conductive hearing loss"], "com": ["chronic otitis media"], "aom": ["acute otitis media"],
 "aea": ["anterior ethmoidal artery"], "spa": ["sphenopalatine artery"], "rln": ["recurrent laryngeal nerve"], "lpr": ["laryngopharyngeal reflux"], "crs": ["chronic rhinosinusitis"],
 "dise": ["drug induced sleep endoscopy"], "uppp": ["uvulopalatopharyngoplasty"], "ci": ["cochlear implant"], "jna": ["juvenile nasopharyngeal angiofibroma", "juvenile angiofibroma"],
 "uvfp": ["vocal fold paralysis", "vocal cord paralysis"], "cabg": ["coronary artery bypass"], "pci": ["percutaneous coronary intervention"], "stemi": ["st elevation myocardial infarction"], "mi": ["myocardial infarction"], "tka": ["total knee arthroplasty", "knee arthroplasty"], "tha": ["total hip arthroplasty", "hip arthroplasty"], "acl": ["anterior cruciate ligament"], "pcnl": ["percutaneous nephrolithotomy"], "turp": ["transurethral resection of the prostate"], "ercp": ["endoscopic retrograde cholangiopancreatography"], "ards": ["acute respiratory distress syndrome"], "dka": ["diabetic ketoacidosis"], "pph": ["postpartum haemorrhage", "postpartum hemorrhage"], "copd": ["chronic obstructive pulmonary disease"], "ckd": ["chronic kidney disease"], "aki": ["acute kidney injury"], "sle": ["systemic lupus erythematosus"], "dvt": ["deep vein thrombosis", "deep venous thrombosis"], "tb": ["tuberculosis"], "nosebleed": ["epistaxis"], "ome": ["otitis media with effusion"], "bleeding": ["haemorrhage", "hemorrhage"]}
# Real English words that are usually a mis-hearing of an anatomical word.
CONFUSED = {"interior": ["anterior", "inferior"], "frontal rhesus": ["frontal recess"], "colon ectomy": ["colectomy"], "calots": [], "callous triangle": ["Calot triangle"], "wipple": ["Whipple"], "pringles": ["Pringle"], "steps": [], "coronary": [], "stable": [], "ostia meatal": ["ostiomeatal"], "sinus itis": ["sinusitis"],
 "vocal chord": ["vocal cord"], "vocal chords": ["vocal cords"], "stay peas": ["stapes"], "stapies": ["stapes"], "coalesteatoma": ["cholesteatoma"], "aria tenoid": ["arytenoid"]}
CONFUSED.update({"infrared temporal": ["infratemporal"], "infrared": ["inferior"], "vegetable or aqueduct": ["vestibular aqueduct"], "vegetable aqueduct": ["vestibular aqueduct"], "middle year": ["middle ear"], "inner year": ["inner ear"], "internal year": ["inner ear"], "legion": ["lesion"], "legions": ["lesions"], "oral polyp": ["aural polyp"], "infrared terminate": ["inferior turbinate"], "infrared turbinate": ["inferior turbinate"], "vegetable": ["vestibule"], "vegetables": ["vestibules"],
 "mini-ars disease": ["Meniere's disease"], "minor's disease": ["Meniere's disease"], "pistachian tube": ["Eustachian tube"], "neural pulsation": ["dural pulsation"], "neural plate": ["dural plate"], "dual plate": ["dural plate"], "basil turn": ["basal turn"], "facial turn": ["basal turn"],
 "eco plane": ["echo-planar"], "non-ecoplane": ["non-echo-planar"], "even hyper intense": ["T1 hyperintense"], "even a hyperidense": ["T1 hyperintense"], "even hyperintense": ["T1 hyperintense"], "thyroid process": ["styloid process"], "thyroid mastoid": ["stylomastoid"],
 "paragon glomal": ["paraganglioma"], "hound spill": ["Hounsfield"], "house filled": ["Hounsfield"], "household units": ["Hounsfield units"], "internal auditory matters": ["internal auditory meatus"], "skull bas": ["skull base"], "common crust": ["common crus"], "genital ganglion": ["geniculate ganglion"], "semi circular": ["semicircular"]})
# "cholesterol" on its own in an ear lecture is nearly always "cholesteatoma"
_CHOL = re.compile(r"\bcholesterol\b(?!\s+(granuloma|cleft|crystal|level|cyst|synthesis|lowering|ester))", re.I)
_EAR = re.compile(r"\b(ear|mastoid|temporal bone|tympan\w*|ossic\w*|granulation|granuloma|dwi|middle ear|cochlea\w*|keratosis|attic|incus|malleus|stapes)\b", re.I)
CONFUSED = {k: v for k, v in CONFUSED.items() if v}
DIRECTION = {"anterior","posterior","superior","inferior","medial","lateral","left","right","proximal","distal","ipsilateral","contralateral","bilateral","unilateral","hypo","hyper",
             "increase","increases","increased","decrease","decreases","decreased","never","always","not","no","avoid","contraindicated","minus","positive","negative"}
def us(w):
    """One spelling for British and American forms, used only for comparing."""
    w = w.replace("ae", "e").replace("oe", "e").replace("sulph", "sulf").replace("goitre", "goiter").replace("fibre", "fiber").replace("litre", "liter")
    return re.sub(r"is(e|ed|es|ing|ation|ations)$", r"iz\1", re.sub(r"our(s?)$", r"or\1", w))
OWN = {}
for _v in SP.TERMS.values():
    for _x in {us(z) for z in _v}: OWN[_x] = OWN.get(_x, 0) + 1
WORDS = {w.lower() for w in TERMS} | {w for v in SP.TERMS.values() for w in v} | set(SP.NEW); WORDS |= {us(w) for w in WORDS}
_LONG = sorted(w for w in WORDS if len(w) >= 6)
def _load(f):
    with gzip.open(os.path.join(os.path.dirname(__file__), f), "rt", encoding="ascii") as h: return set(h.read().split())
@functools.lru_cache(1)
def medical(): return {us(w) for w in _load("medical.txt.gz")} | WORDS
@functools.lru_cache(1)
def english(): return _load("english.txt.gz") | set("online offline workflow website email video videos app apps covid okay youtube zoom powerpoint whatsapp lakh lakhs crore".split())
def sound(w):
    """Rough phonetic key, so 'chenthotomy' meets 'canthotomy'."""
    w = us(w)
    for a, b in (("ph", "f"), ("ch", "k"), ("ck", "k"), ("qu", "k"), ("x", "ks"), ("c", "k"), ("z", "s"), ("th", "t"), ("d", "t"), ("b", "p"), ("v", "f"), ("g", "k"), ("n", "m")): w = w.replace(a, b)
    w = w[:1].translate(str.maketrans("eiouy", "aaaaa")) + re.sub(r"[aeiouyhw]", "", w[1:]); return re.sub(r"(.)\1+", r"\1", w)
@functools.lru_cache(1)
def _sounds():
    d = {}
    for w in _load("medical.txt.gz") | WORDS:
        if len(w) >= 6: d.setdefault(sound(w), []).append(w)
    return d
@functools.lru_cache(4096)
def suggest(w):
    c = {x: difflib.SequenceMatcher(None, us(w), us(x)).ratio() + 0.1 for x in _sounds().get(sound(w), [])}
    for x in difflib.get_close_matches(w, _LONG, n=3, cutoff=0.7): c[x] = max(c.get(x, 0), difflib.SequenceMatcher(None, w, x).ratio() + (0.08 if x in WORDS else 0))
    out = []
    for x in sorted(c, key=lambda k: -c[k]):
        if c[x] >= 0.68 and us(x) not in {us(o) for o in out}: out.append(x)
    return out[:3]
@functools.lru_cache(20000)
def known(w):
    M, E, u = medical(), english(), us(w)
    if u in M or w in E or u in E: return True
    for s, r in (("s", ""), ("es", ""), ("es", "is"), ("al", ""), ("ly", ""), ("ally", ""), ("ed", ""), ("ed", "e"), ("ing", ""), ("ing", "e"), ("ies", "y"), ("ic", ""), ("ae", "a"), ("i", "us")):
        if w.endswith(s) and len(w) - len(s) >= 4 and (us(w[:-len(s)] + r) in M or w[:-len(s)] + r in E): return True
    for p in ("peri", "post", "intra", "extra", "supra", "infra", "sub", "para", "trans", "retro", "inter", "micro", "endo", "hypo", "hyper", "anti", "non", "pre", "hemi", "chemo", "radio", "neuro"):
        if w.startswith(p) and len(w) - len(p) >= 5 and (us(w[len(p):]) in M or w[len(p):] in E): return True
    return False
def is_medical(w): return us(w) in medical() and (w in WORDS or us(w) in WORDS or w not in english() or len(w) >= 9)
def doubtful(text, seen_on_slides=(), ear=False):
    """[(heard, [suggestions])]: likely mis-hearings plus words in neither the English nor the medical list. Nothing is changed automatically."""
    out, seen, low = [], set(), text.lower()
    for k, v in sorted(CONFUSED.items(), key=lambda x: -len(x[0])):
        if k in seen: continue
        if re.search(r"\b" + re.escape(k) + r"\b", low): out.append((k, v)); seen |= {k, *k.split()}
    if _CHOL.search(text) and (ear or _EAR.search(text)): out.append(("cholesterol", ["cholesteatoma"])); seen.add("cholesterol")
    for w in re.findall(r"[a-z]{4,}", low):
        if w in seen or known(w): continue
        seen.add(w); 
        sl = [x for x in seen_on_slides if x != w and (sound(x) == sound(w) or difflib.SequenceMatcher(None, us(w), us(x)).ratio() > 0.72)][:2]
        out.append((w, list(dict.fromkeys(sl + (suggest(w) if len(w) > 5 else [])))[:3]))
    return out
_N = {"zero":"0","one":"1","two":"2","three":"3","four":"4","five":"5","six":"6","seven":"7","eight":"8","nine":"9","ten":"10","eleven":"11","twelve":"12","thirteen":"13","fourteen":"14","fifteen":"15","sixteen":"16","seventeen":"17","eighteen":"18","nineteen":"19","twenty":"20","thirty":"30","forty":"40","fifty":"50","sixty":"60","seventy":"70","eighty":"80","ninety":"90"}
_U = {a: u for u, l in {"mm": "millimeter millimetre", "cm": "centimeter centimetre", "ml": "milliliter millilitre", "mg": "milligram", "mcg": "microgram", "kg": "kilogram", "db": "decibel", "hz": "hertz"}.items() for x in l.split() for a in (x, x + "s")}
def _norm(w):
    if w in _U: return _U[w]
    return _N.get(w, us(w)).replace("\u2212", "-")
def agree(text, other):
    a, b = [[_norm(w) for w in re.findall(r"[a-z]+|\d+", t.lower())] for t in (text, other)]
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0.0 if a or b else 1.0
_WN = re.compile(r"[a-z]+|(?:(?<![\w)\]%\u00b0])[-\u2212])?\d+(?:\.\d+)?")  # words and numbers; a minus sign stays with its number
def _isnum(w): return w.lstrip("-\u2212")[:1].isdigit()
def _strong(w):
    from . import guard
    return w in guard.STRONG
_NT = re.compile(r"\b(is|are|was|were|do|does|did|has|have|had|could|would|should|must|need)n(?:['\u2019]| )?t\b")
def _full(t):
    """"isn't", "isn t" and "is not" say the same thing; a listener that writes them differently has not heard anything different."""
    return _NT.sub(r"\1 not", re.sub(r"\bwon['\u2019]t\b", "will not", re.sub(r"\b(?:can['\u2019]t|cannot)\b", "can not", t.lower())))
def compare(segs, other, numbers=True):
    """Where a second listener differs on something that matters: a medical term, number, side, direction or negative.
    segs: [(seg_id, text)] for one window. Returns [{seg, heard, other, kind}]."""
    A = [(i, w) for i, t in segs for w in _WN.findall(_full(t).replace(",", ""))]; B = _WN.findall(_full(other).replace(",", ""))
    if len(A) < 4 or len(B) < 4: return []
    m = difflib.SequenceMatcher(None, [_norm(w) for _, w in A], [_norm(w) for w in B], autojunk=False)
    if m.ratio() < 0.45: return []  # the second listener lost the thread; its differences mean nothing
    ops, out = m.get_opcodes(), []
    for n, (op, a, b, c, d) in enumerate(ops):
        if op == "equal" or b - a > 3 or d - c > 3 or n in (0, len(ops) - 1): continue
        x, y = [w for _, w in A[a:b]], B[c:d]
        if "".join(map(us, x)) == "".join(map(us, y)): continue
        if {" ".join(x), " ".join(y)} in ({"one", "i"}, {"1", "i"}, {"two", "ii"}, {"2", "ii"}): continue  # "check one" written as "check I"
        num = [w for w in x + y if _isnum(_norm(w))]; side = [w for w in x + y if w in DIRECTION or _strong(w)]; med = [w for w in y if len(w) > 5 and is_medical(w)]
        if not all(known(w) or _isnum(w) or len(w) < 4 for w in y): continue
        kind = "number" if num and (x and y) else "side or negative" if side else "term" if x and med and difflib.SequenceMatcher(None, "".join(x), "".join(y)).ratio() > 0.5 else None
        if not kind or (kind == "number" and not numbers): continue
        sid = A[a][0] if a < b else A[a - 1][0]
        out.append({"seg": sid, "heard": " ".join(x), "other": " ".join(y), "kind": kind})
    return out
# ---------------------------------------------------------------- automatic repair (every change is logged and can be undone)
# Phrases that have only one sensible reading in a medical lecture. Numbers, sides and negatives are never touched here.
SURE = [(r"stylo ?master(ed|al)? ?(foreman|coramine|foramen|foramina|foren|poramine)|stylo ?mastoid (foreman|coramine|coram)", "stylomastoid foramen"), (r"be stylo mastered|stylo ?mastered|stylo ?master\b|stylo ?mastoid", "stylomastoid"), (r"(teri|terri|tery) ?goid", "pterygoid"), (r"tipp?[ai]n?i?c? ?panic|tip panic|tippanic", "tympanic"), (r"(?<=(?:neck|head) of )(the )?malice\b", r"\1malleus"), (r"(?<=handle of )(the )?malice\b", r"\1malleus"), (r"sigmod(esinos|isinus)", "sigmoid sinus"), (r"poraman rotendom", "foramen rotundum"), (r"in(?:codos|cado|cudo) ?(tepidus|stal|sidal|stapedial)", "incudostapedial"), (r"infra temporal|inperatemporal|intratemporal(?= fossa)", "infratemporal"),
 (r"infrared (terminate|turbinate|turbine at|turbine|rabbinate|remnant)", "inferior turbinate"), (r"infrared temporal (fossa|force)", "infratemporal fossa"), (r"imp?ratemporal (force|posa|fossa)", "infratemporal fossa"),
 (r"vegetable (or )?aqueduct", "vestibular aqueduct"), (r"(?<=the )vegetables?(?= (or not|sir|is|and|of|,))", "vestibule"), (r"\blegion\b", "lesion"), (r"legions\b", "lesions"),
 (r"(middle|inner|external|outer) year\b", r"\1 ear"), (r"non[- ]?eco ?plane?r?", "non-echo-planar"), (r"p[ie]stachian tube", "Eustachian tube"), (r"neural pulsation", "dural pulsation"), (r"basil turn", "basal turn"),
 (r"osteomyelitis (colbis|culbase|kulbase|colbi|culvates|scull ?bas\w*)", "osteomyelitis skull base"), (r"mini-?ars disease", "Ménière's disease"), (r"intertimpinic|inter ?tympanic", "intratympanic"), (r"endolympatic hybrids?", "endolymphatic hydrops"), (r"paragon glomal|paragon glomus", "paraganglioma"), (r"glomal tumou?r", "glomus tumour"),
 (r"(hound spill|house ?filled|household|hound field) units?", "Hounsfield unit"), (r"thyroid mastoid (foramen|foramina|foramine|poramen|poramine)", "stylomastoid foramen"), (r"sigm(a|ar|er|od) sinus", "sigmoid sinus"), (r"(second|first) (genou|jenu|gen|geno)\b", r"\1 genu"), (r"(genucleate|genital|genicular|genate) (ganglion|gangon)", "geniculate ganglion"), (r"(genucleate|genate)\b", "geniculate"),
 (r"internal audi\w+ (may attest|matters?|meters?|automator|metus|metis)", "internal auditory meatus"), (r"petro-?scarotid|petrus carotid|petroth carotid|petrous scarotid", "petrous carotid"), (r"hypo-?miso and epitimpanum", "hypo-, meso- and epitympanum"), (r"malleas-?incus", "malleus, incus"), (r"fire suppression", "fat suppression"), (r"in size(?= (?:linearly|longitudinally|transversely|sharply)\b)", "incised"), (r"masa intermedia", "massa intermedia"), (r"mussels? (?=(?:tone|layers?|fib(?:re|er)s?|flaps?|relaxants?|weakness|spasm)\b)", "muscle "), (r"(?<=, )cutum\b", "scutum"), (r"aerosol system", "air cell system")]
SURE = [(re.compile(r"\b(?:" + a + r")", re.I), b) for a, b in SURE]
@functools.lru_cache(1)
def _core(): return sorted({w for v in SP.TERMS.values() for w in v} | {w.lower() for w in TERMS if len(w) > 4})
# Non-words seen in real transcripts (Whisper and YouTube) and what was said. Only strings that are not words in any sense.
WORDFIX = {}
for _k, _v in {"pterygoid": "teriwide teriwired terriboid teribot teriwad teroid terid terigoid", "fossa": "fosa", "foramen": "foramine poramen poramine foren foran forin foramin pamen foramena", "stylomastoid": "styom stom", "tympanic": "tanic", "tympanosclerosis": "tanosclerosis",
 "Eustachian": "ustan estan ustach tachan usachan", "carotid": "koted coted kotd carotin", "petrous": "petas petus petex petc", "cochlear": "cckar coar colear cular cochlar", "cochlea": "cocka ccka pochlea colea", "vestibular": "vular", "vestibule": "vesti vble vesle vestile vesu", "jugular": "ugeular jugler jucular",
 "incus": "inka inca incas inus", "malleus": "malias malas malis malus", "stapes": "stes stepes saes", "stapedial": "stal stepidol steppidel", "ampullary": "amplary ampillary ampouleur ampler ampul", "sigmoid": "sigmod sigmar sigar sigma-sinus", "HRCT": "hrcd hrc hrct hcrt ecclesity", "styloid": "tyloid", "tragus": "tragers tus",
 "nasopharynx": "nezopherics nzo-pharynx neop-pharynx", "ganglion": "gangon", "promontory": "promont promontry", "petrosal": "petral petrozole", "rotundum": "rendum rotandum rotendum randum", "lacerum": "laerum", "spinosum": "spinos spinosome", "ovale": "ovel", "vidian": "vian viian vdian vedian", "sagittal": "sagital sjal sagal sagittical",
 "Teflon": "tlon", "apical": "aal", "modiolus": "modulus-bone", "habenula": "habanola habenola", "quadrigeminal": "quadrageminal quadrogeminal", "choroid": "coroid", "cholesteatoma": "cholester cholestero cholest chesta", "osteomyelitis": "oitis esteration-myelitis", "otologist": "oologist autologist", "otology": "oology"}.items():
    for _w in _v.split(): WORDFIX[_w] = _k
def autofix(text, slide_words=(), spec=None):
    """(new_text, [(before, after, why)]). Medical repairs need medical evidence: a chosen specialty, or another medical word in the same passage.
    With the vocabulary off, nothing is changed. A repair that would touch a number, side or negative is dropped."""
    if spec == "off": return text, []
    new, ch = _autofix(text, slide_words, spec)
    if not ch: return text, []
    from . import guard
    if guard.risky(text, new):  # keep the harmless repairs; the ones that touch a number, side or negative are left for a person
        new, keep = text, []
        for b, a_, why in ch:
            if not guard.risky(b, a_) and b in new: new = new.replace(b, a_, 1); keep.append((b, a_, why))
        ch = keep
        if not ch or guard.risky(text, new): return text, []
    if spec not in SP.TERMS:
        rest = text.lower()
        for b, a_, _ in ch: rest = rest.replace(b.lower(), " " + " ".join(set(b.lower().split()) & set(a_.lower().split())) + " ")  # words the repair leaves alone still count as context
        if not any(w in WORDS or us(w) in WORDS or w in CUES or w in _spwords() for w in re.findall(r"[a-z]+", rest)): return text, []
    return new, ch
CUES = set("foramen patient patients nerve artery vein bone muscle mri hrct tumour tumor lesion lesions surgery surgical anatomy ossicle ossicles sinus fossa gland mucosa biopsy diagnosis clinical symptom symptoms incision flap graft dissection endoscope endoscopic radiology radiologist surgeon contrast axial coronal sagittal".split())
_SPW = []
def _spwords():
    if not _SPW: _SPW.append({w for v in SP.TERMS.values() for t in v for w in re.findall(r"[a-z]+", t.lower()) if len(w) > 5})
    return _SPW[0]
def held_repairs(text, slide_words=(), spec=None):
    """Known mis-hearings whose repair would add or change a side, number or negative: offered as questions, never applied."""
    if spec == "off": return []
    from . import guard
    return [(b, a_) for b, a_, _ in _autofix(text, slide_words, spec)[1] if guard.risky(b, a_)]
def _autofix(text, slide_words=(), spec=None):
    ch = []
    for rx, to in SURE:
        def f(m):
            r = m.expand(to) if "\\" in to else to; r = r[0].upper() + r[1:] if m[0][0].isupper() else r
            if r.lower() != m[0].lower(): ch.append((m[0], r, "known mis-hearing"))
            return r
        text = rx.sub(f, text)
    near = {w.lower() for w in slide_words}; mine = SP.TERMS.get(spec, set())
    def g(m):
        w = m[0]; l = w.lower()
        if l in WORDFIX and l not in ("ampul",) and (l not in english() or l in ("malas", "malus")) and (l not in ("malus", "tus", "saes", "aal", "stal", "petral", "inus") or spec in ("Temporal bone imaging", "ENT and head-neck")):
            r = WORDFIX[l]; r = r[0].upper() + r[1:] if w[0].isupper() and w[1:].islower() else r
            if r.lower() != l: ch.append((w, r, "known mis-hearing"))
            return r
        if l.startswith(("hyper", "hypo")): return w  # opposite meanings: a person decides
        if len(l) < 6 or known(l) or (w[0].isupper() and not re.search(r"(^|[.?!]\s+)$", text[:m.start()])): return w
        best, sc = None, 0
        for c in near | mine | set(_core()):
            if len(c) < 5 or abs(len(c) - len(l)) > 4 or c[:1] not in {l[:1], *({"p": "fp", "f": "fp", "k": "kc", "c": "kcs", "i": "ie", "e": "ie", "s": "sc", "t": "tp", "b": "bp"}.get(l[:1], ""))}: continue
            r = difflib.SequenceMatcher(None, us(l), us(c)).ratio() + (0.12 if sound(l) == sound(c) else 0) + (0.08 if c in near else 0) + (0.04 if c in mine else 0)
            if r > sc: best, sc = c, r
        if best and sc >= (0.86 if best in near or best in mine else 0.92):
            r = best.capitalize() if w[0].isupper() else best; ch.append((w, r, "on the slides" if best in near else "sounds like a known term")); return r
        return w
    text = re.sub(r"[A-Za-z]+", g, text); return text, ch
def compare_ref(segs, ref, win=40.0):
    """Lines up the local transcript with another one (YouTube's) by time and lists differences worth a listen.
    Returns (flags, summary)."""
    if not segs or not ref: return [], {}
    out, agree, n = [], 0.0, 0; end = max(segs[-1]["end"], ref[-1]["start"]); t = 0.0; bad = lambda x: sum(1 for w in re.findall(r"[a-z]{4,}", x.lower()) if not known(w))
    while t < end:
        a = [(s["id"], s["text"]) for s in segs if t <= s["start"] < t + win]; b = " ".join(r["text"] for r in ref if t - 4 <= r["start"] < t + win + 4)
        if a and b:
            tx = " ".join(x for _, x in a); w = len(tx.split()); r = agreement(tx, b); agree += r * w; n += w
            for f in compare(a, b):
                if f["kind"] == "number" and _spoken(f["heard"]) == _spoken(f["other"]): continue
                out.append(f)
        t += win
    A, B = " ".join(s["text"] for s in segs), " ".join(r["text"] for r in ref); T = lambda x: sum(1 for w in re.findall(r"[a-z]{5,}", x.lower()) if w in WORDS or us(w) in WORDS)
    return out, {"agree": round(100 * agree / n) if n else 0, "local": {"unknown": bad(A), "terms": T(A), "words": len(A.split())}, "other": {"unknown": bad(B), "terms": T(B), "words": len(B.split())}}
def agreement(a, b):
    x, y = [[_norm(w) for w in re.findall(r"[a-z]+|\d+", t.lower())] for t in (a, b)]; m = difflib.SequenceMatcher(None, x, y, autojunk=False); return sum(k.size for k in m.get_matching_blocks()) / max(1, len(x))
def _spoken(t): return re.sub(r"[^a-z0-9.\-]", "", " ".join(_N.get(w, w) for w in t.lower().replace("\u2212", "-").replace(",", "").replace("percent", "").replace("degrees", "").replace("%", "").split()))
def trim(f):
    """The other transcript often brings a stray neighbour word along; keep only the real term when that is what differs."""
    o = f["other"].split(); c = [w for w in o if len(w) > 4 and (w.lower() in WORDS or us(w.lower()) in WORDS)]
    return dict(f, other=" ".join(c)) if f["kind"] == "term" and c and len(c) < len(o) and all(len(w) < 3 or w not in WORDS for w in o if w not in c) and len(f["heard"].split()) <= 2 else f
def settle(f, ear=False):
    """'apply' when the other transcript clearly has the real term and ours is a sound-alike, 'ask' when it matters but is open, None for noise."""
    h, o = f["heard"].lower().split(), f["other"].lower().split(); J = lambda w: "".join(map(us, w)); a, b = J(h), J(o); neg = {"not", "no", "never", "without", "dont", "minus", "positive", "negative"}
    if a == b or a.rstrip("s") == b.rstrip("s") or a.replace("donot", "dont") == b.replace("donot", "dont"): return None
    if h and o and a.replace("dont", "donot") == b.replace("dont", "donot"): return None
    hd, od = {w for w in h if w in DIRECTION or _strong(w)}, {w for w in o if w in DIRECTION or _strong(w)}
    cur = lambda w: len(w) > 4 and (w in WORDS or us(w) in WORDS) and w not in DIRECTION
    hc, oc = {us(w) for w in h if cur(w)}, {us(w) for w in o if cur(w)}
    if f["kind"] == "number":
        if not any(_isnum(w) or w in _N for w in h) and not oc: return None
        if not o or (not any(_isnum(w) or w in _N for w in o) and not oc): return None
        return "ask"
    if f["kind"] == "side or negative":
        if hd and od and hd != od and not oc - hc: return "ask"
        if (hd ^ od) & neg or (not h and od & {"left", "right"} ) or (not o and hd & {"left", "right"}): return "ask"
        if not (oc - hc): return None
    if oc - hc and not hc:
        if any(_isnum(w) or w in _N for w in h + o) or a.startswith(("hyper", "hypo")): return "ask"
        r = max(difflib.SequenceMatcher(None, a, b).ratio(), difflib.SequenceMatcher(None, sound(a), sound(b)).ratio()) if a and b else 0
        if len(a) > 6 and (b in a or a in b) and all(known(w) for w in h): return None
        real = [w for w in h if len(w) > 4 and us(w) in medical() and w not in ("cholesterol", "infusion")]
        if real or {us(w) for w in h + o} & {"effusion", "infusion", "diffusion", "perfusion"}: return "ask" if r >= 0.5 else None
        clean = all(known(w) or len(w) < 3 for w in o) and len(o) <= 2
        return "apply" if clean and (r >= 0.62 or (a == "cholesterol" and b.startswith("cholesteatoma") and ear)) and not (hd - od) else "ask" if r >= 0.4 else None
    return None
