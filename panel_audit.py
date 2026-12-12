"""Private six-arm audit. Missing results never become zero-error observations."""
import csv
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
import sys

import schedule
from challenge import write
from engine import SLOTS
from field import COSTS, PLAN, iso, score, sha, verify_lock
from forceprint import digest, read, require


def roster(folder, commitment):
    path = folder / 'commit.json'
    require(sha(path) == commitment, 'wrong schedule commitment')
    obj = read(path)
    require(obj['thresholds'] == PLAN and obj['requests'] == sha('protocol/requests.json')
            and obj['script'] == sha(schedule.__file__), 'protocol changed')
    for name in ('private.csv', 'tickets.csv'):
        require(sha(folder / name) == obj['hashes'][name], 'schedule changed')
    with open(folder / 'private.csv', newline='') as src:
        rows = list(csv.DictReader(src))
    require(len(rows) == len({r['id'] for r in rows}) == 144, 'ticket count')
    blocks = defaultdict(list)
    for row in rows:
        blocks[row['block']].append(row)
    require(len(blocks) == 24, 'block count')
    for group in blocks.values():
        require(len(group) == 6 and {r['method'] for r in group} == set(SLOTS), 'arm count')
        require(len({(r['printer'], r['lot'], r['request']) for r in group}) == 1, 'block mismatch')
    return blocks


def validate_cohort(cohort, blocks):
    require(cohort['source'] in ('physical', 'simulation'), 'unknown source')
    printers, lots = cohort['printers'], cohort['lots']
    require(set(printers) == set(schedule.PRINTERS) and
            set(lots) == {group[0]['lot'] for group in blocks.values()}, 'unknown cohort')
    sites = {p: item['shop'].strip().casefold() for p, item in printers.items()}
    require(all(sites.values()) and sites['East1'] == sites['East2']
            and sites['West1'] == sites['West2'] != sites['East1'], 'site allocation')
    for labels, excluded in [([v['printer_serial'] for v in printers.values()], 'excluded_printers'),
                             (list(lots.values()), 'excluded_lots')]:
        ids = {value.strip().casefold() for value in labels}
        require('' not in ids and len(ids) == len(labels)
                and ids.isdisjoint(value.strip().casefold() for value in cohort[excluded]), 'holdout overlap')


def stats(rows):
    successes = sum(r['success'] for r in rows)
    counts = Counter(r['outcome'] for r in rows)
    complete = [r for r in rows if r['outcome'] == 'complete']
    known = [r for r in rows if 'cost' in r]
    return dict(assigned=len(rows), counts=dict(counts), successes=successes,
                success_bounds=[successes / len(rows), (successes + counts['pending']) / len(rows)],
                qualified=sum(r['qualified'] for r in rows),
                within_bounds=sum(r.get('evidence') == 'within_bounds' for r in rows),
                conditional_means={k: mean(r[k] for r in complete) if complete else None
                                   for k in ('error', 'forecast_error', 'hysteresis', 'wear', 'coverage', 'interval_overlap')},
                missing_costs=len(rows) - len(known),
                observed_totals={k: sum(r[k] for r in known) for k in ('labor_min', 'machine_min', 'waste_g', 'conservative_waste_g')},
                observed_costs={k: sum(r['cost'][k] for r in known) for k in COSTS})


def contrast(rows, arm):
    lookup = {(r['block'], r['method']): r for r in rows}
    pairs = [(r, lookup[r['block'], 'scalar']) for r in rows if r['method'] == arm]
    observed = [(r, s) for r, s in pairs if 'error' in r and 'error' in s]
    deltas = {m: mean(int(r['success']) - int(s['success']) for r, s in pairs if r['printer'] == m)
              for m in schedule.PRINTERS}
    return dict(machine_deltas=deltas, success_delta=mean(deltas.values()),
                leave_one_out={m: mean(v for p, v in deltas.items() if p != m) for m in deltas},
                complete_pairs=len(observed),
                paired_error_means=[mean(pair[i]['error'] for pair in observed) if observed else None
                                    for i in (0, 1)])


