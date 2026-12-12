"""Flat PLA extrusions per protocol/settings.json. Fixture jaws are machined aluminium.
Custom jaw interfaces per protocol/shop.md. The same drawing is used for both jaws."""
from build123d import Box, Cylinder, Pos, Align, Part, export_step, export_stl, import_step
from forceprint import ROOT,volume,TAB,HEIGHT,EXTRA,require,save
import hashlib,struct,sys
from collections import Counter
from pathlib import Path

# INTERFACE (mm)
jaw_y_mm=64
jaw_z_mm=10
hole_d_mm=5.5
bolt_pitch_mm=52
# DESIGN (mm)
pitch_mm=14
comb_y_mm=40
single_y_mm=16
origin=(Align.MIN,)*3

def interfaces():
    return []  # Custom, no catalog fits

def jaw():
    metal=Box(TAB,jaw_y_mm,jaw_z_mm,align=origin)
    for s in (-1,1):
        metal-=Pos(TAB/2,(jaw_y_mm+s*bolt_pitch_mm)/2,jaw_z_mm/2)*Cylinder(hole_d_mm/2,jaw_z_mm+2)
    return metal

def layout(gs):
    y=single_y_mm if len(gs)==1 else comb_y_mm
    yield (0,0,0,TAB,y,HEIGHT)
    for i,(L,b,t) in enumerate(gs):
        center=y/2+pitch_mm*(i-(len(gs)-1)/2)
        yield (TAB,center-b/2,0,L+EXTRA,b,t)

def block(d):
    x,y,z,a,b,c=d
    return Pos(x,y,z)*Box(a,b,c,align=origin)

def build(gs) -> Part:
    return sum((block(d) for d in layout(gs)),Part())

def checks(s,gs):
    require(s.is_valid and len(s.solids())==1,'invalid or disconnected')
    if gs:
        for d in layout(gs):
            gauge=block(d)
            require(abs((s & gauge).volume-gauge.volume)<.001,'missing beam or tab')
        expected=volume(gs)
        dims=[TAB+EXTRA+max(g[0] for g in gs),16 if len(gs)==1 else 40,HEIGHT]
    else:
        import math
        expected=TAB*jaw_y_mm*jaw_z_mm-2*math.pi*(hole_d_mm/2)**2*jaw_z_mm
        dims=[TAB,jaw_y_mm,jaw_z_mm]
        for y in (6,58):
            intrusion=s & (Pos(8,y,5)*Cylinder(2.74,12))
            require(intrusion is None or intrusion.volume<.001,'bore obstruction')
    require(abs(s.volume-expected)<.001,'volume')
    box=s.bounding_box()
    require(max(map(abs,box.min))<.001 and all(abs(u-v)<.001 for u,v in zip(box.size,dims)),'bounds')
    return list(box.size)

def mesh(p):
    raw=p.read_bytes()
    count=struct.unpack_from('<I',raw,80)[0]
    require(len(raw)==84+50*count,'binary STL length')
    edges=Counter()
    vol=0
    for i in range(count):
        a,b,c=[struct.unpack_from('<fff',raw,96+50*i+12*j) for j in range(3)]
        for edge in ((a,b),(b,c),(c,a)): edges[edge]+=1
        vol+=sum(a[j]*(b[(j+1)%3]*c[(j+2)%3]-c[(j+1)%3]*b[(j+2)%3]) for j in range(3))/6
    require(all(n==1 and edges[b,a]==1 for (a,b),n in edges.items()),'mesh open')
    return vol

def export(name,gs):
    base=Path(name)
    step,stl=[base.with_suffix('.'+ext) for ext in ('step','stl')]
    s=build(gs) if gs else jaw()
    export_step(s,step)
    export_stl(s,stl,tolerance=.005,angular_tolerance=.05)
    loaded=import_step(step)
    dims=checks(loaded,gs)
    v=mesh(stl)
    require(abs(v-loaded.volume)<.0002*loaded.volume,'STL mismatch')
    save(base.with_suffix('.check.json'),dict(mm=dims,step_mm3=loaded.volume,stl_mm3=v,
        solids=1,geometry=gs,sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                                     for p in (step,stl,Path(__file__),ROOT/'forceprint.py')}))
    print(name,dims,v)

if __name__ == '__main__':
    sys.exit('Use python build_cad.py NEW_DIRECTORY for the demo or field.py export for a witnessed target.')
