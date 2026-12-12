"""Prospective paired trials. No data collection or printer control."""
import csv,datetime,hashlib,math,sys
from pathlib import Path
from engine import choose,coupon,task,predict,SLOTS
from search import readings
from forceprint import validate, read, require, digest, error, number, TOL
from challenge import now,write

PLAN=dict(max_error=TOL,hysteresis=.15,wear=.1,max_force_N=5,cycles=100,
          readings=6,calibration_jobs=1,target_jobs=1,max_cal_mm3=4600)
SOURCES=['engine.py','forceprint.py','search.py','field.py','schedule.py','panel_audit.py','cad_model.py',
         'transfer/expanded-design.json','transfer/cad/coupon.stl','protocol/settings.json',
         'transfer/PROTOCOL.md','protocol/shop.md','protocol/comparison.md','challenge.py','study.py',
         'protocol/requests.json','examples/request.json']
COSTS=('cal_labor_min','design_min','target_labor_min','cal_print_min','target_print_min',
       'cal_g','target_g','purge_scrap_g','consumables_usd','compute_usd')
SHARED=('purge_scrap_g','consumables_usd','compute_usd')

def area(x,y):
    return sum((b-a)*(u+v)/2 for a,b,u,v in zip(x,x[1:],y,y[1:]))

def same_curve(a,b):
    """Compare piecewise linear orders on every breakpoint of both."""
    if a[-1][0]!=b[-1][0]: return False
    def interp(x,curve):
        for (l,f),(r,g) in zip(curve,curve[1:]):
            if l<=x<=r: return f+(g-f)*((x-l)/(r-l))
    return all(abs(interp(x,b)-y)<=1e-9 for x,y in a) and all(
               abs(interp(x,a)-y)<=1e-9 for x,y in b)

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def iso(s):
    t=datetime.datetime.fromisoformat(s)
    require(t.tzinfo is not None,'missing timezone')
    return t

def wrap(obj):
    return dict(obj,sha256=digest(obj))
def verify(obj,expected):
    payload=dict(obj)
    require(payload.pop('sha256')==expected==digest(payload),'wrong commitment')

def register(meta,r,stamp=None):
    validate(r)
    require(set(meta)-{'excluded_Lbt_mm'}=={'id','shop','printer_serial','lot','profile_sha256','fabricator','assessor',
                       'method','source','request_author','challenge'},'registration fields')
    require(all(type(v)==str and v.strip() and v==v.strip()
                for k,v in meta.items() if k!='excluded_Lbt_mm'),'blank or padded registration')
    blocked=meta.get('excluded_Lbt_mm',[])
    require(isinstance(blocked,list) and all(isinstance(g,list) and len(g)==3 and
            all(number(v) and v>0 for v in g) for g in blocked),'invalid excluded geometry')
    require(meta['source'] in ['physical','simulation'] and meta['method'] in SLOTS,'track')
    require(meta['challenge'] in ('pair','panel','shop'),'unknown challenge')
    require(meta['fabricator'].casefold()!=meta['assessor'].casefold(),'independent assessor')
    require(len(meta['profile_sha256'])==64 and all(x in '0123456789abcdef' for x in meta['profile_sha256']),'profile hash')
    if meta['challenge']=='shop':
        from challenge import requests
        old=[read('examples/request.json'),*read('protocol/requests.json').values(),*requests().values()]
        require(all(not same_curve(r['curve_mm_N'],s['curve_mm_N']) for s in old),'need new shop curve')
    if meta['challenge']=='panel':
        require(r in read('protocol/requests.json').values(),'unknown panel request')
    plan=dict(meta=meta,request=r,created=stamp or now(),thresholds=dict(PLAN),coupon=coupon(),
              settings=read('protocol/settings.json'),sources={p:sha(p) for p in SOURCES})
    if meta['method']=='identical':
        # choose() validates its input even though this arm ignores the forces.
        nominal=readings(plan['coupon'],(2200,0,0,1,1,1))
        plan['before_calibration_Lbtk']=choose(task(r,nominal),'identical',[])
    return wrap(plan)

