"""Portrait assessment pages. All content is native PowerPoint text, tables or charts."""

from math import ceil
from report_office import A, OFFICE, P, presentation, shape, workbook, wrap, xmltext

RED, INK, GRAY, PALE = 'AF2736', '292D30', '60666B', 'F3F2F1'
CHART = 'http://schemas.openxmlformats.org/drawingml/2006/chart'


def lines(text, width, size):
    return wrap(str(text), max(2, int(width / (size * 0.76))))


def xform(x, y, width, height):
    return (
        f'<p:xfrm><a:off x="{round(x * 9525)}" y="{round(y * 9525)}"/>'
        f'<a:ext cx="{round(width * 9525)}" cy="{round(height * 9525)}"/></p:xfrm>'
    )


def frame(idx, transform, uri, contents):
    return (
        f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{idx}" name="Figure {idx}"/>'
        '<p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr>'
        + transform
        + f'<a:graphic><a:graphicData uri="{uri}">{contents}</a:graphicData></a:graphic></p:graphicFrame>'
    )


def table_xml(idx, y, widths, rows, size):
    body = []
    for ri, (cells, height) in enumerate(rows):
        xml = []
        for ci, cell in enumerate(cells):
            bg = RED if ri == 0 else 'F3EFEE' if ci == 0 else 'FFFFFF'
            fg = 'FFFFFF' if ri == 0 else INK
            ps = ''.join(
                f'<a:p><a:r><a:rPr lang="zh-CN" sz="{size * 100}" b="{int(ri == 0 or ci == 0)}">'
                f'<a:solidFill><a:srgbClr val="{fg}"/></a:solidFill><a:latin typeface="Microsoft YaHei"/>'
                f'<a:ea typeface="Microsoft YaHei"/></a:rPr><a:t>{xmltext(s)}</a:t></a:r></a:p>'
                for s in cell
            )
            borders = ''.join(
                f'<a:ln{k} w="7000"><a:solidFill><a:srgbClr val="D7CACC"/></a:solidFill></a:ln{k}>'
                for k in ('L', 'R', 'T', 'B')
            )
            xml.append(
                '<a:tc><a:txBody><a:bodyPr wrap="none"/><a:lstStyle/>' + ps + '</a:txBody>'
                '<a:tcPr marL="80000" marR="65000" marT="35000" marB="35000" anchor="ctr">'
                + borders
                + f'<a:solidFill><a:srgbClr val="{bg}"/></a:solidFill></a:tcPr></a:tc>'
            )
        body.append(f'<a:tr h="{round(height * 9525)}">' + ''.join(xml) + '</a:tr>')
    grid = ''.join(f'<a:gridCol w="{round(w * 9525)}"/>' for w in widths)
    table = '<a:tbl><a:tblPr/><a:tblGrid>' + grid + '</a:tblGrid>' + ''.join(body) + '</a:tbl>'
    return frame(
        idx, xform(52, y, sum(widths), sum(h for _, h in rows)), A.rsplit('/', 1)[0] + '/table', table
    )


