"""Regression checks on release evidence, geometry constraints and refusal boundaries."""
import csv
import unittest
from pathlib import Path

import engine
from field import verify_lock
from forceprint import digest, read, strokes, volume, TOL
from search import QUERY, CANDIDATES, WORLD, readings, slope, compatible
from transfer_audit import source, file_hash
from request_map import classify


def rows(path):
    with open(path,newline='') as f:
        return list(csv.DictReader(f))


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.r = read('examples/request.json')
        self.y = read('transfer/synthetic.json')

    def test_locked_demo(self):
        lock = read('transfer/demo-lock.json')
        verify_lock(lock,lock['sha256'])
        gs = engine.coupon()
        self.assertAlmostEqual(volume(gs),4019.2)
        self.assertEqual(len(gs)*2,6)
        self.assertEqual(readings(gs,(2200,0,0,1,1,1)),self.y)
        p = lock['prediction']
        self.assertEqual(p['geometry'],[47,6,2.8])
        self.assertLessEqual(p['worst_error'],TOL)
        self.assertAlmostEqual(p['predicted_N'][-1],1.39148248)
        for stem,expected in [('coupon',gs), ('target',[tuple(p['geometry'])])]:
            base = Path('transfer/cad')
            check = read(base/(stem+'.check.json'))
            self.assertEqual(list(map(tuple,check['geometry'])),expected)
            for name,h in check['sha256'].items():
                self.assertEqual(file_hash(name if name.endswith('.py') else base/name),h)

    def test_limits(self):
        def result(**overrides):
            t = engine.task(dict(self.r,**overrides),self.y)
            return engine.predict(t,'bounded',physical=True)
        self.assertEqual(result(envelope_mm=[52,16,3.2])['reason'],'no legal shape')
        self.assertEqual(result(curve_mm_N=[[0,0],[1,0],[2,1]])['reason'],'empty slope intersection')
        for key,value in [('max_strain',.00001),('min_thickness_mm',3.4),('max_volume_mm3',400)]:
            self.assertEqual(result(material=dict(self.r['material'],**{key:value}))['status'],'refused')
        with self.assertRaises(ValueError):
            result(material=dict(self.r['material'],name='ABS'))
        for y in ([],[0]*6,[float('nan')]*6,[5]*6,[1]*6):
            with self.assertRaises(ValueError):
                engine.task(self.r,y)
        for g in engine.legal(self.r):
            self.assertFalse(g in QUERY or g in CANDIDATES)
            self.assertLessEqual(volume([g]), self.r['material']['max_volume_mm3'])
        self.assertLess(max(slope(g,w)*strokes(g)[-1] for g in CANDIDATES for w in WORLD), 4.001)

    def test_replay(self):
        pairs = rows('results/replay.csv')
        self.assertEqual((len(pairs),sum(r['passed']=='True' for r in pairs)),(20,16))
        self.assertTrue(all(r['cal']!=r['test'] for r in pairs))
        self.assertEqual(sum(r['robust']=='True' for r in rows('transfer/displacement.csv')),9)

    def test_information(self):
        example = read('transfer/impossibility.json')
        obs = example['task']['forces']
        self.assertEqual(compatible(engine.coupon(),obs),list(map(tuple,example['worlds'])))
        self.assertEqual(classify([r[1:] for r in example['peak_force_by_geometry']],.21),
                         'information_limited')
        self.assertGreater(example['best_joint'][0],TOL)
        self.assertAlmostEqual(read('transfer/blindspot.json')['irreducible'],.24/1.76)
        matrix = rows('transfer/request-map.csv')
        self.assertEqual(len(matrix),308)
        self.assertEqual([sum(int(r[k]) for r in matrix) for k in
                          ['robust','information_limited','grid_limited']], [16722,1660,13958])
        for r in matrix:
            for k in ('robust','information_limited','grid_limited'):
                self.assertEqual(r['per_history'].count(k[0]),int(r[k]))

    def test_comparison(self):
        panel, commitment = source()
        self.assertEqual(len(panel['profiles']),24)
        lock = read('transfer/supplement/fresh.lock.json')
        self.assertEqual(lock.pop('sha256'),digest(lock))
        self.assertEqual(lock['parent'],commitment)
        for name,h in lock['sources'].items():
            self.assertEqual(file_hash(name),h)
        self.assertEqual(len(rows('transfer/panel/all.csv')),960)
        results = rows('transfer/supplement/trials.csv')
        self.assertEqual(len(results),1344)
        self.assertTrue(all(r['status']=='refused' for r in results if
                            r['mode']=='export' and r['coupon']=='expanded' and r['group']=='shift'))
        for r in results:
            self.assertGreaterEqual(float(r['waste_mm3']),float(r['cal_mm3']))
            if r['status']!='proposed':
                self.assertEqual((r['error'],r['success']),('','False'))
