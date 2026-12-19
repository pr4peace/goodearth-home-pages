"""An architect's sketch sheet of a home, made from its own drawings and model. No AI, no invented sizes.
usage (repo root): sketch_sheet.py homes/<home> <view id, e.g. 08_study> <out.jpg> [notes.json]
notes.json (for a room view, which has no labels file): {"notes": [{"at": [x, y], "to": [x, y], "text": .., "sub": ..}], "plan": [x0, y0, x1, y1], "section": [..], "title_at": [x, y], "lines": [..]}; every figure in it must come from the drawings.
The main drawing is the plain render of the view turned to ink line on paper, so it sits exactly under the model and
the finished image from the same camera. Around it, in a hand: each room's name and size (from the view's labels
json, which carries the sizes printed on the plan), the heights (heights.json), and two small doodles: the plan and
a section, also drawn from the model's own renders."""
import sys, json, os, random
import numpy as np
from PIL import Image, ImageFilter, ImageDraw, ImageFont

home, view, out = sys.argv[1].rstrip('/'), sys.argv[2], sys.argv[3]; N = json.load(open(sys.argv[4])) if len(sys.argv) > 4 else None
ST = f'{home}/out/stills/'; PAPER = np.array([238, 240, 233.0]); INK = (52, 50, 48); RED = (150, 72, 42)
random.seed(7)

def ink(path, size=None, strength=1.0, lo=5, span=22):
    im = Image.open(path).convert('RGB')
    if size: im.thumbnail(size, Image.LANCZOS)
    g = np.asarray(im.convert('L').filter(ImageFilter.GaussianBlur(1.1))).astype(float)
    gx = np.zeros_like(g); gy = np.zeros_like(g); gx[:, 1:-1] = g[:, 2:] - g[:, :-2]; gy[1:-1, :] = g[2:, :] - g[:-2, :]
    return np.clip((np.hypot(gx, gy) - lo) / span, 0, 1) ** 0.8 * strength, g

e, g = ink(ST + view + '_landscape.png'); H, W = e.shape
# a looser hand: the line wanders a pixel or two and is gone over twice, slightly off
def wander(a, amp, seed):
    r = np.random.RandomState(seed); small = (H // 60 + 2, W // 60 + 2)
    dx = np.asarray(Image.fromarray((r.rand(*small) * 255).astype('uint8')).resize((W, H), Image.BICUBIC)).astype(float) / 255 - 0.5
    dy = np.asarray(Image.fromarray((r.rand(*small) * 255).astype('uint8')).resize((W, H), Image.BICUBIC)).astype(float) / 255 - 0.5
    yy_, xx_ = np.mgrid[0:H, 0:W]; return a[np.clip((yy_ + dy * amp).astype(int), 0, H - 1), np.clip((xx_ + dx * amp).astype(int), 0, W - 1)]
e = np.clip(wander(e, 7, 1) * 0.85 + wander(e, 11, 2) * 0.45, 0, 1)
# pencil hatching where the model is in shade, so the sketch has some body
yy, xx = np.mgrid[0:H, 0:W]; hatch = (((xx + yy) % 9) < 1.2) * np.clip((105 - g) / 105, 0, 1) * 0.4
e = np.clip(e + hatch, 0, 1)
sheet = PAPER * (1 - e[..., None]) + np.array(INK) * e[..., None]
im = Image.fromarray(sheet.clip(0, 255).astype('uint8')); d = ImageDraw.Draw(im)

def font(sz):
    for f in ('/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf', '/System/Library/Fonts/Noteworthy.ttc'):
        if os.path.exists(f): return ImageFont.truetype(f, sz)
    return ImageFont.load_default()
F, Fs, Fb = font(27), font(22), font(40)
def hand_line(p, q, fill=RED, w=2):      # a line drawn by hand: a little overshoot, a little wobble
    n = 8; pts = [(p[0] + (q[0] - p[0]) * t / n + random.uniform(-1.2, 1.2), p[1] + (q[1] - p[1]) * t / n + random.uniform(-1.2, 1.2)) for t in range(-0, n + 1)]
    d.line(pts, fill=fill, width=w)
def write(xy, t, f, fill):      # hand lettering on a patch of clean paper, so it reads over the linework
    w_ = d.textlength(t, font=f); b_ = (int(xy[0] - 5), int(xy[1] + 2), int(xy[0] + w_ + 5), int(xy[1] + f.size + 8))
    patch = Image.new('RGB', (b_[2] - b_[0], b_[3] - b_[1]), tuple(int(v) for v in PAPER)); im.paste(Image.blend(im.crop(b_), patch, 0.86), b_[:2]); d.text(xy, t, font=f, fill=fill)
def tick(p):
    d.line((p[0] - 7, p[1] + 7, p[0] + 7, p[1] - 7), fill=RED, width=2)

if N:
    for n in N['notes']:
        x, y = n['at']; tx, ty = n['to']; d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=RED); hand_line((x, y), (tx - 6, ty + 16))
        write((tx, ty), n['text'], F, INK)
        if n.get('sub'): write((tx, ty + 30), n['sub'], Fs, RED)
