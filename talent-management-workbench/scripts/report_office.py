"""Write editable Office documents using the Python standard library and a blank theme."""
import io
import json
from math import ceil
from pathlib import Path
import unicodedata
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

OFFICE = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PACKAGE = 'http://schemas.openxmlformats.org/package/2006'
P = 'http://schemas.openxmlformats.org/presentationml/2006/main'
A = 'http://schemas.openxmlformats.org/drawingml/2006/main'
X = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
PPT = 'application/vnd.openxmlformats-officedocument.presentationml.'
XLS = 'application/vnd.openxmlformats-officedocument.spreadsheetml.'
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'


def xmltext(value):
    return escape(''.join(c for c in str(value) if c in '\t\n\r' or ord(c) >= 32))


def relationships(links):
    body = ''.join(f'<Relationship Id="{key}" Type="{OFFICE}/{kind}" Target={quoteattr(target)}/>'
                   for key, kind, target in links)
    return f'<Relationships xmlns="{PACKAGE}/relationships">{body}</Relationships>'


def package(parts, types, main):
    parts['_rels/.rels'] = relationships([('rId1', 'officeDocument', main)])
    overrides = ''.join(f'<Override PartName="/{k}" ContentType="{v}"/>' for k, v in types.items())
    parts['[Content_Types].xml'] = (f'<Types xmlns="{PACKAGE}/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>' + overrides + '</Types>')
    stream = io.BytesIO()
    with ZipFile(stream, 'w', ZIP_DEFLATED) as archive:
        for path, content in parts.items():
            archive.writestr(path, XML + content)
    return stream.getvalue()


def wrap(text, limit):
    """Wrap by visual width so both Chinese characters and Latin text remain readable."""
    lines = []
    for paragraph in text.splitlines() or ['']:
        line, width = '', 0
        for char in paragraph:
            step = 2 if unicodedata.east_asian_width(char) in 'WFA' else 1
            if line and width + step > limit and char not in '。；，、：！？）〕】》.,?!%':
                lines.append(line)
                line, width = '', 0
            line += char
            width += step
        lines.append(line)
    return lines


def shape(index, x, y, w, h, lines, size, color, bold=False, fill=None):
    coords = [round(v * 9525) for v in (x, y, w, h)]
    bg = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else '<a:noFill/>'
    text = []
    for line in lines:
        text.append(f'<a:p><a:pPr><a:lnSpc><a:spcPct val="100000"/></a:lnSpc></a:pPr>'
                    f'<a:r><a:rPr lang="zh-CN" sz="{size*100}" b="{int(bold)}">'
                    f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
                    '<a:latin typeface="Microsoft YaHei"/><a:ea typeface="Microsoft YaHei"/>'
                    f'</a:rPr><a:t>{xmltext(line)}</a:t></a:r></a:p>')
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{index}" name="Text {index}"/><p:cNvSpPr txBox="1"/>'
            f'<p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{coords[0]}" y="{coords[1]}"/>'
            f'<a:ext cx="{coords[2]}" cy="{coords[3]}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/>'
            f'</a:prstGeom>{bg}<a:ln><a:noFill/></a:ln></p:spPr><p:txBody>'
            '<a:bodyPr wrap="none" lIns="0" rIns="0" tIns="0" bIns="0"><a:noAutofit/></a:bodyPr>'
            '<a:lstStyle/>' + ''.join(text) + '</p:txBody></p:sp>')


def pages_for(rows):
    group, used = [], 0
    for label, value in rows:
        values = wrap(value, 80)
        labels = wrap(label, 18)
        while values or labels:
            ls, labels = labels[:11], labels[11:]
            vs, values = values[:11], values[11:]
            height = max(59, 27 * max(len(ls), len(vs)) + 18)
            if group and used + height > 434:
                yield group
                group, used = [], 0
            group.append((ls, vs, height))
            used += height
    if group:
        yield group


