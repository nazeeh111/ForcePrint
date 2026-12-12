"""Design selection, retrospective test, creation of blinded synthetic cases."""
from forceprint import *
from itertools import combinations,product
import csv,random

def csvout(p,rows):
    with open(p,'w',newline='') as f:
        c=csv.DictWriter(f,fieldnames=rows[0].keys())
        c.writeheader()
        c.writerows(rows)

def historical():
    with open('data/virgin.csv') as f:
        head,*rows=csv.reader(f)
    y=list(map(float,head[1:]))
    xs={r[0]:list(map(float,r[1:])) for r in rows}
    k0=eb((100,30,4))
    out=[]
    for a,x in xs.items():
        alpha=sum(i*j for i,j in zip(x,y))/sum(i*i for i in x)/k0
        for b,z in xs.items():
            if a==b: continue
            pred=[alpha*k0*d for d in z]
            err=error(pred,y)
            out.append(dict(cal=a,test=b,alpha=alpha,k_N_mm=k0*alpha,pred_N=pred,
                            raw_error=error([k0*d for d in z],y),error=err,passed=err<=TOL))
    csvout('results/replay.csv',out)
    print(out[:4],sum(r['passed'] for r in out))

def overlap(g,a,b):
    return all(l<=v and u>=s for (l,u),(s,v) in zip(bounds(g,a),bounds(g,b)))

def optimize(drift=DRIFT,prefix=''):
    # A pair counts once per query geometry where no peak request could accept both.
    queries=list(product(range(34,61,2),WIDTHS,[i/5 for i in range(8,17)]))
    pairs=list(combinations(WORLDS,2))
    masks={g:sum(1<<i for i,(a,b) in enumerate(pairs) if overlap(g,a,b)) for g in POOL}
    hist={}
    examples={}
    for g in queries:
        risk=sum(1<<i for i,(a,b) in enumerate(pairs) if
                 max(stiffness(g,a),stiffness(g,b))*(1+drift)*(1-TOL)>min(stiffness(g,a),stiffness(g,b))*(1-drift)*(1+TOL))
        hist[risk]=hist.get(risk,0)+1
        examples[g]=risk
    rows=[]
    for n in (1,2,3):
        for gs in combinations(POOL,n):
            v=volume(gs)
            m=(1<<len(pairs))-1
            for g in gs: m &= masks[g]
            rows.append(dict(gs=gs,volume=v,readings=n*2,eligible=v<=CAL_VOLUME,
                             overlapping=m.bit_count(),risk=sum((m&r).bit_count()*c for r,c in hist.items()),
                             affected=sum(c for r,c in hist.items() if r&m)))
    csvout(f'results/{prefix}search.csv',rows)
    def winner(n):
        return min((r for r in rows if r['eligible'] and len(r['gs'])==n),
                   key=lambda r:(r['risk'],r['affected'],r['overlapping'],r['volume'],r['gs']))
    best=[winner(n) for n in (1,2,3)]
    win=min(best,key=lambda r:(r['risk'],r['affected'],r['overlapping'],r['volume']))
    gs=win['gs']
    mask=(1<<len(pairs))-1
    for g in gs: mask &= masks[g]
    csvout(f'results/{prefix}ambiguity.csv',[dict(L=L,b=b,t=t,conflicts=(mask&m).bit_count())
                                   for (L,b,t),m in examples.items()])
    save(f'results/{prefix}design.json',dict(drift=drift,chosen=gs,strokes=[strokes(g) for g in gs],best=best,
         pairs=len(pairs),queries=len(queries),prior_risk=sum(r.bit_count()*c for r,c in hist.items()),
         eligible=sum(r['eligible'] for r in rows)))
    print(read(f'results/{prefix}design.json'))

def requests():
    base=read('examples/request.json')
    for name,k,X,widths in [('A',.70,70,[8,10,12]),('B',.35,74,[6]),('C',1.25,62,[6,8,10,12])]:
        yield name,dict(base,curve_mm_N=[[d,k*d] for d in (0,.5,1,1.5,2)],envelope_mm=[X,16,3.2],widths_mm=widths)

# Independent test perturbations. Intermediate/off-grid levels and one unmodelled width effect.
MACHINES=[(2200,-.12,2,1,.76),(2200,0,0,1,1),(1850,.12,0,.76,.76),
          (1980,.065,1,.83,.95),(2480,-.09,1.5,.97,.85),(2550,0,2,1,.76)]
def prepare():
    rng=random.Random(11831)
    data={}
    for i,w in enumerate(MACHINES):
        for j in range(2):
            key=f'M{i+1}B{j+1}'
            ys=[round(stiffness(g,w)*d*(1+(.009 if j else -.009)+rng.uniform(-.008,.008)),5)
                for g in design() for d in strokes(g)]
            data[key]=ys
    save('data/cases.json',dict(coupon=design(),displacements=list(map(strokes,design())),
         measured_N=data,requests=dict(requests())))
    save('examples/synthetic.json',data['M2B1'])

if __name__=='__main__':
    historical()
    optimize(0,"stable-")
    optimize()
    prepare()
