"""Classify an explicit grid of linear requests after ambiguous calibration.

Each scenario is a midpoint in the intersection of two six-reading boxes.
All compatible processes participate, including any beyond the original pair.
A count over scenarios is a stress test, never a population probability.
"""
from collections import Counter
from itertools import combinations
from math import inf
from engine import coupon, legal, calibration, predict, task
from search import WORLD, readings, compatible, slope
from forceprint import DRIFT, LIMIT, TOL, WIDTHS, noise, save, read, require
from study import csvout


def histories():
    gs = coupon()
    # Reconstruct the pair list by direct interval arithmetic, independent of search masks.
    observations = {}
    pairs = []
    for a,b in combinations(WORLD,2):
        ys = []
        for u,v in zip(readings(gs,a),readings(gs,b)):
            left, right = max(u-noise(u),v-noise(v)), min(u+noise(u),v+noise(v))
            if left > right + 1e-11:
                break
            ys.append((left+right)/2)
        if len(ys) != 6:
            continue
        pairs.append(dict(a=list(a), b=list(b)))
        calibration(gs,ys)
        kept = compatible(gs,ys)
        require(a in kept and b in kept, 'midpoint lost')
        key = tuple(ys)
        if key not in observations:
            observations[key] = dict(forces=ys, indices=[WORLD.index(w) for w in kept])
    require(pairs == read('transfer/expanded-pairs.json'), 'pair search mismatch')
    return list(observations.values())


def classify(forces, peak):
    """Rows are legal geometries, columns are possible models. Values in N."""
    def loss(v):
        if v * (1 + DRIFT) >= LIMIT:
            return inf
        return max(abs(v*(1-DRIFT)-peak), abs(v*(1+DRIFT)-peak)) / peak
    errors = [[loss(v) for v in row] for row in forces]
    if min(map(max, errors)) <= TOL:
        return 'robust'
    if max(map(min, zip(*errors))) <= TOL:
        return 'information_limited'
    return 'grid_limited'


def main():
    records = histories()
    base = read('examples/request.json')
    save('transfer/histories.json', dict(worlds=WORLD, histories=records))
    rows = []
    for width in WIDTHS:
        req = dict(base, widths_mm=[width], envelope_mm=[75,16,3.2])
        grid = list(legal(req))
        table = [[[2*slope(g,WORLD[i]) for i in rec['indices']] for g in grid]
                 for rec in records]
        for step in range(4,81):
            peak = step / 20
            categories = [classify(values,peak) for values in table]
            counts = Counter(categories)
            rows.append(dict(width_mm=width, peak_N=peak, shapes=len(grid),
                             robust=counts['robust'], information_limited=counts['information_limited'],
                             grid_limited=counts['grid_limited'], per_history=''.join(s[0] for s in categories)))
            # Cross-check selected points through the complete compiler.
            if step in (4,28,80):
                query = dict(req, curve_mm_N=[[0,0],[1,peak/2],[2,peak]])
                for rec,category in zip(records,categories):
                    out = predict(task(query,rec['forces']), 'bounded', physical=True)
                    require((out['status']=='proposed') == (category=='robust'), 'compiler mismatch')
    csvout('transfer/request-map.csv', rows)
    for group in (*WIDTHS,None):
        subset = [r for r in rows if not group or r['width_mm']==group]
        print(group, len(records), {k:sum(r[k] for r in subset)
              for k in ('robust','information_limited','grid_limited')},
              'sometimes limited by information',sum(r['information_limited']>0 for r in subset))


if __name__ == '__main__':
    main()
