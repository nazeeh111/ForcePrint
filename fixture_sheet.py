"""Dimensioned jaw and probe setup for the released transfer coupon, in mm."""
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from forceprint import read, require, strokes

design = read('transfer/expanded-design.json')
gs = read('transfer/cad/coupon.check.json')['geometry']
X, Y, Z = read('cad/jaw.check.json')['mm']
require(gs == design['chosen'] and [list(strokes(tuple(g))) for g in gs] == design['strokes'],
        "CAD and measurement protocol differ")
require([X, Y, Z] == [16, 64, 10] and gs == [[30,6,3.2], [30,10,2.2], [32,12,1.6]],
        "update drawing and probe table after geometry changes")
contacts = [(X+L, Y/2+(i-1)*14) for i,(L,b,t) in enumerate(gs)]
Path('output/pdf').mkdir(exist_ok=True, parents=True)
s = canvas.Canvas('output/pdf/Fixture.pdf', pagesize=(612,792), invariant=1)
s.setTitle('Clamp and probe placement for the three-finger coupon')
ink = '#163341'
teal = '#006B66'
amber = '#B44420'
gray = '#D2E3E6'
white = '#FFFFFF'


def box(x, y, w, h, col):
    s.setFillColor(HexColor(col))
    s.rect(x, y, w, h, stroke=0, fill=1)


def text(x, y, value, n=10, col=ink, bold=False):
    s.setFillColor(HexColor(col))
    s.setFont('Helvetica-Bold' if bold else 'Helvetica', n)
    s.drawString(x, y, value)


def mark(x, y, r, col):
    s.setFillColor(HexColor(col))
    s.circle(x, y, r, fill=1, stroke=0)


text(42,753,'MEASUREMENT FIXTURE     /     REVISION 03',10,teal,True)
text(421,753,'mm      /      NOT TO SCALE',9)
text(42,716,'Clamp and probe placement',24,ink,True)
text(42,687,'Plan view    /    Upper jaw removed',12,ink,True)

x0, y0, u = 72, 388, 4.35
box(x0,y0,X*u,Y*u,gray)
box(x0,y0+12*u,X*u,40*u,teal)
for y in (6,58):
    mark(x0+8*u,y0+y*u,2.75*u,ink)
    mark(x0+8*u,y0+y*u,2.42*u,white)
for y in (0,6,12,18,32,46,52,58,64):
    box(x0-4, y0+y*u, 4, .7, ink)
    text(x0-20, y0+y*u-3, str(y), 9)
for x in (0,8,16,50):
    box(x0+x*u,y0-4,.7,4,ink)
    text(x0+x*u-4,y0-16,str(x),9)
for i, ((L,b,t),(xc,yc)) in enumerate(zip(gs, contacts), 1):
    y = y0+yc*u
    box(x0+X*u, y-b*u/2, (L+2)*u, b*u, teal)
    mark(x0+xc*u,y,4.8,white)
    mark(x0+xc*u,y,3.1,amber)
    text(x0+8*u-5,y-3,f'0{i}',9,white,True)
box(x0+X*u,y0-4,1,Y*u+8,ink)
text(42,351,'Jaw origin at lower left. +Y up, +X right, +Z out of page.',9)

text(322,652,'ALUMINUM JAWS   /   MACHINE TWO',10,teal,True)
for i, line in enumerate(['16 × 64 × 10 each. Flat contact faces.',
                          'Through Ø5.5 at (8, 6) and (8, 58).',
                          'Two M5 × 40 screws, washers and nuts.',
                          'Keep hardware clear of the tab and vise.']):
    text(322,630-i*16,line)
text(322,541,'ROLLER CENTERS   /   X, Y',10,amber,True)
for i, ((xc,yc), (_,b,t)) in enumerate(zip(contacts, gs),1):
    y = 536-i*17
    text(322,y,f'0{i}      {xc:g}, {yc:g}',10,ink,True)
    text(414,y,f'Width {b}     Thickness {t:.1f}',10)
text(322,467,'Target     16 + L, 32',10,ink,True)
text(322,447,'L is the free span to the contact line.',10)
text(322,417,'TAB CENTERING   /   Y LIMITS',10,teal,True)
text(322,398,'Coupon     12 to 52       Target     24 to 40')
text(322,380,'Both tabs extend from X = 0 to X = 16.')

text(42,316,'Side view    /    Section through finger 01 before loading',12,ink,True)
L, b, t = gs[0]
box(60,181,80,50,gray)
box(60,231,80,16,teal)
box(60,247,80,50,gray)
box(140,231,(L+2)*5,t*5,teal)
mark(140+L*5,231+t*5+10,10,amber)
box(138+L*5,267,4,26,amber)
text(316,278,'Load downwards (-Z)',10,amber,True)
text(316,258,'Ø4 × 4 rolling contact, axis along Y')
text(155,210,f'{L:g} span + 2 beyond contact',9)
text(79,269,'Top jaw')
text(70,204,'Lower jaw')
text(42,149,'Clamp the full 16 mm tab flush to the jaw edge. Leave the overhang free.',11,ink,True)
text(42,128,'Anchor the lower jaw in a rigid vise. Align front faces within 0.05 mm and check for slip.')
text(42,110,'Tare on each upper face. Measure the two strokes below in finger order.')
text(42,90,'      /      '.join(f'0{i}    {a:.3f}, {b:.3f}' for i,(a,b) in
                             enumerate(design['strokes'], 1)),11,teal,True)
text(42,51,'Unqualified bench prototype     /     Stop at 5 N or any damage     /     See transfer/PROTOCOL.md.',9)
s.showPage()
s.save()