def table_chunks(widths, headers, rows, capacity=730, size=12):
    """Keep rows together if they fit. Split very long individual rows without dropping text."""

    def cell_lines(row):
        return [lines(v, w - 19, size) for v, w in zip(row, widths)]

    line_height = ceil(size * 1.85)
    header = cell_lines(headers)
    head_h = max(43, 15 + line_height * max(map(len, header)))
    max_lines = max(1, (capacity - head_h - 18) // line_height)
    chunk, used = [(header, head_h)], head_h
    for row in rows:
        cells = cell_lines(row)
        for offset in range(0, max(map(len, cells)), max_lines):
            part = [v[offset : offset + max_lines] or [''] for v in cells]
            height = max(66, 18 + line_height * max(map(len, part)))
            if len(chunk) > 1 and used + height > capacity:
                yield chunk
                chunk, used = [(header, head_h)], head_h
            chunk.append((part, height))
            used += height
    if len(chunk) > 1:
        yield chunk


def chart_files(name, labels, values, rule):
    def cache(kind, source, values):
        pts = ''.join(f'<c:pt idx="{i}"><c:v>{xmltext(v)}</c:v></c:pt>' for i, v in enumerate(values))
        fmt = '<c:formatCode>0.0</c:formatCode>' if kind == 'num' else ''
        return (
            f'<c:{kind}Ref><c:f>{source}</c:f><c:{kind}Cache>{fmt}<c:ptCount val="{len(values)}"/>'
            f'{pts}</c:{kind}Cache></c:{kind}Ref>'
        )

    last = 3 + len(values)
    cats = cache('str', "'能力评分'!$A$4:$A$" + str(last), labels)
    vals = cache('num', "'能力评分'!$B$4:$B$" + str(last), values)
    series = (
        f'<c:ser><c:idx val="0"/><c:order val="0"/><c:tx><c:v>{xmltext(name)}</c:v></c:tx>'
        '<c:spPr><a:solidFill><a:srgbClr val="487DA3"/></a:solidFill></c:spPr>'
        f'<c:cat>{cats}</c:cat><c:val>{vals}</c:val></c:ser>'
    )
    chart = (
        f'<c:chartSpace xmlns:c="{CHART}" xmlns:a="{A}" xmlns:r="{OFFICE}"><c:lang val="zh-CN"/><c:chart>'
        '<c:plotArea><c:layout/><c:barChart><c:barDir val="col"/><c:grouping val="clustered"/>'
        + series
        + '<c:dLbls><c:dLblPos val="outEnd"/><c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbls><c:axId val="1"/><c:axId val="2"/>'
        '</c:barChart><c:catAx><c:axId val="1"/><c:scaling><c:orientation val="minMax"/></c:scaling>'
        '<c:delete val="0"/><c:axPos val="b"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:crossAx val="2"/></c:catAx>'
        '<c:valAx><c:axId val="2"/><c:scaling><c:orientation val="minMax"/>'
        f'<c:max val="{rule["max"]}"/><c:min val="{min(0, rule["min"])}"/></c:scaling><c:delete val="0"/><c:axPos val="l"/>'
        '<c:majorGridlines><c:spPr><a:ln w="9525"><a:solidFill><a:srgbClr val="D9DEE1"/></a:solidFill></a:ln></c:spPr></c:majorGridlines><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:crossAx val="1"/><c:crossBetween val="between"/></c:valAx></c:plotArea><c:plotVisOnly val="1"/></c:chart>'
        '<c:externalData r:id="rIdBook"><c:autoUpdate val="0"/></c:externalData></c:chartSpace>'
    )
    book = workbook([('岗位能力评分', rule['scale'], ['能力项', *labels], [[name, *values]])], ['能力评分'])
    return chart, book


class Report:
    def __init__(self, person, role, as_of):
        self.name = person
        self.role = role
        self.as_of = as_of
        self.pages = []
        self.charts = {}

    def box(self, x, y, w, h, txt='', size=13, color=INK, bold=False, bg=None):
        parts = self.pages[-1]
        parts.append(shape(len(parts) + 2, x, y, w, h, lines(txt, w, size), size, color, bold, bg))

    def page(self, title=None):
        self.pages.append([])
        if title:
            self.box(40, 22, 225, 29, '个人评估报告', 11, INK, True)
            self.box(272, 22, 408, 29, self.name + '  /  ' + self.role, 11, GRAY)
            self.box(40, 58, 640, 1, bg=RED)
            self.box(52, 94, 617, 80, title, 21, RED, True)
        self.box(40, 978, 640, 1, bg='C0BCBC')
        self.box(40, 991, 535, 38, '内部使用   ·   ' + self.as_of, 10, GRAY)
        self.box(627, 991, 53, 30, str(len(self.pages)), 10, GRAY)

    def cover(self, current, recommendation):
        self.page()
        self.box(52, 75, 617, 65, self.role + '   /   人才盘点', 15, INK, True)
        self.box(52, 141, 616, 1, bg=RED)
        self.box(49, 266, 625, 110, '个人评估报告', 40, RED, True)
        self.box(52, 421, 616, 95, self.name, 32, INK, True)
        self.box(54, 547, 615, 90, '现任职务　' + current, 17)
        self.box(54, 648, 615, 80, '目标岗位　' + self.role, 17)
        # The complete recommendation is also on the assessment page.
        if len(lines(recommendation, 610, 15)) <= 5:
            self.box(54, 790, 610, 145, recommendation, 15, GRAY)

    def table(self, title, headers, widths, rows, intro='', start=209):
        for number, chunk in enumerate(table_chunks(widths, headers, rows, capacity=951 - start)):
            self.page(title + ('（续）' if number else ''))
            if intro:
                self.box(52, 158, 618, 52, intro, 12, GRAY)
            self.pages[-1].append(table_xml(len(self.pages[-1]) + 2, start, widths, chunk, 12))

    def panel(self, x, y, w, h, heading, content):
        self.box(x, y, w, 36, heading, 15, INK, True)
        self.box(x, y + 37, w, h - 37, bg=PALE)
        self.box(x, y + 37, w, 1, bg='AAA6A5')
        self.box(x + 12, y + 50, w - 24, h - 55, content, 13)
        self.box(x, y + h, w, 1, bg='AAA6A5')

    def summary(self, p, j, plan, grid):
        title = '综合评价及发展建议'
        sections = [
            ('综合评价', p['summary']),
            ('优势项' if p.get('strengths') else '目前的发展方向', p.get('strengths', p['potential'])),
            ('待发展项', p.get('development_needs', plan['gap'])),
            ('发展建议', p['potential'] if p.get('strengths') else plan['task']),
            (
                '岗位准备度',
                p['recommendation']
                if j['readiness'] in p['recommendation']
                else j['readiness'] + '。' + p['recommendation'],
            ),
        ]
        positions = [
            (52, 165, 616, 200),
            (52, 397, 299, 226),
            (369, 397, 299, 226),
            (52, 659, 299, 273),
            (369, 659, 299, 273),
        ]
        if any(len(lines(v, w - 24, 13)) * 23 > h - 53 for (_, v), (_, _, w, h) in zip(sections, positions)):
            items = sections + (
                [('盘点定位', grid['performance'] + '绩效 · ' + grid['potential'] + '潜力')] if grid else []
            )
            self.table(title, ['评估项目', '对目标岗位的评价'], [154, 462], items)
            return
        self.page(title)
        for (head, val), (x, y, w, h) in zip(sections, positions):
            self.panel(x, y, w, h, head, val)
        if grid:
            x, y = 382, 831
            if len(lines(sections[-1][1], 275, 13)) * 23 > 105:
                self.table(
                    '盘点定位',
                    ['项目', '本轮记录'],
                    [155, 461],
                    [('绩效', grid['performance']), ('潜力', grid['potential'])],
                )
                return
            for row, perf in enumerate(('高', '中', '低')):
                for col, pot in enumerate(('低', '中', '高')):
                    active = grid['performance'] == perf and grid['potential'] == pot
                    self.box(x + col * 23, y + row * 23, 22, 22, bg=RED if active else 'D9D8D7')
            self.box(
                x + 85,
                y + 3,
                177,
                83,
                grid['performance'] + '绩效 · ' + grid['potential'] + '潜力',
                12,
                RED,
                True,
            )

    def plan(self, risks, milestones):
        title = '任用建议与个人发展计划'
        info = dict(risks)
        widths, headers = [99, 112, 201, 204], ['时间', '参与人', '具体任务', '验收与复看']
        if max(len(lines(info[k], 275, 13)) for k in ('任用风险', '主管支持')) > 6:
            self.table(title, ['事项', '本轮安排'], [155, 461], risks)
            self.table('发展任务与复评节点', headers, widths, milestones)
            return
        self.page(title)
        self.panel(52, 166, 299, 201, '任用风险', info['任用风险'])
        self.panel(369, 166, 299, 201, '主管可以怎样支持', info['主管支持'])
        # Explicit mandate and willingness stay visible even if a timeline spans pages.
        details = info['实际及拟议权限']
        if len(lines(details, 616, 12)) > 4:
            self.table('任用与授权条件', ['事项', '本轮安排'], [155, 461], risks)
            self.table('发展任务与复评节点', headers, widths, milestones)
            return
        self.box(52, 380, 616, 29, '授权与责任', 15, INK, True)
        self.box(52, 418, 616, 92, details, 12)
        for i, chunk in enumerate(table_chunks(widths, headers, milestones, capacity=460)):
            if i:
                self.page(title + '（续）')
            self.pages[-1].append(
                table_xml(len(self.pages[-1]) + 2, 494 if not i else 205, widths, chunk, 12)
            )

    def score_chart(self, labels, values, rule, overall, motive):
        for offset in range(0, len(labels), 9):
            ls, vs = labels[offset : offset + 9], values[offset : offset + 9]
            self.page('能力测评整体表现' + ('（续）' if offset else ''))
            self.box(52, 159, 615, 65, rule['scale'] + '　｜　岗位能力逐项评分', 13, GRAY)
            graphic = f'<c:chart xmlns:c="{CHART}" xmlns:r="{OFFICE}" r:id="rIdChart"/>'
            self.pages[-1].append(frame(len(self.pages[-1]) + 2, xform(44, 245, 630, 380), CHART, graphic))
            self.charts[len(self.pages)] = chart_files(self.name, ls, vs, rule)
            if overall is not None:
                self.panel(
                    52,
                    658,
                    616,
                    116,
                    '综合评分　' + str(overall),
                    '按本岗位约定，取全部 ' + str(len(labels)) + ' 项评分的算术平均值，保留一位小数。',
                )
            if len(lines(motive, 592, 13)) <= 4:
                self.panel(52, 796, 616, 145, '工作倾向与发展意愿', motive)
            elif offset == 0:
                self.table('工作倾向与发展意愿', ['项目', '本轮记录'], [145, 471], [('本人情况', motive)])

    def export(self):
        slides = []
        for parts in self.pages:
            slides.append(
                f'<p:sld xmlns:p="{P}" xmlns:a="{A}" showMasterSp="0"><p:cSld>'
                '<p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
                '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
                '<p:grpSpPr/>' + ''.join(parts) + '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/>'
                '</p:clrMapOvr></p:sld>'
            )
        return presentation(slides, self.charts)
