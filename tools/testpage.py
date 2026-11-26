#!/usr/bin/env python3
"""Generate a print-quality test page as PostScript (A4)."""
W, H = 595.276, 841.89
o = []
a = o.append
a('%!PS-Adobe-3.0')
a(f'%%BoundingBox: 0 0 {W:.0f} {H:.0f}')
a('%%Pages: 1')
a('/Helvetica-Bold findfont 20 scalefont setfont')
a('40 %f moveto (Canon G1010 - Print Quality Test) show' % (H - 60))
a('/Helvetica findfont 9 scalefont setfont')
a('40 %f moveto (queue: ______________   date: __________) show' % (H - 76))

# fine text ladder
a('/Helvetica findfont 10 scalefont setfont')
a('40 %f moveto (Fine text ladder) show' % (H - 100))
y = H - 118
for pt in (4, 5, 6, 7, 8, 9, 10, 11):
    a(f'/Helvetica findfont {pt} scalefont setfont')
    a('40 %f moveto (%dpt The quick brown fox jumps over the lazy dog 1234567 8/8/26) show' % (y, pt))
    y -= pt + 5.5

# hairlines
a('/Helvetica findfont 9 scalefont setfont')
a('40 %f moveto (Hairlines 0.10pt -> 1.00pt  - banding / dot placement) show' % (H - 250))
yy = H - 264
for w in (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0):
    a(f'{w} setlinewidth 40 {yy} moveto {W-40} {yy} lineto stroke')
    a(f'/Helvetica findfont 6 scalefont setfont 4 {yy-2} moveto ({w}) show')
    yy -= 11

# greyscale ramp
a('/Helvetica findfont 9 scalefont setfont')
a('40 %f moveto (Greyscale ramp 0-100%% - 21 steps) show' % (H - 385))
for i in range(21):
    v = i / 20
    a(f'{v:.4f} setgray 40 {H-420} moveto {24.5*(i+1):.2f} {H-420} lineto '
      f'{24.5*(i+1):.2f} {H-455} lineto 40 {H-455} lineto closepath fill')
    a('40 %f moveto' % (H - 420))

# colour ramps
a('0 setgray /Helvetica findfont 9 scalefont setfont')
a('40 %f moveto (CMY ramps - colour mixing) show' % (H - 478))
for row, name in enumerate(('C', 'M', 'Y')):
    base = H - 515 - row * 34
    for i in range(21):
        t = i / 20
        c, m, yy2 = (1 - t, t, t) if name == 'C' else ((t, 1 - t, t) if name == 'M' else (t, t, 1 - t))
        a(f'{c:.4f} {m:.4f} {yy2:.4f} setrgbcolor 40 {base} moveto '
          f'{24.5*(i+1):.2f} {base} lineto {24.5*(i+1):.2f} {base-28} lineto 40 {base-28} lineto closepath fill')
    a(f'0 setgray /Helvetica-Bold findfont 8 scalefont setfont {W-52} {base-18} moveto ({name}) show')

# solid patches
a('0 setgray /Helvetica findfont 9 scalefont setfont')
a('40 %f moveto (Solid patches - ink density) show' % (H - 620))
patches = [(0,0,0,'K'),(1,0,0,'C'),(0,1,0,'M'),(0,0,1,'Y'),
           (0.5,0,0,'50C'),(0,0.5,0,'50M'),(0,0,0.5,'50Y'),(0.5,0.5,0.5,'50K')]
for i, (c, m, yy2, lbl) in enumerate(patches):
    x0 = 40 + i * 62
    a(f'{c} {m} {yy2} setrgbcolor {x0} {H-680} moveto {x0+58} {H-680} lineto '
      f'{x0+58} {H-640} lineto {x0} {H-640} lineto closepath fill')
    a('1 1 1 setrgbcolor' if (c+m+yy2) < 1.2 else '0 0 0 setrgbcolor')
    a(f'/Helvetica-Bold findfont 10 scalefont setfont {x0+29} {H-664} moveto ({lbl}) show')
a('0 setgray')

# fine grid 0.5mm
a('/Helvetica findfont 9 scalefont setfont')
a('40 %f moveto (Fine grid 0.5mm - alignment / linearity) show' % (H - 705))
step = 0.5 / 25.4 * 72
a('0.25 setlinewidth')
n = 0
xx = 40.0
while xx < W - 40:
    a(f'{xx:.2f} {H-724} moveto {xx:.2f} {H-764} lineto stroke'); xx += step; n += 1
yy3 = H - 724
while yy3 > H - 764:
    a(f'40 {yy3:.2f} moveto {W-40} {yy3:.2f} lineto stroke'); yy3 -= step
a('/Helvetica findfont 8 scalefont setfont')
a('40 40 moveto (G1010 open-driver test page - A4 - 600dpi) show')
a('showpage')
open('/tmp/quality_test.ps', 'w').write('\n'.join(o) + '\n')
print('wrote /tmp/quality_test.ps')
