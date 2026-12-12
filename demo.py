"""Replay the published simulation using only the standard library.

Run from the repository root. Pass --svg to render the README illustration
on stdout. Both views use the very same input, source and forecast checks.
"""
import sys
from field import register, seal, verify_lock
from forceprint import read, require, digest, DRIFT, TAB, EXTRA


def example():
    meta = read("transfer/demo-meta.json")
    require(meta["source"] == "simulation", "this demo is for simulation only")
    prior = read("transfer/demo-plan.json")
    expected = read("transfer/demo-lock.json")
    plan = register(meta, read("examples/request.json"), prior["created"])
    require(digest(plan) == digest(prior), "registration drift")
    lock = seal(plan, prior["sha256"], read("transfer/synthetic.json"), stamp=expected["created"])
    verify_lock(lock, expected["sha256"])
    require(digest(lock) == digest(expected), "forecast drift")
    return lock


def knots(lock):
    p = lock["prediction"]
    return zip(lock["plan"]["request"]["curve_mm_N"], p["predicted_N"], p["bounds_N"], strict=True)


def table(lock):
    p = lock["prediction"]
    length, width, thickness = p["geometry"]
    print("ForcePrint   |   Synthetic readings   |   No physical validation")
    print(f"Target span {length:g} mm, width {width:g} mm, thickness {thickness:g} mm")
    print("Travel (mm)   Request (N)   Prediction (N)   Conditional range (N)")
    for (d, y), f, (lo, hi) in knots(lock):
        print(f"{d:11.2f}   {y:11.3f}   {f:14.3f}   {lo:7.3f} to {hi:.3f}")
    print(f"Worst modeled error {p['worst_error']:.2%} of requested peak, "
          f"including ±{DRIFT:.0%} drift")
    print("Verified forecast SHA-256", lock["sha256"])


def figure(lock):
    """Plan views share a scale of five pixels/mm. The chart uses N and mm."""
    ink, muted, teal, orange = "#102f40", "#395869", "#006b66", "#af3f13"
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="510" '
           'viewBox="0 0 1200 510" role="img" aria-labelledby="title desc">',
           '<title id="title">One simulated calibration and a different target flexure</title>',
           '<desc id="desc">Orange marks show probe centers and requested forces. '
           'The model band includes drift. The numerical data are in transfer/demo-lock.json.</desc>',
           f'<metadata>Forecast SHA-256 {lock["sha256"]}</metadata>',
           '<rect width="1200" height="510" fill="#f7faf9"/>',
           '<g font-family="Arial, Helvetica, sans-serif">']
    add = out.append

    def label(x, y, s, size=22, color=ink, bold=400, anchor="start"):
        add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'font-weight="{bold}" text-anchor="{anchor}">{s}</text>')

    def line(x1, y1, x2, y2, color, width=1):
        add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"/>')

    def dot(x, y, fill=orange, edge="white", r=6):
        add(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{edge}" stroke-width="3"/>')

    def part(gs, top, tab_width):
        add(f'<rect x="42" y="{top}" width="{5*TAB}" height="{5*tab_width}" fill="{ink}"/>')
        for i, (length, width, thickness) in enumerate(gs):
            cy = top + 5 * (tab_width/2 - (i - (len(gs)-1)/2)*14)
            add(f'<rect x="{42+5*TAB}" y="{cy-2.5*width}" width="{5*(length+EXTRA)}" '
                f'height="{5*width}" fill="{teal}"/>')
            dot(42+5*(TAB+length), cy)
            label(318 if len(gs)>1 else 388, cy+7, f"{length:g} × {width:g} × {thickness:g}", 23, ink, 600)

    label(42, 48, "Calibration object", 29, ink, 700)
    label(42, 83, "Span × width × thickness (mm)", 21, muted)
    part(lock["plan"]["coupon"], 108, 40)
    label(42, 359, "Target flexure", 29, ink, 700)
    part([lock["prediction"]["geometry"]], 383, 16)
    dot(49, 490)
    label(68, 497, "Probe center, 2 mm from each tip", 20, muted)
    line(568, 28, 568, 481, "#bdd1ce", 2)

    label(613, 48, "Force response", 29, ink, 700)
    label(1156, 47, "SIMULATION", 19, teal, 700, "end")
    dot(621, 82, "white", orange)
    label(637, 89, "Request", 20)
    line(746, 82, 776, 82, teal, 4)
    label(786, 89, "Prediction", 20)
    add('<rect x="909" y="73" width="26" height="17" fill="#99d8ce" stroke="#367e76"/>')
    label(945, 89, "Conditional range", 20)
    X = lambda d: 674 + 229*d
    Y = lambda f: 385 - 160*f
    points = list(knots(lock))
    for i in range(5):
        f = i * .4
        line(X(0), Y(f), X(2), Y(f), "#c6d6d6")
        label(656, Y(f)+7, f"{f:.1f}", 18, muted, anchor="end")
    for (d, _), _, _ in points:
        line(X(d), Y(0), X(d), Y(1.6), "#dbe6e5")
        label(X(d), 415, f"{d:g}", 19, muted, anchor="middle")
    label(619, 136, "N", 19, ink, 700, "end")
    label(1151, 415, "mm", 19, ink, 700)
    band = [(d, lo) for (d, _), _, (lo, _) in points]
    band += [(d, hi) for (d, _), _, (_, hi) in reversed(points)]
    def coords(pairs):
        return " ".join(f"{X(d):.3f},{Y(f):.3f}" for d, f in pairs)
    add(f'<polygon points="{coords(band)}" fill="#99d8ce" stroke="#367e76" stroke-width="1.5"/>')
    curve = coords((d, f) for (d, _), f, _ in points)
    add(f'<polyline points="{curve}" fill="none" stroke="{teal}" stroke-width="4"/>')
    for (d, y), _, _ in points:
        dot(X(d), Y(y), "white", orange)
    (d, _), f, (lo, hi) = points[-1]
    label(614, 459, f"{f:.3f} N at {d:g} mm", 26, ink, 700)
    label(614, 493, f"Range {lo:.3f}–{hi:.3f} N with ±{DRIFT:.0%} drift", 21, muted)
    add('</g></svg>')
    return "\n".join(out)


if __name__ == "__main__":
    if sys.argv[1:] == ["--svg"]:
        print(figure(example()))
    elif len(sys.argv) == 1:
        table(example())
    else:
        sys.exit("Usage: python3.13 demo.py [--svg]")