def seal(plan,expected,ys,entry=None,stamp=None):
    verify(plan,expected)
    require(digest(register(plan['meta'],plan['request'],plan['created']))==digest(plan),'registration inputs changed')
    method=plan['meta']['method']
    require(method in ('operator','direct') or entry is None,'unexpected manual entry')
    if ys is None:
        p=dict(status='cal_failed',reason='unavailable coupon')
    else:
        try:
            values=ys
            if plan['meta']['source']=='physical':
                require(isinstance(ys,dict) and set(ys)=={'N','u_N'},'physical readings and bounds')
                values=ys['N']
                # To include any true f in [y-u,y+u], use its lower endpoint
                # in the planning noise allowance .01 + .03*f.
                require(isinstance(values,list) and isinstance(ys['u_N'],list)
                        and len(values)==len(ys['u_N'])==6 and all(
                        number(y) and number(u) and 0<u<y and y+u<PLAN['max_force_N']
                        and 1.03*u<=.01+.03*y for y,u in zip(values,ys['u_N'])),
                        'calibration uncertainty')
            t=task(plan['request'],values)
        except (ValueError,TypeError):
            p=dict(status='cal_failed',reason='invalid calibration')
        else:
            p=predict(t,method,entry,physical=True)
            if p['status']=='proposed' and method=='identical':
                require(tuple(plan['before_calibration_Lbtk'])==(*p['geometry'],p['k']),'nominal CAD changed')
            if p['status']=='proposed' and list(p['geometry']) in plan['meta'].get('excluded_Lbt_mm',[]):
                p=dict(status='refused',reason='development geometry')
    created=stamp or now()
    require(iso(created)>iso(plan['created']),'calibration chronology')
    return wrap(dict(plan=plan,created=created,forces=ys,entry=entry,prediction=p))

def verify_lock(lock,expected):
    verify(lock,expected)
    plan=lock['plan']
    require(digest(seal(plan,plan['sha256'],lock['forces'],lock['entry'],lock['created']))==digest(lock),'changed forecast')

def trace(path,pts):
    with open(path,newline='') as src:
        reader=csv.DictReader(src)
        require(reader.fieldnames==['cycle','branch','knot','seconds','mm','N','u_N'],'trace header')
        rows=list(reader)
    n=len(pts)
    require(len(rows)==PLAN['cycles']*(2*n-1) and all(None not in r for r in rows),'missing or extra knots or fields')
    previous=-1
    cycles=[]
    for c in range(1,PLAN['cycles']+1):
        data=[]
        for j in range(2*n-1):
            r=rows[(c-1)*(2*n-1)+j]
            k=j if j<n else 2*n-2-j
            require((r['cycle'],r['branch'],r['knot'])==(str(c),'up' if j<n else 'down',str(k)),'knot order')
            t,x,f,u=map(float,(r['seconds'],r['mm'],r['N'],r['u_N']))
            require(all(map(math.isfinite,(t,x,f,u))) and t>previous and t>=0,'sample time')
            require(abs(x-pts[k][0])<=.003 and 0<=f<PLAN['max_force_N'] and 0<u<=.01+.03*f,'travel, load or uncertainty')
            previous=t
            data.append((f,u))
        cycles.append((data[:n],data[n-1:][::-1]))
    return cycles

def metrics(pts,p,cycles):
    x,y=zip(*pts)
    a,b=cycles[0]
    c=cycles[-1][0]
    f,u=zip(*a)
    work=lambda series,sign:area(x,[max(0,v+sign*e) for v,e in series])
    alo,ahi=work(a,-1),work(a,1)
    require(alo>0 and f[-1]>u[-1],'insufficient load')
    e=error(f,y)
    upper=max(abs(v-w)+s for v,w,s in zip(f,y,u))/max(y)
    hyst=abs(1-work(b,0)/work(a,0))
    wear=abs(c[-1][0]/f[-1]-1)
    h_upper=max(abs(1-work(b,-1)/ahi),abs(1-work(b,1)/alo))
    w_upper=max(abs(1-max(0,c[-1][0]-c[-1][1])/(f[-1]+u[-1])),
                abs(1-(c[-1][0]+c[-1][1])/(f[-1]-u[-1])))
    ok=e<=TOL and hyst<=PLAN['hysteresis'] and wear<=PLAN['wear']
    robust=ok and upper<=TOL and h_upper<=PLAN['hysteresis'] and w_upper<=PLAN['wear'] and all(
        v+s<PLAN['max_force_N'] for pair in cycles for branch in pair for v,s in branch)
    return dict(success=e<=TOL,error=e,forecast_error=error(p['predicted_N'],f),hysteresis=hyst,wear=wear,
                coverage=all(l<=v<=h for v,(l,h) in zip(f,p['bounds_N'])),qualified=ok,
                interval_overlap=all(l<=v+s and h>=v-s for v,s,(l,h) in zip(f,u,p['bounds_N'])),
                error_upper=upper,hysteresis_upper=h_upper,wear_upper=w_upper,
                evidence='within_bounds' if robust else 'indeterminate' if ok else 'failed')

