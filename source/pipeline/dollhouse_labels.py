"""Draw the drawing's room names and sizes over a finished dollhouse view.
usage: dollhouse_labels.py <finished image> <labels json from build_shell> <out image> "<footer line>"
Sizes are the labels written on the plan, never measured from the picture."""
import sys, json
from PIL import Image, ImageDraw, ImageFont, ImageFilter
src, lab, out, footer = sys.argv[1:5]
im = Image.open(src).convert('RGB'); W, H = im.size; k = W / 1920
F = '/System/Library/Fonts/Avenir Next.ttc'
fn = ImageFont.truetype(F, int(19 * k), index=5); fs = ImageFont.truetype(F, int(17 * k), index=7); ff = ImageFont.truetype(F, int(18 * k), index=7)
def spaced(t): return ' '.join(t.upper())
halo = Image.new('RGBA', im.size, (0, 0, 0, 0)); hd = ImageDraw.Draw(halo); txt = Image.new('RGBA', im.size, (0, 0, 0, 0)); td = ImageDraw.Draw(txt)
for l in json.load(open(lab)):
    x, y = l['px'][0] * k, l['px'][1] * k; n = spaced(l['name']); wn = td.textlength(n, font=fn); ws = td.textlength(l['size'], font=fs) if l['size'] else 0
    hgt = int(26 * k) + (int(24 * k) if l['size'] else 0); pw = max(wn, ws) + 26 * k
    hd.rounded_rectangle([x - pw / 2, y - hgt / 2 - 6 * k, x + pw / 2, y + hgt / 2 + 6 * k], radius=6 * k, fill=(255, 255, 255, 190))
    td.text((x - wn / 2, y - hgt / 2), n, font=fn, fill=(40, 38, 35, 255))
    if l['size']:
        td.line([x - 14 * k, y, x + 14 * k, y], fill=(160, 120, 80, 255), width=max(1, int(1.2 * k)))
        td.text((x - ws / 2, y + 4 * k), l['size'], font=fs, fill=(70, 66, 60, 255))
wf = td.textlength(footer, font=ff); td.text((W - wf - 40 * k, H - 52 * k), footer, font=ff, fill=(60, 56, 52, 255))
im = Image.alpha_composite(im.convert('RGBA'), halo.filter(ImageFilter.GaussianBlur(1.5 * k))); im = Image.alpha_composite(im, txt)
im.convert('RGB').save(out, quality=92); print(out, im.size)
