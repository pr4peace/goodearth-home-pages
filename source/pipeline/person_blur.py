"""Motion-blur only the people in a finished image; the room behind stays sharp.
usage: person_blur.py <image> <out> <x0,y0,x1,y1> [more boxes]   (boxes as fractions of the image, one per person; end a box with 'e' to use a soft ellipse
instead of the Vision mask, for a part of a figure Vision does not pick up)
Per box: person mask from macOS Vision (pipeline/person_mask.swift, on a 4x enlarged crop), background filled in
row by row behind the person, the cut-out blurred sideways and laid back."""
import sys, subprocess, tempfile, os
import numpy as np
from PIL import Image, ImageFilter
src, out = sys.argv[1:3]; im = Image.open(src).convert('RGB'); W, H = im.size
here = os.path.dirname(os.path.abspath(__file__)); tmp = tempfile.mkdtemp()
for n, b in enumerate(sys.argv[3:]):
    ell = b.endswith('e'); b = b.rstrip('e')
    x0, y0, x1, y1 = [float(v) for v in b.split(',')]; box = (int(x0 * W), int(y0 * H), int(x1 * W), int(y1 * H))
    c = im.crop(box); cw, ch = c.size; pad = cw  # room either side for the blur to run into
    if ell:
        yy, xx = np.mgrid[0:ch, 0:cw]; e = ((xx - cw / 2) / (cw / 2)) ** 2 + ((yy - ch / 2) / (ch / 2)) ** 2
        Image.fromarray((np.clip((1 - e) * 4, 0, 1) * 255).astype('uint8')).resize((cw * 4, ch * 4)).save(f'{tmp}/m{n}.png')
    c.resize((cw * 4, ch * 4), Image.LANCZOS).save(f'{tmp}/c{n}.png')
    r = subprocess.run(['true'] if ell else ['swift', here + '/person_mask.swift', f'{tmp}/c{n}.png', f'{tmp}/m{n}.png'], capture_output=True, text=True)
    if r.returncode: print('no person found in box', n, r.stdout, r.stderr[-200:]); continue
    m = Image.open(f'{tmp}/m{n}.png').convert('L').resize((cw, ch), Image.LANCZOS).filter(ImageFilter.MaxFilter(1 if ell else 5))
    M = np.asarray(m, float) / 255; A = np.asarray(c, float); F = A.copy()
    for y in range(ch):  # fill behind the person: straight blend between the first clear pixels left and right
        xs = np.where(M[y] > 0.08)[0]
        if len(xs) == 0: continue
        a, bb = max(xs[0] - 2, 0), min(xs[-1] + 2, cw - 1); t = np.linspace(0, 1, bb - a + 1)[:, None]
        F[y, a:bb + 1] = A[y, a] * (1 - t) + A[y, bb] * t
    k = max(5, int((M.max(0) > 0.3).sum() * 0.33)) | 1  # blur length: a third of the figure's width
    P = np.zeros((ch, cw + 2 * pad, 4)); P[:, pad:pad + cw, :3] = A * M[..., None]; P[:, pad:pad + cw, 3] = M
    ker = np.ones(k) / k; P = np.apply_along_axis(lambda v: np.convolve(v, ker, 'same'), 1, P)
    big = (box[0] - pad, box[1], box[2] + pad, box[3]); G = np.asarray(im.crop(big), float); G[:, pad:pad + cw] = F
    a = P[..., 3:4]; G = P[..., :3] + G * (1 - a)
    im.paste(Image.fromarray(np.clip(G, 0, 255).astype('uint8')), big[:2]); print('box', n, 'blur', k, 'px')
im.save(out, quality=95) if out.lower().endswith('jpg') else im.save(out)
