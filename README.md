# ForcePrint

Turn a force–displacement curve, a size envelope and material limits into an editable PLA flexure. On an unfamiliar printer, the budget is **one calibration object, six force readings and at most one target print**.

[Paper](output/pdf/paper.pdf) · [LaTeX](paper/main.tex) · [Calibration STEP](transfer/cad/coupon.step) · [Target STEP](transfer/cad/target.step) · [Fixture](output/pdf/Fixture.pdf) · [Blind test kit](transfer/PROTOCOL.md) · [Print settings](protocol/settings.json)

**Simulation and research prototype.** Independent PLA transfer, operator trials and a second shop’s response are pending. The parts are for low-force, noncritical bench work only.

![Simulated example. The three-finger coupon leads to a 47 × 6 × 2.8 mm target. At 2 mm the request is 1.400 N and the prediction is 1.391 N with a conditional range of 1.322–1.461 N.](transfer/example.svg)

## Try the example without a printer

Use Python 3.13 and the standard library. The demo recomputes the bounded design from the [request](examples/request.json) and [six synthetic forces](transfer/synthetic.json), then checks it against the [locked prediction](transfer/demo-lock.json). It prints every requested force, prediction and interval. It never sends a job to a printer.

~~~sh
git clone https://github.com/nazeeh111/ForcePrint.git
cd ForcePrint
python3.13 demo.py
~~~

The example fits a 70 × 16 × 3.2 mm box. At 2 mm travel it predicts **1.391 N** for a **1.400 N** request. The 1.322–1.461 N range covers compatible models under an assumed ±5% drift. It has no confidence level. A real part can fall outside it.

[Inspect the registration](transfer/demo-plan.json) · [Coupon views](transfer/cad/coupon.png) · [Target views](transfer/cad/target.png) · [Numerical trials](transfer/supplement/summary.csv)

## Rebuild the geometry

The STEP and STL files are ready to inspect. To regenerate them, use the repository root and a fresh destination. The numerical replay uses Python 3.13. The CAD rebuild was checked with Python 3.12 and build123d 0.13.0.

~~~sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python build_cad.py .work/demo
~~~

The rebuild verifies the registration and prediction bytes, STEP geometry, bore clearance, STL volume, mesh closure and STL hashes. It reuses simulation timestamps for reproducibility. STEP export timestamps may vary.

| Released part | Nominal size in mm | Volume in mm³ | Fabrication |
|---|---|---:|---|
| [Calibration object](transfer/cad/coupon.stl) | 50 × 40 × 3.2 | 4019.2 | Print once, flat |
| [Synthetic target](transfer/cad/target.stl) | 65 × 16 × 3.2 | 1642.4 | Example only |
| [Jaw](cad/jaw.step) | 16 × 64 × 10 | 9764.83 | Machine two in aluminum |

## Compile another order

Edit a copy of the example JSON. Use increasing displacements in mm, nondecreasing forces in N, a zero origin and at least two loaded knots. Specify the static XYZ box, widths chosen from 6, 8, 10 and 12 mm, minimum thickness, maximum nominal volume and maximum strain. The span runs from the clamp edge to the roller axis. The box includes the tab and 2 mm beyond that axis. Allow separate space for motion, the roller and the clamp.

Only near-linear loading, 0.2–5 N requested peak, travel through 3 mm and flat unfilled PLA are supported. The compiler limits nominal root strain to 0.006 or the stricter user value. It screens predicted loads below 5 N. The root shoulder, adhesion, creep and wear still need physical checks. Use only for noncritical bench work.

For a **simulation** with a different order, replace the request path. These commands take the digest from each new file for a local dry run.

~~~sh
mkdir -p .work/example
python3.13 field.py register transfer/demo-meta.json examples/request.json .work/example/plan.json
REG=$(python3.13 -c 'from forceprint import read; print(read(".work/example/plan.json")["sha256"])')
python3.13 field.py seal .work/example/plan.json "$REG" transfer/synthetic.json .work/example/lock.json
LOCK=$(python3.13 -c 'from forceprint import read; print(read(".work/example/lock.json")["sha256"])')
.venv/bin/python field.py export .work/example/lock.json "$LOCK" .work/example/target
~~~

