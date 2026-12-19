"""Design check: compare the top-down render with the DXF linework.

usage: python pipeline/design_check.py homes/<home>

Uses check/plan_mask.png (wall footprints rendered flat, 0.5 cm per pixel) and the
plan camera recorded in render_log.json. Writes check/plan_overlay.png (the lit
top view with the drawing's lines in red) and check/design_check.json.
A moved wall or opening shows up as a wall edge in the render with no drawn line under it.
"""
import json, math, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import ezdxf
sys.path.insert(0, str(Path(__file__).parent))
from extract_shell import flatten
from home_data import need, fail, is_legacy, G304_CHECK_WALL_LAYERS

FAIL_CM = 2.0

def main(home_dir):
    home = Path(home_dir)
    for f, made_by in (('trace.json', 'the hand trace'), ('shell.json', 'extract_shell.py'), ('render_log.json', 'build_shell.py'), ('check/plan_mask.png', 'build_shell.py (without --no-render)')):
        if not (home / f).exists(): fail(f"{home} has no {f}; it is made by {made_by}.")
    tr = json.loads((home / 'trace.json').read_text()); log = json.loads((home / 'render_log.json').read_text())
    S = json.loads((home / 'shell.json').read_text())
    check_layers = G304_CHECK_WALL_LAYERS if is_legacy(tr) else need(tr, 'check_wall_layers', f"{home}/trace.json", 'The DXF layers that carry the wall lines themselves.')
    cam = need(log, 'plan_camera', f"{home}/render_log.json", 'Run build_shell.py without --no-render so the plan view is rendered.'); (cx, cy), ppm, (tw, th) = cam['centre'], cam['px_per_m'], cam['px']
    ox, oy = tr['origin']; s = 1 / tr['units_per_m']; rot = math.radians(90 + tr['north_cw_from_plus_x_deg']); cr, sr = math.cos(rot), math.sin(rot)
    def to_m(p):
        x, y = (p[0] - ox) * s, (p[1] - oy) * s; return (x * cr - y * sr, x * sr + y * cr)
    def to_px(m): return ((m[0] - cx) * ppm + tw / 2, th / 2 - (m[1] - cy) * ppm)

    doc = ezdxf.readfile(Path(tr['dxf']).expanduser()); layers = set(tr['wall_layers'])
    segs = []; wallsegs = []
    for e in doc.modelspace():
        for l, k, pts in flatten(e):
            if l not in layers: continue
            for a, b in zip(pts, pts[1:]):
                A, B = to_m(a), to_m(b)
                if math.dist(A, B) < 1e-4: continue
                segs.append((A, B))
                if l in check_layers: wallsegs.append((A, B))
    SA = np.array([a for a, b in segs]); SB = np.array([b for a, b in segs])

    mask = np.array(Image.open(home / 'check' / 'plan_mask.png').convert('L')) > 127
    pad = np.pad(mask, 1)
    edge = mask & ~(pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:])
    ey, ex = np.nonzero(edge)
    E = np.stack([(ex + 0.5 - tw / 2) / ppm + cx, (th / 2 - ey - 0.5) / ppm + cy], 1)

    def dist_to_segs(Pts, A, B, chunk=2000):
        out = np.empty(len(Pts)); D = B - A; L2 = (D ** 2).sum(1)
        for i in range(0, len(Pts), chunk):
            P = Pts[i:i + chunk, None, :]; t = np.clip(((P - A) * D).sum(2) / L2, 0, 1)
            out[i:i + chunk] = np.sqrt(((P - A - t[..., None] * D) ** 2).sum(2)).min(1)
        return out
    d = dist_to_segs(E, SA, SB) * 100                           # cm, rendered wall edge -> nearest drawn line

    # edges the model adds on purpose: where a wall is cut at the edge of this session's scope, or a far face that the drawing does not draw
    worst = np.argsort(-d)[:2000]; clusters = []
    for i in worst:
        if d[i] <= FAIL_CM: break
        for c in clusters:
            if math.dist(c['at_m'], E[i]) < 0.35: c['n'] += 1; break
        else: clusters.append({'at_m': [round(float(E[i][0]), 3), round(float(E[i][1]), 3)], 'max_cm': round(float(d[i]), 1), 'n': 1})
    # where is each cluster in DXF coordinates, for looking it up on the drawing
    for c in clusters:
        x, y = c['at_m']; c['at_dxf_cm'] = [round((x * cr + y * sr) / s + ox, 1), round((-x * sr + y * cr) / s + oy, 1)]

    # the other direction: drawn wall lines near the model that no rendered wall edge follows
    samples = []
    for A, B in wallsegs:
        n = max(1, int(math.dist(A, B) / 0.01))
        samples += [(A[0] + (B[0] - A[0]) * i / n, A[1] + (B[1] - A[1]) * i / n) for i in range(n + 1)]
    if not samples: fail(f"{home}/trace.json check_wall_layers {check_layers} match no linework in the drawing.")
    Sm = np.array(samples); px = np.array([to_px(p) for p in samples]); ok = (px[:, 0] > 2) & (px[:, 0] < tw - 2) & (px[:, 1] > 2) & (px[:, 1] < th - 2)
    Sm = Sm[ok]
    from_dxf = np.full(len(Sm), 1e9)
    for i in range(0, len(Sm), 500):
        from_dxf[i:i + 500] = np.sqrt(((Sm[i:i + 500, None, :] - E[None, :, :]) ** 2).sum(2)).min(1) * 100
    near_miss = (from_dxf > FAIL_CM) & (from_dxf < 25)

    nm = []
    for i in np.nonzero(near_miss)[0]:
        for c in nm:
            if math.dist(c['at_m'], Sm[i]) < 0.5: c['cm_of_line'] += 1; c['max_cm'] = max(c['max_cm'], round(float(from_dxf[i]), 1)); break
        else: nm.append({'at_m': [float(Sm[i][0]), float(Sm[i][1])], 'cm_of_line': 1, 'max_cm': round(float(from_dxf[i]), 1)})
    for c in nm:
        x, y = c['at_m']; c['at_dxf_cm'] = [round((x * cr + y * sr) / s + ox), round((-x * sr + y * cr) / s + oy)]; del c['at_m']
    nm.sort(key=lambda c: -c['cm_of_line'])
    result = {
        'pixel_cm': 100 / ppm,
        'render_edges_vs_drawing': {'edge_pixels': int(len(d)), 'mean_cm': round(float(d.mean()), 2), 'p99_cm': round(float(np.percentile(d, 99)), 2), 'max_cm': round(float(d.max()), 2),
                                    'share_within_1cm': round(float((d <= 1.0).mean()), 4), 'over_%gcm_clusters' % FAIL_CM: clusters},
        'drawn_wall_lines_vs_render': {'samples_in_frame': int(len(Sm)), 'followed_within_%gcm' % FAIL_CM: int((from_dxf <= FAIL_CM).sum()),
                                       'near_miss_2_to_25cm_metres': round(float(near_miss.sum()) * 0.01, 2), 'near_miss_places': nm, 'not_modelled_over_25cm_metres': round(float((from_dxf >= 25).sum()) * 0.01, 2)},
    }
    (home / 'check' / 'design_check.json').write_text(json.dumps(result, indent=1))

    img = Image.open(home / 'out' / f"{S['home']}_plan_top.png").convert('RGB'); dr = ImageDraw.Draw(img)
    for A, B in segs: dr.line([to_px(A), to_px(B)], fill=(255, 0, 0), width=2)
    for c in clusters:
        x, y = to_px(c['at_m']); dr.ellipse([x - 30, y - 30, x + 30, y + 30], outline=(255, 220, 0), width=4)
    img.save(home / 'check' / 'plan_overlay.png')
    print(json.dumps(result, indent=1))

if __name__ == '__main__':
    main(sys.argv[1])
