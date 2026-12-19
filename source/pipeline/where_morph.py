# "Where it sits" as one morph: the village map, then the project plan in its place on it, then the block tilting and its floors
# stacking, then the home on its floor (Prashanth, 18 Dec 2026: "Everything should morph beautifully from master plan to cadence to
# G block to G304"). Called by build_page.py when page.json has where.morph. It cuts the pictures and writes the numbers page.js needs:
# every picture is a layer placed in one world (the village map's pixels), and the scroll moves a camera through that world.
import json, math, os
import numpy as np
from collections import deque
from PIL import Image, ImageChops, ImageDraw, ImageFilter
Image.MAX_IMAGE_PIXELS = None

def _outside(im, thresh):      # the paper around a drawing: everything reachable from the edges through near-white
    a = np.asarray(im.convert('RGB')).astype(int); white = a.min(2) > thresh; h, w = white.shape
    seen = np.zeros_like(white); q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if white[y, x] and not seen[y, x]: seen[y, x] = True; q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if white[y, x] and not seen[y, x]: seen[y, x] = True; q.append((y, x))
    while q:
        y, x = q.popleft()
        for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= yy < h and 0 <= xx < w and white[yy, xx] and not seen[yy, xx]: seen[yy, xx] = True; q.append((yy, xx))
    return seen

def _largest(mask):      # the largest connected piece of a mask, worked at a quarter of the size
    small = mask[::4, ::4]; lab = np.zeros(small.shape, int); best = (0, 0); k = 0
    for y in range(small.shape[0]):
        for x in range(small.shape[1]):
            if small[y, x] and not lab[y, x]:
                k += 1; q = deque([(y, x)]); lab[y, x] = k; n = 0
                while q:
                    cy, cx = q.popleft(); n += 1
                    for yy, xx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                        if 0 <= yy < small.shape[0] and 0 <= xx < small.shape[1] and small[yy, xx] and not lab[yy, xx]: lab[yy, xx] = k; q.append((yy, xx))
                if n > best[0]: best = (n, k)
    keep = Image.fromarray(((lab == best[1]) * 255).astype('uint8')).resize((mask.shape[1], mask.shape[0]), Image.NEAREST).filter(ImageFilter.MaxFilter(9))
    return mask & (np.asarray(keep) > 0)

def _rot(deg, x, y): c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg)); return c * x - s * y, s * x + c * y

