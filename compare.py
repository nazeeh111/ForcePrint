"""Compare two policies on the same simulated assignments. No optimizer or device access."""
import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from itertools import groupby, product
from math import isfinite
from pathlib import Path
from statistics import mean
from typing import NamedTuple

from forceprint import require

ROOT = Path(__file__).resolve().parent / 'transfer'
# Published outcome bytes only. verify.py independently regenerates them from the locks.
OUTCOMES = {
    'panel/all.csv': '741ba0380b022c495482a921f6c2d3a461576df03dbac5f332ed4fba532659d2',
    'supplement/trials.csv': '91f2be2e7e92bba9474b026be3f04d42c852794e4ba0d54ebabb000f8cf07fac',
}
METHODS = ('identical', 'scalar', 'mechanics', 'bounded', 'direct', 'fresh')
COUPONS = ('expanded', 'original')
REQUESTS = ('fine', 'medium', 'firm', 'wide')
CASES = {f'H{i:02}-L{lot}': 'near' if i <= 6 else 'shift'
         for i in range(1, 13) for lot in (1, 2)}


class Trial(NamedTuple):
    outcome: str
    error: float | None
    reason: str | None = None


def released_rows(root):
    for name, expected in OUTCOMES.items():
        data = (root / name).read_bytes()
        require(hashlib.sha256(data).hexdigest() == expected, f'changed release file {name}')
        yield from csv.DictReader(io.StringIO(data.decode('utf-8')))


def index(rows):
    """Require a complete factorial panel, independent of CSV row order."""
    trials = {}
    for r in rows:
        key = (r['coupon'], r['arm'], r['case'], r['request'], r.get('mode', 'point'))
        require(key not in trials, f'duplicate assignment {key}')
        require(CASES.get(r['case']) == r['group'], f'wrong population {key}')
        if r['status'] == 'refused':
            require(r['success'] == 'False' and not r['error'], f'scored refusal {key}')
            trials[key] = Trial('refused', None, r['reason'])
        else:
            require(r['status'] == 'proposed' and r['success'] in ('True', 'False'),
                    f'unknown outcome {key}')
            error = float(r['error'])
            require(isfinite(error) and error >= 0, f'invalid error {key}')
            trials[key] = Trial('pass' if r['success'] == 'True' else 'miss', error)
    for key in product(COUPONS, METHODS, CASES, REQUESTS):
        point, export = (trials.get((*key, mode)) for mode in ('point', 'export'))
        require(point and export, f'incomplete assignment {key}')
        require(export.error is None or point == export, f'export changed the prediction {key}')
    require(len(trials) == 2 * len(COUPONS) * len(METHODS) * len(CASES) * len(REQUESTS),
            'unexpected assignment')
    return trials


def describe(pairs):
    counts = Counter(export.outcome for point, export in pairs)
    errors = [export.error for point, export in pairs if export.error is not None]
    reasons = Counter(e.reason for _, e in pairs if e.outcome == 'refused')
    return dict(assigned=len(pairs), point_pass=sum(p.outcome == 'pass' for p, _ in pairs),
                withheld_pass=sum(p.outcome == 'pass' and e.outcome == 'refused' for p, e in pairs),
                export_pass=counts['pass'], export_miss=counts['miss'], refused=counts['refused'],
                refusal_reasons=dict(reasons),
                attempted=len(errors), mean_error=mean(errors) if errors else None)


def compare(trials, method='fresh', against='scalar', coupon='expanded', group='all'):
    tasks = [(case, request) for case, request in product(CASES, REQUESTS)
             if group in ('all', CASES[case])]

    def series(arm):
        return [(trials[coupon, arm, case, request, 'point'], trials[coupon, arm, case, request, 'export'])
                for case, request in tasks]

    left, right = series(method), series(against)
    records = []
    common = []
    for (case, request), (p, a), (q, b) in zip(tasks, left, right, strict=True):
        records.append(dict(case=case, request=request, group=CASES[case],
                            point=[p.outcome, q.outcome], export=[a.outcome, b.outcome],
                            errors=[a.error, b.error], refusal_reasons=[a.reason, b.reason]))
        if a.error is not None and b.error is not None:
            common.append((a.error, b.error))
    wins = sum(a.outcome == 'pass' and b.outcome != 'pass' for (_, a), (_, b) in zip(left, right))
    losses = sum(a.outcome != 'pass' and b.outcome == 'pass' for (_, a), (_, b) in zip(left, right))
    return dict(source='simulation', outcome_sha256=OUTCOMES, coupon=coupon, group=group,
                methods=[method, against], results=[describe(left), describe(right)],
                only_first=wins, only_second=losses, common_attempts=len(common),
                common_mean_errors=[mean(errors) for errors in zip(*common)] if common else [None, None],
                assignments=records)


def percent(value):
    return '—' if value is None else f'{value:.2%}'