else:
    L = json.load(open(ST + view + '_labels.json'))
    for l in L:      # the room's name and the size printed on the plan, with a short leader to the room
        if not l.get('size'): continue
        x, y = l['px']; up = y < H * 0.5; ty = y - 78 if up else y + 40
        d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=RED); hand_line((x, y), (x + 26, ty + (34 if up else 0)))
        write((x + 30, ty), l['name'], F, INK); write((x + 30, ty + 30), l['size'], Fs, RED)

hts = json.load(open(f'{home}/heights.json'))
def doodle(path, box, title, notes=()):      # a small drawing in the margin, in a hand-ruled frame
    x0, y0, x1, y1 = box; ee, _ = ink(path, (x1 - x0 - 24, y1 - y0 - 60), 0.85, lo=7, span=26); h_, w_ = ee.shape
    px, py = x0 + (x1 - x0 - w_) // 2, y0 + 44
    reg = np.asarray(im.crop((px, py, px + w_, py + h_))).astype(float); reg = reg * (1 - ee[..., None]) + np.array(INK) * ee[..., None]
    im.paste(Image.fromarray(reg.astype('uint8')), (px, py))
    d.text((x0 + 6, y0), title, font=F, fill=INK); hand_line((x0 + 4, y0 + 36), (x0 + 4 + d.textlength(title, font=F) + 14, y0 + 36))
    for i, n in enumerate(notes): d.text((x0 + 6, y1 - 30 * (len(notes) - i)), n, font=Fs, fill=RED)
plan = ST + '26b_rendered_plan_landscape.png'; sec = ST + '26d_section_landscape.png'
if os.path.exists(plan): doodle(plan, tuple(N['plan']) if N else (880, 770, 1170, 1066), 'plan')
if os.path.exists(sec) and (not N or N.get('section')): doodle(sec, tuple(N['section']) if N else (1180, 800, 1470, 1050), 'section', (f"clear height {hts['clear_ceiling']:.3f} m", f"floor to floor {hts['floor_to_floor']:.2f} m"))

# title block and a few working marks
tx_, ty_ = N['title_at'] if N else (40, 30)
write((tx_, ty_), json.load(open(f'{home}/shell.json'))['home'].upper() + (', ' + N['title'] if N and N.get('title') else ''), Fb, INK); hand_line((tx_ - 2, ty_ + 54), (tx_ + 250, ty_ + 54), INK, 3)
for i_, t_ in enumerate(N['lines'] if N else ['drawn from the working drawings', f"door head {hts['door_head']:.1f} m   bay seat {hts['bay_seat'] * 1000:.0f} mm", f"terrace railing {hts['railing_terrace']:.1f} m"]):
    write((tx_, ty_ + 64 + i_ * 32), t_, Fs, INK if i_ == 0 else RED)
im.save(out, quality=90); print(out, im.size)
