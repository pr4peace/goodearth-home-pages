"""Measured check of finished stills against their plain renders: has any wall, opening or edge moved?
usage (repo root): still_check.py homes/<home> <finished folder> <out folder> [still id ...]
For every finished still it finds the plain render of the same name and shape, cuts both into tiles, and in each
tile that holds a strong straight edge in the plain render it measures how far that edge sits from the same edge in
the finished image (sideways from upright edges, up or down from level edges). Furnishing the AI added has no edge
in the plain render, so it is not measured; only what the model drew is.
Writes <out>/still_check.json, one overlay per still (plain-render edges in red over the finished image, moved
tiles boxed) and prints a table. Shifts are in pixels of a 1920-wide frame; no AI, no network."""
import sys, os, glob, json
import numpy as np
from PIL import Image, ImageFilter, ImageDraw

home, fin, out = sys.argv[1].rstrip('/'), sys.argv[2].rstrip('/'), sys.argv[3].rstrip('/'); only = sys.argv[4:]
os.makedirs(out, exist_ok=True)
TILE, SEARCH = 160, 48          # tile size and how far an edge may be looked for, in px of a 1920-wide frame
OK, LOOK = 10, 22               # up to OK px: in place. Up to LOOK: look at it. Beyond: moved.

def grads(im):
    g = np.asarray(im.convert('L').filter(ImageFilter.GaussianBlur(1.6))).astype(float)
    gx = np.zeros_like(g); gy = np.zeros_like(g); gx[:, 1:-1] = np.abs(g[:, 2:] - g[:, :-2]); gy[1:-1, :] = np.abs(g[2:, :] - g[:-2, :])
    return gx, gy

def shift_1d(a, b, axis):
    """a, b: edge-strength tiles (b is larger by SEARCH on each side along axis). Best offset of a inside b, and how sure."""
    pa = a.sum(axis=1 - axis); pb = b.sum(axis=1 - axis)       # profiles across the edge direction
    pa = pa - pa.mean(); n = len(pa); best = (-9, 0)
    sc = []
    for d in range(0, 2 * SEARCH + 1):
        w = pb[d:d + n]; w = w - w.mean(); den = np.sqrt((pa ** 2).sum() * (w ** 2).sum()) + 1e-9; sc.append(float((pa * w).sum() / den))
    sc = np.array(sc); d = int(sc.argmax()); peak = sc[d]
    far = np.abs(np.arange(len(sc)) - d) > 8; second = sc[far].max() if far.any() else 0
    return d - SEARCH, float(peak), float(peak - second)

