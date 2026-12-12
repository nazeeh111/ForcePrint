"""Frozen virtual transfer challenge. An assignment includes its own whole coupon."""
from pathlib import Path
import copy,csv,datetime,hashlib,json,math,random,sys
from statistics import mean
import engine
from forceprint import read,volume,require,digest,strokes,design,TOL
from search import readings,WORLD,QUERY,CANDIDATES
from study import MACHINES, csvout

ROOT=Path('transfer')
FILES=['engine.py','search.py','forceprint.py','study.py','challenge.py','transfer/direct.py',
       'transfer/contest.md','transfer/expanded-design.json','protocol/settings.json','results/design.json']
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def write(path,obj):
    with Path(path).open('x') as f:
        json.dump(obj,f,sort_keys=True,separators=(',',':'),allow_nan=False)
        f.write('\n')

def hashes():
    return {p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in FILES}

def requests():
    # Procedural study requests. No external shop input.
    base=read('examples/request.json')
    rows=[('fine',.29,2.25,75,[6,8],.00),('medium',.82,1.80,71,[8,10,12],.03),
          ('firm',1.55,1.25,65,[10,12],-.035),('wide',.52,2.1,75,[12],0)]
    return {name:dict(base,curve_mm_N=[[round(d*i/4,6),round(k*d*i/4*(1+bow*(1-i/4)),7)]
                for i in range(5)],envelope_mm=[X,16,3.2],widths_mm=widths)
            for name,k,d,X,widths,bow in rows}

def population():
    rng=random.Random(630002)
    profiles={}
    for i in range(12):
        # First six near library centers, other six deliberately misspecified.
        if i<6:
            base=WORLD[[3,22,49,86,107,134][i]]
            w=(base[0]+rng.uniform(-12,12),*base[1:])
        else:
            w=(rng.uniform(1870,2520),rng.uniform(-.11,.11),rng.uniform(.1,1.9),
               *[rng.uniform(.77,1.03) for _ in range(3)])
        require(w not in WORLD and w[:5] not in MACHINES,'machine leak')
        for j in range(2):
            shift=rng.uniform(-.007,.007)
            require(abs(shift)!=.009,'lot leak')
            profiles[f'H{i+1:02}-L{j+1}']=dict(w=w,lot=shift,
              group='near' if i<6 else 'shift',width8=1 if i<6 else rng.uniform(.79,1.04),
              exponent=0 if i<6 else rng.uniform(-.19,.16))
    require(len(set(v['lot'] for v in profiles.values()))==24,'duplicate lot')
    return profiles

def block(key,name,profile):
    job=random.Random('fpt-control-'+key+'-'+name)
    return dict(noise=[job.uniform(-.006,.006) for i in range(6)],
                drift=job.uniform(-.045,.045))

def forces(gs,p,b):
    return [round(f*(1+p['lot'])*(1+e),6) for f,e in zip(readings(gs,p['w']),b['noise'])]

def truth(g,p,b,d):
    # Independently implemented compliance with smooth span trend and width8 effect.
    L,B,t=g
    E,h,c,a,j,u=p['w']
    effective=E*(a if B==6 else u if B==12 else p['width8'] if B==8 else 1)
    effective*=j if int(round(5*t))%2 else 1
    I=B*(t+h)**3/12
    A=B*(t+h)
    G=effective/2.7
    compliance=(L+c)**3/(3*effective*I)+(L+c)/((5/6)*A*G)
    factor=(1+p['lot'])*(1+b['drift'])*(L/32)**p['exponent']
    return [x*factor*(1+.9*(x/L)**2)/compliance for x in d]

def seal(folder):
    from transfer.direct import propose
    folder.mkdir(parents=True,exist_ok=False)
    profiles=population()
    req=requests()
    require(not any(g in QUERY or g in CANDIDATES for r in req.values() for g in engine.legal(r)),'geometry leak')
    sources=hashes()
    data=[]
    for key,p in profiles.items():
        for name,r in req.items():
            b=block(key,name,p)
            for label,gs in [('original',design()),('expanded',engine.coupon())]:
                t=dict(request=r,coupon=[list(g) for g in gs],forces=forces(gs,p,b),
                       strokes=[list(strokes(g)) for g in gs])
                external=propose(copy.deepcopy(t))
                preds={m:engine.predict(t,m,external) for m in engine.ARMS}
                data.append(dict(case=key,request=name,coupon=label,task=t,submission=external,predictions=preds))
    require(hashes()==sources,'code changed during lock')
    bundle=dict(time=now(),mode='simulation',missing=['operator'],threshold=TOL,profiles=profiles,
                sources=sources,records=data,arms=engine.ARMS)
    write(folder/'forecasts.json',bundle)
    write(folder/'receipt.json',dict(time=bundle['time'],sha256=digest(bundle)))
    print('Frozen',len(data)*len(engine.ARMS),digest(bundle))

