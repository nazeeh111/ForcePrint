"""One-coupon point design. All priors are planning assumptions."""
from itertools import product
from math import erf, exp, log, sqrt


def _slope(g, E=2200, h=0, c=1):
    L, b, t = g
    ratio = (L + c) / (t + h)
    return E * b / (4 * ratio**3 + 3.24 * ratio)


def _features(g):
    L, b, t = g
    return (round(t * 5) % 2, b == 6, b == 12)


def _dot(x, y):
    return sum(a * b for a, b in zip(x, y))


def _cov(g, q, scale):
    # Linearized log-stiffness effects of E, effective thickness and clamp.
    L, b, t = g
    M, w, u = q
    physical = .108**2 + (.09 * 3)**2 / (t * u) + (3 * .84)**2 / ((L + 1) * (M + 1))
    # Residuals shared by the same path, thickness, or penalty class.
    extra = (.016**2 * (b == w) + .013**2 * (t == u)
             + .032**2 * _dot(_features(g), _features(q))
             + .012**2 * (g == q))
    return physical + scale**2 * extra


def _reading(g, strokes, forces):
    # Fit through contact, weighting each reading by its sensor allowance.
    base = _slope(g)
    num = den = 0.
    for d, f in zip(strokes, forces):
        s = .62 * (.01 + .03 * abs(f))
        num += d * f / s**2
        den += d * d / s**2
    if den == 0 or num <= 0:
        return 0., 1e4
    k = num / den
    variance = 1 / (den * k * k)
    return log(k / base), variance


def _whiten(v, root):
    x = []
    for y, row in zip(v, root):
        x.append((y - _dot(row, x)) / row[-1])
    return x


def _fit(task):
    coupon = [tuple(g) for g in task["coupon"]]
    readings = [_reading(g, task["strokes"][i], task["forces"][2*i:2*i+2])
                for i, g in enumerate(coupon)]
    # Smooth the binary planning prior with an intermediate penalty.
    levels = [(0., .55), (log(.76) / 2, .15), (log(.76), .30)]
    fits = []
    # Give an inconsistent coupon a broader residual model.
    for scale, prior in [(1., .85), (2.5, .15)]:
        root = []
        for i, g in enumerate(coupon):
            row = _whiten([_cov(g, q, scale) for q in coupon[:i]], root)
            var = _cov(g, g, scale) + readings[i][1] + (.011 * scale)**2
            root.append(row + [sqrt(var - _dot(row, row))])
        normalizer = log(prior) - sum(log(r[-1]) for r in root)
        for factors in product(levels, repeat=3):
            offsets, weights = zip(*factors)
            y = [r[0] - _dot(_features(g), offsets)
                 for g, r in zip(coupon, readings)]
            residual = _whiten(y, root)
            score = normalizer + sum(map(log, weights)) - .5 * _dot(residual, residual)
            fits.append((score, scale, root, offsets, residual))
    best = max(f[0] for f in fits)
    return coupon, [(exp(score - best), *params) for score, *params in fits
                    if score > best - 25]


def _predict(g, coupon, fits, lower, upper):
    # Integrate the admissible interval under the conditional mixture.
    # Return the conditional mean slope given a successful transfer.
    baseline = log(_slope(g))
    flags = _features(g)
    total = moment = 0.
    previous = None
    for weight, scale, root, offsets, residual in fits:
        if scale != previous:
            cross = _whiten([_cov(g, q, scale) for q in coupon], root)
            var = _cov(g, g, scale) - _dot(cross, cross)
            var += (.011 * scale)**2 + .05**2 / 3
            spread = sqrt(2 * var)
            previous = scale
        mu = baseline + _dot(flags, offsets) + _dot(cross, residual)
        lo, hi = lower - mu, upper - mu
        mass = erf(hi / spread) - erf(lo / spread)
        total += weight * mass
        moment += weight * exp(mu + .5 * var) * (
            erf((hi - var) / spread) - erf((lo - var) / spread))
    return total, moment / total if total else 0.


def propose(task):
    request = task["request"]
    curve = request["curve_mm_N"]
    material = request["material"]
    length, width, height = request["envelope_mm"]
    dmax, peak = curve[-1]
    if width < 16 or height < 3.2 or peak <= 0 or dmax <= 0:
        return None
    lower = max((f - .1 * peak) / d for d, f in curve if d > 0)
    upper = min(min(f + .1 * peak, 5.) / d for d, f in curve if d > 0)
    if lower > upper or lower * dmax >= 5:
        return None
    coupon, fits = _fit(task)
    best = -1.
    result = None
    for L, b, layers in product((35, 37, 41, 43, 47, 49, 51, 53, 55, 57),
                                sorted(request["widths_mm"]), range(8, 17)):
        t = layers / 5
        if L + 18 > length or dmax / L > .08 or t < material["min_thickness_mm"]:
            continue
        if 819.2 + (L + 2) * b * t > material["max_volume_mm3"]:
            continue
        if 1.5 * (t + .12) * dmax / L**2 > min(.006, material["max_strain"]):
            continue
        g = (L, b, t)
        if dmax * _slope(g, 2550, .12, 0) >= 5:
            continue
        score, k = _predict(g, coupon, fits, log(lower), log(upper))
        if score > best:
            if not lower < k < upper:
                k = (lower + upper) / 2
            result = (*g, k)
            best = score
    return result