def report(data):
    print(f"Simulation · {data['coupon']} coupon · {data['group']} · {len(data['assignments'])} assignments")
    print('Method      Point pass  Withheld   Export pass   Miss   Refused   Attempt error')
    for name, row in zip(data['methods'], data['results']):
        print(f"{name:<11}{row['point_pass']:>10}{row['withheld_pass']:>10}"
              f"{row['export_pass']:>14}{row['export_miss']:>7}{row['refused']:>10}"
              f"{percent(row['mean_error']):>16}")
    a, b = data['methods']
    print('A miss is a failed attempt. Refusals also count against assigned success.')
    print('Withheld counts point passes refused at export. Attempt error excludes refusals.')
    for name, row in zip(data['methods'], data['results']):
        for reason, count in row['refusal_reasons'].items():
            print(f'{name} · {count} refused · {reason}')
    print(f"Only {a} passed {data['only_first']} · Only {b} passed {data['only_second']}")
    errors = ' vs '.join(map(percent, data['common_mean_errors']))
    print(f"Mean error on {data['common_attempts']} shared attempts · {errors}")
    print('Export passes by virtual printer · each row includes two lots and four requests')
    print(f'Printer {a:>11}{b:>11}')
    for machine, rows in by_printer(data):
        counts = [sum(r['export'][i] == 'pass' for r in rows) for i in (0, 1)]
        print(f'{machine:<8}{counts[0]:>11}{counts[1]:>11}')


def by_printer(data):
    for key, group in groupby(data['assignments'], lambda r: r['case'].split('-')[0]):
        yield key, list(group)


def figure(data):
    """Each pair keeps the printed method order, including in monochrome."""
    ink, muted, teal, orange = '#102f40', '#395869', '#006b66', '#af3f13'
    first, second = (name.capitalize() for name in data['methods'])
    a, b = data['results']
    title = f"{first} {a['export_pass']}  /  {second} {b['export_pass']}"
    description = (f"Paired export passes on {a['assigned']} simulated assignments. "
                   f"Only {first} passed {data['only_first']}. Only {second} passed {data['only_second']}.")
    machines = list(by_printer(data))
    height = 246 + 38 * len(machines)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="620" height="{height}" '
           f'viewBox="0 0 620 {height}" role="img" aria-labelledby="title desc">',
           f'<title id="title">{title}</title><desc id="desc">{description}</desc>',
           '<rect width="100%" height="100%" fill="#f7faf9"/>',
           '<g font-family="Arial, Helvetica, sans-serif">']

    def text(x, y, value, size=22, color=ink, weight=400, align='start'):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
                   f'fill="{color}" text-anchor="{align}">{value}</text>')

    text(22, 35, f"SIMULATION   /   {data['coupon'].upper()}   /   {data['group'].upper()}", 20, teal, 700)
    text(22, 82, title, 38, ink, 700)
    text(22, 116, f"Export passes on the same {a['assigned']} assignments", 24, muted)
    text(22, 158, 'Printer', 21, muted)
    for x, lot in [(209, 'Lot 1'), (474, 'Lot 2')]:
        text(x, 158, lot, 22, muted, 700, 'middle')
    for i, (machine, rows) in enumerate(machines):
        y = 189 + i * 38
        text(22, y+6, machine, 21, muted, 700)
        for j, row in enumerate(rows):
            x = 116 + 62*j + 17*(j//4)
            left, right = row['export']
            label = left[0].upper() + right[0].upper()
            fill = orange if left != right else teal if label == 'PP' else '#e0e9ed'
            out.append(f'<g><title>{row["case"]} · {row["request"]} · {first} {left}, {second} {right}</title>')
            out.append(f'<rect x="{x-28}" y="{y-17}" width="56" height="33" rx="4" fill="{fill}"/>')
            text(x, y+7, label, 22, 'white' if fill in (teal, orange) else ink, 700, 'middle')
            out.append('</g>')
    text(22, height-49, 'Each lot in order · Fine, Medium, Firm, Wide', 22)
    text(22, height-17, 'P pass    M miss    R refused    ·    Orange pairs differ', 21, muted)
    return '\n'.join(out + ['</g></svg>'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('method', nargs='?', choices=METHODS, default='fresh', help='first policy (default fresh)')
    parser.add_argument('--against', choices=METHODS, default='scalar', help='second policy (default scalar)')
    parser.add_argument('--coupon', choices=COUPONS, default='expanded')
    parser.add_argument('--group', choices=('all', 'near', 'shift'), default='all')
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--json', action='store_true', help='include every pair in method order')
    output.add_argument('--svg', action='store_true', help='draw the export comparison on stdout')
    args = parser.parse_args()
    try:
        data = compare(index(released_rows(ROOT)), args.method, args.against, args.coupon, args.group)
    except (OSError, ValueError) as exc:
        parser.error(f'{exc}. Use a clean copy of this release.')
    if args.json:
        print(json.dumps(data, indent=2, allow_nan=False))
    elif args.svg:
        print(figure(data))
    else:
        report(data)


if __name__ == '__main__':
    main()