Use [field.py](field.py) for enrollment and export. The earlier standalone commands in `forceprint.py` and `study.py` remain frozen dependencies of the original computational panel. They use an older coupon and are unsuitable for field jobs. The [CAD source](cad_model.py) and STEP solids are editable. Editing a sealed geometry invalidates the forecast.

## Smallest physical test

Follow [the custodian protocol](transfer/PROTOCOL.md) and [instrument setup](protocol/shop.md). Start with the scalar registration template, an unfamiliar printer and a fresh identified PLA lot. An independent witness holds the hashes. Use one connected coupon and take two readings on each of its three fingers. Include absolute instrument bounds in [the physical form](transfer/six.template.json). Freeze the target prediction, CAD and sliced job before independent fabrication. Print the proposed target once. No tuning, replacements or alternate designs. Keep the calibration cost and any failure even when there is no target.

The primary tolerance is **10% of requested peak at every first-loading knot**. For qualification also require hysteresis ≤15% and peak force change by cycle 100 ≤10%. Report raw and uncertainty-expanded decisions. Limit positive claims to audited, measured combinations.

The [comparison plan](protocol/comparison.md) reserves four printers, eight lots, three requests per lot and six methods. A private randomized schedule and [audit tool](panel_audit.py) track all 144 assignments, including refusals and missing costs. A separate shop must sign a genuinely new request before seeing any prediction. Do not publish the key, identities, raw records, profiles or toolpaths.

## What one object can identify

- [Exhaustive design search](transfer/expanded-design.json) evaluated 210,575 feasible designs under 4600 mm³ and six force readings. Among 144 hypothetical processes and 504 query shapes, the selected coupon cuts pair–shape conflicts from 26,726 to 2,268. Conflicts now touch 252 shapes, up from 168. The optimum depends on which loss is minimized.
- [Exact counterexample](transfer/blindspot.json) shows why a 24% penalty confined to an untested 8 mm path can change the target by 0.333 N without changing any reading. A [second pair](transfer/impossibility.json) fits the same readings within error. Its best shared design misses by 10.34% although each model separately permits a solution.
- [Request map](transfer/request-map.csv) crosses 308 orders with 105 deliberately ambiguous [histories](transfer/histories.json). Of 32,340 cases, 16,722 have a common design, 1,660 need more information and 13,958 lack a solution for at least one possible process. The last column codes each history in file order with r, i or g. These counts depend on the grid and sampling rule.
- [Sensitivity](transfer/sensitivity.csv) varies force uncertainty and drift. The paper gives the derivation and finite search space. No library can rule out effects on unobserved process paths.

## Trial evidence

The [published PLA replay](results/replay.csv) fits one multiplier per specimen. Sixteen of 20 ordered same-geometry pairs meet the response tolerance, falling to nine under a [±0.2 mm sensitivity check](transfer/displacement.csv). The five specimens are reused. In a [cross-geometry nylon diagnostic](data/nylon.md), none of 30 slope predictions passes. The source has inconsistent dimensions and modulus summaries. Neither result is a paired PLA transfer test. See [provenance](data/README.md).

For the selected coupon, each row below uses the same **96 simulated assignments** on 12 virtual printers, two lots each and four requests. Point scoring permits unsupported guesses. Export scoring requires model support and a load ceiling for everyone. Refusals count against assigned success. The report calls an attempted target that failed a **miss**. Passes, misses and refusals together account for all 96 assignments. Mean error includes attempts only. Waste charges full coupon volume and every missed target. Real time, failures during fabrication, hysteresis and wear are unobserved.

