"""Independent checks of the assignment match and published simulation summaries."""
import csv
import json
import statistics
import unittest
import xml.etree.ElementTree as ET
from itertools import product
from pathlib import Path
from unittest.mock import patch

import compare as study


class PairedSimulation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(study.released_rows(study.ROOT))
        cls.trials = study.index(cls.rows)

    def test_all_released_summaries(self):
        reveal = json.loads((study.ROOT / 'panel/reveal.json').read_text())
        self.assertEqual(reveal['outcome_file_sha256'], study.OUTCOMES['panel/all.csv'])
        with (study.ROOT / 'supplement/summary.csv').open(newline='') as stream:
            summaries = list(csv.DictReader(stream))
        self.assertEqual(len(summaries), 14)
        for expected in summaries:
            coupon, arm, mode = (expected[k] for k in ('coupon', 'arm', 'mode'))
            cohort = [r for r in self.rows if r.get('mode') == mode and
                      r['arm'] == arm and r['coupon'] == coupon]
            self.assertEqual(len(cohort), int(expected['n']))
            attempts = [r for r in cohort if r['status'] == 'proposed']
            for field in ('error', 'forecast_error', 'waste_mm3'):
                observations = cohort if field == 'waste_mm3' else attempts
                self.assertEqual(statistics.mean(float(r[field]) for r in observations),
                                 float(expected[field]))
            for status in ('refused', 'invalid'):
                self.assertEqual(sum(r['status'] == status for r in cohort), int(expected[status]))
            self.assertEqual(sum(r['covered'] == 'True' for r in attempts), int(expected['covered']))
            self.assertEqual(sum(bool(r['covered']) for r in attempts), int(expected['intervals']))
            found = study.compare(self.trials, arm, coupon=coupon)['results'][0]
            self.assertEqual(found[mode+'_pass'], int(expected['passes']))
            if mode == 'export':
                self.assertEqual(found['refused'], int(expected['refused']))
                self.assertEqual(found['mean_error'], float(expected['error']))

    def test_pair_identity_and_shift(self):
        data = study.compare(self.trials)
        self.assertEqual((data['only_first'], data['only_second']), (4, 0))
        self.assertEqual([r['withheld_pass'] for r in data['results']], [41, 34])
        changes = {(r['case'], r['request']) for r in data['assignments']
                   if r['export'][0] != r['export'][1]}
        self.assertEqual(changes, {('H01-L1', 'medium'), ('H03-L1', 'firm'),
                                   ('H03-L2', 'firm'), ('H05-L1', 'medium')})
        direct = study.compare(self.trials, against='direct')
        self.assertTrue(all(a == b for a, b in (r['export'] for r in direct['assignments'])))
        shift = study.compare(self.trials, group='shift')
        self.assertEqual(shift['common_attempts'], 0)
        self.assertEqual(shift['common_mean_errors'], [None, None])
        self.assertEqual([r['mean_error'] for r in shift['results']], [None, None])
        bounded = study.compare(self.trials, 'bounded')
        self.assertEqual(bounded['common_attempts'], 46)
        self.assertNotEqual(bounded['common_mean_errors'][1], bounded['results'][1]['mean_error'])

    def test_partition_every_contrast(self):
        for a, b, coupon in product(study.METHODS, study.METHODS, study.COUPONS):
            whole, near, shift = (study.compare(self.trials, a, b, coupon, g)
                                  for g in ('all', 'near', 'shift'))
            self.assertEqual(whole['assignments'], near['assignments'] + shift['assignments'])
            for field in ('only_first', 'only_second', 'common_attempts'):
                self.assertEqual(whole[field], near[field] + shift[field])
            left, right = whole['results']
            self.assertEqual(whole['only_first'] - whole['only_second'],
                             left['export_pass'] - right['export_pass'])

    def test_refuse_partial_or_inconsistent_panels(self):
        rows = self.rows
        self.assertEqual(study.index(reversed(rows)), self.trials)
        for data in (rows[:-1], rows[:-1]+rows[:1]):
            with self.assertRaises(ValueError):
                study.index(data)
        for patch_row in ({'group': 'shift'}, {'error': '0'}, {'error': 'nan'}, {'status': 'refused'}):
            with self.assertRaises(ValueError):
                study.index([dict(rows[0], **patch_row)] + rows[1:])
        with patch.object(Path, 'read_bytes', return_value=b'changed'):
            with self.assertRaisesRegex(ValueError, 'changed release'):
                study.index(study.released_rows(study.ROOT))

    def test_graphic_and_labels(self):
        data = study.compare(self.trials)
        chart = study.figure(data)
        self.assertEqual(chart + '\n', (study.ROOT / 'paired.svg').read_text())
        titles = ET.fromstring(chart).findall('.//{*}g/{*}title')
        for title, row in zip(titles, data['assignments'], strict=True):
            self.assertIn(row['case'], title.text)
            self.assertIn(row['request'], title.text)
            self.assertIn('Fresh ' + row['export'][0], title.text)
            self.assertIn('Scalar ' + row['export'][1], title.text)
