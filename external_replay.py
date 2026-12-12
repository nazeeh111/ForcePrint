"""Cross-design slope diagnostic for Almeida et al. (2019). See data/nylon.md."""
import csv
from itertools import permutations
from statistics import median

from forceprint import ROOT, TOL, eb, number, require

SOURCE = ROOT / 'data/nylon.csv'
OUTPUT = ROOT / 'transfer/nylon-replay.csv'
E_NYLON = 1700.0  # MPa, article Table 2. Cancels from all predictions.


def load():
    with SOURCE.open(newline='') as src:
        rows = [{k: (int(v) if k == 'design' else float(v)) for k, v in row.items()}
                for row in csv.DictReader(src)]
    require([r['design'] for r in rows] == list(range(1, 7)), 'expected designs 1 to 6')
    require(all(number(v) and v > 0 for r in rows for v in r.values()), 'invalid source value')
    return rows


def nominal(row):
    return row['L_mm'], row['b_mm'], row['t_mm']


def forecast(cal_shape, cal_k_N_m, test_shape):
    """The target contributes only its nominal geometry to the prediction."""
    scale = cal_k_N_m / (1000 * eb(cal_shape, E_NYLON))
    return scale, scale * 1000 * eb(test_shape, E_NYLON)


def implied_modulus(row):
    # Independent unit check on Table 1 and Table 2 summaries using Eq. 1.
    return (4 * row['measured_L_mm']**3 * row['k_N_m'] / 1000
            / (row['measured_b_mm'] * row['measured_t1_mm']**3))


def replay(rows):
    for cal, test in permutations(rows, 2):
        scale, pred = forecast(nominal(cal), cal['k_N_m'], nominal(test))
        actual = test['k_N_m']
        err = abs(pred - actual) / actual
        yield dict(cal=cal['design'], test=test['design'], alpha=scale,
                   predicted_N_m=pred, reported_N_m=actual, relative_error=err,
                   passed=err <= TOL, test_implied_E1_MPa=implied_modulus(test),
                   test_reported_E1_MPa=test['reported_E1_MPa'])


if __name__ == '__main__':
    pairs = list(replay(load()))
    with OUTPUT.open('w', newline='') as dest:
        writer = csv.DictWriter(dest, fieldnames=pairs[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(pairs)
    print('Published nylon slopes, unresolved inconsistencies. See data/nylon.md.')
    print(f"{sum(p['passed'] for p in pairs)}/{len(pairs)} within {TOL:.0%}, "
          f"median relative error {median(p['relative_error'] for p in pairs):.2%}")
