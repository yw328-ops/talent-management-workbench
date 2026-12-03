"""Build the meeting comparison and personal assessments from the same reviewed records."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from math import isfinite

from consulting_layout import Report
from report_office import Formula, col, workbook


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def validate_reports(data, tables):
    errors = []
    profiles = data.get('assessments')
    if not nonempty(data.get('report_as_of')):
        errors.append('report_as_of required')
    if not tables['people'] or not isinstance(profiles, dict) or set(profiles) != set(tables['people']):
        return errors + ['assessments must cover every person exactly once']
    for pid, profile in profiles.items():
        person = tables['people'][pid]
        if not isinstance(profile, dict):
            errors.append('assessment object required: ' + pid)
            continue
        for key in ('summary', 'recommendation', 'potential', 'risk', 'mitigation'):
            if not nonempty(profile.get(key)):
                errors.append(pid + ' missing ' + key)
        for key in ('display_name', 'current_role', 'willingness'):
            if not nonempty(person.get(key)):
                errors.append(pid + ' missing ' + key)
        sid = person.get('target_standard_id')
        standard = tables['standards'].get(sid, {})
        active = [j for j in tables['judgments'].values() if j.get('person_id') == pid
                  and j.get('standard_id') == sid and j.get('assessment_state') == 'active']
        if len(active) != 1 or profile.get('judgment_id') != active[0]['id']:
            errors.append(pid + ' requires one current target-role judgment')
            continue
        plan = tables['plans'].get(str(profile.get('plan_id')), {})
        if plan.get('person_id') != pid or plan.get('standard_id') != sid or any(
                p.get('previous_id') == plan.get('id') for p in tables['plans'].values()):
            errors.append(pid + ' requires a current personal plan for this standard')
        dims = standard.get('report_dimensions')
        notes = profile.get('dimensions')
        if not isinstance(dims, list) or not dims or not all(nonempty(x) for x in dims) or len(set(dims)) != len(dims):
            errors.append(pid + ' invalid standard report_dimensions')
            continue
        if not isinstance(notes, list) or not all(isinstance(n, dict) for n in notes) or [n.get('name') for n in notes] != dims:
            errors.append(pid + ' dimensions must match target standard in order')
            continue
        errors.extend(validate_consulting(profile, plan, standard, active[0], tables['evidence']))
        for n in notes:
            ids = n.get('evidence_ids')
            if not isinstance(ids, list) or not all(isinstance(i, str) and i in active[0]['evidence_ids']
                    and tables['evidence'].get(i, {}).get('person_id') == pid
                    and sid in tables['evidence'].get(i, {}).get('standard_ids', []) for i in ids):
                errors.append(pid + ' dimension evidence outside current assessment')
                continue
            if not all(nonempty(n.get(k)) for k in ('assessment', 'check')) or (not ids and not nonempty(n.get('gap'))):
                errors.append(pid + ' dimension needs assessment, next check and grounds or explicit gap')
            if 'rating_evidence_id' in n:
                eid = n['rating_evidence_id']
                measured = tables['evidence'].get(str(eid), {}).get('measure')
                if eid not in ids or not isinstance(measured, dict) or measured.get('dimension') != n['name'] or not all(
                        nonempty(measured.get(k)) for k in ('value', 'scale')):
                    errors.append(pid + ' rating requires a matching source value and scale')
    return errors


def rating(note, evidence):
    if 'rating_evidence_id' not in note:
        return ''
    measure = evidence[note['rating_evidence_id']]['measure']
    return '记录评分 ' + measure['value'] + '（' + measure['scale'] + '）'


def report_path(number, name):
    label = ''.join(c if c.isalnum() or c in '-_' else '_' for c in name.strip())[:48]
    return f'reports/{number:03d}-{label}.pptx'


def validate_consulting(profile, plan, standard, judgment, evidence):
    errors = []
    ids = judgment['evidence_ids']
    if 'experience_evidence_ids' in profile:
        selected = profile['experience_evidence_ids']
        if (
            not isinstance(selected, list)
            or not selected
            or not all(isinstance(x, str) and x in ids for x in selected)
        ):
            errors.append('experience evidence must belong to the current assessment')
    for key in ('strengths', 'development_needs'):
        if key in profile and not nonempty(profile[key]):
            errors.append('empty portrait field: ' + key)
    if 'grid_evidence_id' in profile:
        eid = profile['grid_evidence_id']
        grid = evidence.get(str(eid), {}).get('grid')
        if (
            eid not in ids
            or not isinstance(grid, dict)
            or not all(grid.get(k) in ('高', '中', '低') for k in ('performance', 'potential'))
        ):
            errors.append('grid requires an attributable performance and potential record')
    if 'milestones' in plan:
        rows = plan['milestones']
        if (
            not isinstance(rows, list)
            or not rows
            or not all(
                isinstance(r, dict)
                and all(nonempty(r.get(k)) for k in ('when', 'owner', 'task', 'acceptance'))
                for r in rows
            )
        ):
            errors.append('plan milestones require time, owner, task and acceptance')
    if 'scoring' in standard:
        rule = standard['scoring']
        if (
            not isinstance(rule, dict)
            or not nonempty(rule.get('scale'))
            or not all(type(rule.get(k)) in (int, float) and isfinite(rule[k]) for k in ('min', 'max'))
            or rule['min'] >= rule['max']
            or (rule.get('aggregate') not in (None, 'mean'))
            or not rule.get('source_id') in standard.get('source_ids', [])
        ):
            errors.append('scoring requires a sourced scale, range and supported aggregation')
    return errors


def score_values(notes, evidence, rule):
    """Chart/average only complete, comparable, numeric source measurements."""
    if not rule:
        return None, None
    values = []
    for n in notes:
        measure = evidence.get(n.get('rating_evidence_id'), {}).get('measure', {})
        if measure.get('scale') != rule['scale']:
            return None, None
        try:
            number = Decimal(measure['value'])
        except (KeyError, InvalidOperation, TypeError):
            return None, None
        if not number.is_finite() or not rule['min'] <= number <= rule['max']:
            return None, None
        values.append(number)
    mean = None
    if rule.get('aggregate') == 'mean':
        mean = float((sum(values) / len(values)).quantize(Decimal('.1'), rounding=ROUND_HALF_UP))
    return list(map(float, values)), mean


def personal_report(data, person, profile, standard, judgment, plan, evidence, plans, values, mean):
    report = Report(person['display_name'], standard['role'], data['report_as_of'])
    report.cover(person['current_role'], profile['recommendation'])
    fact_ids = profile.get('experience_evidence_ids', judgment['evidence_ids'])
    facts = [
        ('现任职务', person['current_role']),
        ('目标岗位', standard['strategy'] + '。' + standard['behavior']),
    ]
    facts.extend(
        (evidence[i].get('report_label') or '任职材料', evidence[i]['observation']) for i in fact_ids
    )
    if values is None:
        facts.append(('本人意愿', person['willingness']))
    report.table(
        '任职背景与评估说明',
        ['项目', '职责与工作经历'],
        [157, 459],
        facts,
        '结合本人实际承担的职责、绩效与岗位要求阅读以下评价。',
    )
    grid = evidence.get(profile.get('grid_evidence_id'), {}).get('grid')
    report.summary(profile, judgment, plan, grid)
    dims = profile['dimensions']
    if values is not None:
        report.score_chart(
            standard['report_dimensions'], values, standard['scoring'], mean, person['willingness']
        )
    rows = []
    for n in dims:
        score = rating(n, evidence)
        label = n['name'] + ('\n' + score.replace('记录评分 ', '') if score else '')
        observed = n['assessment'] + ('　' + n['gap'] if not n['evidence_ids'] else '')
        rows.append((label, observed, n['check']))
    for i in range(0, len(rows), 5):
        report.table(
            '能力素质与行为表现' + ('（续）' if i else ''),
            ['能力项', '工作表现及评价', '下一次具体看什么'],
            [113, 276, 227],
            rows[i : i + 5],
            '逐项对照目标岗位的任职要求，面谈时可用最后一列跟进。',
        )
    milestones = plan.get('milestones')
    risk_rows = [
        ('任用建议', profile['recommendation']),
        ('任用风险', profile['risk']),
        ('主管支持', profile['mitigation']),
        ('本人意愿', person['willingness']),
        ('实际及拟议权限', plan['authority']),
    ]
    if milestones:
        report.plan(risk_rows, [(r['when'], r['owner'], r['task'], r['acceptance']) for r in milestones])
    else:
        risk_rows.extend(
            [
                ('培养任务', plan['task']),
                ('分工与支持', plan['owner'] + '。' + plan['support']),
                ('验收', plan['deliverable'] + '。' + plan['criteria']),
                ('复看时间', plan['due']),
            ]
        )
        report.table('任用建议与个人发展计划', ['事项', '本轮建议与安排'], [153, 463], risk_rows)
    for review in data['reviews']:
        old = plans[review['plan_id']]
        if review.get('next_plan_id') != plan['id'] and not (
            old['id'] == plan['id'] and review.get('next_plan_id') is None
        ):
            continue
        if not review['evidence_ids'] and review['status'] != 'observed':
            continue
        feedback = [('原先的培养任务', old['goal'] + '。' + old['task'])]
        feedback.extend(
            (evidence[e].get('report_label') or '本轮反馈', evidence[e]['observation'])
            for e in review['evidence_ids']
        )
        feedback.extend(
            [
                ('个人评价的更新', review['diagnosis']),
                ('为什么改计划', review['reason']),
                ('下一轮授权', plan['authority']),
                ('接下来怎么做', plan['next_action']),
                ('何时复评', plan['due']),
            ]
        )
        report.table('工作反馈与授权调整', ['复评事项', '新增表现与后续安排'], [157, 459], feedback)
    return report.export()


def compile_reports(data):
    records = {k: {r['id']: r for r in data[k]} for k in ('judgments', 'standards', 'plans', 'evidence')}
    evidence = records['evidence']
    groups = defaultdict(list)
    for number, person in enumerate(data['people'], 1):
        profile = data['assessments'][person['id']]
        j = records['judgments'][profile['judgment_id']]
        s = records['standards'][j['standard_id']]
        plan = records['plans'][profile['plan_id']]
        dims = profile['dimensions']
        values, mean = score_values(dims, evidence, s.get('scoring'))
        filename = report_path(number, person['display_name'])
        yield (
            filename,
            personal_report(data, person, profile, s, j, plan, evidence, records['plans'], values, mean),
        )
        row = [
            person['display_name'] + ' · ' + person['current_role'],
            profile['recommendation'],
            profile['summary'],
            profile.get('development_needs') or plan['gap'],
            profile['risk'],
            plan['task'],
            plan['owner'],
            plan['due'],
            person['willingness'],
            '已确认评估意见' if j['human_confirmed'] else '建议，待负责人确认',
            filename,
        ]
        for n in dims:
            row.append(' '.join(filter(None, [n['assessment'], rating(n, evidence)])))
        groups[(j['position_id'], s['id'])].append((row, values, mean))
    sheets, names = [], []
    for idx, ((pos, sid), group) in enumerate(groups.items(), 1):
        s = records['standards'][sid]
        title = s['role'] + ' · 同岗位人选对比'
        context = data['report_as_of'] + '　｜　任职标准 v' + str(s['version']) + '　｜　' + pos
        if len(group) == 1:
            context += '　｜　本轮只有一位人选'
        headers = [
            '人选 / 现岗',
            '本轮用人建议',
            '综合评价',
            '待补经历',
            '任用风险',
            '培养任务',
            '负责人',
            '何时复看',
            '本人意愿',
            '确认状态',
            '个人报告文件',
            *s['report_dimensions'],
        ]
        scores_name = f'能力评分 {idx}'
        rows = [r for r, _, _ in group]
        has_scores = any(vals is not None for _, vals, _ in group)
        if has_scores and s['scoring'].get('aggregate') == 'mean':
            headers.insert(2, '综合评分（同量表）')
            rn = 4 + len(s['report_dimensions'])
            for cn, (row, _, mean) in enumerate(group, 2):
                row.insert(
                    2, Formula(f"'{scores_name}'!{col(cn)}{rn}", mean) if mean is not None else '材料不足'
                )
        sheets.append((title, context, headers, rows))
        names.append(f'岗位对比 {idx}')
        if has_scores:
            score_rows = []
            for cn, (row, vals, mean) in enumerate(group, 2):
                score_row = [
                    row[0],
                    *(vals if vals is not None else ['未形成同量表评分'] * len(s['report_dimensions'])),
                ]
                if s['scoring'].get('aggregate') == 'mean':
                    letter = col(cn)
                    score_row.append(
                        Formula(
                            f'ROUND(AVERAGE({letter}4:{letter}{3 + len(s["report_dimensions"])}),1)', mean
                        )
                        if mean is not None
                        else '材料不足'
                    )
                score_rows.append(score_row)
            labels = ['能力项', *s['report_dimensions']]
            if s['scoring'].get('aggregate') == 'mean':
                labels.append('综合评分')
            sheets.append(
                (s['role'] + ' · 能力评分', s['scoring']['scale'] + '　｜　' + context, labels, score_rows)
            )
            names.append(scores_name)
    yield 'comparison.xlsx', workbook(sheets, names)