def make(P, w, O, E):
    m = w['morph']; paper = tuple(w.get('map_paper', (255, 255, 255))); tint = lambda im: ImageChops.multiply(im.convert('RGB'), Image.new('RGB', im.size, paper))
    L = {}
    # 1 the village map, on the page's paper
    V = Image.open(m['village']).convert('RGBA'); VW, VH = V.size
    base = Image.new('RGBA', V.size, paper + (255,)); base.alpha_composite(V); v = base.convert('RGB'); v.thumbnail((3200, 3200), Image.LANCZOS); v.save(O + 'img/mw-village.jpg', quality=84, progressive=True)
    L['village'] = dict(p=[0, 0], s=VW / v.size[0], r=0, w=v.size[0], h=v.size[1], src='img/mw-village.jpg')
    # 2 the project plan, its paper cut away, placed on the village map
    C = Image.open(w['map']).convert('RGB'); CW, CH = C.size; f = m['fit']      # plan px -> village px: scale, turn, shift
    place = lambda x, y: [f['scale'] * v_ + t for v_, t in zip(_rot(f['rot'], x, y), (f['tx'], f['ty']))]
    cr = [int(w['map_crop'][0] * CW), int(w['map_crop'][1] * CH), int(w['map_crop'][2] * CW), int(w['map_crop'][3] * CH)]; c = C.crop(cr)
    sm = c.resize((c.size[0] // 4, c.size[1] // 4), Image.LANCZOS); out = Image.fromarray((_outside(sm, 244) * 255).astype('uint8')).filter(ImageFilter.MinFilter(3)).resize(c.size, Image.BILINEAR)
    ct = tint(c).convert('RGBA'); ct.putalpha(ImageChops.invert(out)); ct = ct.resize((4800, round(c.size[1] * 4800 / c.size[0])), Image.LANCZOS); ct.save(O + 'img/mw-plan.webp', quality=80, method=4)
    L['plan'] = dict(p=place(cr[0], cr[1]), s=f['scale'] * c.size[0] / 4800, r=f['rot'], w=4800, h=ct.size[1], src='img/mw-plan.webp')
    # 3 the block, cut out of the plan along its party walls: the bright rooms and dark walls inside a loose outline
    b = m['block']; X0, Y0, X1, Y1 = b['crop']; bc = C.crop((X0, Y0, X1, Y1)); a = np.asarray(bc).astype(int); s_ = a.sum(2)
    mk = Image.fromarray(((((s_ > 618) & (a[..., 1] - a[..., 2] < 70)) | (s_ < 200)) * 255).astype('uint8')).filter(ImageFilter.MaxFilter(13)).filter(ImageFilter.MinFilter(13)).filter(ImageFilter.MinFilter(9)).filter(ImageFilter.MaxFilter(9))
    pm = Image.new('L', bc.size, 0); d = ImageDraw.Draw(pm); d.polygon([(x - X0, y - Y0) for x, y in b['outline']], fill=255)
    for ex in b.get('leave_out', []): d.polygon([(x - X0, y - Y0) for x, y in ex], fill=0)
    mask = _largest((np.asarray(mk) > 0) & (np.asarray(pm) > 0)); bt = tint(bc).convert('RGBA'); bt.putalpha(Image.fromarray((mask * 255).astype('uint8')).filter(ImageFilter.GaussianBlur(0.8)))
    bt.save(O + 'img/mw-block.webp', quality=84, method=4)
    L['block'] = dict(p=place(X0, Y0), s=f['scale'], r=f['rot'], w=bt.size[0], h=bt.size[1], src='img/mw-block.webp')
    # 4 the home's furnished plan, its paper cut away, placed on its footprint in the block
    h = m['home']; Hm = Image.open(h['image']).convert('RGB'); k = Hm.size[0] / h['frame']      # the fit is given in a frame of this width
    hs = Hm.resize((Hm.size[0] // 2, Hm.size[1] // 2), Image.LANCZOS); bgc = hs.getpixel((4, 4)); diff = ImageChops.difference(hs, Image.new('RGB', hs.size, bgc)).convert('L').point(lambda v_: 0 if v_ > 14 else 255)
    oh = Image.fromarray((_outside(diff.convert('RGB'), 128) * 255).astype('uint8')).filter(ImageFilter.MaxFilter(3)).resize(Hm.size, Image.BILINEAR); al = ImageChops.invert(oh); bb = al.point(lambda v_: 255 if v_ > 128 else 0).getbbox()
    hc = Hm.convert('RGBA'); hc.putalpha(al.filter(ImageFilter.GaussianBlur(1))); hc = hc.crop(bb); hw = min(1600, hc.size[0]); hc2 = hc.resize((hw, round(hc.size[1] * hw / hc.size[0])), Image.LANCZOS); hc2.save(O + 'img/mw-home.webp', quality=86, method=4)
    hp = [h['scale'] * v_ + t for v_, t in zip(_rot(h['rot'], bb[0] / k, bb[1] / k), (h['tx'], h['ty']))]      # the cut-out's corner, in plan px
    L['home'] = dict(p=place(*hp), s=f['scale'] * h['scale'] * (hc.size[0] / k) / hw, r=f['rot'] + h['rot'], w=hw, h=hc2.size[1], src='img/mw-home.webp')
    hcen = [h['scale'] * v_ + t for v_, t in zip(_rot(h['rot'], (bb[0] + bb[2]) / 2 / k, (bb[1] + bb[3]) / 2 / k), (h['tx'], h['ty']))]
    # the camera: what is centred, how many village px fill the view's width, and the turn that sets each picture upright
    cams = [dict(c=[VW / 2, VH / 2], F=VW / 0.97, th=0),
            dict(c=place((cr[0] + cr[2]) / 2, (cr[1] + cr[3]) / 2), F=f['scale'] * c.size[0] / 0.97, th=-f['rot']),
            dict(c=place((X0 + X1) / 2 + b.get('shift', [0, 0])[0], (Y0 + Y1) / 2 + b.get('shift', [0, 0])[1]), F=f['scale'] * (X1 - X0) * b.get('room', 1.6), th=-f['rot']),
            dict(c=place(*hcen), F=f['scale'] * h['scale'] * (bb[2] - bb[0]) / k / 0.78, th=-(f['rot'] + h['rot']))]
    data = dict(L={n: dict(p=[round(x, 2) for x in l['p']], s=round(l['s'], 6), r=round(l['r'], 3), w=l['w']) for n, l in L.items()}, cams=cams, pin=place(*m['pin']), floors=len(m['floors']) - 1)
    im_ = lambda n, cls, src=None: f'<img class="mw__l {cls}" data-l="{n}" src="{L[src or n]["src"]}" width="{L[src or n]["w"]}" height="{L[src or n]["h"]}" alt="" loading="lazy" decoding="async">'
    floors = ''.join(im_('block', 'mw__f', 'block').replace('data-l="block"', f'data-l="f{i}"') for i in range(1, len(m['floors'])))
    key = ''.join(f'<li>{E(n)}</li>' for n in reversed(m['floors']))
    return (f'<div class="mw" data-m="{E(json.dumps(data, separators=(",", ":")))}" role="img" aria-label="{E(m["alt"])}">{im_("village", "")}{im_("plan", "")}{floors}{im_("home", "mw__home")}<span class="mw__ring"></span></div>'
            f'<ol class="mw__floors" aria-hidden="true">{key}</ol>')
