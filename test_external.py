import csv
import unittest

from external_replay import OUTPUT, implied_modulus, load, replay


class NylonReplay(unittest.TestCase):
    def test_held_out(self):
        rows = load()
        pair = next(replay(rows))
        self.assertEqual((pair['cal'], pair['test']), (1, 2))
        self.assertAlmostEqual(pair['predicted_N_m'], 15.7 * (1 / 0.8)**3)
        self.assertAlmostEqual(pair['alpha'], 15.7 / (1000 * 1700 * 5 * 0.8**3 / (4 * 30**3)))
        rows[1].update(k_N_m=13, measured_t1_mm=1, reported_E1_MPa=900)
        changed = next(replay(rows))
        self.assertEqual(changed['predicted_N_m'], pair['predicted_N_m'])
        self.assertNotEqual(changed['relative_error'], pair['relative_error'])

    def test_source_discrepancy(self):
        row = load()[3]
        self.assertEqual(row['reported_E1_MPa'], 796)
        self.assertAlmostEqual(implied_modulus(row), 1942.41245136)

    def test_complete_release(self):
        rows = list(replay(load()))
        self.assertEqual({(r['cal'], r['test']) for r in rows},
                         {(i, j) for i in range(1, 7) for j in range(1, 7) if i != j})
        self.assertEqual(len(rows), 30)
        self.assertFalse(any(r['passed'] for r in rows))
        with OUTPUT.open(newline='') as src:
            self.assertEqual(list(csv.DictReader(src)),
                             [{k: str(v) for k, v in r.items()} for r in rows])
