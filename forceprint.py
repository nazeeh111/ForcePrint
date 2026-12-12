"""ForcePrint v2. Units mm, N, MPa. No hardware I/O."""
import json, math, itertools, hashlib, sys
from pathlib import Path
from functools import lru_cache
from statistics import mean

ROOT = Path(__file__).resolve().parent
E0, TOL, LIMIT = 2200., .10, 5.
TAB, HEIGHT, EXTRA = 16, 3.2, 2
WIDTHS = (6,8,10,12)
# (effective modulus, thickness offset, virtual extension, narrow factor, odd layer factor)
WORLDS = list(itertools.product((1850,2200,2550),(-.12,0,.12),(0,2),(.76,1),(.76,1)))
NOMINAL = (E0,0,0,1,1)
POOL = list(itertools.product((32,52),(6,10),[i/5 for i in range(8,17)]))
ARMS = ('identical','scalar','mechanics','bounded')
CAL_VOLUME = 4600

def read(p):
    return json.loads(Path(p).read_text())

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False).encode()).hexdigest()

def save(p,x):
    Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')

def require(ok,message):
    if not ok:
        raise ValueError(message)

def number(x):
    return type(x) in (int,float) and math.isfinite(x)

def volume(gs):
    return TAB*(16 if len(gs)==1 else 40)*HEIGHT + sum((L+EXTRA)*b*t for L,b,t in gs)

def eb(g,E=E0):
    L,b,t=g
    return E*b*t**3/(4*L**3)

@lru_cache(None)
def stiffness(g,w):
    L,b,t=g
    E,h,c,narrow,odd=w
    if b==6: E*=narrow
    if round(5*t)%2: E*=odd
    # Timoshenko cantilever under transverse point load, nu=.35, rectangular shear factor 5/6
    return 1/(1/eb((L+c,b,t+h),E)+2.7*(L+c)/(E*(5/6)*b*(t+h)))

def strokes(g):
    L,b,t=g
    peak=math.floor(100*min(2, .005*L**2/(1.5*(t+.12)), 4/stiffness(g,(2550,.12,0,1,1))))/100
    return (peak/2,peak)

def noise(f):
    return .01+.03*f

def bounds(g,w):
    return [(f-noise(f),f+noise(f)) for f in (stiffness(g,w)*d for d in strokes(g))]

def matches(gs,ys):
    return [w for w in WORLDS if all(lo<=y<=hi for (lo,hi),y in
             zip((v for g in gs for v in bounds(g,w)),ys))]

def design():
    return [tuple(g) for g in read(ROOT/'results/design.json')['chosen']]

def calibration(gs,ys):
    require(len(ys)==2*len(gs) and all(number(y) and 0<y<LIMIT for y in ys),'invalid readings')
    slopes=[]
    for i,g in enumerate(gs):
        a,b=ys[2*i:2*i+2]
        d,e=strokes(g)
        require(abs(2*a-b)<=.03+.08*b,'nonlinear or inconsistent calibration')
        slopes.append((d*a+e*b)/(d*d+e*e)/eb(g))
    return mean(slopes)

def validate(r):
    require(set(r)=={'curve_mm_N','envelope_mm','material','widths_mm'},'request fields')
    m=r['material']
    require(set(m)=={'name','max_strain','min_thickness_mm','max_volume_mm3'} and
            m['name']=='PLA' and all(number(v) and v>0 for k,v in m.items() if k!='name'),'material constraints')
    xyz=r['envelope_mm']
    require(len(xyz)==3 and all(number(v) and v>0 for v in xyz),'envelope')
    require(r['widths_mm'] and all(number(b) and b in WIDTHS for b in r['widths_mm']),'width')
    pts=r['curve_mm_N']
    require(len(pts)>=3 and pts[0]==[0,0] and all(len(p)==2 and all(map(number,p)) for p in pts),'curve')
    require(all(x<u and y<=v for (x,y),(u,v) in zip(pts,pts[1:])) and
            .2<=pts[-1][1]<=LIMIT and pts[-1][0]<=3,'unsupported curve or load')
    return pts

def candidates(r):
    pts=validate(r)
    X,Y,Z=r['envelope_mm']
    m=r['material']
    if Y<16 or Z<HEIGHT: return
    for L,b,i in itertools.product(range(34,61,2),sorted(set(r['widths_mm'])),range(8,17)):
        g=(L,b,i/5)
        d=pts[-1][0]
        if L+TAB+EXTRA>X or i/5<m['min_thickness_mm'] or volume([g])>m['max_volume_mm3']: continue
        if d/L>.08 or 1.5*(i/5+.12)*d/L**2>min(.006,m['max_strain']): continue
        if stiffness(g,(2550,.12,0,1,1))*d<LIMIT: yield g

