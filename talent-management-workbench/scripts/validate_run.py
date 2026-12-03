"""Validate a run ledger; never makes employment decisions or sends data."""
import json
import re
import sys
from pathlib import Path

ARTIFACTS = ['01_config.md', '02_standards.md', '03_cards.md', '04_calibration.md', '05_succession.md', '06_idp.md', '07_reviews.md', '08_changes.md', '09_dashboard.md', '10_index.md']
BUSINESS_ARTIFACTS = ['03b_portrait.md', '11_compare.md']
PLAN_FIELDS = ['goal', 'gap', 'task', 'deliverable', 'criteria', 'support', 'authority', 'owner', 'due', 'next_action']


def validate(d, directory=None):
    errors = []
    def require(ok, msg):
        if not ok:
            errors.append(msg)
    if not isinstance(d, dict):
        return ['run must be an object']
    require(d.get('schema_version') in [1, 2, 3], 'schema_version must be 1, 2 or 3')
    require(bool(d.get('enterprise_id')), 'enterprise_id required')
    require(d.get('mode') in ['fictional', 'private'], 'invalid mode')
    require(d.get('status') in ['draft', 'pending_evidence', 'reviewed'], 'invalid status')
    tables = {}
    for k in ['sources', 'standards', 'people', 'evidence', 'judgments', 'plans', 'reviews']:
        rows = d.get(k)
        if not isinstance(rows, list) or any(not isinstance(x, dict) for x in rows):
            errors.append(k + ' must be object array')
            rows = []
        keys = [r.get('id') for r in rows]
        require(all(isinstance(x, str) and x for x in keys) and len(set(str(x) for x in keys)) == len(keys), k + ' IDs invalid or duplicate')
        tables[k] = {r['id']: r for r in rows if isinstance(r.get('id'), str)}
    def refs(ids, table, label, needed=True):
        valid = isinstance(ids, list) and all(isinstance(x, str) for x in ids)
        require(valid and (bool(ids) or not needed), label + ' references missing')
        if valid:
            for x in ids:
                require(x in tables[table], label + ' unknown ' + table + ' reference ' + x)
        return ids if valid else []
    for s in tables['sources'].values():
        require(s.get('kind') in ['original', 'user_context', 'historical_output', 'fictional'], 'source kind invalid')
        require(bool(s.get('locator')), 'source locator required')
    for s in tables['standards'].values():
        refs(s.get('source_ids'), 'sources', 'standard')
        require(isinstance(s.get('version'), int) and s['version'] > 0, 'standard version invalid')
        require(s.get('state') in ['draft', 'human_confirmed'], 'standard state invalid')
        for k in ['role', 'strategy', 'capability', 'behavior', 'experience']:
            require(bool(s.get(k)), 'standard missing ' + k)
    for p in tables['people'].values():
        require(p.get('target_standard_id') in tables['standards'], 'person target standard invalid')
    for e in tables['evidence'].values():
        require(e.get('person_id') in tables['people'], 'evidence person invalid')
        require(e.get('source_id') in tables['sources'], 'evidence source invalid')
        require(e.get('kind') in ['fact', 'inference', 'missing'], 'evidence kind invalid')
        require(e.get('level') in ['一级', '二级', '三级', '待核实'], 'evidence level invalid')
        require(bool(e.get('locator')) and bool(e.get('observation')), 'evidence locator and observation required')
        refs(e.get('standard_ids'), 'standards', 'evidence standard')
        source = tables['sources'].get(e.get('source_id'), {})
        require(not (source.get('kind') == 'historical_output' and e.get('kind') == 'fact' and e.get('level') == '一级'), 'historical output cannot be first-level fact without original verification')
    for group in ['judgments', 'plans']:
        for row in tables[group].values():
            require(row.get('person_id') in tables['people'], group + ' person invalid')
            require(row.get('standard_id') in tables['standards'], group + ' standard invalid')
            for eid in refs(row.get('evidence_ids'), 'evidence', group + ' evidence'):
                e = tables['evidence'].get(eid)
                if e:
                    require(e.get('person_id') == row.get('person_id'), group + ' cross-person evidence')
                    require(row.get('standard_id') in e.get('standard_ids', []), group + ' evidence does not support standard')
    for j in tables['judgments'].values():
        s = tables['standards'].get(j.get('standard_id'), {})
        require(j.get('standard_version') == s.get('version'), 'judgment standard version mismatch')
        require(j.get('confidence') in ['高', '中', '低', '未知'], 'confidence invalid')
        require(bool(j.get('reason')), 'judgment reason required')
        require(isinstance(j.get('human_confirmed'), bool), 'judgment human_confirmed required')
        if j.get('human_confirmed'):
            require(bool(j.get('confirmation_role')), 'human confirmation role required')
        if j.get('readiness') == 'Ready Now' or j.get('readiness_code') == 'ready_now':
            es = [tables['evidence'][x] for x in j.get('evidence_ids', []) if x in tables['evidence']]
            kinds = {tables['sources'].get(e.get('source_id'), {}).get('category') for e in es}
            kinds.discard(None)
            kinds.discard('')
            require(j.get('human_confirmed') is True and s.get('state') == 'human_confirmed', 'Ready Now needs human confirmed judgment and standard')
            require(all(j.get('checks', {}).get(k) is True for k in ['performance_stable', 'capability_fit', 'similar_complexity', 'willingness', 'risk_controlled']), 'Ready Now evidence gates missing')
            require(len(kinds) >= 2 and any(e.get('level') == '一级' and e.get('kind') == 'fact' for e in es), 'Ready Now requires multiple source types and first-level fact; independence needs human review')
    for p in tables['plans'].values():
        require(isinstance(p.get('version'), int) and p['version'] > 0, 'plan version invalid')
        require(p.get('state') in ['draft', 'human_confirmed'], 'plan state invalid')
        for k in PLAN_FIELDS:
            require(isinstance(p.get(k), str) and bool(p[k].strip()), 'plan missing ' + k)
        if p.get('previous_id'):
            old = tables['plans'].get(p['previous_id'])
            require(old is not None, 'previous plan missing')
            if old:
                require(p.get('version') == old.get('version', 0) + 1 and p.get('person_id') == old.get('person_id'), 'plan version or person chain invalid')
                require(p.get('standard_id') == old.get('standard_id') or bool(p.get('target_change_reason')), 'plan target change needs explicit reason')
    for r in tables['reviews'].values():
        old = tables['plans'].get(r.get('plan_id'))
        require(old is not None, 'review plan invalid')
        require(r.get('status') in ['observed', 'pending_evidence'], 'review status invalid')
        evidence = refs(r.get('evidence_ids'), 'evidence', 'review evidence', needed=r.get('status') == 'observed')
        if r.get('status') == 'observed':
            require(bool(evidence), 'observed review needs evidence')
            if old:
                require(bool(set(evidence) - set(old.get('evidence_ids', []))), 'observed review needs new evidence beyond the prior plan snapshot; chronology still requires human verification')
        if old:
            require(all(tables['evidence'].get(e, {}).get('person_id') == old.get('person_id') for e in evidence), 'review cross-person evidence')
        require(bool(r.get('reason')) and bool(r.get('diagnosis')), 'review diagnosis and reason required')
        require(r.get('decision') in ['adjust', 'retain', 'pending'], 'review decision invalid')
        if r.get('status') == 'pending_evidence':
            require(r.get('decision') == 'pending' and not r.get('next_plan_id'), 'pending review cannot fabricate next plan')
        if r.get('decision') in ['adjust', 'retain']:
            new = tables['plans'].get(r.get('next_plan_id'))
            require(new is not None, 'review next plan missing')
            if old and new:
                require(new.get('previous_id') == old['id'], 'review plan chain mismatch')
                changed = [k for k in PLAN_FIELDS if old.get(k) != new.get(k)]
                if r['decision'] == 'adjust':
                    require(bool(changed), 'adjust requires substantive plan change')
                require(set(evidence).issubset(set(new.get('evidence_ids', []))), 'review evidence must reach revised plan')
    if d.get('schema_version') in (2, 3):
        from validate_business import validate_business
        errors.extend(validate_business(d, tables))
    if d.get('schema_version') == 3 and not errors:
        from assessment_reports import validate_reports
        errors.extend(validate_reports(d, tables))
    if directory is not None:
        base = Path(directory).resolve()
        manifest = d.get('artifacts', [])
        expected = ARTIFACTS + BUSINESS_ARTIFACTS if d.get('schema_version') == 3 or any(
            name in manifest or (base / name).exists() for name in BUSINESS_ARTIFACTS
        ) else ARTIFACTS
        require(len(manifest) == len(expected) and set(manifest) == set(expected),
                'artifact manifest incomplete or unexpected')
        for name in expected:
            p = base / name
            require(p.is_file() and len(p.read_text(encoding='utf-8').strip()) >= 80, 'artifact missing or empty: ' + name)
        if expected != ARTIFACTS and (base / BUSINESS_ARTIFACTS[0]).is_file():
            portrait = (base / BUSINESS_ARTIFACTS[0]).read_text(encoding='utf-8')
            person = None
            seen = set()
            for line in portrait.splitlines():
                heading = re.fullmatch(r'## (\S+)｜.+', line)
                if heading:
                    person = heading[1]
                    require(person in tables['people'], 'portrait person unknown: ' + person)
                    seen.add(person)
                if line.startswith('- '):
                    citation = re.search(r'〔([^〕]+)〕[。.]?$', line)
                    ids = citation[1].split('、') if citation else []
                    for eid in refs(ids, 'evidence', 'portrait evidence'):
                        require(tables['evidence'].get(eid, {}).get('person_id') == person,
                                'portrait evidence belongs to another person or is missing a person heading')
            require(seen == set(tables['people']), 'portrait missing or unexpected person heading')
    return errors


