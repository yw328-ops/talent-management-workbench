from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1] / 'talent-management-workbench'
sys.path.insert(0, str(ROOT / 'scripts'))
from assessment_reports import compile_reports, report_path
from export_run import export
from consulting_layout import table_chunks
from validate_run import validate

RUN = ROOT / 'examples/service-region/outputs'


class Reports(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((RUN / 'run.json').read_text(encoding='utf-8'))

    def test_complete_normal_export(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / 'test.zip'
            export(RUN, dest)
            with ZipFile(dest) as archive:
                manifest = json.loads(archive.read('manifest.sha256.json'))
                self.assertIn('comparison.xlsx', manifest)
                for n, person in enumerate(self.data['people'], 1):
                    path = report_path(n, person['display_name'])
                    self.assertIn(path, manifest)
                    with ZipFile(BytesIO(archive.read(path))) as report:
                        slide = ET.fromstring(report.read('ppt/slides/slide1.xml'))
                        text = ''.join(slide.itertext())
                        self.assertIn(person['display_name'], text)
                        self.assertIn(self.data['assessments'][person['id']]['recommendation'], text.replace('\n',''))
                with ZipFile(BytesIO(archive.read('comparison.xlsx'))) as comparison:
                    text = ''.join(ET.fromstring(comparison.read('xl/worksheets/sheet1.xml')).itertext())
                    for p in self.data['assessments'].values():
                        self.assertIn(p['recommendation'], text)
            saved = dest.read_bytes()
            with self.assertRaises(ValueError):
                export(RUN, dest)
            self.assertEqual(saved, dest.read_bytes())

    def test_cross_person_or_stale_inputs_rejected(self):
        profile = self.data['assessments']['B']
        for key, wrong in [('plan_id','P1'), ('judgment_id','JB')]:
            with patch.dict(profile,{key:wrong}):
                self.assertTrue(validate(self.data))
        with patch.dict(profile['dimensions'][0], {'evidence_ids':['AS2']}):
            self.assertTrue(validate(self.data))

    def test_missing_person_dimension_and_measure(self):
        profile = self.data['assessments']['B']
        with patch.dict(self.data, {'assessments':{'B':profile}}):
            self.assertTrue(validate(self.data))
        with patch.dict(profile, {'dimensions':profile['dimensions'][:1]}):
            self.assertTrue(validate(self.data))
        note = profile['dimensions'][0]
        with patch.dict(note, {'rating_evidence_id':'B5'}):
            self.assertTrue(validate(self.data))
            item = next(e for e in self.data['evidence'] if e['id']=='B5')
            with patch.dict(item, {'measure':{'dimension':note['name'],'value':'4','scale':'5分制'}}):
                self.assertFalse(validate(self.data))
                self.assertIn('记录评分 4', self.sheet_text())

    def sheet_text(self):
        payload = dict(compile_reports(self.data))['comparison.xlsx']
        with ZipFile(BytesIO(payload)) as z:
            return ''.join(ET.fromstring(z.read('xl/worksheets/sheet1.xml')).itertext())

    def test_separate_positions_and_single_person(self):
        self.data['positions'].append(dict(self.data['positions'][0], id='R2'))
        next(j for j in self.data['judgments'] if j['id']=='JC')['position_id']='R2'
        with ZipFile(BytesIO(dict(compile_reports(self.data))['comparison.xlsx'])) as z:
            text = ''.join(ET.fromstring(z.read('xl/worksheets/sheet2.xml')).itertext())
            self.assertIn('本轮只有一位人选',text)
            self.assertIn('陈川',text)
            self.assertNotIn('林岚',text)

    def test_no_partial_package_on_render_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / 'test.zip'
            with patch('assessment_reports.compile_reports', side_effect=ValueError('render')), self.assertRaises(ValueError):
                export(RUN, dest)
            self.assertFalse(list(Path(temp).iterdir()))

    def test_long_content_continues_without_cutting_text(self):
        original = '长段材料' * 1000
        groups = list(table_chunks([154, 462], ['项目', '内容'], [('说明', original)]))
        self.assertGreater(len(groups), 2)
        self.assertEqual(
            original, ''.join(line for group in groups for cells, _ in group[1:] for line in cells[1])
        )
        self.assertTrue(all(sum(h for _, h in group) <= 730 for group in groups))

    def test_consulting_default_and_optional_scores(self):
        from assessment_reports import score_values

        std = self.data['standards'][0]
        dims = std['report_dimensions']
        rule = dict(scale='5分制', min=1, max=5, aggregate='mean', source_id=std['source_ids'][0])
        std['scoring'] = rule
        pid = self.data['people'][0]['id']
        profile = self.data['assessments'][pid]
        j = next(r for r in self.data['judgments'] if r['id'] == profile['judgment_id'])
        seed = next(r for r in self.data['evidence'] if r['id'] == j['evidence_ids'][0])
        for i, n in enumerate(profile['dimensions']):
            eid = 'SCORE' + str(i)
            self.data['evidence'].append(
                dict(seed, id=eid, measure=dict(dimension=n['name'], value='4', scale='5分制'))
            )
            n['evidence_ids'].append(eid)
            j['evidence_ids'].append(eid)
            n['rating_evidence_id'] = eid
        self.assertFalse(validate(self.data))
        files = dict(compile_reports(self.data))
        for idx, p in enumerate(self.data['people'], 1):
            with ZipFile(BytesIO(files[report_path(idx, p['display_name'])])) as z:
                size = ET.fromstring(z.read('ppt/presentation.xml')).find('{*}sldSz')
                self.assertLess(int(size.get('cx')), int(size.get('cy')))
                self.assertEqual(any(n.endswith('.xlsx') for n in z.namelist()), idx == 1)
                slides = [
                    ET.fromstring(z.read(n))
                    for n in z.namelist()
                    if n.startswith('ppt/slides/slide') and n.endswith('.xml')
                ]
                self.assertTrue(any(s.find('.//{*}tbl') is not None for s in slides))
                self.assertNotIn('虚构演练', ''.join(''.join(s.itertext()) for s in slides))
        with ZipFile(BytesIO(files['comparison.xlsx'])) as z:
            score_sheet = ET.fromstring(z.read('xl/worksheets/sheet2.xml'))
            self.assertIn('ROUND(AVERAGE(B4:', ''.join(score_sheet.itertext()))
        es = {e['id']: e for e in self.data['evidence']}
        for bad in ('超出', 'NaN', '6'):
            with patch.dict(es['SCORE0']['measure'], {'value': bad}):
                self.assertEqual((None, None), score_values(profile['dimensions'], es, rule))
        with patch.dict(es['SCORE0']['measure'], {'scale': '另一量表'}):
            self.assertEqual((None, None), score_values(profile['dimensions'], es, rule))
        self.assertEqual(
            ([4.0] * len(dims), None), score_values(profile['dimensions'], es, dict(rule, aggregate=None))
        )

    def test_portrait_may_not_borrow_grid_or_experience(self):
        a = self.data['assessments']['A']
        b = self.data['assessments']['B']
        other = b['dimensions'][0]['evidence_ids'][0]
        for field, v in [('grid_evidence_id', other), ('experience_evidence_ids', [other])]:
            with patch.dict(a, {field: v}):
                self.assertTrue(validate(self.data))
