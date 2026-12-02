import importlib.util, unittest
from pathlib import Path
P=Path(__file__).resolve().parents[1]/"talent-management-workbench/scripts/validate_run.py"
s=importlib.util.spec_from_file_location("validator",P);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class RunValidation(unittest.TestCase):
 def test_unknown_reference_rejected(self):
  d=m.sample();d["judgments"][0]["evidence_ids"]=["MISSING"]
  self.assertTrue(any("evidence" in x for x in m.validate(d)))
 def test_unconfirmed_ready_rejected(self):
  d=m.sample();d["judgments"][0]["readiness"]="Ready Now"
  self.assertTrue(any("Ready Now" in x for x in m.validate(d)))
 def test_number_only_revision_rejected(self):
  d=m.sample();old=d["plans"][0];new=dict(old,id="P2",version=2,previous_id="P1");d["plans"].append(new)
  d["reviews"]=[dict(id="V1",plan_id="P1",next_plan_id="P2",evidence_ids=["E1"],diagnosis="支持不足",decision="adjust",reason="调整支持",status="observed")]
  self.assertTrue(any("substantive" in x for x in m.validate(d)))
 def test_cross_person_evidence_rejected(self):
  d=m.sample();d["evidence"][0]["person_id"]="OTHER"
  self.assertTrue(any("person" in x for x in m.validate(d)))
 def test_missing_feedback_cannot_be_observed(self):
  d=m.sample();d["reviews"]=[dict(id="V1",plan_id="P1",next_plan_id=None,evidence_ids=[],diagnosis="未知",decision="pending",reason="无反馈",status="observed")]
  self.assertTrue(any("observed" in x for x in m.validate(d)))
 def test_two_manager_documents_do_not_count_as_two_source_types(self):
  d=m.sample();d["standards"][0]["state"]="human_confirmed"
  d["sources"][0]["category"]="manager_feedback"
  d["sources"].append(dict(id="S2",title="另一份主管记录",locator="模拟",kind="fictional",category="manager_feedback"))
  d["evidence"][0]["level"]="一级"
  d["evidence"].append(dict(d["evidence"][0],id="E2",source_id="S2"))
  j=d["judgments"][0];j.update(readiness="Ready Now",human_confirmed=True,confirmation_role="模拟负责人",evidence_ids=["E1","E2"],checks={k:True for k in ["performance_stable","capability_fit","similar_complexity","willingness","risk_controlled"]})
  self.assertTrue(any("source types" in x for x in m.validate(d)))
 def test_old_evidence_alone_cannot_claim_a_new_observed_round(self):
  d=m.sample();d["plans"].append(dict(d["plans"][0],id="P2",version=2,previous_id="P1",task="新任务"))
  d["reviews"]=[dict(id="V1",plan_id="P1",next_plan_id="P2",evidence_ids=["E1"],diagnosis="仅重读旧记录",decision="adjust",reason="希望新版本",status="observed")]
  self.assertTrue(any("new evidence" in x for x in m.validate(d)))
 def test_minimum_valid_draft(self):
  self.assertEqual(m.validate(m.sample()),[])
if __name__=="__main__":unittest.main()


class BusinessPortrait(unittest.TestCase):
    def test_portrait_cannot_drop_or_invent_reference(self):
        from tempfile import TemporaryDirectory
        from shutil import copytree
        import json

        source = P.parents[1] / "examples/fictional/outputs"
        with TemporaryDirectory() as directory:
            run = copytree(source, Path(directory) / "run")
            ledger = json.loads((run / "run.json").read_text(encoding="utf-8"))
            portrait = run / "03b_portrait.md"
            original = portrait.read_text(encoding="utf-8")
            self.assertEqual([], m.validate(ledger, run))
            for citation in ("", "〔UNKNOWN〕"):
                with self.subTest(citation=citation):
                    portrait.write_text(original.replace("〔SIM-E1、SIM-E6〕", citation, 1), encoding="utf-8")
                    self.assertTrue(any("portrait evidence" in error for error in m.validate(ledger, run)))
