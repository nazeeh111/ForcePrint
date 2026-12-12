"""ForcePrint transfer edition. Pure proposals from a single six-reading history."""
from functools import lru_cache
from statistics import mean
from math import exp,log
from itertools import product
from forceprint import (ROOT, read, calibration, validate, number, require, eb, volume,
                        error, strokes, band, LIMIT, TOL, DRIFT, stiffness)
from search import compatible, slope, readings

LENGTHS=(35,37,41,43,47,49,51,53,55,57)
ARMS=('identical','scalar','mechanics','bounded','direct')
SLOTS=(*ARMS,'operator')

def coupon():
    return [tuple(g) for g in read(ROOT/'transfer/expanded-design.json')['chosen']]

def task(request,ys):
    gs=coupon()
    validate(request)
    calibration(gs,ys)
    return dict(request=request,coupon=gs,forces=ys,strokes=list(map(strokes,gs)))

def legal(r):
    pts=validate(r)
    m=r['material']
    X,Y,Z=r['envelope_mm']
    d=pts[-1][0]
    for L,b,i in product(LENGTHS,sorted(set(r['widths_mm'])),range(8,17)):
        g=(L,b,i/5)
        if X<L+18 or Y<16 or Z<3.2 or g[2]<m['min_thickness_mm']: continue
        if volume([g])>m['max_volume_mm3'] or d/L>.08: continue
        if 1.5*(g[2]+.12)*d/L**2>min(.006,m['max_strain']): continue
        if stiffness(g,(2550,.12,0,1,1))*d<LIMIT: yield g

@lru_cache(None)
def profile(gs):
    # Profile E analytically. Cache only the geometry-dependent features.
    return [(w,tuple(map(log,readings(gs,w))),
        .0001*((h/.12)**2+(c/2)**2+sum(((1-z)/.24)**2 for z in (a,b,j))))
        for h,c,a,b,j in product([i/100 for i in range(-15,16,3)],(0,1,2),*(3*[(.76,.88,1)]))
        for w in [(2200,h,c,a,b,j)]]

@lru_cache(None)
def fitted(gs,ys):
    best=None
    y=tuple(map(log,ys))
    for w,base,penalty in profile(gs):
        z=[u-v for u,v in zip(y,base)]
        a=min(log(2800/2200),max(log(1600/2200),sum(z)/6))
        val=sum((u-a)**2 for u in z)+penalty
        if best is None or val<best[0]: best=val,(2200*exp(a),*w[1:])
    return best[1]

def bounds(g,worlds):
    values=[slope(g,w) for w in worlds]
    return (min(values)*(1-DRIFT),max(values)*(1+DRIFT)) if values else None

def choose(t,method,worlds):
    r,gs,ys=t['request'],tuple(map(tuple,t['coupon'])),tuple(t['forces'])
    pts=r['curve_mm_N']
    k_scale=calibration(gs,ys)
    if method=='mechanics': params=fitted(gs,ys)
    if method=='bounded' and not worlds: return None
    pool=[]
    for g in legal(r):
        if method=='bounded':
            ends=bounds(g,worlds)
            k=sum(ends)/2
        else:
            k=slope(g,params) if method=='mechanics' else eb(g)*(k_scale if method=='scalar' else 1)
            ends=(k,k)
        if max(ends)*pts[-1][0]>=LIMIT: continue
        e=max(abs(d*v-f) for d,f in pts for v in ends)/pts[-1][1]
        if e<=TOL: pool.append((e,volume([g]),g,k))
    return (*min(pool)[2],min(pool)[3]) if pool else None

def predict(t,method,external=None,physical=False):
    """Identical feasibility and instrument gates for operator and code."""
    require(method in SLOTS,'unknown arm')
    gs=list(map(tuple,t['coupon']))
    r=t['request']
    pts=validate(r)
    ys=t['forces']
    alpha=calibration(gs,ys)
    worlds=compatible(gs,ys)
    result=dict(method=method,compatible=len(worlds),scalar=alpha)
    def stop(why,status='refused'):
        return dict(result,status=status,reason=why)
    if physical and not worlds: return stop('no supported uncertainty set')
    low,high=band(pts)
    if low>high: return stop('empty slope intersection')
    if not any(legal(r)): return stop('no legal shape')
    answer=external if method in ('operator','direct') else choose(t,method,worlds)
    if answer is None:
        return stop('no supported uncertainty set' if method=='bounded' and not worlds else
                    'no robust fit' if method=='bounded' else 'no proposal')
    if not isinstance(answer,(tuple,list)) or len(answer)!=4 or not all(map(number,answer)):
        return stop('invalid answer','invalid')
    g,k=tuple(answer[:3]),answer[3]
    if g not in legal(r) or g in gs or not low-1e-12<=k<=high+1e-12 or k*pts[-1][0]>=LIMIT:
        return stop('invalid dimensions or prediction','invalid')
    ends=bounds(g,worlds)
    if physical and ends[-1]*pts[-1][0]>=LIMIT: return stop('upper bound at load cap')
    return dict(result,status='proposed',geometry=g,volume_mm3=volume([g]),k=k,
        predicted_N=[d*k for d,_ in pts],
        bounds_N=[[d*v for v in ends] for d,_ in pts] if ends else None,
        worst_error=max(abs(v*d-y) for d,y in pts for v in ends)/pts[-1][1] if ends else None)
