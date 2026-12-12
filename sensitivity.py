"""Checks independent of the bit-mask selector and adverse-pair certificate."""
import csv,itertools,math
from pathlib import Path
from engine import coupon,legal,task,predict
from forceprint import (stiffness,strokes,read,save,volume,noise,require,design,DRIFT)
from search import QUERY, WORLD, compatible, readings, slope, conflicts
from study import csvout

def replay():
    with open('data/virgin.csv') as src:
        header,*rows=csv.reader(src)
    y=list(map(float,header[1:]))
    data={r[0]:list(map(float,r[1:])) for r in rows}
    sensitivity=[]
    for a,x in data.items():
        for b,z in data.items():
            if a==b: continue
            # Independent +/-0.2 mm displacement boxes. Dyadic slope bound
            # from bounding numerator and denominator separately.
            k=sum(f*d for f,d in zip(y,x))/sum(d*d for d in x)
            lo=sum(f*(d-.2) for f,d in zip(y,x))/sum((d+.2)**2 for d in x)
            hi=sum(f*(d+.2) for f,d in zip(y,x))/sum((d-.2)**2 for d in x)
            # Here every derivative has negative sign throughout the box if
            # y_i < 2*(x_i-.2)*lo. Then tighter bounds occur at opposite corners.
            require(all(f<2*(d-.2)*lo for f,d in zip(y,x)),'nonmonotone slope')
            def corner(d):
                return sum(f*(s+d) for f,s in zip(y,x))/sum((s+d)**2 for s in x)
            lo,hi=corner(.2),corner(-.2)
            e=max(abs(k*d-f) for f,d in zip(y,z))/max(y)
            upper=max(max(abs(lo*(d-.2)-f),abs(hi*(d+.2)-f)) for f,d in zip(y,z))/max(y)
            sensitivity.append(dict(cal=a,test=b,error=e,slope=k,low=lo,high=hi,box_error=upper,
                                    robust=upper<=.1))
    csvout('transfer/displacement.csv',sensitivity)
    print('historical',sensitivity[0],sum(x['robust'] for x in sensitivity))

def profile():
    gs=coupon()
    detailed=[]
    for label,group in [('old',design()),('short',list(map(tuple,read('transfer/base-design.json')['chosen']))),('expanded',gs)]:
        signals={w:readings(group,w) for w in WORLD}
        for factor in [.5,1,1.5]:
            left=[(a,b) for a,b in itertools.combinations(WORLD,2) if all(
              max(u-factor*noise(u),v-factor*noise(v)) <= min(u+factor*noise(u),v+factor*noise(v))+1e-11
              for u,v in zip(signals[a],signals[b]))]
            for drift in (0,.05,.10):
                counts=[sum(conflicts(g,p,drift) for p in left) for g in QUERY]
                detailed.append(dict(coupon=label,noise_multiplier=factor,drift=drift,
                                 pairs=len(left),conflicts=sum(counts),affected=sum(c>0 for c in counts)))
    csvout('transfer/sensitivity.csv',detailed)
    for x in detailed:
        if x['noise_multiplier']==1 and x['drift']==.05: print(x)

def adversary():
    gs=coupon()
    # Unseen 8 mm path penalty gives identical calibration for all six forces.
    w=(2200,0,0,1,1,1)
    ys=readings(gs,w)
    base=read('examples/request.json')
    r=dict(base,widths_mm=[8])
    t=task(r,ys)
    p=predict(t,'bounded',physical=True)
    require(p['status']=='proposed','expected a hidden-path example')
    g=p['geometry']
    def k(g,world): return slope(g,w)*(.76 if world and g[1]==8 else 1)
    require(all(k(h,True)==k(h,False) for h in gs),'leak')
    mismatch=max(abs(y-k(g,True)*d) for d,y in r['curve_mm_N'])/1.4
    require(mismatch>.10,'expected failure')
    save('transfer/blindspot.json',dict(task=t,prediction=p,hypothesis='Only width 8 suffers a 24% path penalty',
        nominal_N=[k(g,False)*d for d,_ in r['curve_mm_N']],counterexample_N=[k(g,True)*d for d,_ in r['curve_mm_N']],
        error=mismatch,irreducible=.24/1.76))
    # Construct a within-library ambiguous request where either single world
    # admits a solution under drift, but their intersection does not.
    for pair in read('transfer/expanded-pairs.json'):
        worlds=list(map(tuple,pair.values()))
        a,b=[readings(gs,w) for w in worlds]
        obs=[(max(i-noise(i),j-noise(j))+min(i+noise(i),j+noise(j)))/2 for i,j in zip(a,b)]
        if len(compatible(gs,obs))!=2: continue
        for width in (6,8,10,12):
            r=dict(base,widths_mm=[width],envelope_mm=[75,16,3.2])
            geometries=list(legal(r))
            ranges=[(g,*[slope(g,w)*2 for w in worlds]) for g in geometries]
            for step in range(40,751):
                peak=step/200
                def err(f): return max(abs(.95*f-peak),abs(1.05*f-peak))/peak
                single=[min((err(v[j]),v[0]) for v in ranges) for j in (1,2)]
                joint=min((max(err(x),err(y)),g) for g,x,y in ranges)
                if max(z[0] for z in single)<.10 and joint[0]>.101:
                    r['curve_mm_N']=[[0,0],[1,peak/2],[2,peak]]
                    t=task(r,obs)
                    pred=predict(t,'bounded',physical=True)
                    require(pred['status']=='refused','must refuse')
                    save('transfer/impossibility.json',dict(worlds=worlds,task=t,prediction=pred,
                      legal=len(ranges),best_each=single,best_joint=joint,peak_force_by_geometry=ranges))
                    print('in-library',single,joint,peak,width)
                    return
    raise AssertionError('no witness')

if __name__=='__main__':
    replay()
    adversary()
    profile()
