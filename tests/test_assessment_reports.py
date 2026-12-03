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
from report_office import pages_for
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
        groups = list(pages_for([('说明', original)]))
        self.assertGreater(len(groups), 2)
        self.assertEqual(original, ''.join(line for group in groups for _,lines,_ in group for line in lines))
        self.assertTrue(all(sum(h for _,_,h in group) <= 434 for group in groups))
