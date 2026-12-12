"""Use simulated inputs throughout. No experiment or hard-coded positive scores."""
import copy
import csv
from pathlib import Path
import tempfile
import unittest

import field
import panel_audit
import schedule
from forceprint import read, save, volume

REGISTERED = '2025-01-01T00:00:00+00:00'
SEALED = '2025-01-02T00:00:00+00:00'


class FieldChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Path('.work').mkdir(exist_ok=True)
        cls.root = Path(tempfile.mkdtemp(prefix='field-', dir='.work'))
        cls.meta = read('transfer/demo-meta.json')
        cls.request = read('examples/request.json')
        cls.forces = read('transfer/synthetic.json')

    def lock(self, plan=None, forces=None, entry=None):
        plan = plan or field.register(self.meta, self.request, REGISTERED)
        return field.seal(plan, plan['sha256'], self.forces if forces is None else forces, entry, SEALED)

    def record(self, lock, outcome, order=1):
        data = read('transfer/record.template.json')
        audit = 'transfer/demo-meta.json'
        cost = dict.fromkeys(field.COSTS, 1)
        if lock['prediction']['status'] != 'proposed':
            cost.update(target_g=0, target_labor_min=0, target_print_min=0)
        else:
            data['target_start'] = f'2025-01-03T00:{order:02d}:00+00:00'
        return dict(data, ticket=lock['plan']['meta']['id'], lock=lock['sha256'], outcome=outcome,
                    notes='synthetic unit test', cost=cost, shared_calibration=dict.fromkeys(field.SHARED, .5),
                    audit_file=audit, audit_sha256=field.sha(audit))

    def test_freeze(self):
        lock = self.lock()
        self.assertEqual(lock['prediction']['status'], 'proposed')
        self.assertNotIn(lock['prediction']['geometry'], field.coupon())
        self.assertLessEqual(volume(field.coupon()), field.PLAN['max_cal_mm3'])
        self.assertEqual(len(lock['forces']), field.PLAN['readings'])
        field.verify_lock(lock, lock['sha256'])
        with self.assertRaisesRegex(ValueError, 'commitment'):
            field.verify_lock(lock, '0' * 64)
        changed = copy.deepcopy(lock)
        changed.pop('sha256')
        changed['prediction']['predicted_N'][-1] = 3
        tampered = field.wrap(changed)
        with self.assertRaisesRegex(ValueError, 'changed forecast'):
            field.verify_lock(tampered, tampered['sha256'])
        with self.assertRaisesRegex(ValueError, 'chronology'):
            field.seal(lock['plan'], lock['plan']['sha256'], self.forces, stamp=REGISTERED)
        target = self.root / 'locked.stl'
        target.write_text('retain')
        path = self.root / 'locked.json'
        save(path, lock)
        with self.assertRaisesRegex(ValueError, 'existing export'):
            field.main('export', str(path), lock['sha256'], str(target))
        self.assertEqual(target.read_text(), 'retain')

    def test_holdouts(self):
        with self.assertRaisesRegex(ValueError, 'assessor'):
            field.register(dict(self.meta, assessor=self.meta['fabricator'].upper()), self.request)
        curve = [[0, 0], [1.2, .84], [2, 1.4]]
        shop = dict(self.meta, challenge='shop')
        with self.assertRaisesRegex(ValueError, 'new shop curve'):
            field.register(shop, dict(self.request, curve_mm_N=curve))
        field.register(shop, dict(self.request, curve_mm_N=curve[:-1] + [[2, 1.45]]))
        g = self.lock()['prediction']['geometry']
        blocked = dict(self.meta, excluded_Lbt_mm=[list(g)])
        rejected = self.lock(field.register(blocked, self.request, REGISTERED))
        self.assertEqual(rejected['prediction']['reason'], 'development geometry')

    def test_instrument(self):
        plan = field.register(dict(self.meta, source='physical'), self.request, REGISTERED)
        data = {'N': self.forces, 'u_N': [.004]*6}
        self.assertEqual(self.lock(plan, data)['prediction']['status'], 'proposed')
        for obs in [self.forces, dict(data,u_N=[.003]*5), dict(data,u_N=[0]*6),
                    dict(data,u_N=[.01+.03*y for y in self.forces])]:
            self.assertEqual(self.lock(plan, obs)['prediction']['status'], 'cal_failed')

    def test_failures(self):
        for observations in ([], [1] * 6, [0] * 6, self.forces[:-1]):
            lock = self.lock(forces=observations)
            self.assertEqual(lock['prediction']['status'], 'cal_failed')
            rec = self.record(lock, 'cal_failed')
            fail = field.score(lock, lock['sha256'], rec)
            self.assertFalse(fail['success'])
            self.assertNotIn('error', fail)
            self.assertEqual(fail['waste_g'], 2)
        manual = field.register(dict(self.meta, method='operator'), self.request, REGISTERED)
        for entry, status in [(None, 'refused'), ([30, 6, 3.2, .7], 'invalid')]:
            lock = self.lock(manual, entry=entry)
            self.assertEqual(lock['prediction']['status'], status)
            dest = self.root / (status + '.json')
            save(dest, lock)
            with self.assertRaisesRegex(ValueError, 'no target'):
                field.main('export', str(dest), lock['sha256'], str(self.root / status))
        good = self.lock()
        for reason in ('print_failed', 'test_failed'):
            rec = self.record(good, reason)
            out = field.score(good, good['sha256'], rec)
            self.assertEqual(out['waste_g'], 3)
            self.assertFalse(out['success'])
            rec['cost']['cal_g'] = 0
            with self.assertRaisesRegex(ValueError, 'calibration material'):
                field.score(good, good['sha256'], rec)

    def test_measurement(self):
        path = self.root / 'trace.csv'
        lock = self.lock()
        pts = self.request['curve_mm_N']
        rows = []
        for c in range(1, 101):
            for j, k in enumerate([0, 1, 2, 3, 4, 3, 2, 1, 0]):
                x, f = pts[k]
                if c == 1 and j > 4:
                    f *= .9
                if c == 100 and j == 4:
                    f *= .95
                rows.append([c, 'up' if j <= 4 else 'down', k, 2 * len(rows), x, f, .003])
        def write(rows):
            with path.open('w', newline='') as stream:
                stream.write('cycle,branch,knot,seconds,mm,N,u_N\n')
                csv.writer(stream).writerows(rows)
        write(rows)
        rec = dict(self.record(lock, 'complete'), trace_file=str(path), trace_sha256=field.sha(path))
        result = field.score(lock, lock['sha256'], rec)
        self.assertEqual(result['evidence'], 'within_bounds')
        self.assertAlmostEqual(result['wear'], .05)
        self.assertAlmostEqual(result['hysteresis'], .075)
        self.assertEqual(result['waste_g'], 2)
        rows[0][5] = .002
        rows[-5][5] = 1.4 * .901
        write(rows)
        with self.assertRaisesRegex(ValueError, 'wrong trace'):
            field.score(lock, lock['sha256'], rec)
        result = field.score(lock, lock['sha256'], dict(rec, trace_sha256=field.sha(path)))
        self.assertTrue(result['success'] and result['qualified'])
        self.assertEqual(result['evidence'], 'indeterminate')
        self.assertEqual(result['conservative_waste_g'], 3)
        self.assertFalse(result['coverage'])
        self.assertTrue(result['interval_overlap'])
        for col, bad in [(1, 'down'), (3, 0), (4, 1.2), (5, 5), (6, .1)]:
            malformed = copy.deepcopy(rows)
            malformed[1][col] = bad
            write(malformed)
            with self.assertRaises(ValueError):
                field.trace(path, pts)
        write(rows[:-1])
        with self.assertRaisesRegex(ValueError, 'knots'):
            field.trace(path, pts)

    def test_panel(self):
        directory = self.root / 'order'
        schedule.generate(directory)
        commitment = field.sha(directory / 'commit.json')
        blocks = panel_audit.roster(directory, commitment)
        cohort = read(directory / 'cohort.template.json')
        cohort['source'] = 'simulation'
        cohort['lots'] = {k: k for k in cohort['lots']}
        for machine, item in cohort['printers'].items():
            item.update(shop=machine[:-1], printer_serial=machine, profile_sha256='1' * 64)
        with self.assertRaisesRegex(ValueError, 'holdout'):
            panel_audit.validate_cohort(dict(cohort, excluded_printers=['east1']), blocks)
        save(directory / 'cohort.json', cohort)
        receipts = read(directory / 'receipts.template.json')
        def audit():
            save(directory / 'receipts.json', receipts)
            return panel_audit.audit(directory, commitment, field.sha(directory / 'cohort.json'),
                                     field.sha(directory / 'receipts.json'))
        empty = audit()
        self.assertEqual(empty['assigned']['counts'], {'pending': 144})
        self.assertEqual(empty['arms']['scalar']['success_bounds'], [0, 1])
        for i, block in enumerate(blocks.values()):
            for ticket in block:
                key = ticket['id']
                info = dict(self.meta, id=key, method=ticket['method'], challenge='panel', lot=ticket['lot'],
                            **cohort['printers'][ticket['printer']])
                plan = field.register(info, read(directory / (ticket['request'] + '.json')), REGISTERED)
                lock = field.seal(plan, plan['sha256'], self.forces if i else None, stamp=SEALED)
                save(directory / (key + '.lock.json'), lock)
                status = lock['prediction']['status']
                rec = self.record(lock, 'print_failed' if status == 'proposed' else status, int(ticket['target_order']))
                path = directory / (key + '.record.json')
                save(path, rec)
                receipts[key] = dict(registration=plan['sha256'], lock=lock['sha256'], record=field.sha(path))
        all_failed = audit()
        self.assertTrue(all_failed['complete'])
        self.assertEqual(all_failed['assigned']['counts']['cal_failed'], 6)
        self.assertEqual(all_failed['assigned']['successes'], 0)
        self.assertEqual(all_failed['assigned']['observed_costs']['cal_g'], 144)
        self.assertEqual(all_failed['observed_program_costs']['cal_g'], 24)
        self.assertEqual(all_failed['observed_program_costs']['purge_scrap_g'], 84)
        self.assertIsNone(all_failed['arms']['scalar']['conditional_means']['error'])
        rec['cost']['cal_g'] += 1
        save(path, rec)
        receipts[key]['record'] = field.sha(path)
        with self.assertRaisesRegex(ValueError, 'shared calibration costs'):
            audit()
