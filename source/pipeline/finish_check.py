"""Check AI-finished images against the plain guide render: has any wall or opening moved?
Usage: python pipeline/finish_check.py <guide.png> <mask.png or -> <out_dir> <finished.png>...
Measures, in the guide and in each finished image, the same structural lines (back-wall corners,
ceiling line, door-frame outline) and reports the shift in cm at the door wall.
For masked (route A) images it also writes a composite that keeps the guide wherever the mask is black."""
import sys, json, os
import numpy as np
from PIL import Image, ImageFilter

W, H = 1920, 1080
PX_PER_M = 287.0            # at the door wall, from door head 2.32 m = 665 px in this view

def gray(im): return np.asarray(im.convert('L').filter(ImageFilter.GaussianBlur(1.2))).astype(float)

def vline(g, x0, x1, y0, y1):
    d = np.abs(np.diff(g[y0:y1, x0:x1], axis=1)).mean(0); return x0 + int(d.argmax()), float(d.max())

def hline(g, x0, x1, y0, y1):
    d = np.abs(np.diff(g[y0:y1, x0:x1], axis=0)).mean(1); return y0 + int(d.argmax()), float(d.max())

def measure(im):
    g = gray(im)
    return {
        'left wall corner x':   vline(g, 395, 475, 90, 190),
        'right wall corner x':  vline(g, 1465, 1545, 90, 190),
        'ceiling line y':       hline(g, 700, 1220, 20, 110),
        'opening left x':    vline(g, 625, 705, 420, 520),
        'opening right x':   vline(g, 1215, 1295, 420, 520),
        'window sill y':        hline(g, 720, 1200, 755, 815),   # only meaningful when the opening has a sill
        'opening head y':    hline(g, 700, 1220, 188, 235),   # narrow band: a curtain rod just above must not be read as the head
    }

def main():
    guide = Image.open(sys.argv[1]).convert('RGB'); mask = sys.argv[2]; out = sys.argv[3]
    ref = measure(guide); rep = {}
    for f in sys.argv[4:]:
        im = Image.open(f).convert('RGB').resize((W, H), Image.LANCZOS)
        name = os.path.basename(f).replace('_raw', '').replace('.png', '')
        if mask != '-' and '_raw' in f:
            m = Image.open(mask).convert('L').filter(ImageFilter.GaussianBlur(2))
            im = Image.composite(im, guide, m)
        im.save(os.path.join(out, name + '_1920.jpg'), quality=92)
        got = measure(im)
        shifts = {k: round((got[k][0] - ref[k][0]) / PX_PER_M * 100, 1) for k in ref}
        weak = [k for k in ref if got[k][1] < 0.35 * ref[k][1]]
        rep[name] = {'shift_cm': shifts, 'max_abs_cm': max(abs(v) for v in shifts.values()), 'line_not_found': weak}
    json.dump(rep, open(os.path.join(out, 'finish_check.json'), 'w'), indent=1)
    for n, r in rep.items(): print(n, 'max', r['max_abs_cm'], 'cm', r['shift_cm'], 'weak:', r['line_not_found'])

main()