def score(lock,expected,record):
    verify_lock(lock,expected)
    meta=lock['plan']['meta']
    require(record['ticket']==meta['id'] and record['lock']==expected,'wrong assignment')
    outcome=record['outcome']
    p=lock['prediction']
    require(outcome in (['complete','print_failed','test_failed'] if p['status']=='proposed'
                        else [p['status']]),'wrong status')
    cost=record['cost']
    require(set(cost)==set(COSTS) and all(number(v) and v>=0 for v in cost.values()),'missing cost')
    require(cost['cal_labor_min']>0,'calibration cost')
    if outcome!='cal_failed': require(cost['cal_g']>0 and cost['cal_print_min']>0,'calibration material')
    if outcome in ('complete','test_failed'):
        require(cost['target_g']>0 and cost['target_print_min']>0,'target costs')
    if outcome in ('complete','test_failed','print_failed'):
        require(cost['target_labor_min']>0 and iso(record['target_start'])>iso(lock['created']),'target start or labor')
    else:
        require(not (record.get('target_start') or cost['target_g'] or cost['target_print_min'] or cost['target_labor_min']),'no target permitted')
    if meta['challenge']=='panel':
        shared=record.get('shared_calibration',{})
        require(set(shared)==set(SHARED) and all(number(v) and 0<=v<=cost[k] for k,v in shared.items()),
                'calibration cost split')
    require(record['notes'].strip() and record['audit_sha256']==sha(record['audit_file']),'audit trail')
    out=dict(id=meta['id'],source=meta['source'],method=meta['method'],outcome=outcome,success=False,
             qualified=False,evidence='unavailable',cost=cost,labor_min=sum(cost[k] for k in
             ('cal_labor_min','target_labor_min','design_min')),machine_min=cost['cal_print_min']+cost['target_print_min'])
    if outcome=='complete':
        require(sha(record['trace_file'])==record['trace_sha256'],'wrong trace')
        pts=lock['plan']['request']['curve_mm_N']
        out.update(metrics(pts,p,trace(record['trace_file'],pts)))
    out['waste_g']=cost['cal_g']+cost['purge_scrap_g']+(0 if out['qualified'] else cost['target_g'])
    out['conservative_waste_g']=cost['cal_g']+cost['purge_scrap_g']+(
        0 if out['evidence']=='within_bounds' else cost['target_g'])
    return out

def main(cmd,*args):
    if cmd=='register':
        meta,req,dest=args
        out=register(read(meta),read(req))
    elif cmd=='seal':
        path,expected,obs,dest,*entry=args
        out=seal(read(path),expected,None if obs=='-' else read(obs),read(entry[0]) if entry else None)
    elif cmd=='export':
        path,expected,stem=args
        lock=read(path)
        verify_lock(lock,expected)
        require(lock['prediction']['status']=='proposed','no target authorized')
        require(not any(Path(stem).with_suffix(s).exists() for s in ['.step','.stl','.check.json']),'existing export')
        from cad_model import export
        return export(stem,[lock['prediction']['geometry']])
    elif cmd=='score':
        path,expected,rec,dest=args
        out=score(read(path),expected,read(rec))
    else: raise ValueError('register, seal, export or score')
    write(dest,out)
    print(out.get('sha256',out),out.get('prediction',''))

if __name__=='__main__': main(*sys.argv[1:])
