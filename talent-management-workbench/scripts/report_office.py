"""Write editable Office documents using the Python standard library and a blank theme."""
import io
import json
from dataclasses import dataclass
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
            archive.writestr(path, content if isinstance(content, bytes) else XML + content)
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


def presentation(slides, charts):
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
    ids = []
    for n, slide in enumerate(slides, 1):
        path = f'ppt/slides/slide{n}.xml'
        parts[path] = slide
        rels = [('rIdLayout', 'slideLayout', '../slideLayouts/slideLayout1.xml')]
        if n in charts:
            chart, book = charts[n]
            rels.append(('rIdChart', 'chart', f'../charts/chart{n}.xml'))
            chart_path = f'ppt/charts/chart{n}.xml'
            book_path = f'ppt/embeddings/scores{n}.xlsx'
            parts[chart_path] = chart
            parts[book_path] = book
            parts[f'ppt/charts/_rels/chart{n}.xml.rels'] = relationships([
                ('rIdBook', 'package', f'../embeddings/scores{n}.xlsx')])
            types[chart_path] = 'application/vnd.openxmlformats-officedocument.drawingml.chart+xml'
            types[book_path] = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        parts[f'ppt/slides/_rels/slide{n}.xml.rels'] = relationships(rels)
        types[path] = PPT + 'slide+xml'
        ids.append(f'<p:sldId id="{255+n}" r:id="rId{n}"/>')
        links.append((f'rId{n}', 'slide', f'slides/slide{n}.xml'))
    parts['ppt/presentation.xml'] = (f'<p:presentation xmlns:p="{P}" xmlns:r="{OFFICE}"><p:sldMasterIdLst>'
        '<p:sldMasterId id="2147483648" r:id="rIdMaster"/></p:sldMasterIdLst><p:sldIdLst>' + ''.join(ids) +
        '</p:sldIdLst><p:sldSz cx="6858000" cy="9906000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    parts['ppt/_rels/presentation.xml.rels'] = relationships(links)
    return package(parts, types, 'ppt/presentation.xml')


def col(n):
    result = ''
    while n:
        n, r = divmod(n-1, 26)
        result = chr(65+r) + result
    return result


@dataclass(frozen=True)
class Formula:
    expression: str
    value: float


def workbook(sheets, sheet_names=None):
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
                addr = f'{col(cn)}{rn}'
                if isinstance(item, Formula):
                    cells.append(f'<c r="{addr}" s="{style}"><f>{xmltext(item.expression)}</f><v>{item.value}</v></c>')
                elif isinstance(item, (float, int)):
                    cells.append(f'<c r="{addr}" s="{style}"><v>{item}</v></c>')
                else:
                    cells.append(f'<c r="{addr}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{xmltext(item)}</t></is></c>')
            height = 39 if rn == 1 else 31 if rn <= 3 else max(33, 20 * max(len(wrap(str(t.value if isinstance(t, Formula) else t), 43)) for t in items))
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
        sheet_name = sheet_names[idx-1] if sheet_names else f'岗位对比 {idx}'
        names.append(f'<sheet name={quoteattr(sheet_name)} sheetId="{idx}" r:id="rId{idx}"/>')
    parts['xl/workbook.xml'] = f'<workbook xmlns="{X}" xmlns:r="{OFFICE}"><sheets>' + ''.join(names) + '</sheets></workbook>'
    parts['xl/_rels/workbook.xml.rels'] = relationships(links)
    types['xl/workbook.xml'] = XLS + 'sheet.main+xml'
    return package(parts, types, 'xl/workbook.xml')
