"""Extract a clean shell JSON for one home from its DXF, guided by a trace file.

usage: python pipeline/extract_shell.py homes/<home>
       python pipeline/extract_shell.py --survey <plan.dxf>     what the drawing holds, before any tracing

Reads  homes/<home>/trace.json + heights.json and the DXF named in the trace.
Writes homes/<home>/shell.json (metres, north-up frame) and prints a check report.
Every traced point is snapped to a real DXF vertex; anything that does not land
on the drawing, and any size that differs from the drawing's own dimensions by
more than 2 cm, is reported rather than fixed.
"""
import json, math, re, sys
from pathlib import Path
import ezdxf
sys.path.insert(0, str(Path(__file__).parent))
from home_data import need, fail, is_legacy, railings, SCENE_KEYS, BLANKS

SNAP_TOL = 2.0      # cm
MISMATCH = 2.0      # cm

def flatten(e, layer=None):
    """Yield (layer, [points]) in world coordinates, exploding inserts."""
    t = e.dxftype(); layer = layer or e.dxf.layer
    if t == 'LINE':
        yield layer, 'LINE', [(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]
    elif t == 'LWPOLYLINE':
        pts = [(p[0], p[1]) for p in e.get_points('xy')]
        if e.closed: pts.append(pts[0])
        yield layer, 'PL', pts
    elif t == 'ARC':
        c, r, a0, a1 = e.dxf.center, e.dxf.radius, e.dxf.start_angle, e.dxf.end_angle
        if a1 < a0: a1 += 360
        n = max(8, int((a1 - a0) / 3))
        yield layer, 'ARC', [(c.x + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
                              c.y + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]
    elif t == 'INSERT':
        try:
            for v in e.virtual_entities():
                yield from flatten(v, layer)
        except Exception:
            pass

def seg_dist(p, a, b):
    ax, ay = a; bx, by = b; px, py = p
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)

def ftin(s):
    m = re.match(r"\s*(\d+)'-(\d+)''", s)
    return (int(m.group(1)) * 12 + int(m.group(2))) * 2.54

def survey(dxf):
    """Print what a plan DXF holds, so the hand trace can start: layers, extent, room labels, dimensions."""
    dxf = Path(dxf).expanduser()
    if not dxf.exists(): fail(f"no drawing at {dxf}")
    doc = ezdxf.readfile(dxf); msp = doc.modelspace(); per = {}; xs = []; ys = []
    for e in msp:
        for l, k, pts in flatten(e):
            c = per.setdefault(l, {'LINE': 0, 'PL': 0, 'ARC': 0}); c[k] += 1; xs += [p[0] for p in pts]; ys += [p[1] for p in pts]
    if not xs: fail(f"{dxf.name}: no lines, polylines or arcs in model space")
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    print(f"{dxf.name}: extent x {min(xs):.1f} to {max(xs):.1f}, y {min(ys):.1f} to {max(ys):.1f} ({w:.0f} x {h:.0f} drawing units; $INSUNITS {doc.header.get('$INSUNITS', 'not set')})")
    print('layers with linework (lines, polylines, arcs):')
    for l, c in sorted(per.items(), key=lambda kv: -sum(kv[1].values())): print(f"  {l!r}: {c['LINE']}, {c['PL']}, {c['ARC']}")
    labels = [e for e in msp.query('MTEXT') if re.search(r"\d+'-\d+''x", e.text)]
    print(f"room labels with sizes ({len(labels)}):")
    for e in labels: print(f"  at [{e.dxf.insert.x:.0f}, {e.dxf.insert.y:.0f}]: {e.plain_text().strip()!r}".replace('\\n', ' / '))
    others = sorted({e.plain_text().strip()[:40] for e in msp.query('MTEXT TEXT') if e not in labels} - {''}) if labels is not None else []
    print(f"other text ({len(others)}): {others[:40]}")
    print(f"dimension entities: {len(msp.query('DIMENSION'))}; block inserts by layer: { {l: n for l, n in sorted(__import__('collections').Counter(i.dxf.layer for i in msp.query('INSERT')).items())} }")
    print(f"\nThis is as far as a drawing goes on its own. NEXT STEP IS BY HAND: copy {BLANKS}trace.json and heights.json into the home's folder, "
          "trace rooms, wall runs and openings over this drawing, take every opening type and height from the home's own working drawing, then run extract_shell.py on the folder.")

def main(home_dir):
    home = Path(home_dir)
    for f in ('trace.json', 'heights.json'):
        if not (home / f).exists():
            fail(f"{home} has no {f}. This is the hand-trace step: copy {BLANKS}{f} into {home}/ and fill it from the drawing. "
                 "To see what a drawing holds first: python pipeline/extract_shell.py --survey <plan.dxf>")
    tr = json.loads((home / 'trace.json').read_text())
    H = json.loads((home / 'heights.json').read_text())
    T = f"{home}/trace.json"
    for k in ('home', 'dxf', 'units_per_m', 'north_cw_from_plus_x_deg', 'origin', 'origin_note', 'site', 'wall_layers', 'rooms', 'wall_runs'): need(tr, k, T)
    if not is_legacy(tr):
        for k in ('default_view', 'floor_above', 'opening_types', 'check_wall_layers'): need(tr, k, T)
    empty = [k for k in ('home', 'dxf', 'north_cw_from_plus_x_deg', 'origin', 'wall_layers', 'rooms', 'wall_runs') if tr[k] in ('', None, [], {})]
    empty += ['site.' + k for k in ('lat', 'lon', 'tz_hours') if tr['site'].get(k) is None]
    if empty: fail(f"{T} is not filled in yet: {', '.join(empty)} {'is' if len(empty) == 1 else 'are'} empty. This is the hand-trace step; each key is explained in the file's own _keys.")
    for k in ('clear_ceiling', 'skirting', 'floor_to_floor'):
        if need(H, k, f"{home}/heights.json") is None: fail(f"{home}/heights.json '{k}' is empty. Take it from the home's own working drawing.")
    dxf = Path(tr['dxf']).expanduser()
    if not dxf.is_file(): fail(f"{T} names the drawing {tr['dxf']}, which is not on this machine.")
    doc = ezdxf.readfile(dxf); msp = doc.modelspace()
    report = {'snapped': 0, 'on_line': 0, 'derived': 0, 'not_on_drawing': [], 'mismatches': [], 'checks': []}

    wall_layers = set(tr['wall_layers'])
    polys = [(l, k, pts) for e in msp for l, k, pts in flatten(e) if l in wall_layers]
    verts = [p for _, _, pts in polys for p in pts]
    if not verts: fail(f"{T} wall_layers match no linework in {dxf.name}. Layers asked for: {sorted(wall_layers)}. Run --survey on the drawing for its layer names.")
    segs = [(a, b) for _, _, pts in polys for a, b in zip(pts, pts[1:])]

    def snap(p, derived=False, what=''):
        best = min(verts, key=lambda v: math.dist(v, p))
        if math.dist(best, p) <= SNAP_TOL:
            report['snapped'] += 1; return best
        d = min(seg_dist(p, a, b) for a, b in segs)
        if derived:
            report['derived'] += 1; return tuple(p)
        if d <= 0.5:
            report['on_line'] += 1; return tuple(p)
        report['not_on_drawing'].append({'what': what, 'pt': p, 'nearest_vertex_cm': round(math.dist(best, p), 1)})
        return tuple(p)

    # ---- frame: DXF cm -> metres, north up, origin at trace origin
    ox, oy = tr['origin']; s = 1.0 / tr['units_per_m']
    rot = math.radians(90 + tr['north_cw_from_plus_x_deg'])
    cr, sr = math.cos(rot), math.sin(rot)
    def M(p):
        x, y = (p[0] - ox) * s, (p[1] - oy) * s
        return [round(x * cr - y * sr, 4), round(x * sr + y * cr, 4)]

    def hval(v):
        return need(H, v, f"{home}/heights.json", 'A trace entry asks for this height by name.') if isinstance(v, str) else v

    # ---- terrace curve from the drawing's arcs
    def chain_curve(c, room):
        start = snap(c['via_line_to'], what=f'{room} curve start'); end = snap(c['to'], what=f'{room} curve end')
        arcs = [pts for l, k, pts in polys if k == 'ARC' and l == c['arc_layer']]
        out = [snap(c['from'], what=f'{room} curve from'), start]; cur = start; used = set()
        while math.dist(cur, end) > 1.0:
            for i, a in enumerate(arcs):
                if i in used: continue
                if math.dist(a[0], cur) < 1.0: out += a[1:]; cur = a[-1]; used.add(i); break
                if math.dist(a[-1], cur) < 1.0: out += a[-2::-1]; cur = a[0]; used.add(i); break
            else:
                raise SystemExit('%s curve does not chain from %s' % (room, cur))
        return out

    rooms = {}; rooms_cm = {}; curves_cm = {}
    for name, r in tr['rooms'].items():
        pts = []
        for k in ('pts', 'floor', 'ceiling'): need(r, k, f"{T} rooms.{name}")
        if not is_legacy(tr): need(r, 'kind', f"{T} rooms.{name}", 'One of: room, toilet, outdoor.')
        for i, p in enumerate(r['pts']):
            if p == 'CURVE':
                curve_cm = curves_cm[name] = chain_curve(need(r, 'curve', f"{T} rooms.{name}", "Its pts has 'CURVE'."), name); pts += curve_cm[1:]   # 'from' point is already in the list
            else:
                pts.append(snap(p, i in r.get('derived_pts', []), f'room {name} pt {i}'))
        rooms_cm[name] = pts
        rooms[name] = {'floor': r['floor'], 'ceiling': r['ceiling'], 'outline': [M(p) for p in pts]}
        if 'level' in r: rooms[name]['level'] = r['level']       # a floor set below the rooms, such as a toilet wet area
        if 'kind' in r: rooms[name]['kind'] = r['kind']
        if 'roof' in r: rooms[name]['roof'] = {**r['roof'], 'eave': hval(r['roof']['eave'])}

    # ---- wall runs -> prisms (full height, lintel above an opening, sill wall below)
    top = H['clear_ceiling']; prisms = []; openings = []
    for w in tr['wall_runs']:
        a = snap(w['a'], w.get('derived_a', False), w['id'] + ' a'); b = snap(w['b'], w.get('derived_b', False), w['id'] + ' b')
        L = math.dist(a, b); ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        nx, ny = (-uy, ux) if w['side'] == 'left' else (uy, -ux)
        t = w['thickness']
        def quad(u0, u1):
            return [M((a[0] + ux * u0, a[1] + uy * u0)), M((a[0] + ux * u1, a[1] + uy * u1)),
                    M((a[0] + ux * u1 + nx * t, a[1] + uy * u1 + ny * t)), M((a[0] + ux * u0 + nx * t, a[1] + uy * u0 + ny * t))]
        cuts = []
        for o in w['openings']:
            oa = snap(o['a'], o.get('derived_a', False), o['id'] + ' a'); ob = snap(o['b'], False, o['id'] + ' b')
            u0 = (oa[0] - a[0]) * ux + (oa[1] - a[1]) * uy; u1 = (ob[0] - a[0]) * ux + (ob[1] - a[1]) * uy
            off = max(seg_dist(oa, a, b), seg_dist(ob, a, b))
            if off > 0.5: report['mismatches'].append(f"opening {o['id']} is {off:.1f} cm off its wall line")
            sill, head = hval(o['sill']), hval(o['head'])
            cuts.append((u0, u1, sill, head, o))
            posts = door_posts(msp, o, oa, (ux, uy), u1 - u0) if o.get('insert_layer') else None
            openings.append({'id': o['id'], 'type': o['type'], 'wall': w['id'], 'state': o['state'],
                             'a': M(oa), 'b': M(ob), 'out': M((ox + nx * 100, oy + ny * 100)),
                             'width': round((u1 - u0) / 100, 4), 'thickness': t / 100, 'sill': sill, 'head': head,
                             'provisional_sill': isinstance(o['sill'], str) and o['sill'].startswith('PROVISIONAL'),
                             'posts': posts, 'spec': o.get('spec'), 'open_panels': o.get('open_panels', []),
                             'depth': o.get('depth', 0) / 100, 'hinge': o.get('hinge'), 'swing': o.get('swing'), 'open_deg': o.get('open_deg', 0)})
        cuts.sort(); u = 0.0
        for u0, u1, sill, head, o in cuts:
            if u0 - u > 0.05: prisms.append({'id': w['id'], 'kind': w['kind'], 'footprint': quad(u, u0), 'z0': 0.0, 'z1': top})
            if head < top: prisms.append({'id': o['id'] + '_lintel', 'kind': 'lintel', 'footprint': quad(u0, u1), 'z0': head, 'z1': top})
            if sill > 0:   prisms.append({'id': o['id'] + '_sill', 'kind': 'sill', 'footprint': quad(u0, u1), 'z0': 0.0, 'z1': sill})
            u = u1
        if L - u > 0.05: prisms.append({'id': w['id'], 'kind': w['kind'], 'footprint': quad(u, L), 'z0': 0.0, 'z1': top})
    for bl in tr.get('blocks', []):
        pts = [snap(p, i in bl.get('derived_pts', []), f"block {bl['id']} pt {i}") for i, p in enumerate(bl['pts'])]
        prisms.append({'id': bl['id'], 'kind': bl['kind'], 'footprint': [M(p) for p in pts], 'z0': 0.0, 'z1': hval(bl['z1']) if 'z1' in bl else top})

    # ---- skirting: room edges that are walls, minus floor-level openings
    skirting = []
    floor_ops = [(o, c) for w in tr['wall_runs'] for o in w['openings'] if hval(o['sill']) == 0
                 for c in [(snap(o['a'], True), snap(o['b'], True))]]
    for name, r in tr['rooms'].items():
        if not r.get('skirting'): continue
        pts = rooms_cm[name]
        for i in range(len(pts)):
            if i in r.get('open_edges', []): continue
            a, b = pts[i], pts[(i + 1) % len(pts)]; L = math.dist(a, b)
            if L < 1: continue
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            gaps = []
            for o, (oa, ob) in floor_ops:
                if seg_dist(oa, a, b) < 1 and seg_dist(ob, a, b) < 1:
                    us = sorted(((p[0] - a[0]) * ux + (p[1] - a[1]) * uy) for p in (oa, ob)); gaps.append(us)
            u = 0.0
            for g0, g1 in sorted(gaps):
                if g0 - u > 1: skirting.append({'room': name, 'floor': r['floor'], 'a': M((a[0] + ux * u, a[1] + uy * u)), 'b': M((a[0] + ux * g0, a[1] + uy * g0))})
                u = max(u, g1)
            if L - u > 1: skirting.append({'room': name, 'floor': r['floor'], 'a': M((a[0] + ux * u, a[1] + uy * u)), 'b': M(b)})

    # ---- size checks against the drawing's own DIMENSION entities and room labels
    dims = []
    for d in msp.query('DIMENSION'):
        try: dims.append(d.get_measurement())
        except Exception: pass
    labels = [(e.dxf.insert.x, e.dxf.insert.y, e.text) for e in msp.query('MTEXT') if re.search(r"\d+'-\d+''x", e.text)]
    for c in tr.get('checks', []):
        if 'expect_cm' not in c and not (dims and labels):
            fail(f"{T} check '{c['name']}' compares against the drawing's own dimensions and room labels, but {dxf.name} has {len(dims)} dimensions and {len(labels)} sized room labels. Give the check an 'expect_cm' from the working drawing instead.")
        if 'extent_y_from' in c:
            got = max(p[1] for p in rooms_cm[c['room']]) - c['extent_y_from']
        else:
            got = math.dist(snap(c['a'], c.get('derived', False), c['name']), snap(c['b'], False, c['name']))
        row = {'name': c['name'], 'extracted_cm': round(got, 1)}
        if 'expect_cm' in c:
            row['stated_cm'] = c['expect_cm']; row['diff_cm'] = round(got - c['expect_cm'], 1)
        else:
            near = min(dims, key=lambda v: abs(v - got)); row['dimension_cm'] = round(near, 1); row['diff_dimension_cm'] = round(got - near, 1)
            lx, ly, txt = min(labels, key=lambda l: math.hypot(l[0] - c['label_at'][0], l[1] - c['label_at'][1]))
            part = txt.split('\\P')[-1].split('x')[c['label_part']]
            row['label'] = part.strip(); row['label_cm'] = round(ftin(part), 1); row['diff_label_cm'] = round(got - ftin(part), 1)
        report['checks'].append(row)
        for k in ('diff_cm', 'diff_dimension_cm', 'diff_label_cm'):
            if k in row and abs(row[k]) > MISMATCH:
                report['mismatches'].append(f"{c['name']}: extracted {row['extracted_cm']} cm vs {k[5:-3]} ({row.get('label', '')}) differs by {row[k]} cm")

    rails = []                                   # none, one or several: along a room's traced curve, or along a path of its own
    for i, rl in enumerate(railings(tr)):
        R = f"{T} railing[{i}]"
        if rl.get('along') == 'terrace_curve': room = 'terrace'                     # as G-304's trace wrote it
        else: room = rl.get('along_curve_of')
        if room:
            if room not in curves_cm: fail(f"{R} runs along the curve of room '{room}', but that room has no 'CURVE' in its pts.")
            path = curves_cm[room] + [rooms_cm[room][-1]]
        else: path = [snap(p, False, f'railing {i} pt {j}') for j, p in enumerate(need(rl, 'path', R, "Give 'path' (points in drawing units) or 'along_curve_of' (a room name)."))]
        rails.append({'path': [M(p) for p in path], 'height': hval(need(rl, 'height', R)), **({'planting_bed': rl['planting_bed']} if rl.get('planting_bed') else {})})
    out = {
        'home': tr['home'], 'units': 'metres', 'frame': 'x east, y north, origin ' + tr['origin_note'],
        'transform': {'origin_dxf_cm': tr['origin'], 'rot_deg': 90 + tr['north_cw_from_plus_x_deg'], 'scale': s},
        'site': tr['site'], 'heights': {k: v for k, v in H.items() if not k.startswith('_')},
        'fitout': [{'id': f['id'], 'footprint': [M(p) for p in f['pts']], 'z1': hval(f['z1'])} for f in tr.get('fitout', [])],
        'above': [{'outline': x['outline_m'], 'soffit': x['soffit']} for x in tr.get('above', [])],     # slabs of the home above that cover outdoor space
        'rooms': rooms, 'walls': prisms, 'openings': openings, 'skirting': skirting,
        **({'railing': rails[0] if isinstance(tr['railing'], dict) else rails} if rails else {}),
        'report': report,
    }
    if not is_legacy(tr): out.update({k: tr[k] for k in SCENE_KEYS if k in tr})
    (home / 'shell.json').write_text(json.dumps(out, indent=1))
    print(f"points snapped to drawing vertices: {report['snapped']}, on a drawn line: {report['on_line']}, derived: {report['derived']}")
    print('not on drawing:', report['not_on_drawing'] or 'none')
    for r in report['checks']: print(' ', r)
    print('MISMATCHES over %.0f cm:' % MISMATCH); [print('  -', m) for m in report['mismatches']] or print('  none')
    print('walls', len(prisms), 'openings', len(openings), 'skirting runs', len(skirting), '->', home / 'shell.json')

def door_posts(msp, o, oa, u, width):
    """Read frame and mullion positions (cm along the opening) from the door block drawn in the opening."""
    ux, uy = u; best = None
    for ins in msp.query('INSERT'):
        if ins.dxf.layer != o['insert_layer']: continue
        us = set(); inside = 0
        for _, _, pts in flatten(ins):
            for p, q in zip(pts, pts[1:]):
                pu = (p[0] - oa[0]) * ux + (p[1] - oa[1]) * uy; pv = -(p[0] - oa[0]) * uy + (p[1] - oa[1]) * ux
                qu = (q[0] - oa[0]) * ux + (q[1] - oa[1]) * uy; qv = -(q[0] - oa[0]) * uy + (q[1] - oa[1]) * ux
                if -1 <= pu <= width + 1 and abs(pv) < 25: inside += 1
                if abs(pu - qu) < 0.5 and abs(pv - qv) >= 5.0 and -1 <= pu <= width + 1 and -1 <= min(pv, qv) and max(pv, qv) <= 21: us.add(round(pu, 1))
        if inside > 10 and (best is None or inside > best[0]): best = (inside, sorted(us))
    if not best: return None
    posts = [round(v / 100, 4) for v in best[1]]
    if len(posts) % 2: raise SystemExit(f"door block in {o['id']}: odd number of frame lines {posts}")
    return posts

if __name__ == '__main__':
    if len(sys.argv) < 2: fail('usage: extract_shell.py homes/<home>   or   extract_shell.py --survey <plan.dxf>')
    survey(sys.argv[2]) if sys.argv[1] == '--survey' else main(sys.argv[1])