def evaluate(folder):
    bundle=read(folder/'forecasts.json')
    receipt=read(folder/'receipt.json')
    require(receipt['sha256']==digest(bundle) and bundle['sources']==hashes(),'release mismatch')
    rows=[]
    for row in bundle['records']:
        key,name=row['case'],row['request']
        p=bundle['profiles'][key]
        b=block(key,name,p)
        t=row['task']
        x,y=zip(*t['request']['curve_mm_N'])
        for m,z in row['predictions'].items():
            q=dict(case=key,machine=key.split('-')[0],group=p['group'],request=name,coupon=row['coupon'],
                   arm=m,status=z['status'],reason=z.get('reason'),cal_mm3=volume(t['coupon']),
                   target_mm3=0,geometry=None,expected=None,actual=None,error=None,forecast_error=None,
                   success=False,covered=None)
            if z['status']=='proposed':
                g=z['geometry']
                f=truth(g,p,b,x)
                e=max(abs(a-v) for a,v in zip(f,y))/max(y)
                q.update(geometry=g,expected=z['predicted_N'],actual=f,error=e,
                         forecast_error=max(abs(a-v) for a,v in zip(f,z['predicted_N']))/max(f),
                         target_mm3=z['volume_mm3'],success=e<=TOL and max(f)<5,
                         covered=all(l<=a<=u for a,(l,u) in zip(f,z['bounds_N'])) if z['bounds_N'] else None)
            q['waste_mm3']=q['cal_mm3']+(0 if q['success'] else q['target_mm3'])
            rows.append(q)
    require(len(rows)==960 and len({(r['case'],r['request'],r['arm'],r['coupon']) for r in rows})==960,'missing trial')
    csvout(folder/'all.csv',rows)
    summary=[]
    for label in ['original','expanded']:
        for group in ['all','near','shift']:
            for m in engine.ARMS:
                s=[r for r in rows if r['coupon']==label and r['arm']==m and (group=='all' or r['group']==group)]
                attempted=[v for v in s if v['actual']]
                coverage=[r['covered'] for r in attempted if r['covered'] is not None]
                avg=lambda k:mean(r[k] for r in attempted) if attempted else None
                summary.append(dict(coupon=label,group=group,arm=m,n=len(s),pass_n=sum(r['success'] for r in s),
                  refusal=sum(r['status']=='refused' for r in s),invalid=sum(r['status']=='invalid' for r in s),
                  conditional_error=avg('error'),forecast_error=avg('forecast_error'),covered=sum(coverage),
                  with_interval=len(coverage),waste_mm3=mean(r['waste_mm3'] for r in s)))
    csvout(folder/'summary.csv',summary)
    # Paired difference in success vs scalar, resampling whole machine clusters.
    comp=[]
    for m in engine.ARMS:
        for comparison in ('vs scalar','vs original coupon'):
            diffs=[]
            for machine in sorted({r['machine'] for r in rows}):
                def rate(label,a):
                    return mean(r['success'] for r in rows if r['machine']==machine and r['arm']==a and r['coupon']==label)
                diffs.append(rate('expanded',m)-(rate('expanded','scalar') if comparison=='vs scalar' else rate('original',m)))
            rng=random.Random(918)
            boot=sorted(sum(rng.choices(diffs,k=12))/12 for _ in range(10000))
            comp.append(dict(arm=m,comparison=comparison,delta=mean(diffs),lo=boot[249],hi=boot[9749],machine_deltas=diffs))
    csvout(folder/'contrasts.csv',comp)
    write(folder/'reveal.json',dict(time=now(),sha256=receipt['sha256'],outcome_file_sha256=hashlib.sha256((folder/'all.csv').read_bytes()).hexdigest()))

if __name__=='__main__':
    cmd,folder=sys.argv[1:]
    {'seal':seal,'score':evaluate}[cmd](Path(folder))
