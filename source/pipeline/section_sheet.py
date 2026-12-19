"""Lay a finished cut section out as a sheet: heights, room names with their sizes, title and a small key plan.
usage: section_sheet.py <finished section> <section labels json> <plan labels json> <out> <crop top px of the 1080 frame> <x of the clear-height dimension in the 1920 frame> <x of the floor-to-floor dimension, on the other side> <side of the first: 1 right, -1 left> "<title>" "<clear height>" "<floor to floor>" [key plan image]
Heights come from the rules, room sizes from the labels on the drawing; nothing is measured from the picture."""
import sys, json
from PIL import Image, ImageDraw, ImageFont
src, lab, plab, out, top, dx, dx2, side, title, clear, f2f = sys.argv[1:12]; key = sys.argv[12] if len(sys.argv) > 12 else None; dx2 = float(dx2)
top = float(top); dx = float(dx); side = int(side)
im0 = Image.open(src).convert('RGB'); W0, H = im0.size; k = W0 / 1920; PAD = int(250 * k)  # white margins so the heights sit outside the drawing
im = Image.new('RGB', (W0 + 2 * PAD, H), im0.getpixel((5, 5))); im.paste(im0, (PAD, 0)); W = im.size[0]; d = ImageDraw.Draw(im)
AV = '/System/Library/Fonts/Avenir Next.ttc'; F = lambda s, i: ImageFont.truetype(AV, int(s * k), index=i)
fn, fs, fh, ft = F(14, 5), F(13, 7), F(22, 2), F(12, 7); INK = (40, 38, 35); SOFT = (120, 114, 106); ACC = (158, 64, 38)
J = json.load(open(lab)); L = {l['name']: (l['px'][0] * k + PAD, (l['px'][1] - top) * k) for l in J}
SZ = {l['name']: l['size'] for l in json.load(open(plab)) if l.get('size')}
lw = max(1, int(1.3 * k))
def dim(x, y0, y1, big, small, sd):
    t = 6 * k; d.line([x, y0, x, y1], fill=ACC, width=lw)
    for y in (y0, y1): d.line([x - t, y - t, x + t, y + t], fill=ACC, width=lw); d.line([x - 2 * t, y, x + 2 * t, y], fill=ACC, width=lw)
    m = (y0 + y1) / 2; wb = d.textlength(big, font=fh); ws = d.textlength(small, font=ft)
    d.text((x + 14 * k if sd > 0 else x - 14 * k - wb, m - 26 * k), big, font=fh, fill=INK)
    d.text((x + 14 * k if sd > 0 else x - 14 * k - ws, m + 4 * k), small, font=ft, fill=SOFT)
x = dx * k + PAD; ox = (dx2 * k + PAD)
dim(x, L['ceiling'][1], L['floor'][1], clear, 'F L O O R   T O   C E I L I N G', side)
dim(ox, L['floor_above'][1], L['floor'][1], f2f, 'F L O O R   T O   F L O O R', -side)
for n, (px, py) in L.items():
    if n in ('floor', 'ceiling', 'floor_above'): continue
    t = ' '.join(n.upper()); w = d.textlength(t, font=fn); d.text((px - w / 2, py), t, font=fn, fill=INK)
    d.line([px - 9 * k, py + 25 * k, px + 9 * k, py + 25 * k], fill=ACC, width=lw)
    s = SZ.get(n, '').replace('x', '  x  ')
    if s: w = d.textlength(s, font=fs); d.text((px - w / 2, py + 32 * k), s, font=fs, fill=SOFT)
y0 = int(max(0, L['floor_above'][1] - 190 * k)); y1 = int(min(H, L['floor'][1] + 175 * k)); im = im.crop((0, y0, W, y1)); d = ImageDraw.Draw(im)
d.text((70 * k, 40 * k), title, font=F(15, 7), fill=INK)
if key:
    kp = Image.open(key).convert('RGB'); kw = int(300 * k); kp = kp.resize((kw, int(kp.size[1] * kw / kp.size[0])), Image.LANCZOS)
    im.paste(kp, (int(70 * k), int(80 * k)))
im.save(out, quality=93); print(out, im.size)
