"""Supplement to the preserved simulation. Seal the fresh agent before scoring.

The archived synthetic outcomes were already available to the integrator.
The new policy author received only the contest brief and process settings.
"""
import copy
import hashlib
import sys
from pathlib import Path
from statistics import mean

from challenge import hashes, write, truth, block, csvout
from engine import ARMS, predict, TOL, LIMIT
from forceprint import read, require, digest, volume, error

PANEL = Path('transfer/panel')
ARMS_PLUS = (*ARMS, 'fresh')


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source():
    original = read(PANEL/'forecasts.json')
    receipt = read(PANEL/'receipt.json')
    require(digest(original) == receipt['sha256'] and original['sources'] == hashes(),
            'original forecasts or code have changed')
    require(len(original['records']) == 192 and original['threshold'] == TOL, 'panel size or threshold')
    return original, receipt['sha256']


def seal(folder):
    from transfer.fresh import propose
    panel, parent = source()
    folder.mkdir(exist_ok=False, parents=True)
    code = {name: file_hash(name) for name in ['transfer/fresh.py', 'transfer_audit.py']}
    entries = []
    for row in panel['records']:
        t = row['task']
        answer = propose(copy.deepcopy(t))
        p = predict(t, 'direct', answer)
        entries.append(dict(task_sha256=digest(t), answer=answer, forecast=p))
    payload = dict(parent=parent, sources=code, threshold=TOL, entries=entries)
    write(folder/'fresh.lock.json', dict(**payload, sha256=digest(payload)))
    print('Sealed', len(entries), digest(payload))


def score(folder):
    panel, parent = source()
    lock = read(folder/'fresh.lock.json')
    require(lock.pop('sha256') == digest(lock) and lock['parent'] == parent and
            all(file_hash(p) == v for p,v in lock['sources'].items()), 'invalid additional lock')
    rows = []
    for row, entry in zip(panel['records'], lock['entries'], strict=True):
        t, name, case = row['task'], row['request'], row['case']
        require(digest(t) == entry['task_sha256'], 'unmatched tasks')
        x,y = zip(*t['request']['curve_mm_N'])
        profile = panel['profiles'][case]
        for arm in ARMS_PLUS:
            policy = 'direct' if arm == 'fresh' else arm
            answer = entry['answer'] if arm == 'fresh' else row['submission']
            p = entry['forecast'] if arm == 'fresh' else row['predictions'][arm]
            require(digest(predict(t, policy, answer)) == digest(p), 'point design mismatch')
            export = predict(t, policy, answer, physical=True)
            if export['status'] == 'proposed':
                require(digest(export) == digest(p), 'export changed geometry')
            # Point outcomes for the five original policies are in panel/all.csv.
            variants = [('export', export)]
            if arm == 'fresh':
                variants.append(('point', p))
            for mode,z in variants:
                item = dict(mode=mode, coupon=row['coupon'], case=case, request=name,
                            group=profile['group'], arm=arm, status=z['status'],
                            reason=z.get('reason'), success=False, error=None, forecast_error=None,
                            covered=None, geometry=None, predicted_N=None, actual_N=None,
                            cal_mm3=volume(t['coupon']), target_mm3=0)
                if z['status'] == 'proposed':
                    f = truth(z['geometry'], profile, block(case, name, profile), x)
                    e = error(f,y)
                    item.update(success=e <= TOL and max(f) < LIMIT, error=e,
                                forecast_error=error(z['predicted_N'],f),
                                geometry=z['geometry'], predicted_N=z['predicted_N'], actual_N=f,
                                target_mm3=z['volume_mm3'], covered=all(a<=v<=b for v,(a,b) in
                                zip(f,z['bounds_N'])) if z['bounds_N'] else None)
                item['waste_mm3'] = item['cal_mm3'] + (0 if item['success'] else item['target_mm3'])
                rows.append(item)
    csvout(folder/'trials.csv', rows)
    summary = []
    for mode,label,arm in sorted({(r['mode'], r['coupon'], r['arm']) for r in rows}):
        subset = [r for r in rows if (r['mode'],r['coupon'],r['arm']) == (mode,label,arm)]
        require(len(subset) == len({(r['case'],r['request']) for r in subset}) == 96, 'missing case')
        tests = [r for r in subset if r['status'] == 'proposed']
        summary.append(dict(mode=mode,coupon=label,arm=arm,n=len(subset),
                      passes=sum(r['success'] for r in subset),
                      refused=sum(r['status']=='refused' for r in subset),
                      invalid=sum(r['status']=='invalid' for r in subset),
                      error=mean(r['error'] for r in tests) if tests else None,
                      forecast_error=mean(r['forecast_error'] for r in tests) if tests else None,
                      covered=sum(r['covered'] is True for r in tests),
                      intervals=sum(r['covered'] is not None for r in tests),
                      waste_mm3=mean(r['waste_mm3'] for r in subset)))
    csvout(folder/'summary.csv', summary)


if __name__ == '__main__':
    mode, dest = sys.argv[1:]
    {'seal': seal, 'score': score}[mode](Path(dest))
