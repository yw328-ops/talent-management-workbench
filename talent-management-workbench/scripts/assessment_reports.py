"""Build the meeting comparison and personal assessments from the same reviewed records."""
from collections import defaultdict
from math import ceil

from report_office import presentation, workbook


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


def compile_reports(data):
    tables = {name: {v['id']: v for v in data[name]} for name in
              ('judgments', 'standards', 'evidence', 'plans', 'sources', 'positions')}
    evidence = tables['evidence']
    groups = defaultdict(list)
    for number, person in enumerate(data['people'], 1):
        pid = person['id']
        profile = data['assessments'][pid]
        judgment = tables['judgments'][profile['judgment_id']]
        standard = tables['standards'][judgment['standard_id']]
        plan = tables['plans'][profile['plan_id']]
        identity = person['display_name'] + ' · ' + person['current_role']
        status = '评估意见已由负责人确认' if judgment['human_confirmed'] else '评估建议，供负责人审议'
        scenario = '虚构演练' if data['mode'] == 'fictional' else '内部盘点'
        context = scenario + '   /   ' + data['report_as_of'] + '   /   ' + status
        pages = [('个人评估报告', identity, [
            ('目标岗位', standard['role'] + '　｜　' + standard['strategy']),
            ('综合评价', profile['summary']), ('本轮用人建议', profile['recommendation'])])]
        facts = [('岗位要承担什么', standard['behavior'] + '。岗位经历要求：' + standard['experience'])]
        for eid in judgment['evidence_ids']:
            item = evidence[eid]
            facts.append((tables['sources'][item['source_id']]['title'] + '〔' + eid + '〕', item['observation']))
        pages.append(('岗位要求与本人经历', '哪些工作由本人完成，哪些由别人签字', facts))
        notes = profile['dimensions']
        middle = ceil(len(notes) / 2)
        for group in [notes[:middle], notes[middle:]]:
            if not group:
                continue
            rows = []
            for n in group:
                ids = '、'.join(n['evidence_ids'])
                detail = n['assessment'] + ('〔' + ids + '〕' if ids else '　' + n['gap'])
                score = rating(n, evidence)
                if score:
                    detail += '　' + score
                rows.extend([(n['name'], detail), ('下一次看什么', n['check'])])
            pages.append(('岗位能力逐项评价', ' / '.join(n['name'] for n in group), rows))
        pages.append(('任用条件与发展方向', '现在能承担什么，往前一步需要什么条件', [
            ('接任准备', judgment['readiness'] + '。' + judgment['reason']), ('本人意愿', person['willingness']),
            ('发展方向', profile['potential']),
            ('现在任用的风险', profile['risk']), ('如何降低风险', profile['mitigation']),
            ('任用由谁决定', data['business_case']['business_owner'] + '负责确认任用与授权。' + status + '。')]))
        pages.append(('下一步培养计划', plan['goal'], [
            ('工作任务', plan['task']), ('执行与支持', plan['owner'] + '。' + plan['support']),
            ('授权范围', plan['authority']), ('何时检查', plan['due']),
            ('交付与验收', plan['deliverable'] + '。' + plan['criteria'])]))
        reviews = [v for v in data['reviews'] if v.get('status') == 'observed'
                   and (v.get('next_plan_id') == plan['id'] or
                        (v['plan_id'] == plan['id'] and not v.get('next_plan_id')))]
        updates = []
        if reviews:
            for review in reviews:
                old = tables['plans'][review['plan_id']]
                updates.append(('原先的任务', old['goal'] + '。' + old['task']))
                for eid in review['evidence_ids']:
                    updates.append(('新材料〔' + eid + '〕', evidence[eid]['observation']))
                updates.append(('这次调整的理由', review['diagnosis'] + '。' + review['reason']))
        else:
            pending = [v for v in data['reviews'] if v['plan_id'] == plan['id'] and v['status'] == 'pending_evidence']
            pending_ids = list(dict.fromkeys(i for v in pending for i in v['evidence_ids']))
            for eid in pending_ids:
                updates.append(('新材料〔' + eid + '〕', evidence[eid]['observation']))
            updates.append(('本轮进展', '尚未收到这项任务的执行结果。现阶段可依据已有经历讨论安排。'))
        updates.extend([('接下来怎么安排', plan['next_action']), ('复看时间', plan['due'])])
        pages.append(('收到反馈后如何调整', data['report_as_of'] + '的复看记录', updates))
        yield report_path(number, person['display_name']), presentation(pages, identity, context)
        row = [identity, profile['recommendation'], profile['summary']]
        for n in notes:
            pieces = [n['assessment'], rating(n, evidence)]
            if n['evidence_ids']:
                pieces.append('〔' + '、'.join(n['evidence_ids']) + '〕')
            row.append(' '.join(filter(None, pieces)))
        row.extend([person['willingness'], profile['risk'], plan['task'], plan['owner'], plan['due'], status,
                    report_path(number, person['display_name'])])
        key = (judgment['position_id'], standard['id'])
        groups[key].append(row)
    sheets = []
    for (position_id, sid), rows in groups.items():
        s = tables['standards'][sid]
        headers = ['人选 / 现岗', '本轮用人建议', '综合评价', *s['report_dimensions'], '本人意愿',
                   '任用风险', '下一步任务', '负责人', '何时复看', '确认状态', '个人报告文件']
        title = s['role'] + ' · 同岗位人选对比'
        subtitle = data['report_as_of'] + '　｜　岗位 ' + position_id + '　｜　任职要求 v' + str(s['version'])
        if len(rows) == 1:
            subtitle += '　｜　本轮只有一位人选'
        sheets.append((title, subtitle, headers, rows))
    yield 'comparison.xlsx', workbook(sheets)
