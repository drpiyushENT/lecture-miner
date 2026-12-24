"""Run from the verified Lecture Miner source root on a disposable working copy.
python -B -m unittest discover -s tests -p test_miner_review.py -v
These are proposed behavioral requirements on the 1.3.2 interfaces. Keep the
expected outcomes when adapting the bindings. No real provider or video used.
"""
import unittest
from miner import notes as N, organise as O, textwork as T

ITEM = dict(title="Workshop", chapters=[], credit="", dur=40)
def line(t):
    return dict(id=1,start=0,end=5,text=t)
def slide(i,a,b,title,text):
    return dict(id=i,kind="slide",start=a,end=b,shown=[[a,b]],file=f"s{i}.jpg",
                title=title,auto=title,text=text,insets=[])
def fake_qa():
    def writer(*_):
        return {"points":[],"qa":[{"q":"How long did the trial run?",
                                   "a":"99 seconds","src":[1]}]}
    return N.build(ITEM,[],[line("The trial ran for 20 seconds.")],[],
                   engine="synthetic",ask=writer)
class Review(unittest.TestCase):
    def test_quantity_index(self):
        s="Success went from 80% to 100% in 77 seconds."
        r=N.build(ITEM,[],[line(s)],[])
        self.assertTrue({"80%","100%","77 seconds"} <=
                        {v["value"] for v in r["numbers"]})
    def test_distinct_quantity(self):
        self.assertTrue(N.Have("The run total was 120.").lacks("The run total was 20."))
    def test_short_slide_labels(self):
        labels=["30","20","5","3–6","10","3"]
        s=slide(1,0,9,"Test plan","\n".join(labels))
        self.assertTrue(set(labels) <= set(N.slide_lines(s,set())))
    def test_units(self):
        self.assertTrue(T.check("The gap is 5 cm.","The gap is 5 mm."))
    def test_negation_scope(self):
        self.assertTrue(T.check("Do not open A. Open B.","Open A. Do not open B."))
    def test_clean_control(self):
        s="Open A. Do not open B."
        self.assertFalse(T.check(s,s))
    def test_unrelated_brief_slide(self):
        v=[slide(1,0,20,"Project costs","Budget for the project"),
           slide(2,20,24,"Failure modes","Never retry a completed job")]
        sec=N.skeleton(ITEM,v,[],[])
        self.assertIn(2,[b["v"] for s in sec for b in s["blocks"]])
    def test_do_not_export_disputed_answer(self):
        r=fake_qa()
        self.assertNotIn("99 seconds",N.cards_tsv(r))
    def test_report_question_warnings(self):
        r=fake_qa()
        self.assertTrue(r["audit"]["check"] or r["audit"].get("qa_warnings"))
    def test_sentence_retains_its_context(self):
        s=line("The introductory remarks lasted five seconds.")
        self.assertTrue(O.said([s],[[0,5]]))
    def test_empty_alignment_is_not_silence(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            v=slide(1,0,2,"Workshop","A brief slide")
            g=[line("The introductory remarks lasted five seconds.")]
            v=O.enrich([v],g)
            page=O.pack(ITEM,v,[],tmp,[],segs=g)
            self.assertNotIn("Nothing was said over this slide.",page)
    def test_unit_change_needs_a_person(self):
        from miner import cloud as C
        a,b="threshold 5 mm","threshold 5 cm"
        self.assertNotEqual("apply",C.judge({"heard":a,"correct":b},{"text":a},b))
    def test_reassignment_needs_a_person(self):
        from miner import cloud as C
        a,b="left side 2 mm right side 3 mm","left side 3 mm right side 2 mm"
        self.assertNotEqual("apply",C.judge({"heard":a,"correct":b},{"text":a},b))

    def test_nonmedical_content(self):
        from miner.glossary import autofix
        s="The fire suppression system protects buildings."
        self.assertEqual(s,autofix(s,(),"off")[0])

class ProcessReview(unittest.TestCase):
    """Isolate orchestration with mocked devices, file decoding and no app launch."""
    def replay(self,second):
        import tempfile
        from unittest.mock import patch
        from pathlib import Path
        from miner import app as A
        with tempfile.TemporaryDirectory() as tmp:
            m=A.Miner.__new__(A.Miner)
            m.root=tmp
            m.st=A.Store(tmp)
            try:
                m.stop=False
                m.cancel=set()
                m._dev=[["GPU","Stub"],["NPU","Stub"],["CPU","Stub"]]
                m.model_dir=lambda: (tmp,"synthetic")
                m.st.set("device","BOTH")
                m.st.set("second",second)
                m.st.set("autofolder",False)
                f=Path(tmp)/"fixture.wav"
                f.touch()
                key,_=m.st.add(str(f))
                def fake(args,on,mod="miner.worker",bg=False,**kw):
                    if mod=="miner.listener": return False,"synthetic offline listener failure"
                    on({"t":"ready"})
                    for i in range(5):
                        t=["The workshop starts with a ruler and two marks on the whiteboard.",
                           "We check the surface and line up the instrument.",
                           "For this part the distance between the two marks is 2 mm on the scale.",
                           "Now return to the table and repeat the experiment.",
                           "The final report should list all observations."][i]
                        if bg and i==2: t=t.replace("2 mm","3 mm")
                        on(dict(t="win",start=i*10,end=i*10+10,
                                segs=[[i*10,i*10+9,t]],flag="",speed=20))
                    return True,""
                m.worker=fake
                info=dict(duration=50,audio="pcm",video=None)
                with patch.object(A.media,"probe",return_value=info), \
                     patch.object(A.media,"to_pcm",side_effect=lambda a,b:Path(b).write_bytes(bytes(50*32000))), \
                     patch.object(A.models,"listener_ready",side_effect=lambda root,k:k=="parakeet"):
                    m.process(key)
                result=(m.st.get("cmp2:"+key),m.st.q("SELECT kind,heard,other FROM flag WHERE item=?",key))
                return result
            finally:
                m.st.db.close()

    def test_disagreement_control(self):
        summary,flags=self.replay(False)
        self.assertTrue(summary["asked"] and flags,(summary,flags))
    def test_disagreement_survives_failed_extra_listener(self):
        summary,flags=self.replay(True)
        self.assertTrue(summary["asked"] and flags,(summary,flags))
if __name__ == "__main__":
    unittest.main()