def sample():
    """Minimal synthetic ledger for validator unit tests, not a business example."""
    return dict(schema_version=1, enterprise_id='SYNTH', mode='fictional', status='draft', sources=[dict(id='S1', title='虚构观察', locator='模拟', kind='fictional')], standards=[dict(id='ST1', version=1, role='项目负责人', strategy='交付改善', capability='风险管理', behavior='解释取舍', experience='项目', source_ids=['S1'], state='draft')], people=[dict(id='P1', target_standard_id='ST1')], evidence=[dict(id='E1', person_id='P1', source_id='S1', locator='模拟', observation='待独立验证', standard_ids=['ST1'], kind='fact', level='二级')], judgments=[dict(id='J1', person_id='P1', standard_id='ST1', standard_version=1, evidence_ids=['E1'], readiness='待验证', confidence='低', reason='证据有限', human_confirmed=False)], plans=[dict(id='P1', version=1, previous_id=None, person_id='P1', standard_id='ST1', evidence_ids=['E1'], state='draft', **{k:'待验证' for k in PLAN_FIELDS})], reviews=[])


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python validate_run.py run.json')
    p = Path(sys.argv[1])
    try:
        errors = validate(json.loads(p.read_text(encoding='utf-8')), p.parent)
    except (ValueError, TypeError, KeyError, OSError) as err:
        raise SystemExit('Validation failed: ' + str(err))
    for error in errors:
        print('FAIL: ' + error)
    if errors:
        raise SystemExit(1)
    print('PASS: run references, revisions and artifact structure. Business judgment/privacy still require review.')