def audit(directory, commitment, cohort_sha, receipts_sha):
    folder = Path(directory)
    blocks = roster(folder, commitment)
    require(sha(folder / 'cohort.json') == cohort_sha and
            sha(folder / 'receipts.json') == receipts_sha, 'wrong cohort or receipt digest')
    cohort, receipts = read(folder / 'cohort.json'), read(folder / 'receipts.json')
    validate_cohort(cohort, blocks)
    require(set(receipts) == {r['id'] for group in blocks.values() for r in group}, 'receipt roster')
    requests = read('protocol/requests.json')
    rows, shared, traces = [], {}, set()
    for block, group in blocks.items():
        inputs, enrolled, frozen, starts = set(), [], [], []
        for ticket in sorted(group, key=lambda r: int(r['target_order'])):
            key = ticket['id']
            row = dict(ticket, site=cohort['printers'][ticket['printer']]['shop'], outcome='pending', success=False, qualified=False)
            row.pop('status')
            rows.append(row)
            receipt = receipts[key]
            lock_path, record_path = [folder / (key + suffix) for suffix in ('.lock.json', '.record.json')]
            if receipt is None:
                require(not lock_path.exists() and not record_path.exists(), 'unindexed assignment')
                continue
            lock = read(lock_path)
            plan = lock['plan']
            meta = plan['meta']
            printer = cohort['printers'][ticket['printer']]
            require(plan['sha256'] == receipt['registration'] and meta['id'] == key and
                    meta['challenge'] == 'panel' and meta['source'] == cohort['source'] and
                    meta['method'] == ticket['method'] and meta['lot'] == cohort['lots'][ticket['lot']] and
                    all(meta[k] == printer[k] for k in ('shop', 'printer_serial', 'profile_sha256')) and
                    meta.get('excluded_Lbt_mm', []) == cohort['excluded_Lbt_mm'] and
                    plan['request'] == requests[ticket['request']], 'assignment mismatch')
            inputs.add(digest(lock['forces']))
            enrolled.append(iso(plan['created']))
            frozen.append(iso(lock['created']))
            pred = lock['prediction']
            row.update(geometry=pred.get('geometry'), reason=pred.get('reason'))
            if receipt['record'] is None:
                require(not record_path.exists(), 'unindexed record')
                verify_lock(lock, receipt['lock'])
                if pred['status'] != 'proposed':
                    row['outcome'] = pred['status']
                continue
            require(sha(record_path) == receipt['record'], 'changed record')
            record = read(record_path)
            row.update(score(lock, receipt['lock'], record))
            if row['outcome'] == 'complete':
                require(record['trace_sha256'] not in traces, 'reused trace')
                traces.add(record['trace_sha256'])
            if pred['status'] == 'proposed':
                starts.append(iso(record['target_start']))
            expense = dict(record['shared_calibration'])
            expense.update({k: v for k, v in row['cost'].items() if k.startswith('cal_')})
            require(shared.setdefault(block, expense) == expense, 'shared calibration costs differ')
        require(len(inputs) <= 1, 'unequal calibration readings')
        if frozen:
            require(max(enrolled) < min(frozen), 'late registration')
        if starts:
            require(len(frozen) == 6 and max(frozen) < min(starts), 'block not frozen before target')
            require(all(a < b for a, b in zip(starts, starts[1:])), 'target order')

    totals = stats(rows)
    actual = dict(totals['observed_costs'])
    waste = totals['observed_totals']['waste_g']
    for block, n in Counter(r['block'] for r in rows if 'cost' in r).items():
        for k, v in shared[block].items():
            actual[k] -= (n - 1) * v
        waste -= (n - 1) * (shared[block]['cal_g'] + shared[block]['purge_scrap_g'])
    strata = {}
    for field in ('site', 'printer', 'lot', 'request'):
        strata[field] = {v: {m: stats([r for r in rows if r[field] == v and r['method'] == m])
                             for m in SLOTS} for v in sorted({r[field] for r in rows})}
    return dict(source=cohort['source'], schedule=commitment, cohort=cohort_sha, receipts=receipts_sha,
                complete=totals['missing_costs'] == 0, assigned=totals,
                observed_program_costs=actual, observed_program_waste_g=waste,
                observed_program_conservative_waste_g=waste + sum(
                    r['conservative_waste_g'] - r['waste_g'] for r in rows if 'cost' in r),
                strata=strata,
                arms={m: stats([r for r in rows if r['method'] == m]) for m in SLOTS},
                vs_scalar={m: contrast(rows, m) for m in SLOTS if m != 'scalar'}, rows=rows)


if __name__ == '__main__':
    directory, commitment, cohort_sha, receipts_sha, dest = sys.argv[1:]
    report = audit(directory, commitment, cohort_sha, receipts_sha)
    write(dest, report)
    print(report['source'], report['assigned']['counts'], 'costs missing', report['assigned']['missing_costs'])
