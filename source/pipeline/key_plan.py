"""Draw the section cut lines on a plan seen from above (key plan).
usage: key_plan.py <plan image> <plan labels json from build_shell> <sections json> <out image> [width px]
The drawing-to-pixel fit comes from the label positions build_shell exported, so the lines sit where the cuts really are."""
import sys, json
from PIL import Image, ImageDraw, ImageFont
src, lab, secs, out = sys.argv[1:5]; outw = int(sys.argv[5]) if len(sys.argv) > 5 else 0
im = Image.open(src).convert('RGB'); W, H = im.size; k = W / 1920
L = [l for l in json.load(open(lab)) if l.get('px')]
def fit(i):  # px = a + b * coord, least squares over the labels
    xs = [l['at'][i] for l in L]; ys = [l['px'][i] for l in L]; n = len(L); mx = sum(xs) / n; my = sum(ys) / n
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs); return my - b * mx, b
(ax, bx), (ay, by) = fit(0), fit(1)
P = lambda X, Y: ((ax + bx * X) * k, (ay + by * Y) * k)
d = ImageDraw.Draw(im); ACC = (158, 64, 38); AV = '/System/Library/Fonts/Avenir Next.ttc'; f = ImageFont.truetype(AV, int(22 * k), index=7); w = max(2, int(2.2 * k)); r = 19 * k
for s in json.load(open(secs)):
    a, b = (P(s['from'], s['at']), P(s['to'], s['at'])) if s['axis'] == 'y' else (P(s['at'], s['from']), P(s['at'], s['to']))
    n = 28  # dash-dot line
    for i in range(n):
        if i % 2 == 0: d.line([a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n, a[0] + (b[0] - a[0]) * (i + 1) / n, a[1] + (b[1] - a[1]) * (i + 1) / n], fill=ACC, width=w)
    sx, sy = {'+y': (0, -1), '-y': (0, 1), '+x': (1, 0), '-x': (-1, 0)}[s['look']]
    for p in (a, b):
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=(252, 250, 246), outline=ACC, width=w)
        tw = d.textlength(s['id'], font=f); d.text((p[0] - tw / 2, p[1] - 15 * k), s['id'], font=f, fill=ACC)
        t = (p[0] + sx * r * 1.75, p[1] + sy * r * 1.75); q = (-sy, sx)  # arrow head shows which way the section looks
        d.polygon([t, (p[0] + sx * r * 1.1 + q[0] * r * .5, p[1] + sy * r * 1.1 + q[1] * r * .5), (p[0] + sx * r * 1.1 - q[0] * r * .5, p[1] + sy * r * 1.1 - q[1] * r * .5)], fill=ACC)
if outw: im = im.resize((outw, int(H * outw / W)), Image.LANCZOS)
im.save(out, quality=92); print(out, im.size)