def slide_xml(title, subtitle, group, identity, context, number, total):
    parts = []
    def box(*args, **kwargs):
        parts.append(shape(len(parts) + 2, *args, **kwargs))
    box(0, 0, 1280, 8, [''], 1, '125D5A', fill='125D5A')
    box(64, 32, 1160, 29, [context], 13, '23726B', True)
    box(61, 73, 1160, 65, [title], 34, '163A3B', True)
    sub = wrap(subtitle, 100)
    box(64, 150, 1160, 68, sub, 16, '4A6668')
    y = 213
    for label, value, height in group:
        box(64, y, 1152, 1, [''], 1, 'D1DEDA', fill='D1DEDA')
        box(65, y + 11, 232, height - 13, label, 15, '176A64', True)
        box(305, y + 10, 903, height - 11, value, 16, '203A3B')
        y += height
    box(64, 665, 1152, 1, [''], 1, 'B6C9C5', fill='B6C9C5')
    box(64, 675, 1000, 28, [identity + '　｜　AI 人才管理工作台'], 12, '456865')
    box(1129, 675, 90, 28, [f'{number:02d} / {total:02d}'], 12, '456865', True)
    return (f'<p:sld xmlns:p="{P}" xmlns:a="{A}" showMasterSp="0"><p:cSld>'
            '<p:bg><p:bgPr><a:solidFill><a:srgbClr val="F8FAF7"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
            '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/>'
            '</p:nvGrpSpPr><p:grpSpPr/>' + ''.join(parts) + '</p:spTree></p:cSld>'
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')


def presentation(sections, identity, context):
    template = json.loads((Path(__file__).resolve().parents[1] / 'assets/templates/report-template.json')
                          .read_text(encoding='utf-8'))
    parts = {'ppt/theme/theme1.xml': template['theme'], 'ppt/slideMasters/slideMaster1.xml': template['master'],
             'ppt/slideLayouts/slideLayout1.xml': template['layout']}
    types = {'ppt/theme/theme1.xml': 'application/vnd.openxmlformats-officedocument.theme+xml',
             'ppt/slideMasters/slideMaster1.xml': PPT + 'slideMaster+xml',
             'ppt/slideLayouts/slideLayout1.xml': PPT + 'slideLayout+xml',
             'ppt/presentation.xml': PPT + 'presentation.main+xml'}
    parts['ppt/slideMasters/_rels/slideMaster1.xml.rels'] = relationships([
        ('rIdLayout', 'slideLayout', '../slideLayouts/slideLayout1.xml'), ('rIdTheme', 'theme', '../theme/theme1.xml')])
    parts['ppt/slideLayouts/_rels/slideLayout1.xml.rels'] = relationships([
        ('rIdMaster', 'slideMaster', '../slideMasters/slideMaster1.xml')])
    links = [('rIdMaster', 'slideMaster', 'slideMasters/slideMaster1.xml')]
    slides = [(title if i == 0 else title + '（续）', sub, rows) for title, sub, all_rows in sections
              for i, rows in enumerate(pages_for(all_rows))]
    ids = []
    for n, (title, subtitle, rows) in enumerate(slides, 1):
        path = f'ppt/slides/slide{n}.xml'
        parts[path] = slide_xml(title, subtitle, rows, identity, context, n, len(slides))
        parts[f'ppt/slides/_rels/slide{n}.xml.rels'] = relationships([('rIdLayout', 'slideLayout', '../slideLayouts/slideLayout1.xml')])
        types[path] = PPT + 'slide+xml'
        ids.append(f'<p:sldId id="{255+n}" r:id="rId{n}"/>')
        links.append((f'rId{n}', 'slide', f'slides/slide{n}.xml'))
    parts['ppt/presentation.xml'] = (f'<p:presentation xmlns:p="{P}" xmlns:r="{OFFICE}"><p:sldMasterIdLst>'
        '<p:sldMasterId id="2147483648" r:id="rIdMaster"/></p:sldMasterIdLst><p:sldIdLst>' + ''.join(ids) +
        '</p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    parts['ppt/_rels/presentation.xml.rels'] = relationships(links)
    return package(parts, types, 'ppt/presentation.xml')


def col(n):
    result = ''
    while n:
        n, r = divmod(n-1, 26)
        result = chr(65+r) + result
    return result


def workbook(sheets):
    parts, types, links, names = {}, {}, [], []
    styles = ('<fonts count="4">' + ''.join('<font>' + ('<b/>' if bold else '') +
              f'<sz val="{size}"/><color rgb="FF{color}"/><name val="Microsoft YaHei"/></font>'
              for size, color, bold in [(12,'203A3B',False),(17,'FFFFFF',True),(12,'176A64',True),(12,'FFFFFF',True)]) +
              '</fonts><fills count="4"><fill><patternFill patternType="none"/></fill>'
              '<fill><patternFill patternType="gray125"/></fill>' +
              ''.join(f'<fill><patternFill patternType="solid"><fgColor rgb="FF{c}"/><bgColor indexed="64"/></patternFill></fill>'
                      for c in ('195D59','EBF3EF')) + '</fills><borders count="1"><border/></borders>'
              '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
              '<cellXfs count="5">' + ''.join(f'<xf numFmtId="0" fontId="{f}" fillId="{bg}" borderId="0" xfId="0" '
              'applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>'
              for f,bg in [(0,0),(1,2),(2,3),(3,2),(0,3)]) + '</cellXfs>'
              '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>')
    parts['xl/styles.xml'] = f'<styleSheet xmlns="{X}">{styles}</styleSheet>'
    types['xl/styles.xml'] = XLS + 'styles+xml'
    links.append(('rIdStyles', 'styles', 'styles.xml'))
    for idx, (title, subtitle, headers, people) in enumerate(sheets, 1):
        # Transpose so the same requirement appears on the same line for every candidate.
        matrix = [[title], [subtitle]] + [[label] + [p[i] for p in people] for i, label in enumerate(headers)]
        rows = []
        for rn, items in enumerate(matrix, 1):
            cells = []
            for cn, item in enumerate(items, 1):
                style = 1 if rn == 1 else 2 if rn == 2 else 3 if rn == 3 else 2 if cn == 1 else 4 if rn % 2 else 0
                cells.append(f'<c r="{col(cn)}{rn}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{xmltext(item)}</t></is></c>')
            height = 39 if rn == 1 else 31 if rn <= 3 else max(33, 20 * max(len(wrap(t, 43)) for t in items))
            rows.append(f'<row r="{rn}" ht="{min(409,height)}" customHeight="1">' + ''.join(cells) + '</row>')
        end = col(len(people)+1)
        number = len(people)+1
        path = f'xl/worksheets/sheet{idx}.xml'
        parts[path] = (f'<worksheet xmlns="{X}"><sheetViews><sheetView workbookViewId="0"><pane xSplit="1" ySplit="3" '
            'topLeftCell="B4" activePane="bottomRight" state="frozen"/></sheetView></sheetViews>'
            f'<cols><col min="1" max="1" width="21" customWidth="1"/><col min="2" max="{number}" width="49" customWidth="1"/></cols>'
            '<sheetData>' + ''.join(rows) + f'</sheetData><mergeCells count="2"><mergeCell ref="A1:{end}1"/>'
            f'<mergeCell ref="A2:{end}2"/></mergeCells></worksheet>')
        types[path] = XLS + 'worksheet+xml'
        links.append((f'rId{idx}', 'worksheet', f'worksheets/sheet{idx}.xml'))
        names.append(f'<sheet name="岗位对比 {idx}" sheetId="{idx}" r:id="rId{idx}"/>')
    parts['xl/workbook.xml'] = f'<workbook xmlns="{X}" xmlns:r="{OFFICE}"><sheets>' + ''.join(names) + '</sheets></workbook>'
    parts['xl/_rels/workbook.xml.rels'] = relationships(links)
    types['xl/workbook.xml'] = XLS + 'sheet.main+xml'
    return package(parts, types, 'xl/workbook.xml')
