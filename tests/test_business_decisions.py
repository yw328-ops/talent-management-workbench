import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / 'talent-management-workbench/scripts/validate_run.py'
sys.path.insert(0, str(PATH.parent))
SPEC = importlib.util.spec_from_file_location('business_validator', PATH)
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


def business_sample():
    d = M.sample()
    d['schema_version'] = 2
    d['sources'][0]['category'] = 'business_brief'
    d['business_case'] = dict(id='B1', question='扩张时如何覆盖岗位风险', business_owner='运营负责人', decision_due_day=10,
                              horizon_days=90, source_ids=['S1'])
    d['positions'] = [dict(id='R1', standard_id='ST1', need_by_day=30, coverage_status='unknown',
                           interim_owner='待运营负责人确认', interim_state='proposed',
                           origin_risk='调出岗位备份未评估', source_ids=['S1'])]
    d['judgments'][0].update(position_id='R1', readiness_code='unknown', readiness_days=None,
                             willingness_status='unknown', availability_status='unknown', assessment_state='active')
    d['actions'] = [dict(id='A1', position_id='R1', person_id='P1', action_type='development',
                         owner='项目负责人', accountable='运营负责人', due_day=14, state='proposed',
                         acceptance_criteria='提交独立风险初稿及观察记录', source_ids=['S1'], plan_id='P1')]
    return d


class BusinessDecisions(unittest.TestCase):
    def test_business_draft_is_valid(self):
        self.assertEqual(M.validate(business_sample()), [])

    def test_unconsented_candidate_cannot_be_ready_now(self):
        d = business_sample()
        d['standards'][0].update(state='human_confirmed', confirmation_role='运营负责人', confirmation_source_id='S1')
        d['sources'].append(dict(id='S2', title='模拟任务记录', locator='模拟2', kind='fictional', category='task_result'))
        d['evidence'][0]['level'] = '一级'
        d['evidence'].append(dict(d['evidence'][0], id='E2', source_id='S2'))
        d['judgments'][0].update(readiness='Ready Now', readiness_code='ready_now', readiness_days=0,
                                 human_confirmed=True, confirmation_role='运营负责人', confirmation_source_id='S1',
                                 evidence_ids=['E1', 'E2'], willingness_status='declined', availability_status='available',
                                 checks={k: True for k in ['performance_stable','capability_fit','similar_complexity','willingness','risk_controlled']})
        self.assertTrue(any('consent' in e for e in M.validate(d)))

    def test_role_coverage_cannot_use_only_long_term_candidate(self):
        d = business_sample()
        d['positions'][0]['coverage_status'] = 'confirmed'
        d['judgments'][0].update(readiness_code='one_two_years', readiness_days=365)
        self.assertTrue(any('coverage' in e for e in M.validate(d)))

    def test_approved_action_needs_approval_source(self):
        d = business_sample()
        d['actions'][0]['state'] = 'approved'
        self.assertTrue(any('approval' in e for e in M.validate(d)))

    def test_completed_action_needs_completion_evidence(self):
        d = business_sample()
        d['actions'][0].update(state='completed', approval_source_id='S1')
        self.assertTrue(any('completion' in e for e in M.validate(d)))

    def test_metric_ratio_must_reconcile(self):
        d = business_sample()
        d['metrics'] = [dict(name='覆盖率', metric_type='ratio', value=1, numerator=0, denominator=2,
                             period='T0', source_ids=['S1'], limitation='模拟')]
        self.assertTrue(any('metric' in e for e in M.validate(d)))

    def test_review_evidence_must_reach_revised_plan(self):
        d = business_sample()
        d['evidence'].append(dict(d['evidence'][0], id='E2', observation='新任务观察'))
        d['plans'].append(dict(d['plans'][0], id='P2', version=2, previous_id='P1', task='改为独立起草'))
        d['reviews'] = [dict(id='V1', plan_id='P1', next_plan_id='P2', evidence_ids=['E2'],
                             diagnosis='支持过度', decision='adjust', reason='减少代做', status='observed')]
        self.assertTrue(any('revised plan' in e for e in M.validate(d)))

    def test_revised_plan_cannot_change_person_or_target_silently(self):
        d = business_sample()
        d['standards'].append(dict(d['standards'][0], id='ST2'))
        d['evidence'].append(dict(d['evidence'][0], id='E2', standard_ids=['ST1', 'ST2']))
        d['plans'].append(dict(d['plans'][0], id='P2', version=2, previous_id='P1',
                               standard_id='ST2', evidence_ids=['E1', 'E2'], task='改任务'))
        self.assertTrue(any('target change' in e for e in M.validate(d)))

    def test_missing_business_owner_rejected(self):
        d = business_sample()
        del d['business_case']['business_owner']
        self.assertTrue(any('business_owner' in e for e in M.validate(d)))

    def test_ready_code_cannot_bypass_ready_text_gates(self):
        d = business_sample()
        d['judgments'][0]['readiness_code'] = 'ready_now'
        self.assertTrue(any('Ready Now' in e for e in M.validate(d)))

    def test_old_standard_judgment_can_be_kept_as_history(self):
        d = business_sample()
        d['standards'].append(dict(d['standards'][0], id='ST2', version=2))
        d['positions'][0]['standard_id'] = 'ST2'
        d['judgments'][0]['assessment_state'] = 'superseded'
        self.assertEqual(M.validate(d), [])

    def test_other_persons_evidence_cannot_complete_action(self):
        d = business_sample()
        d['people'].append(dict(d['people'][0], id='OTHER'))
        d['evidence'].append(dict(d['evidence'][0], id='E2', person_id='OTHER'))
        d['actions'][0].update(state='completed', approval_source_id='S1', completion_evidence_ids=['E2'])
        self.assertTrue(any('completion person' in e for e in M.validate(d)))

    def test_inference_cannot_confirm_action_completed(self):
        d = business_sample()
        d['evidence'][0]['kind'] = 'inference'
        d['actions'][0].update(state='completed', approval_source_id='S1', completion_evidence_ids=['E1'])
        self.assertTrue(any('completion fact' in e for e in M.validate(d)))


if __name__ == '__main__':
    unittest.main()
