"""The sun through the day on one finished still, from the model's own sun. No AI.
usage (repo root): sun_day.py homes/<home> <still id> <finished.jpg> <out folder> [base time, default 1600]
Needs plain renders of the same camera at several times and one with the sun off, made with
  Blender -b --python pipeline/build_shell.py -- homes/<home> --shots --only <still id> --tag sun_<hhmm> --time <h.h>
  ... --tag sun_none --no-sun
For each time, the sun's own light is read as render(time) / render(no sun). The finished still already holds the
base time's sun, so that is divided out and the other time's sun multiplied in. Writes <out>/<hhmm>.jpg per time."""
import sys, os, glob
import numpy as np
from PIL import Image, ImageFilter

home, sid, fin, out = sys.argv[1].rstrip('/'), sys.argv[2], sys.argv[3], sys.argv[4].rstrip('/'); base = sys.argv[5] if len(sys.argv) > 5 else '1600'
os.makedirs(out, exist_ok=True)
F = Image.open(fin).convert('RGB'); shape = 'portrait' if F.size[1] > F.size[0] else 'landscape'
def load(tag):
    im = Image.open(f'{home}/out/stills/sun_{tag}/{sid}_{shape}.png').convert('RGB').resize(F.size, Image.LANCZOS)
    return np.asarray(im).astype(float) ** 2.2          # back to light, roughly, so ratios mean something
none = load('none')
def gain(tag):
    g = (load(tag).mean(2) + 60.0) / (none.mean(2) + 60.0)
    p_ = np.pad(g, 1, mode='edge'); g = sum(p_[a:a + g.shape[0], b:b + g.shape[1]] for a in range(3) for b in range(3)) / 9   # a hair of softening hides the finish's small misfit at shadow edges
    return np.clip(g, 1.0, 12.0)
f = np.asarray(F).astype(float) ** 2.2; gb = gain(base)
warm = {'1700': (1.06, 0.97, 0.86), '1750': (1.12, 0.95, 0.78)}       # late sun is warmer; the tint is a look, the shadow is the model's
for d in sorted(glob.glob(f'{home}/out/stills/sun_[0-9]*')):
    tag = d.split('sun_')[-1]
    if not os.path.exists(f'{d}/{sid}_{shape}.png'): continue
    g = gain(tag); k = (g / gb) ** 0.55                 # the finish holds the sun at less than the render's full contrast
    o = f * k[..., None]
    if tag in warm: s = np.clip((g - 1) / 3, 0, 1)[..., None]; o = o * (1 + s * (np.array(warm[tag]) - 1))
    o = np.clip(o, 0, 255 ** 2.2) ** (1 / 2.2)
    Image.fromarray(o.astype('uint8')).save(f'{out}/{tag}.jpg', quality=88); print(tag)