rows = []
stills = sorted(f for f in glob.glob(fin + '/[0-9]*.jpg') if not any(t in f for t in ('_first_try', '_second_try', '_no_curtain', '_people_sharp', '_before_blur', '_with_', '26_', '25_')))
for f in stills:
    sid = os.path.basename(f)[:-4]
    if only and not any(sid.startswith(o) for o in only): continue
    fim = Image.open(f).convert('RGB'); shape = 'portrait' if fim.size[1] > fim.size[0] else 'landscape'
    g = f'{home}/out/stills/{sid}_{shape}.png'
    if not os.path.exists(g): rows.append({'still': sid, 'result': 'no plain render of this shape', 'note': ''}); continue
    gim = Image.open(g).convert('RGB'); W = 1920 if shape == 'landscape' else 1080; H = round(W * gim.size[1] / gim.size[0])
    ar_g, ar_f = gim.size[0] / gim.size[1], fim.size[0] / fim.size[1]
    gim = gim.resize((W, H), Image.LANCZOS)
    if abs(ar_g - ar_f) > 0.01:   # the finish came back a little wider or taller: centre-crop it to the plain render's shape
        fw, fh = fim.size
        if ar_f > ar_g: nw = round(fh * ar_g); fim = fim.crop(((fw - nw) // 2, 0, (fw - nw) // 2 + nw, fh))
        else: nh = round(fw / ar_g); fim = fim.crop((0, (fh - nh) // 2, fw, (fh - nh) // 2 + nh))
    fim = fim.resize((W, H), Image.LANCZOS)
    ggx, ggy = grads(gim); fgx, fgy = grads(fim)
    thr = np.percentile(np.concatenate([ggx.ravel(), ggy.ravel()]), 92)
    found = []; cand = 0
    for y0 in range(SEARCH, H - TILE - SEARCH + 1, TILE):
        for x0 in range(SEARCH, W - TILE - SEARCH + 1, TILE):
            for axis, gg, fg in ((1, ggx, fgx), (0, ggy, fgy)):     # axis 1: upright edges, sideways shift. axis 0: level edges
                a = gg[y0:y0 + TILE, x0:x0 + TILE]
                prof = a.sum(axis=1 - axis)
                if prof.max() < thr * TILE * 0.55: continue           # no long straight edge of the model in this tile
                cand += 1
                b = fg[y0 - (SEARCH if axis == 0 else 0):y0 + TILE + (SEARCH if axis == 0 else 0), x0 - (SEARCH if axis == 1 else 0):x0 + TILE + (SEARCH if axis == 1 else 0)]
                d, peak, margin = shift_1d(a, b, axis)
                if peak < 0.6 or margin < 0.2 or abs(d) >= SEARCH - 3: continue   # the finish hides or repaints this edge: not measurable
                found.append({'x': x0, 'y': y0, 'dir': 'sideways' if axis == 1 else 'up-down', 'px': d, 'sure': round(peak, 2)})
    sh = np.array([abs(t['px']) for t in found]) if found else np.array([0])
    # A wall or opening that moved shifts a whole edge, so it shows as neighbouring tiles agreeing. One odd tile is a new object, not a move.
    def run(t): return [u for u in found if u is not t and u['dir'] == t['dir'] and abs(u['x'] - t['x']) <= TILE and abs(u['y'] - t['y']) <= TILE and abs(u['px'] - t['px']) <= 6 and u['px'] * t['px'] > 0]
    moved = [t for t in found if abs(t['px']) > LOOK and run(t)]; look = [t for t in found if OK < abs(t['px']) <= LOOK and run(t)]
    inplace = round(100 * float((sh <= OK).mean()))
    res = 'no edges measurable' if not found else 'moved' if moved else 'look' if look else 'in place'
    def where(t): return ('left' if t['x'] < W / 3 else 'right' if t['x'] > 2 * W / 3 else 'centre') + ' ' + ('top' if t['y'] < H / 3 else 'bottom' if t['y'] > 2 * H / 3 else 'middle')
    worst = sorted(moved + look, key=lambda t: -abs(t['px']))[:3]
    note = '; '.join(f"{where(t)} {t['dir']} {abs(t['px'])} px" for t in worst)
    rows.append({'still': sid, 'shape': shape, 'result': res, 'edges': len(found), 'median_px': float(np.median(sh)), 'in_place_pct': inplace, 'model_edges': cand, 'measured_pct': round(100 * len(found) / max(cand, 1)), 'note': note})
    # overlay: plain-render edges in red over the finished image, tiles that moved boxed
    e = np.maximum(ggx, ggy) > thr * 1.6; o = np.asarray(fim).copy(); o[e] = (o[e] * 0.25 + np.array([255, 40, 30]) * 0.75).astype('uint8')
    oi = Image.fromarray(o); dr = ImageDraw.Draw(oi)
    for t in moved: dr.rectangle((t['x'], t['y'], t['x'] + TILE, t['y'] + TILE), outline=(255, 235, 0), width=5)
    for t in look: dr.rectangle((t['x'], t['y'], t['x'] + TILE, t['y'] + TILE), outline=(255, 255, 255), width=2)
    oi.save(f'{out}/{sid}_overlay.jpg', quality=82)
json.dump(rows, open(out + '/still_check.json', 'w'), indent=1)
for r in rows: print(f"{r['still'][:34]:34} {r.get('result',''):22} edges {r.get('edges','-'):>3}  median {r.get('median_px','-')}  in place {r.get('in_place_pct','-')}%  measured {r.get('measured_pct','-')}% of {r.get('model_edges','-')}  {r.get('note','')}")
