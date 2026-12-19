"""Draw heights and room names over a finished cut section.
usage: section_labels.py <finished image> <labels json from build_shell> <out image> <crop top px of the 1080 frame> "<clear height text>" "<floor to floor text>"
Heights are the ones in the rules and house sheet, never measured from the picture."""
import sys, json
from PIL import Image, ImageDraw, ImageFont
src, lab, out, top, clear, f2f = sys.argv[1:7]; top = float(top)
im = Image.open(src).convert('RGB'); W, H = im.size; k = W / 1920; d = ImageDraw.Draw(im)
AV = '/System/Library/Fonts/Avenir Next.ttc'; fn = ImageFont.truetype(AV, int(15 * k), index=5); fs = ImageFont.truetype(AV, int(15 * k), index=7); INK = (40, 38, 35); ACC = (158, 64, 38)
L = {l['name']: ((l['px'][0]) * k, (l['px'][1] - top) * k) for l in json.load(open(lab))}
def dim(x, y0, y1, text, side):
    t = 7 * k; d.line([x, y0, x, y1], fill=ACC, width=max(1, int(1.4 * k)))
    for y in (y0, y1): d.line([x - t, y, x + t, y], fill=ACC, width=max(1, int(1.4 * k)))
    w = d.textlength(text, font=fs); d.text((x + 14 * k if side > 0 else x - 14 * k - w, (y0 + y1) / 2 - 10 * k), text, font=fs, fill=INK)
x = L['floor'][0]
dim(x + 78 * k, L['ceiling'][1], L['floor'][1], clear, 1)
dim(150 * k, L['floor_above'][1], L['floor'][1], f2f, -1) if False else dim(x + 78 * k + 150 * k, L['floor_above'][1], L['floor'][1], f2f, 1)
for n, (px, py) in L.items():
    if n in ('floor', 'ceiling', 'floor_above'): continue
    t = ' '.join(n.upper()); w = d.textlength(t, font=fn); d.text((px - w / 2, py), t, font=fn, fill=INK)
im.save(out, quality=92); print(out, im.size)
