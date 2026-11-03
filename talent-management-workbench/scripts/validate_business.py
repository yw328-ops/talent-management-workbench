"""Check business decision records; source truth and approvals still need review."""
import math


def validate_business(d, tables):
    errors = []

    def require(ok, message):
        if not ok:
            errors.append(message)

    def nonempty(value):
        return isinstance(value, str) and bool(value.strip())

    def day(value):
        return type(value) is int and value >= 0

    def source_refs(value, label):
        ok = isinstance(value, list) and bool(value) and all(isinstance(x, str) and x in tables['sources'] for x in value)
        require(ok, label + ' source references invalid')

    def rows(name):
        value = d.get(name)
        if not isinstance(value, list) or not value or any(not isinstance(x, dict) for x in value):
            errors.append(name + ' must be a nonempty object array')
            return []
        ids = [x.get('id') for x in value]
        require(all(nonempty(x) for x in ids) and len(set(map(str, ids))) == len(ids), name + ' IDs invalid')
        return value

    case = d.get('business_case', {})
    if not isinstance(case, dict):
        case = {}
    for key in ['id', 'question', 'business_owner']:
        require(nonempty(case.get(key)), 'business_case missing ' + key)
    for key in ['decision_due_day', 'horizon_days']:
        require(day(case.get(key)), 'business_case invalid ' + key)
    source_refs(case.get('source_ids'), 'business_case')

    positions = {x.get('id'): x for x in rows('positions') if nonempty(x.get('id'))}
    actions = rows('actions')
    for p in positions.values():
        require(p.get('standard_id') in tables['standards'], 'position standard invalid')
        require(day(p.get('need_by_day')), 'position need_by_day invalid')
        require(p.get('coverage_status') in ['unknown', 'proposed', 'confirmed'], 'coverage status invalid')
        require(p.get('interim_state') in ['not_arranged', 'proposed', 'approved'], 'interim state invalid')
        for key in ['interim_owner', 'origin_risk']:
            require(nonempty(p.get(key)), 'position missing ' + key)
        source_refs(p.get('source_ids'), 'position')

    for s in tables['standards'].values():
        if s.get('state') == 'human_confirmed':
            require(nonempty(s.get('confirmation_role')), 'standard confirmation role required')
            require(s.get('confirmation_source_id') in tables['sources'], 'standard approval source required')

    readiness_codes = ['ready_now', 'one_two_years', 'three_four_years', 'long_term', 'unknown', 'not_ready']
    for j in tables['judgments'].values():
        position = positions.get(j.get('position_id'))
        require(position is not None, 'judgment position invalid')
        if position and j.get('assessment_state') == 'active':
            require(j.get('standard_id') == position.get('standard_id'), 'judgment position standard mismatch')
        require(j.get('assessment_state') in ['active', 'superseded'], 'judgment assessment_state required')
        require(j.get('readiness_code') in readiness_codes, 'readiness code invalid')
        require(j.get('readiness_days') is None or day(j.get('readiness_days')), 'readiness_days invalid')
        require(j.get('willingness_status') in ['agreed', 'declined', 'conditional', 'unknown'], 'consent status invalid')
        require(j.get('availability_status') in ['available', 'not_available', 'conditional', 'unknown'], 'availability status invalid')
        if j.get('human_confirmed'):
            require(j.get('confirmation_source_id') in tables['sources'], 'judgment approval source required')
        ready = j.get('readiness_code') == 'ready_now' or j.get('readiness') == 'Ready Now'
        if ready:
            require(j.get('readiness_code') == 'ready_now' and j.get('readiness') == 'Ready Now', 'Ready Now code and description mismatch')
            require(j.get('willingness_status') == 'agreed' and j.get('availability_status') == 'available', 'Ready Now requires consent and availability')
            require(j.get('readiness_days') == 0, 'Ready Now readiness_days must be zero')

    for action in actions:
        require(action.get('position_id') in positions, 'action position invalid')
        require(action.get('person_id') is None or action.get('person_id') in tables['people'], 'action person invalid')
        require(action.get('action_type') in ['development', 'interim_cover', 'search', 'evidence'], 'action type invalid')
        require(action.get('state') in ['proposed', 'approved', 'in_progress', 'completed'], 'action state invalid')
        for key in ['owner', 'accountable', 'acceptance_criteria']:
            require(nonempty(action.get(key)), 'action missing ' + key)
        require(day(action.get('due_day')), 'action due_day invalid')
        source_refs(action.get('source_ids'), 'action')
        if action.get('state') in ['approved', 'in_progress', 'completed']:
            require(action.get('approval_source_id') in tables['sources'], 'action approval source required')
        if action.get('state') == 'completed':
            es = action.get('completion_evidence_ids')
            require(isinstance(es, list) and bool(es) and all(x in tables['evidence'] for x in es), 'action completion evidence required')
            for eid in es if isinstance(es, list) else []:
                evidence = tables['evidence'].get(eid, {})
                require(evidence.get('kind') == 'fact', 'action completion fact required')
                if action.get('person_id'):
                    require(evidence.get('person_id') == action['person_id'], 'action completion person mismatch')
        if action.get('plan_id'):
            plan = tables['plans'].get(action['plan_id'])
            require(plan is not None and plan.get('person_id') == action.get('person_id'), 'action plan or person mismatch')

    for pid, position in positions.items():
        if position.get('coverage_status') != 'confirmed':
            continue
        ready = any(j.get('position_id') == pid and j.get('assessment_state') == 'active'
                    and j.get('readiness_code') == 'ready_now' for j in tables['judgments'].values())
        cover = any(a.get('position_id') == pid and a.get('action_type') == 'interim_cover'
                    and a.get('state') in ['approved', 'in_progress', 'completed']
                    and a.get('approval_source_id') in tables['sources']
                    and day(a.get('due_day')) and day(position.get('need_by_day'))
                    and a['due_day'] <= position['need_by_day'] for a in actions)
        require(ready or cover, 'confirmed coverage requires current Ready Now or approved interim cover before need date')

    metrics = d.get('metrics', [])
    require(isinstance(metrics, list), 'metrics must be array')
    for metric in metrics if isinstance(metrics, list) else []:
        if not isinstance(metric, dict):
            errors.append('metric must be object')
            continue
        source_refs(metric.get('source_ids'), 'metric')
        value = metric.get('value')
        if value is None:
            require(nonempty(metric.get('limitation')), 'unknown metric requires limitation')
            continue
        require(type(value) in [int, float] and math.isfinite(value), 'metric value must be finite number or null')
        if metric.get('metric_type') == 'ratio':
            numerator, denominator = metric.get('numerator'), metric.get('denominator')
            valid = (type(numerator) in [int, float] and type(denominator) in [int, float]
                     and math.isfinite(numerator) and math.isfinite(denominator)
                     and denominator > 0 and 0 <= numerator <= denominator)
            require(valid, 'metric ratio requires valid numerator and denominator')
            if valid and type(value) in [int, float]:
                require(math.isclose(value, numerator / denominator, abs_tol=1e-9), 'metric ratio value mismatch')
        else:
            require(metric.get('metric_type') == 'count', 'numeric metric needs ratio or count type')
        require(nonempty(metric.get('period')) and nonempty(metric.get('scope')), 'metric period and scope required')
    return errors
