"""Exact finite design search, including transfer hazards on the widest line pattern."""
from itertools import combinations, product
from functools import lru_cache
from collections import Counter
from pathlib import Path
from forceprint import (WORLDS, WIDTHS, stiffness, strokes, volume, DRIFT, TOL, noise,
                        design, save, CAL_VOLUME, require)
from study import csvout

# Extended worlds include a penalty only on the widest path. This was a known
# counterexample in the previous panel. It is not a discovered material law.
WORLD = [(*w,wide) for w in WORLDS for wide in (1,.76)]
QUERY = list(product(range(34,61,2),WIDTHS,[i/5 for i in range(8,17)]))
CANDIDATES = list(product((30,32,39,45,52,59),(6,10,12),[i/5 for i in range(8,17)]))
OUT = Path('transfer')

@lru_cache(None)
def slope(g,w):
    return stiffness(g,w[:5]) * (w[5] if g[1]==12 else 1)

def readings(gs,w):
    return [slope(g,w)*d for g in gs for d in strokes(g)]

def compatible(gs,ys,worlds=WORLD):
    return [w for w in worlds if all(abs(y-f)<=noise(f)+1e-11 for y,f in
                       zip(ys,readings(gs,w),strict=True))]

def conflicts(g,worlds,drift=DRIFT):
    ks=[slope(g,w) for w in worlds]
    return max(ks)*(1+drift)*(1-TOL)>min(ks)*(1-drift)*(1+TOL)

def analyze(worlds,tag):
    pairs=list(combinations(range(len(worlds)),2))
    # Nonnegative slopes imply that the larger displacement has the tighter
    # separation criterion. Two strokes are still required to audit linearity.
    def mask(g,kind):
        ks=[slope(g,w) for w in worlds]
        if kind=='read':
            fs=[k*strokes(g)[-1] for k in ks]
            flags=(abs(fs[i]-fs[j])<=.02+.03*(fs[i]+fs[j])+1e-11 for i,j in pairs)
        else:
            flags=(max(ks[i],ks[j])*1.05*.90>min(ks[i],ks[j])*.95*1.1 for i,j in pairs)
        return int(''.join('1' if f else '0' for f in flags),2)
    risk={g:mask(g,'target') for g in QUERY}
    patterns=Counter(risk.values())
    masks={g:mask(g,'read') for g in CANDIDATES}
    full=(1<<len(pairs))-1
    @lru_cache(None)
    def rate(m):
        counts=[((m&r).bit_count(),freq) for r,freq in patterns.items()]
        return (sum(k*c for k,c in counts),sum(c for k,c in counts if k),m.bit_count())
    def rank(gs):
        m=full
        for g in gs: m&=masks[g]
        return (*rate(m),round(volume(gs),5),gs)
    best=[]
    for n in (1,2,3):
        eligible=0
        winner=None
        for gs in combinations(CANDIDATES,n):
            if volume(gs)>CAL_VOLUME: continue
            eligible+=1
            winner=min(winner,rank(gs)) if winner else rank(gs)
        best.append(dict(eligible=eligible,rank=winner))
    win=min(r['rank'] for r in best)
    gs=win[-1]
    m=full
    for g in gs: m&=masks[g]
    csvout(OUT/(tag+'-ambiguity.csv'),[dict(L=g[0],b=g[1],t=g[2],conflicts=(m&r).bit_count())
                                     for g,r in risk.items()])
    remain=[dict(a=worlds[i],b=worlds[j]) for index,(i,j) in enumerate(pairs)
            if m & (1<<(len(pairs)-1-index))]
    save(OUT/(tag+'-pairs.json'),remain)
    report=dict(worlds=len(worlds),pairs=len(pairs),queries=len(QUERY),prior=rate(full),
                candidates=len(CANDIDATES),rank_order=['conflicts','shapes','pairs','mm3','geometry'],
                original=rank(design()),best=best,chosen=gs,strokes=list(map(strokes,gs)))
    save(OUT/(tag+'-design.json'),report)
    print(tag,best,flush=True)
    return report

if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    basic=analyze(WORLD[::2],'base')
    require(basic['original'][:3]==(364,56,65),'legacy design mismatch')
    extended=analyze(WORLD,'expanded')