def error(pred,actual):
    return max(abs(y-z) for y,z in zip(pred,actual,strict=True))/max(actual)

def band(pts):
    # Necessary and sufficient for a through-origin line on this knot set.
    peak=pts[-1][1]
    return max((y-TOL*peak)/x for x,y in pts[1:]),min((y+TOL*peak)/x for x,y in pts[1:])

def fit(gs,ys):
    # Fit common modulus analytically for each discrete process, profile log residuals.
    best=None
    for h,c,n,o in itertools.product((i/100 for i in range(-15,16,3)),(0,1,2),(.76,.88,1),(.76,.88,1)):
        w=(E0,h,c,n,o)
        z=[math.log(y/f) for y,f in zip(ys,[d*stiffness(g,w) for g in gs for d in strokes(g)])]
        a=max(math.log(1600/E0),min(math.log(2800/E0),mean(z)))
        loss=sum((v-a)**2 for v in z)+.0001*((h/.12)**2+(c/2)**2+((1-n)/.24)**2+((1-o)/.24)**2)
        p=(min(2800,max(1600,E0*math.exp(a))),h,c,n,o)
        if best is None or loss<best[0]: best=(loss,p)
    return best[1]

# Hypothetical residual change between prints. No empirical coverage claim.
DRIFT=.05

def interval(g,possible):
    if not possible: return None
    ks=[stiffness(g,w) for w in possible]
    return (min(ks)*(1-DRIFT),max(ks)*(1+DRIFT))

def compile_request(r,ys,arm='bounded'):
    pts=validate(r)
    require(arm in ARMS,'method')
    gs=design()
    a=calibration(gs,ys)
    possible=matches(gs,ys)
    fit_w=fit(gs,ys) if arm=='mechanics' else None
    info=dict(method=arm,compatible_worlds=len(possible),scalar=a,fit=fit_w,tolerance=TOL)
    def refuse(reason):
        return dict(info,status='refused',reason=reason)
    lo,hi=band(pts)
    if lo>hi: return refuse('curve outside linear family')
    if arm=='bounded' and not possible: return refuse('outside calibration library')
    pool=[]
    for g in candidates(r):
        if arm=='bounded':
            l,u=interval(g,possible)
            k=(l+u)/2
        else:
            k=stiffness(g,fit_w) if fit_w else eb(g)*(1 if arm=='identical' else a)
            l=u=k
        if u*pts[-1][0]>=LIMIT: continue
        score=max(abs(x*v-y) for v in (l,u) for x,y in pts)/pts[-1][1]
        pool.append((score,volume([g]),g,k))
    if not pool: return refuse('no geometry within envelope, strain, volume and load limits')
    score,vol,g,k=min(pool)
    info.update(best_error=score,grid_count=len(pool))
    if score>TOL: return refuse('no robust grid fit' if arm=='bounded' else 'no grid fit')
    limits=interval(g,possible)
    return dict(info,status='proposed',geometry_Lbt_mm=g,volume_mm3=vol,
                predicted_N=[d*k for d,_ in pts],
                library_bounds_N=[[d*limits[0],d*limits[1]] for d,_ in pts] if limits else None)

def freeze(request,ys,method):
    prediction=compile_request(request,ys,method)
    if prediction['status']=='proposed' and prediction['library_bounds_N'] is not None and prediction['library_bounds_N'][-1][1]>=LIMIT:
        prediction=dict(status='refused',method=method,reason='uncertain peak exceeds cap',tolerance=TOL)
    if prediction['status']=='proposed' and prediction['library_bounds_N'] is None:
        prediction=dict(status='refused',method=method,reason='no uncertainty set',tolerance=TOL)
    record=dict(request=request,calibration_Lbt_mm=design(),calibration_N=ys,
                prediction=prediction,settings=read(ROOT/'protocol/settings.json'),
                source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    return dict(record,sha256=digest(record))

if __name__=='__main__':
    if len(sys.argv)!=5: sys.exit('python forceprint.py REQUEST.json READINGS.json METHOD NEW_LOCK.json')
    _,req,obs,method,out=sys.argv
    result=freeze(read(req),read(obs),method)
    with open(out,'x') as f: json.dump(result,f,indent=2,allow_nan=False)
    print(result['sha256'],result['prediction'])