| Method | Point passes | Export passes | Export refusals | Mean export error | Waste mm³ per export assignment |
|---|---:|---:|---:|---:|---:|
| Identical CAD | 7 | 1 | 48 | 24.70% | 4874 |
| Scalar stiffness | 78 | 44 | 48 | 6.00% | 4097 |
| Fitted mechanics | 84 | 42 | 48 | 6.08% | 4134 |
| Bounded mechanics | 46 | 46 | 50 | 2.90% | 4019 |
| Original direct policy | 88 | 48 | 48 | 3.99% | 4019 |
| Fresh agent policy | 89 | 48 | 48 | 3.93% | 4019 |
| Skilled operator | Pending | Pending | Pending | — | — |

The [original forecast lock](transfer/panel/forecasts.json), [960 outcomes](transfer/panel/all.csv), [stratified results](transfer/panel/summary.csv) and [machine-level contrasts](transfer/panel/contrasts.csv) cover two coupons and five methods. The [supplemental lock](transfer/supplement/fresh.lock.json) adds a fresh agent on those same tasks. Its [trials](transfer/supplement/trials.csv) include the 192 additional point predictions and common eligibility checks for all six computational methods. These are rescoring comparisons on one panel. All methods refuse the 48 shifted cases under the selected coupon's export rule. See [method provenance](transfer/METHODS.md) and [matched results](transfer/supplement/summary.csv).

**Keep scalar as the physical reference.** Investigate a richer model if repeatable structured misses exceed instrument bounds on at least two printers. Require ≥10 percentage points more assigned success overall and on at least three of four printers, ≥20% lower complete-pair error, no higher refusal or qualification-failure rate, ≤10% extra labor and waste, and confirmation in a fresh cohort.

### Which requests changed?

Compare two policies without running the search. The default compares Fresh with Scalar on the expanded coupon. Every cell reads in that order. **PM** means Fresh passed and Scalar missed. **RR** means both refused.

![Simulated export decisions on the expanded coupon. Fresh and Scalar both pass 44 assignments and both refuse 48. Only Fresh passes the medium requests on H01 and H05 lot one and the firm requests on both H03 lots.](transfer/paired.svg)

Fresh gains four passes on three of the twelve virtual printers. On the six shifted printers **all 48 requests are refused**, including 41 that passed under point scoring for Fresh. Its 3.93% mean export error describes only the 48 attempted targets. Fresh and Direct have identical export outcomes on this coupon, even though their point pass counts differ.

~~~sh
python3.13 compare.py
python3.13 compare.py fresh --against direct --group shift
python3.13 compare.py bounded --against scalar --coupon original --json
python3.13 compare.py --svg
~~~

The [reader](compare.py) checks the two released outcome files against their recorded SHA-256 values and matches by coupon, virtual printer, lot and request. Run it on a clean copy if a file differs. These byte checks catch drift. Use the full replay below to regenerate results from the source. The JSON includes every matched assignment, with each pair in command order. Errors are fractions of the requested peak. A refused target has a null error. Both shared means use only the assignments where both policies attempted a target.

The comparison follows [blocking by common conditions](https://www.itl.nist.gov/div898/handbook/pri/section3/pri332.htm) and separates [acceptance from conditional error](https://proceedings.mlr.press/v97/geifman19a.html). Requests repeat within printers. These descriptive counts cannot establish physical transfer or an independent replication.

## Reproduce the research

~~~sh
python3.13 -m unittest -v
python3.13 verify.py
.venv/bin/python fixture_sheet.py
sh paper/build.sh
~~~

Run `python3.13 demo.py --svg` to emit the illustration above from the same checked data. The full numerical replay takes several minutes and writes an isolated directory under .work. It regenerates the searches, measured replays, uncertainty checks, request map, all forecasts and scored rows. It checks the original receipt, replays predictions allowing the new simulation clock, then uses the original receipt to verify the supplemental lock. The paper builds with Tectonic and a standard TeX bundle. The self-contained main.tex also has an inline bibliography. No authorship or affiliation is asserted. The drawing uses ReportLab. No command controls a printer.
