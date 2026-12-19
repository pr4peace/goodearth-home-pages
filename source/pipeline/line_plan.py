"""A plain line plan of a home, drawn from its shell (no AI): walls as ink outlines, windows and doors marked, the fit-out as thin lines.
usage: line_plan.py <home dir> <plan labels json> <out.png> [width px, default 2720] [frame px of the label fit, default 1920]
It is drawn in the same pixel frame as the finished plan (the labels json from build_shell gives the drawing-to-pixel fit, as key_plan.py does), so
it drops into the page wherever the finished plan is placed. Transparent outside the home; the inside is a light paper fill so the map does not show through.
(Prashanth, 19 Dec 2026, "where it sits" 4.4: a plain line plan.)"""
import sys, json, math
from PIL import Image, ImageDraw
home, lab, out = sys.argv[1:4]; W = int(sys.argv[4]) if len(sys.argv) > 4 else 2720; FR = int(sys.argv[5]) if len(sys.argv) > 5 else 1920
S = json.load(open(home + '/shell.json')); T = S['transform']; k = W / FR; H = round(W * 1530 / 2720)
L = [l for l in json.load(open(lab)) if l.get('px')]
def fit(i):
    xs = [l['at'][i] for l in L]; ys = [l['px'][i] for l in L]; n = len(L); mx = sum(xs) / n; my = sum(ys) / n
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs); return my - b * mx, b
(ax, bx), (ay, by) = fit(0), fit(1)
c, s = math.cos(math.radians(-T['rot_deg'])), math.sin(math.radians(-T['rot_deg'])); ox, oy = T['origin_dxf_cm']
def px(p):      # shell metres -> picture pixels
    X = ox + (c * p[0] - s * p[1]) / T['scale'] / 1.0; Y = oy + (s * p[0] + c * p[1]) / T['scale'] / 1.0
    return ((ax + bx * X) * k, (ay + by * Y) * k)
SS = 2; im = Image.new('RGBA', (W * SS, H * SS), (255, 255, 255, 0)); d = ImageDraw.Draw(im)
INK = (40, 38, 36, 255); FILL = (244, 241, 232, 255); lw = lambda w: max(1, round(w * k * SS))
poly = lambda pts: [(x * SS, y * SS) for x, y in (px(p) for p in pts)]
# floors: every room's outline filled with paper, so the plan is a solid shape on the map
for n, r in S['rooms'].items():
    if r.get('outline'): d.polygon(poly(r['outline']), fill=FILL)
# fit-out (kitchen counters, basin counters): thin lines
for f in S.get('fitout', []):
    pts = poly(f['footprint']); d.line(pts + [pts[0]], fill=INK, width=lw(1.3), joint='curve')
# walls: outline only, the wall itself left paper
for w in S['walls']:
    if w['kind'] in ('external', 'internal', 'core'):
        pts = poly(w['footprint']); d.polygon(pts, fill=FILL); d.line(pts + [pts[0]], fill=INK, width=lw(2.4 if w['kind'] != 'internal' else 1.9), joint='curve')
# openings: glazing lines across the wall thickness for windows and bays, a door leaf line for doors
for o in S['openings']:
    a, b = o['a'], o['b']; n = o.get('out') or [0, 0]; t = o.get('thickness', 0.2)
    nl = math.hypot(*n) or 1; n = (n[0] / nl, n[1] / nl)
    if o['type'] in ('window', 'bay', 'door_window'):
        for fr in (-0.25, 0.0, 0.25):
            p = [(a[0] + n[0] * t * fr, a[1] + n[1] * t * fr), (b[0] + n[0] * t * fr, b[1] + n[1] * t * fr)]
            d.line(poly(p), fill=INK, width=lw(1.2))
    else:
        p = [(a[0] - n[0] * t * 0.5, a[1] - n[1] * t * 0.5), (b[0] - n[0] * t * 0.5, b[1] - n[1] * t * 0.5)]; d.line(poly(p), fill=INK, width=lw(1.6))
        p = [(a[0] + n[0] * t * 0.5, a[1] + n[1] * t * 0.5), (b[0] + n[0] * t * 0.5, b[1] + n[1] * t * 0.5)]; d.line(poly(p), fill=INK, width=lw(1.6))
# terrace railing: a single fine line
pts = poly(S['railing']['path']); d.line(pts, fill=INK, width=lw(1.4), joint='curve')
im = im.resize((W, H), Image.LANCZOS); im.save(out); print(out, im.size)
