"""Single-coupon estimator for the virtual PLA panel. Units are mm, N, MPa."""

from itertools import product
from math import erf, exp, inf, log, sqrt


def _stiffness(length, width, thickness, modulus=2200.0):
    ratio = length / thickness
    return modulus * width / (4 * ratio ** 3 + 3.24 * ratio)


def _odd(t):
    return round(5 * t) % 2


def _cov(a, b):
    """Prior covariance of log stiffness left over after the discrete effects."""
    L, w, t = a
    M, v, s = b
    near = exp(-0.5 * (((L - M) / 12) ** 2 + ((t - s) / 0.55) ** 2))
    return (0.135 ** 2                         # shared log modulus
            + 0.027 ** 2 * (w == v)           # width-specific paths
            + 0.018 ** 2 * (_odd(t) == _odd(s))
            + 0.018 ** 2 * (round(5*t) == round(5*s))
            + 0.023 ** 2 * near)              # smooth geometry errors


def _dot(a, b):
    return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]


def _mul(matrix, vector):
    return tuple(_dot(row, vector) for row in matrix)


def _inverse(matrix):
    """Inverse of a positive definite symmetric three-by-three matrix."""
    (a, b, c), (_, d, e), (_, _, f) = matrix
    x, y, z = d*f - e*e, c*e - b*f, b*e - c*d
    det = a*x + b*y + c*z
    cof = ((x, y, z), (y, a*f - c*c, b*c - a*e), (z, b*c - a*e, a*d - b*b))
    return tuple(tuple(v / det for v in row) for row in cof)


def _observations(task):
    readings, variances = [], []
    for i, strokes in enumerate(task["strokes"]):
        cross = info = 0.0
        for d, f in zip(strokes, task["forces"][2*i:2*i+2]):
            precision = 3 / (0.01 + 0.03 * abs(f)) ** 2
            cross += d * f * precision
            info += d * d * precision
        # Treat a finger below sensor resolution as an imprecise observation.
        sd = 1 / sqrt(max(info, 1e-12))
        k = max(cross * sd**2, 0.5 * sd)
        readings.append(log(k))
        variances.append((sd/k)**2 + 0.015**2)
    return readings, variances


def _posterior(task):
    coupon = task["coupon"]
    readings, noise = _observations(task)
    cov = [[_cov(a, b) + (noise[i] if i == j else 0)
            for j, b in enumerate(coupon)] for i, a in enumerate(coupon)]
    precision = _inverse(cov)

    # Mix the planning extremes with partial penalties and intermediate offsets.
    offsets = [(-0.12, .24), (-0.06, .14), (0, .24), (.06, .14), (.12, .24)]
    extensions = [(0, .40), (1, .20), (2, .40)]
    factors = [(log(.76), .32), (log(.88), .18), (0, .50)]
    models = []
    for (h, ph), (c, pc) in product(offsets, extensions):
        errors = [y - log(_stiffness(L+c, b, t+h))
                  for y, (L, b, t) in zip(readings, coupon)]
        states = []
        for (odd, po), (six, ps), (twelve, pt) in product(factors, repeat=3):
            residual = [y - odd*_odd(t) - six*(b == 6) - twelve*(b == 12)
                        for y, (_, b, t) in zip(errors, coupon)]
            coef = _mul(precision, residual)
            q = _dot(residual, coef)
            # Heavy tails soften the influence of out-of-library readings.
            mass = ph * pc * po * ps * pt * (1 + q/8) ** -5.5
            states.append((odd, six, twelve, coef, mass, max(1., (8+q)/11)))
        models.append((h, c, states))
    return precision, models


def _candidates(request, dmax):
    material = request["material"]
    xmax, ymax, zmax = request["envelope_mm"]
    if ymax < 16 or zmax < 3.2:
        return
    for L in (35, 37, 41, 43, 47, 49, 51, 53, 55, 57):
        if L + 18 > xmax or dmax / L > .08:
            continue
        for layers in range(8, 17):
            t = layers / 5
            if t < material["min_thickness_mm"]:
                continue
            if 1.5 * (t+.12) * dmax / L**2 > min(.006, material["max_strain"]):
                continue
            for b in sorted(request["widths_mm"]):
                if 819.2 + (L+2)*b*t > material["max_volume_mm3"]:
                    continue
                if _stiffness(L, b, t+.12, 2550) * dmax < 5:
                    yield (L, b, t)


def propose(task):
    """Maximize estimated joint knot success, with a constrained slope estimate."""
    request = task["request"]
    curve = request["curve_mm_N"]
    dmax, peak = curve[-1]
    if dmax <= 0 or peak <= 0:
        return None
    tol = .1 * peak
    lo = max((f - tol)/d for d, f in curve if d > 0)
    hi = min((f + tol)/d for d, f in curve if d > 0)
    hi = min(hi, (5 - 1e-12) / dmax)
    if lo > hi or hi <= 0:
        return None
    loglo, loghi = (log(lo) if lo > 0 else -inf), log(hi)
    precision, models = _posterior(task)
    best, answer = (-1., -inf), None
    for candidate in _candidates(request, dmax):
        L, b, t = candidate
        odd_layer = _odd(t)
        cross = [_cov(candidate, a) for a in task["coupon"]]
        var = max(0., _cov(candidate, candidate) - _dot(cross, _mul(precision, cross)))
        score = weight = logsum = 0.
        for h, c, states in models:
            base = log(_stiffness(L+c, b, t+h))
            for odd, six, twelve, coef, mass, inflate in states:
                mu = (base + odd*odd_layer + six*(b == 6) + twelve*(b == 12)
                      + _dot(cross, coef))
                # Approximate the remaining uncertainty with a Gaussian.
                scale = sqrt(2 * ((var + .015**2)*inflate + .05**2/3))
                score += mass * (erf((loghi-mu)/scale) - erf((loglo-mu)/scale))
                logsum += mass * mu
                weight += mass
        estimate = exp(logsum / weight)
        rank = (score, -abs(estimate*dmax - peak))
        if rank > best:
            # Keep the reported point estimate feasible even for a long shot.
            inset = min(1e-10 * hi, (hi-lo)/2)
            k = min(hi-inset, max(lo+inset, estimate))
            best, answer = rank, (L, b, t, k)
    return answer
