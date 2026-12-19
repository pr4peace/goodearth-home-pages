"""Build the light 3D shell of one home from shell.json and render plain views.

usage: /Applications/Blender.app/Contents/MacOS/Blender -b --python pipeline/build_shell.py -- homes/<home> [--engine cycles|eevee] [--date 2026-12-17] [--time 16.0]

Everything is generated: no imported assets, no furniture, no plants.
Sizes that the drawings and rules do not give are collected in PLACEHOLDERS
below so they are in one place and easy to replace once answered; a home's
trace.json can override any of them under "placeholders".
What differs from home to home (the first view, room kinds and levels, opening
types, railings, planting bed, the floor above) is read from shell.json, which
extract_shell.py fills from trace.json; pipeline/home_data.py lists the keys.
"""
import bpy, bmesh, json, math, os, sys, time
from pathlib import Path
from mathutils import Vector, Matrix

import sys as _s
_a = _s.argv[_s.argv.index('--') + 1:]
KOTA_OFFSET = _a[_a.index('--kota-offset') + 1] if '--kota-offset' in _a else 45   # diagonal, picked by Prashanth 17 Dec
VARIANT = ('_' + _a[_a.index('--variant') + 1]) if '--variant' in _a else ''

PLACEHOLDERS = {                       # not given by the drawings or the rules
    'slab_thickness': 0.175,           # floor-to-floor minus clear ceiling
    'skirting_thickness': 0.012,
    'leaf_stile': 0.055, 'leaf_top_rail': 0.055, 'leaf_bottom_rail': 0.12, 'leaf_thickness': 0.035, 'leaf_mid_rail_z': 0.95, 'leaf_mid_rail': 0.09,
    'grill_bar': 0.012, 'grill_spacing': 0.119,       # horizontal black bars, 15 mm at 119 mm centres, as drawn on FD3 (RULES section 3)
    'verandah_roof_thickness': 0.06, 'rafter_width': 0.05, 'rafter_depth': 0.10, 'rafter_spacing': 0.45, 'batten_width': 0.05, 'batten_depth': 0.025, 'batten_spacing': 0.30,   # rafter and batten sizes are placeholders (RULES section 5)
    'french_glass_open_deg': 72, 'side_shutters_open': False, 'threshold': 0.025,
    'frame_head': 0.06, 'window_frame': 0.045, 'main_door_frame': 0.065,
    'frame_depth': 0.09, 'frame_v1': 0.175,   # frame is 3.5 in deep, not the full wall (Prashanth, 17 Dec); its outer face sits where the DXF door block puts it
    'french_open_deg': 95, 'window_open_deg': 45,   # open window shutters stand at about 45 degrees so the shutter is seen (Prashanth, 17 Dec)
    'rail_bar': 0.012, 'rail_bar_spacing': 0.10, 'rail_flat': 0.04, 'rail_bottom_gap': 0.05,
    'kota_slab': 0.60, 'kota_grid_deg_from_dxf_x': 21.8 + float(KOTA_OFFSET),
    'verandah_slab': 0.60, 'terrace_tile': 0.30,
    'door_stile': 0.10, 'door_bottom_rail': 0.20, 'door_mid_rail': 0.12, 'door_mid_rail_z': 0.80,   # internal door leaf members, scaled off DW-02
    'bay_seat_board': 0.025, 'bay_cheek': 0.10, 'bay_slab': 0.12, 'counter_top': 0.04, 'toilet_tile': (0.60, 1.20), 'toilet_tile_to': 2.10, 'toilet_drop': -0.01,   # 2 x 4 ft tile to door height, floor 10 mm down (Prashanth, 17 Dec); tile laid upright is a placeholder
    'bed_width': 0.45,                 # width of the flush planting bed along the terrace edge; not given
    'terrace_finish_level': 0.0, 'verandah_finish_level': -0.05,   # verandah 50 mm below the rooms (G-204 working drawing)
}

argv = sys.argv[sys.argv.index('--') + 1:]
HOME = Path(argv[0]).resolve()
def opt(name, default):
    return argv[argv.index(name) + 1] if name in argv else default
TAG = opt('--tag', '')     # with --shots: write to out/stills/<tag>/ and leave the home's own renders, .blend and log alone (sun studies, drawing passes)
ENGINE = opt('--engine', 'cycles'); DATE = opt('--date', '2026-12-17'); HOUR = float(opt('--time', '16.0'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_data
if not (HOME / 'shell.json').exists(): home_data.fail(f"{HOME} has no shell.json. Run pipeline/extract_shell.py on the folder first.")
S = json.loads((HOME / 'shell.json').read_text()); H = S['heights']; P = PLACEHOLDERS
for k_ in ('clear_ceiling', 'skirting', 'floor_to_floor'): home_data.need(H, k_, f"{HOME}/heights.json")
if home_data.is_legacy(S): home_data.legacy_defaults(S, P)          # G-304: written before the per-home keys existed
else:
    home_data.check_scene(S, f"{HOME}/shell.json")
    P['slab_thickness'] = round(H['floor_to_floor'] - H['clear_ceiling'], 4)
    for k_, v_ in S.get('placeholders', {}).items():
        if k_.startswith('_'): continue
        if k_ not in P: home_data.fail(f"{HOME}/trace.json placeholders has '{k_}', which is not a size build_shell.py uses. Its sizes: {', '.join(P)}.")
        P[k_] = v_
TYPES = S['opening_types']; DV = S['default_view']
dd_ = opt('--door-deg', '')
if dd_:      # sections: every open door leaf at this angle (Prashanth, 19 Dec 2026: 45 degrees, a leaf at 90 reads as part of the wall beside it)
    for o_ in S['openings']:
        if o_.get('open_deg'): o_['open_deg'] = float(dd_)
    P['french_glass_open_deg'] = float(dd_); P['french_open_deg'] = float(dd_)
OUT = HOME / 'out'; CHECK = HOME / 'check'; OUT.mkdir(exist_ok=True); CHECK.mkdir(exist_ok=True)
ROT = math.radians(S['transform']['rot_deg'])        # DXF x axis -> this angle in the north-up frame

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------------------------------------------------------------- geometry helpers
groups = {}                                           # object name -> (bmesh, material name)
def bm_for(name, mat):
    if name not in groups: groups[name] = (bmesh.new(), mat)
    return groups[name][0]

def prism(name, mat, footprint, z0, z1):
    bm = bm_for(name, mat)
    lo = [bm.verts.new((x, y, z0)) for x, y in footprint]; hi = [bm.verts.new((x, y, z1)) for x, y in footprint]
    n = len(lo)
    bm.faces.new(lo[::-1]); bm.faces.new(hi)
    for i in range(n): bm.faces.new((lo[i], lo[(i + 1) % n], hi[(i + 1) % n], hi[i]))

def box8(name, mat, corners):
    bm = bm_for(name, mat); v = [bm.verts.new(c) for c in corners]
    for f in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)): bm.faces.new([v[i] for i in f])

class Frame:
    """Local frame of an opening: u along the wall from jamb a, v outward, z up."""
    def __init__(self, a, b, out):
        self.o = Vector((a[0], a[1], 0)); self.u = (Vector((b[0], b[1], 0)) - self.o).normalized(); self.v = Vector((out[0], out[1], 0)).normalized()
    def pt(self, u, v, z): return self.o + self.u * u + self.v * v + Vector((0, 0, z))
    def rod(self, name, mat, u0, u1, vc, zc, r, hinge=None, ang=0.0, n=10):
        """A round rod along the wall between u0 and u1, centred at (vc, zc)."""
        def tr(u, v):
            if hinge is None: return u, v
            du, dv = u - hinge[0], v - hinge[1]; c, s = math.cos(ang), math.sin(ang)
            return hinge[0] + du * c - dv * s, hinge[1] + du * s + dv * c
        bm = bm_for(name, mat); rings = []
        for u in (u0, u1):
            rings.append([bm.verts.new(self.pt(*tr(u, vc + r * math.cos(2 * math.pi * i / n)), zc + r * math.sin(2 * math.pi * i / n))) for i in range(n)])
        bm.faces.new(rings[0][::-1]); bm.faces.new(rings[1])
        for i in range(n): bm.faces.new((rings[0][i], rings[0][(i + 1) % n], rings[1][(i + 1) % n], rings[1][i]))
    def box(self, name, mat, u0, u1, v0, v1, z0, z1, hinge=None, ang=0.0):
        def tr(u, v):
            if hinge is None: return u, v
            du, dv = u - hinge[0], v - hinge[1]; c, s = math.cos(ang), math.sin(ang)
            return hinge[0] + du * c - dv * s, hinge[1] + du * s + dv * c
        cs = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
        box8(name, mat, [self.pt(*tr(u, v), z) for z in (z0, z1) for u, v in cs])

def inside(pt, poly):
    x, y = pt; c = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: c = not c
    return c

# ---------------------------------------------------------------- shell
def slab_over(outline, z):      # Prashanth 19 Dec 2026: soffit and slab front a good earth green; slab edges on exposed walls are clad with the wall brick (no slab line)
    prism('ledges', 'wall', outline, z, z + slab); prism('soffit', 'soffit', outline, z - 0.004, z)
top = H['clear_ceiling']; slab = P['slab_thickness']
FLOORS = ('kota', 'verandah_granite', 'terrace_tile', 'grass', 'toilet_granite')      # floor finishes that have a material below
for name, r in S['rooms'].items():
    if r['floor'] not in FLOORS: home_data.fail(f"{HOME}/trace.json rooms.{name}.floor is '{r['floor']}'. Floors this script can show: {', '.join(FLOORS)}. Add a material for a new one in build_shell.py.")
    z = r.get('level', 0.0)
    prism('floor_' + r['floor'], r['floor'], r['outline'], z - slab, z)
    if r.get('roof'):                                  # sloping tile roof: eave on one edge, rising towards the building
        o_ = r['outline']; i0, i1 = r['roof']['eave_edge']; a, b = Vector(o_[i0]), Vector(o_[i1]); d = (b - a).normalized(); n = Vector((-d.y, d.x))
        cen = sum((Vector(q) for q in o_), Vector((0, 0))) / len(o_)
        if (cen - a).dot(n) < 0: n = -n
        tp = math.tan(math.radians(r['roof']['pitch_deg'])); th_ = P['verandah_roof_thickness']; bm = bm_for('roof_tile', 'roof_tile')
        rz_ = P['rafter_depth'] + P['batten_depth']        # tiles sit on battens on rafters; the rafter soffit is at the eave height
        lo = [bm.verts.new((q[0], q[1], r['roof']['eave'] + rz_ + max(0.0, (Vector(q) - a).dot(n)) * tp)) for q in o_]
        hi = [bm.verts.new((v.co.x, v.co.y, v.co.z + th_)) for v in lo]; k = len(lo)
        bm.faces.new(lo[::-1]); bm.faces.new(hi)
        for i in range(k): bm.faces.new((lo[i], lo[(i + 1) % k], hi[(i + 1) % k], hi[i]))
        Lr = (b - a).length; Dr = max((Vector(q) - a).dot(n) for q in o_); bt = bm_for('roof_timber', 'timber'); e0 = r['roof']['eave']
        def _stick(p0, p1, w, zlo, zhi):              # a sloping timber member from p0 to p1 (plan points), w wide, between zlo and zhi above the rafter soffit plane
            dd = (p1 - p0).normalized(); nn = Vector((-dd.y, dd.x)) * (w / 2); vs = []
            for p in (p0 - nn, p0 + nn, p1 + nn, p1 - nn):
                zb = e0 + max(0.0, (p - a).dot(n)) * tp
                vs.append((bt.verts.new((p.x, p.y, zb + zlo)), bt.verts.new((p.x, p.y, zb + zhi))))
            bt.faces.new([v[0] for v in vs][::-1]); bt.faces.new([v[1] for v in vs])
            for i in range(4): bt.faces.new((vs[i][0], vs[(i + 1) % 4][0], vs[(i + 1) % 4][1], vs[i][1]))
        s_ = 0.08
        while s_ <= Lr - 0.05:                         # rafters run up the slope
            _stick(a + d * s_, a + d * s_ + n * Dr, P['rafter_width'], 0.0, P['rafter_depth']); s_ += P['rafter_spacing']
        t_ = 0.05
        while t_ <= Dr:                                # battens run across the rafters, under the tiles
            _stick(a + n * t_, a + n * t_ + d * Lr, P['batten_width'], P['rafter_depth'], rz_); t_ += P['batten_spacing']
        bw_ = bm_for('walls', 'wall'); zl_ = top - 0.02      # the walls stop at the ceiling line but the lean-to roof climbs above it: carry the wall face up to the roof soffit so brick runs to the top (Prashanth, 17 Dec 2026)
        for i in range(len(o_)):
            if {i, (i + 1) % len(o_)} == {i0, i1}: continue
            p0, p1 = Vector(o_[i]), Vector(o_[(i + 1) % len(o_)]); m_ = (p0 + p1) / 2; inw = (cen - m_).normalized() * 0.01
            z0_, z1_ = (r['roof']['eave'] + rz_ + max(0.0, (q - a).dot(n)) * tp for q in (p0, p1))
            if max(z0_, z1_) <= zl_ + 0.01: continue
            if z0_ < zl_: p0 = p1 + (p0 - p1) * ((z1_ - zl_) / (z1_ - z0_)); z0_ = zl_
            if z1_ < zl_: p1 = p0 + (p1 - p0) * ((z0_ - zl_) / (z0_ - z1_)); z1_ = zl_
            p0 += inw; p1 += inw
            bw_.faces.new([bw_.verts.new(c) for c in ((p0.x, p0.y, zl_), (p1.x, p1.y, zl_), (p1.x, p1.y, z1_), (p0.x, p0.y, z0_))])
    elif r['ceiling'] and r['kind'] == 'outdoor': slab_over(r['outline'], top)      # outdoor ceiling: the slab of the home above, earth-green soffit, brick-clad edge
    elif r['ceiling']: prism('ceiling', 'wall', r['outline'], top, top + slab)
for a_ in S.get('above', []): slab_over(a_['outline'], a_['soffit'])      # the slab of the home above over a terrace or verandah
for w in S['walls']:
    grp = {'lintel': 'lintels', 'sill': 'sills', 'standin': 'standin', 'ledge': 'ledges'}.get(w['kind'], 'walls')   # low ledge walls stay out of the plan mask
    prism(grp, 'wall', w['footprint'], w['z0'] - (0.07 if w['z0'] == 0 else 0), w['z1'])   # walls run down past the lower verandah floor
for sk in S['skirting']:
    a, b = Vector(sk['a']), Vector(sk['b']); d = (b - a).normalized(); n = Vector((-d.y, d.x))
    if not inside(tuple((a + b) / 2 + n * 0.05), S['rooms'][sk['room']]['outline']): n = -n
    t = P['skirting_thickness']
    prism('skirting_' + sk['floor'], sk['floor'], [tuple(a), tuple(b), tuple(b + n * t), tuple(a + n * t)], 0, H['skirting'])

for f_ in S.get('fitout', []):                         # kitchen counters as drawn on the plan: plain stand-ins, timber body and a light top
    prism('fitout', 'timber', f_['footprint'], 0.0, f_['z1'] - P['counter_top']); prism('fitout_top', 'counter', f_['footprint'], f_['z1'] - P['counter_top'], f_['z1'])

def grill(fr, u0, u1, z0, z1, vc, hinge=None, ang=0.0):
    """Horizontal black round rods between z0 and z1 (Cadence: grills and door-leaf bars are horizontal)."""
    bar, sp = P['grill_bar'], P['grill_spacing']; n = int((z1 - z0 - 0.04) / sp); zs = (z0 + z1) / 2 - (n - 1) * sp / 2   # fixed centres, set out from the middle
    for i in range(n):
        z = zs + i * sp; fr.rod('grill', 'black_metal', u0, u1, vc, z, bar / 2, hinge, ang)   # round rods, not square bars (Prashanth, 17 Dec)

def leaf(fr, u0, u1, zb, zt, hinge_side, ang, vc, door=False, mid=False, bars=False, solid_to=None, gmat='glass'):
    """One timber leaf between u0 and u1, hinged on one side, swung outward by ang.
    door: deeper bottom rail. mid: a mid rail. bars: horizontal bars fixed to the leaf on its room side (they move with it).
    solid_to: height up to which the leaf is a solid timber panel instead of glass."""
    st, tr_, th = P['leaf_stile'], P['leaf_top_rail'], P['leaf_thickness']; br = P['leaf_bottom_rail'] if door else st
    hu = u0 if hinge_side == 'a' else u1; sgn = 1 if hinge_side == 'a' else -1
    h = (hu, vc); a = sgn * ang; v0, v1 = vc - th / 2, vc + th / 2
    T = lambda *b: fr.box('timber', 'timber', *b, h, a)
    T(u0, u0 + st, v0, v1, zb, zt); T(u1 - st, u1, v0, v1, zb, zt)
    T(u0 + st, u1 - st, v0, v1, zb, zb + br); T(u0 + st, u1 - st, v0, v1, zt - tr_, zt)
    g0 = zb + br
    if solid_to:
        T(u0 + st, u1 - st, vc - 0.012, vc + 0.012, g0, solid_to); T(u0 + st, u1 - st, v0, v1, solid_to, solid_to + P['leaf_mid_rail']); g0 = solid_to + P['leaf_mid_rail']
    spans = [(g0, zt - tr_)]
    if mid and not solid_to:
        mz, mr = P['leaf_mid_rail_z'], P['leaf_mid_rail']; T(u0 + st, u1 - st, v0, v1, mz - mr / 2, mz + mr / 2); spans = [(g0, mz - mr / 2), (mz + mr / 2, zt - tr_)]
    fr.box(gmat, gmat, u0 + st, u1 - st, vc + 0.004, vc + 0.010, g0, zt - tr_, h, a)
    if bars:
        for z0_, z1_ in spans: grill(fr, u0 + st, u1 - st, z0_, z1_, vc - 0.008, h, a)

# Opening types (TYPES) come from the home's own schedule: trace.json 'opening_types'. Each panel: kind, width in metres, hinge side.
# w = window shutter (grill fixed to the frame), d = door leaf (bars on the leaf), k = kitchen door leaf (bars over a solid lower panel),
# v = ventilator, '|' = mullion. A fourth value is the sill of a part that starts above the floor.
def build_opening(fr, o, v0, v1):
    W, sill, head, th = o['width'], o['sill'], o['head'], P['leaf_thickness']; f = P['window_frame']; T = TYPES[o['spec']]
    panels = T['panels']; nm = panels.count('|'); tot = sum(p[1] for p in panels if p != '|')
    free = W - 2 * f - tot; mull = max(free / nm, 0.03) if nm else 0.0
    k = (W - 2 * f - mull * nm) / tot                      # shutters share whatever width is left after frame and mullions
    is_open = o['state'] == 'open'; vg = v0 + 0.02; vl = v0 + 0.045 + th / 2
    fr.box('timber', 'timber', 0, f, v0, v1, sill, head); fr.box('timber', 'timber', W - f, W, v0, v1, sill, head); fr.box('timber', 'timber', 0, W, v0, v1, head - f, head)
    if v0 > 0.01:                                          # the reveal on the room side of the frame is plaster, never brick: a thin lining over each jamb and the head
        fr.box('reveal_lining', 'wall', 0, 0.004, 0, v0, sill, head); fr.box('reveal_lining', 'wall', W - 0.004, W, 0, v0, sill, head); fr.box('reveal_lining', 'wall', 0, W, 0, v0, head - 0.004, head)
    if sill > 0: fr.box('timber', 'timber', 0, W, v0, v1, sill, sill + f)
    else:
        fr.box('timber', 'timber', 0, W, v0, o['thickness'], -0.07, P['threshold'])      # timber threshold, as deep as the frame
        fr.box('floor_kota', 'kota', 0, W, 0, v0, -0.02, 0)                              # room floor runs into the reveal up to the frame
    u = f; idx = -1
    for p in panels:
        if p == '|':
            fr.box('timber', 'timber', u, u + mull, v0, v1, sill, head); u += mull; continue
        idx += 1; kind, w, hinge = p[0], p[1] * k, p[2]; ps = p[3] if len(p) > 3 else sill; u0, u1 = u, u + w; u = u1
        if ps > sill:                                      # a window beside a door: wall below it, and its own sill member
            fr.box('sills', 'wall', u0 - mull / 2, W, 0, o['thickness'], 0, ps); fr.box('timber', 'timber', u0, W - f, v0, v1, ps, ps + f)
        zb = (ps + f) if ps > 0 else P['threshold'] + 0.003; zt = head - f
        if kind == 'w':                                    # window: grill fixed to the frame, glazed shutter outside it
            grill(fr, u0, u1, zb, zt, vg)   # the grill is fixed to the frame and runs unbroken behind the shutter stiles, from frame member to frame member (Prashanth, 17 Dec)
            leaf(fr, u0, u1, zb, zt, hinge, math.radians(P['window_open_deg']) if idx in o.get('open_panels', []) else 0.0, vl, door=ps == 0, mid=T.get('mid', False))
        elif kind == 'd':                                  # door leaf carrying its own bars
            leaf(fr, u0, u1, zb, zt, hinge, math.radians(P['french_glass_open_deg']) if is_open else 0.0, vl, door=True, mid=True, bars=True)
        elif kind == 'v':                                  # toilet ventilator: split shutter, fixed below and top hung above (Prashanth, 17 Dec); frosted, shown closed; the split at mid height is a placeholder
            zm = (zb + zt) / 2; fr.box('timber', 'timber', u0, u1, v0, v1, zm - f / 2, zm + f / 2)
            leaf(fr, u0, u1, zb, zm - f / 2, hinge, 0.0, vl, gmat='frosted'); leaf(fr, u0, u1, zm + f / 2, zt, hinge, 0.0, vl, gmat='frosted')
        else:                                              # kitchen door: bars over a solid lower panel
            leaf(fr, u0, u1, zb, zt, hinge, math.radians(P['french_glass_open_deg']) if is_open else 0.0, vl, door=True, bars=True, solid_to=P['leaf_mid_rail_z'])

def internal_door(fr, o):
    """D1, D1a, D2: Honne frame, full-height leaf of Honne stiles and rails with two rubberwood panels. Hinge side and swing are read off the plan."""
    W, t, head = o['width'], o['thickness'], o['head']; f = P['window_frame']; lh = head - f; th = P['leaf_thickness']   # the leaf runs the full height of the opening: nothing fixed above a door; above the frame is plastered wall (Prashanth, 17 Dec)
    T = lambda *b: fr.box('timber', 'timber', *b)
    T(0, f, 0, t, 0, head); T(W - f, W, 0, t, 0, head); T(0, W, 0, t, head - f, head)
    fr.box('floor_kota', 'kota', 0, W, 0, t, -0.02, 0)
    sw = o.get('swing') or 1; hs = o.get('hinge') or 'a'; ang = math.radians(o.get('open_deg') or 0) * sw * (1 if hs == 'a' else -1)
    vc = (t - th / 2) if sw > 0 else th / 2; h = ((f if hs == 'a' else W - f), vc); u0, u1 = f, W - f; zb, zt = 0.008, lh - 0.004
    st, br, mr, mz = P['door_stile'], P['door_bottom_rail'], P['door_mid_rail'], P['door_mid_rail_z']
    L = lambda grp, mat, *b: fr.box(grp, mat, *b, h, ang)
    L('timber', 'timber', u0, u0 + st, vc - th / 2, vc + th / 2, zb, zt); L('timber', 'timber', u1 - st, u1, vc - th / 2, vc + th / 2, zb, zt)
    for z0_, z1_ in ((zb, zb + br), (mz, mz + mr), (zt - st, zt)): L('timber', 'timber', u0 + st, u1 - st, vc - th / 2, vc + th / 2, z0_, z1_)
    L('rubberwood', 'rubberwood', u0 + st, u1 - st, vc - 0.008, vc + 0.008, zb + br, mz)   # Honne frame, stiles and rails with pale rubberwood panels, toilets included, as on L-102
    L('rubberwood', 'rubberwood', u0 + st, u1 - st, vc - 0.008, vc + 0.008, mz + mr, zt - st)

bay_rects = []
def bay(fr, o):
    """Bay window: a box projecting 600 from the inner wall face, seat at the sill, window on its outer face, head at the nib."""
    W, t, D, sill, head = o['width'], o['thickness'], o['depth'], o['sill'], o['head']; c = P['bay_cheek']
    fr.box('sills', 'wall', -c, W + c, t, D, sill - P['bay_slab'], sill)                 # projecting seat slab
    fr.box('walls', 'wall', -c, 0, t, D, sill, head); fr.box('walls', 'wall', W, W + c, t, D, sill, head)
    fr.box('lintels', 'wall', -c, W + c, t, D + 0.05, head, head + P['bay_slab'])        # flat top; the small outside roof and corbels are not modelled yet
    build_opening(fr, o, D - P['frame_depth'], D)
    fr.box('timber', 'timber', 0, W, -0.02, D - P['frame_depth'], sill, sill + P['bay_seat_board'])   # the bay seat is wood (Prashanth, 17 Dec); board thickness is a placeholder
    bay_rects.append([tuple(fr.pt(u, v, 0))[:2] for u, v in ((0, 0), (W, 0), (W, D), (0, D))])

for o in S['openings']:
    fr = Frame(o['a'], o['b'], o['out']); W = o['width']; sill, head = o['sill'], o['head']
    v1 = min(P['frame_v1'], o['thickness']); v0 = v1 - P['frame_depth']; vc = v0 + 0.02 + P['leaf_thickness'] / 2
    if o['type'] == 'bay': bay(fr, o)
    elif o['type'] == 'door': internal_door(fr, o)
    elif o.get('spec') in TYPES: build_opening(fr, o, v0, v1)
    elif o['type'] == 'main_door':                        # ED1: four-panel timber leaf on the drawing; shown here as a plain leaf
        f = P['main_door_frame']
        fr.box('timber', 'timber', 0, f, v0, v1, 0, head); fr.box('timber', 'timber', W - f, W, v0, v1, 0, head); fr.box('timber', 'timber', 0, W, v0, v1, head - f, head)
        fr.box('timber', 'timber', f, W - f, vc - 0.02, vc + 0.02, 0.005, head - f)
    else: home_data.fail(f"opening {o['id']} (type '{o['type']}', spec '{o.get('spec')}') is not in this home's opening_types. Add '{o.get('spec')}' to trace.json opening_types from the door and window schedule. Types given: {', '.join(TYPES)}.")

# railings: plain black vertical bars between two flat rails. A home has none, one or several.
# A railing may carry a flush planting bed along its inner side, inside the room named for it: soil level with the lawn, no upstand (RULES section 3).
# Low green stand-in mounds show the AI finishing step where planting is and how high; they are not the plants.
named_points = {}                                      # places a shot can aim at by name, such as the tree in a planting bed
hb, hf = P['rail_bar'] / 2, P['rail_flat'] / 2; z0 = P['rail_bottom_gap']; sp = P['rail_bar_spacing']; bw = P['bed_width']
for rail in home_data.railings(S):
    path = [Vector(p) for p in rail['path']]; rh = rail['height']
    pts = [path[0]]; carry = 0.0
    for a, b in zip(path, path[1:]):
        L = (b - a).length; d = sp - carry
        while d <= L: pts.append(a + (b - a) * (d / L)); d += sp
        carry = (carry + L) % sp
    for i, p in enumerate(pts):
        prism('railing', 'black_metal', [(p.x + hb * math.cos(2 * math.pi * k_ / 10), p.y + hb * math.sin(2 * math.pi * k_ / 10)) for k_ in range(10)], z0, rh)   # round bars (Prashanth, 17 Dec)
        if i + 1 < len(pts):
            q = pts[i + 1]; d = (q - p).normalized(); n = Vector((-d.y, d.x)) * hf
            quad = [tuple(p - n), tuple(q - n), tuple(q + n), tuple(p + n)]
            prism('railing', 'black_metal', quad, rh - 0.012, rh); prism('railing', 'black_metal', quad, z0, z0 + 0.012)
    bed = rail.get('planting_bed')
    if not bed: continue
    bed_outline = S['rooms'][bed['room']]['outline']
    run = 0.0; k_ = 0
    for a, b in zip(path, path[1:]):
        d = (b - a).normalized(); n = Vector((-d.y, d.x))
        if not inside(tuple((a + b) / 2 + n * 0.08), bed_outline): n = -n      # into the room, tested at this segment (the centroid test put the bed outside on the narrow strip)
        prism('planting_bed', 'bed', [tuple(a + n * 0.03), tuple(b + n * 0.03), tuple(b + n * bw), tuple(a + n * bw)], 0.0, 0.012)
        L = (b - a).length; t = (0.3 - run % 0.3) % 0.3
        while t <= L:
            k_ += 1; h1 = (math.sin(k_ * 12.9898) * 43758.5453) % 1; h2 = (math.sin(k_ * 78.233) * 12543.123) % 1
            c = a + d * t + n * (0.12 + h2 * (bw - 0.24)); r = 0.10 + 0.09 * h1; ht = 0.22 + 0.42 * h2
            prism('planting_standin', 'foliage', [(c.x + r * math.cos(i * math.pi / 3), c.y + r * math.sin(i * math.pi / 3)) for i in range(6)], 0.012, ht)
            t += 0.3
        run += L
    if not bed.get('tree'): continue
    # one slim tree in the middle of the bed's length (G-304: a plumeria, Prashanth, 17 Dec); trunk and canopy are stand-ins. Shots can aim at it by its name.
    half = run / 2; acc = 0.0
    for a, b in zip(path, path[1:]):
        L = (b - a).length
        if acc + L >= half:
            d = (b - a).normalized(); n = Vector((-d.y, d.x))
            if not inside(tuple((a + b) / 2 + n * 0.08), bed_outline): n = -n
            c = a + d * (half - acc) + n * (bw / 2); hexa = lambda r: [(c.x + r * math.cos(i * math.pi / 3), c.y + r * math.sin(i * math.pi / 3)) for i in range(6)]
            prism('planting_standin', 'foliage', hexa(0.04), 0.0, 1.7); prism('planting_standin', 'foliage', hexa(0.55), 1.7, 2.5); named_points[bed['tree']] = (c.x, c.y)
            break
        acc += L

# ---------------------------------------------------------------- materials (procedural)
def new_mat(name):
    m = bpy.data.materials.new(name)
    try: m.use_nodes = True
    except Exception: pass
    nt = m.node_tree; b = nt.nodes.get('Principled BSDF')
    return m, nt, b

def tiles(nt, bsdf, size, angle, c1, c2, mortar, mortar_size, rough, offset=0.0):
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); mp.vector_type = 'TEXTURE'
    mp.inputs['Rotation'].default_value = (0, 0, angle)
    br = nt.nodes.new('ShaderNodeTexBrick'); br.offset = offset; br.squash = 1.0
    for k, v in (('Scale', 1.0), ('Mortar Size', mortar_size), ('Mortar Smooth', 0.0), ('Bias', 0.0), ('Brick Width', size), ('Row Height', size)): br.inputs[k].default_value = v
    br.inputs['Color1'].default_value = (*c1, 1); br.inputs['Color2'].default_value = (*c2, 1); br.inputs['Mortar'].default_value = (*mortar, 1)
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 3.0; nz.inputs['Detail'].default_value = 6.0
    mix = nt.nodes.new('ShaderNodeMixRGB'); mix.blend_type = 'MULTIPLY'; mix.inputs['Fac'].default_value = 0.12
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], br.inputs['Vector']); nt.links.new(mp.outputs['Vector'], nz.inputs['Vector'])
    nt.links.new(br.outputs['Color'], mix.inputs['Color1']); nt.links.new(nz.outputs['Fac'], mix.inputs['Color2'])
    nt.links.new(mix.outputs['Color'], bsdf.inputs['Base Color']); bsdf.inputs['Roughness'].default_value = rough

mats = {}
m, nt, b = new_mat('wall'); mats['wall'] = m                      # off-white distemper with a little character
b.inputs['Base Color'].default_value = (0.80, 0.77, 0.70, 1); b.inputs['Roughness'].default_value = 0.92
nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 14.0; nz.inputs['Detail'].default_value = 8.0
bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.06
tc = nt.nodes.new('ShaderNodeTexCoord'); nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
nt.links.new(nz.outputs['Fac'], bp.inputs['Height']); nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])

m, nt, b = new_mat('soffit'); mats['soffit'] = m                    # earth-green plaster under the slab of the home above (verandah and terrace)
b.inputs['Base Color'].default_value = (0.1329, 0.15, 0.0685, 1); b.inputs['Roughness'].default_value = 0.9      # GoodEarth earthern green #666c4a, brand colour sheet (Photos Bridge, 'Brand Colours.jpg')
m, nt, b = new_mat('kota'); mats['kota'] = m                      # polished Kota, very light shade variation
tiles(nt, b, P['kota_slab'], ROT + math.radians(P['kota_grid_deg_from_dxf_x']), (0.27, 0.30, 0.27), (0.30, 0.325, 0.295), (0.12, 0.13, 0.12), 0.002, 0.14)
m, nt, b = new_mat('verandah_granite'); mats['verandah_granite'] = m   # dark granite with light strips (sheet E2 image 10)
tiles(nt, b, P['verandah_slab'], ROT, (0.035, 0.035, 0.038), (0.045, 0.045, 0.048), (0.55, 0.53, 0.48), 0.012, 0.35)
m, nt, b = new_mat('terrace_tile'); mats['terrace_tile'] = m      # Kota Terracotta tile, diagonal
tiles(nt, b, P['terrace_tile'], ROT + math.radians(45), (0.42, 0.17, 0.09), (0.46, 0.20, 0.11), (0.25, 0.14, 0.09), 0.004, 0.75)

m, nt, b = new_mat('roof_tile'); mats['roof_tile'] = m            # clay roof tile, plain stand-in
b.inputs['Base Color'].default_value = (0.36, 0.14, 0.08, 1); b.inputs['Roughness'].default_value = 0.8

m, nt, b = new_mat('brick'); mats['brick'] = m                    # exposed brick on external faces
uvn = nt.nodes.new('ShaderNodeTexCoord'); br = nt.nodes.new('ShaderNodeTexBrick'); br.offset = 0.5
# Cadence block as on L-102: 300 x 100 x 50 mm, showing the 300 x 50 face, 10 mm buff joints, brochure terracotta
for k_, v_ in (('Scale', 1.0), ('Mortar Size', 0.005), ('Mortar Smooth', 0.1), ('Bias', 0.0), ('Brick Width', 0.31), ('Row Height', 0.06)): br.inputs[k_].default_value = v_
br.inputs['Color1'].default_value = (0.40, 0.10, 0.055, 1); br.inputs['Color2'].default_value = (0.46, 0.13, 0.07, 1); br.inputs['Mortar'].default_value = (0.47, 0.25, 0.17, 1)   # joint tinted towards the block so the wall reads as one soft surface (Prashanth, 17 Dec 2026: grey pointing too stark); tone is a placeholder
nt.links.new(uvn.outputs['UV'], br.inputs['Vector']); nt.links.new(br.outputs['Color'], b.inputs['Base Color']); b.inputs['Roughness'].default_value = 0.85

m, nt, b = new_mat('grass'); mats['grass'] = m                    # plain stand-in for grass and planting, which come in the finishing step
b.inputs['Base Color'].default_value = (0.10, 0.19, 0.06, 1); b.inputs['Roughness'].default_value = 0.95

m, nt, b = new_mat('bed'); mats['bed'] = m                        # soil of the planting bed
b.inputs['Base Color'].default_value = (0.09, 0.06, 0.035, 1); b.inputs['Roughness'].default_value = 1.0
m, nt, b = new_mat('foliage'); mats['foliage'] = m                # stand-in planting mass
b.inputs['Base Color'].default_value = (0.07, 0.22, 0.05, 1); b.inputs['Roughness'].default_value = 0.9

m, nt, b = new_mat('toilet_granite'); mats['toilet_granite'] = m  # leather-finish granite: dark, matt
b.inputs['Base Color'].default_value = (0.045, 0.045, 0.047, 1); b.inputs['Roughness'].default_value = 0.6
m, nt, b = new_mat('toilet_tile'); mats['toilet_tile'] = m        # simple beige wall tile; tile size is a placeholder
uvn = nt.nodes.new('ShaderNodeTexCoord'); br = nt.nodes.new('ShaderNodeTexBrick'); br.offset = 0.0
for k_, v_ in (('Scale', 1.0), ('Mortar Size', 0.0015), ('Mortar Smooth', 0.0), ('Bias', 0.0), ('Brick Width', P['toilet_tile'][0]), ('Row Height', P['toilet_tile'][1])): br.inputs[k_].default_value = v_
br.inputs['Color1'].default_value = (0.72, 0.66, 0.56, 1); br.inputs['Color2'].default_value = (0.735, 0.675, 0.575, 1); br.inputs['Mortar'].default_value = (0.58, 0.54, 0.48, 1)
sx = nt.nodes.new('ShaderNodeSeparateXYZ'); gt = nt.nodes.new('ShaderNodeMath'); gt.operation = 'GREATER_THAN'; gt.inputs[1].default_value = P['toilet_tile_to']
mxt = nt.nodes.new('ShaderNodeMixRGB'); mxt.inputs['Color2'].default_value = (0.80, 0.77, 0.70, 1)       # plaster above the tile
nt.links.new(uvn.outputs['UV'], br.inputs['Vector']); nt.links.new(uvn.outputs['Object'], sx.inputs[0]); nt.links.new(sx.outputs['Z'], gt.inputs[0])
nt.links.new(gt.outputs[0], mxt.inputs['Fac']); nt.links.new(br.outputs['Color'], mxt.inputs['Color1']); nt.links.new(mxt.outputs['Color'], b.inputs['Base Color']); b.inputs['Roughness'].default_value = 0.35
m, nt, b = new_mat('rubberwood'); mats['rubberwood'] = m          # pale rubberwood door panel
b.inputs['Base Color'].default_value = (0.62, 0.47, 0.30, 1); b.inputs['Roughness'].default_value = 0.5
m, nt, b = new_mat('counter'); mats['counter'] = m                # light counter top (sheet F2 images 1 to 3)
b.inputs['Base Color'].default_value = (0.72, 0.70, 0.66, 1); b.inputs['Roughness'].default_value = 0.35
m, nt, b = new_mat('frosted'); mats['frosted'] = m                # frosted glass
b.inputs['Base Color'].default_value = (0.85, 0.87, 0.86, 1); b.inputs['Roughness'].default_value = 0.6
tl = nt.nodes.new('ShaderNodeBsdfTranslucent'); tl.inputs['Color'].default_value = (0.92, 0.94, 0.93, 1); mxf = nt.nodes.new('ShaderNodeMixShader'); mxf.inputs['Fac'].default_value = 0.25
nt.links.new(tl.outputs[0], mxf.inputs[1]); nt.links.new(b.outputs[0], mxf.inputs[2]); nt.links.new(mxf.outputs[0], nt.nodes.get('Material Output').inputs['Surface'])

m, nt, b = new_mat('timber'); mats['timber'] = m                  # mid-brown timber
tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (40, 40, 2)
nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.0; nz.inputs['Detail'].default_value = 4.0
cr = nt.nodes.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0.16, 0.085, 0.04, 1); cr.color_ramp.elements[1].color = (0.33, 0.19, 0.095, 1)
cr.color_ramp.elements[0].position = 0.3; cr.color_ramp.elements[1].position = 0.7
nt.links.new(tc.outputs['Object'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], nz.inputs['Vector'])
nt.links.new(nz.outputs['Fac'], cr.inputs['Fac']); nt.links.new(cr.outputs['Color'], b.inputs['Base Color']); b.inputs['Roughness'].default_value = 0.5

m, nt, b = new_mat('black_metal'); mats['black_metal'] = m
b.inputs['Base Color'].default_value = (0.012, 0.012, 0.012, 1); b.inputs['Roughness'].default_value = 0.45

m, nt, b = new_mat('glass'); mats['glass'] = m
out = nt.nodes.get('Material Output'); tr = nt.nodes.new('ShaderNodeBsdfTransparent'); gl = nt.nodes.new('ShaderNodeBsdfGlossy'); mx = nt.nodes.new('ShaderNodeMixShader')
gl.inputs['Roughness'].default_value = 0.02; mx.inputs['Fac'].default_value = 0.08
nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(gl.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], out.inputs['Surface'])
for attr, val in (('surface_render_method', 'DITHERED'), ('use_transparent_shadow', True)):
    try: setattr(m, attr, val)
    except Exception: pass

mask_mat, nt, b = new_mat('_mask'); em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (1, 1, 1, 1)
nt.links.new(em.outputs[0], nt.nodes.get('Material Output').inputs['Surface'])

objs = {}
def dist_to_poly(p, poly):
    best = 1e9
    for i in range(len(poly)):
        a, b = Vector(poly[i]), Vector(poly[(i + 1) % len(poly)]); d = b - a
        t = max(0, min(1, (Vector(p) - a).dot(d) / d.length_squared)); best = min(best, (Vector(p) - a - d * t).length)
    return best
interior = [r['outline'] for r in S['rooms'].values() if r['kind'] in ('room', 'toilet')] + bay_rects
toilets = [r['outline'] for r in S['rooms'].values() if r['kind'] == 'toilet']
for name, (bm, mat) in groups.items():
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    brick_faces = []; tile_faces = []
    if name in ('walls', 'lintels', 'sills', 'ledges'):   # faces that do not look into a room are exposed brick; faces inside a toilet are tiled
        uv = bm.loops.layers.uv.new('brick')
        for f in bm.faces:
            if abs(f.normal.z) > 0.5: continue
            q = f.calc_center_median() + f.normal * 0.03; q2 = (q.x, q.y)
            if any(inside(q2, t_) for t_ in toilets):
                tile_faces.append(f.index); t = Vector((-f.normal.y, f.normal.x, 0)).normalized()
                for l in f.loops: l[uv].uv = (l.vert.co.dot(t), l.vert.co.z)
                continue
            if any(inside(q2, i_) or dist_to_poly(q2, i_) < 0.13 for i_ in interior): continue
            t = Vector((-f.normal.y, f.normal.x, 0)).normalized()
            c_ = f.calc_center_median(); hw_ = max(abs((v.co - c_).dot(t)) for v in f.verts)   # a jamb (the wall thickness at an opening) that runs into a room is plaster, never brick, however thick the wall
            if hw_ < 0.25 and any(inside(((c_ + t * s_ * (hw_ + 0.05) + f.normal * 0.03).x, (c_ + t * s_ * (hw_ + 0.05) + f.normal * 0.03).y), i_) for s_ in (1, -1) for i_ in interior): continue
            brick_faces.append(f.index)
            for l in f.loops: l[uv].uv = (l.vert.co.dot(t), l.vert.co.z)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob); me.materials.append(mats[mat]); objs[name] = ob
    if brick_faces or tile_faces:
        me.materials.append(mats['brick']); me.materials.append(mats['toilet_tile'])
        for i in brick_faces: me.polygons[i].material_index = 1
        for i in tile_faces: me.polygons[i].material_index = 2

# ---------------------------------------------------------------- sun, sky, cameras
def sun_position(date, hour, lat, lon, tz):
    y, mo, d = map(int, date.split('-')); n = (bpy.app.version and __import__('datetime').date(y, mo, d).timetuple().tm_yday)
    g = 2 * math.pi / 365 * (n - 1 + (hour - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    dec = 0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g)
    tst = hour * 60 + eqt + 4 * lon - 60 * tz; ha = math.radians(tst / 4 - 180); la = math.radians(lat)
    alt = math.asin(math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(ha))
    az = math.atan2(-math.sin(ha), math.tan(dec) * math.cos(la) - math.sin(la) * math.cos(ha)) % (2 * math.pi)
    return math.degrees(alt), math.degrees(az)

site = S['site']; ALT, AZ = sun_position(DATE, HOUR, site['lat'], site['lon'], site['tz_hours'])
sd = Vector((math.sin(math.radians(AZ)) * math.cos(math.radians(ALT)), math.cos(math.radians(AZ)) * math.cos(math.radians(ALT)), math.sin(math.radians(ALT))))
sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); scene.collection.objects.link(sun)
sun.rotation_euler = sd.to_track_quat('Z', 'Y').to_euler(); sun.data.energy = 5.0; sun.data.angle = math.radians(0.53)       # the real sun's size, for clear, distinct shadows (RULES, Film and stills); sun.data.color = (1.0, 0.90, 0.76)

world = bpy.data.worlds.new('sky'); scene.world = world
try: world.use_nodes = True
except Exception: pass
wn = world.node_tree; bg = wn.nodes.get('Background') or wn.nodes.new('ShaderNodeBackground')
wout = wn.nodes.get('World Output') or wn.nodes.new('ShaderNodeOutputWorld'); wn.links.new(bg.outputs[0], wout.inputs['Surface'])
bg.inputs['Color'].default_value = (0.50, 0.66, 0.95, 1); bg.inputs['Strength'].default_value = 1.6

def camera(name, pos, target, lens=None, ortho=None, fit='AUTO'):
    cd = bpy.data.cameras.new(name); ob = bpy.data.objects.new(name, cd); scene.collection.objects.link(ob)
    ob.location = pos; ob.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
    cd.clip_start = 0.05; cd.clip_end = 500; cd.sensor_fit = fit
    if ortho: cd.type = 'ORTHO'; cd.ortho_scale = ortho
    else: cd.lens = lens
    return ob

door = next(o for o in S['openings'] if o['id'] == DV['opening']); outv = Vector((door['out'][0], door['out'][1], 0)).normalized()
mid = Vector(((door['a'][0] + door['b'][0]) / 2, (door['a'][1] + door['b'][1]) / 2, 0))
eye = mid - outv * 4.3 + Vector((0, 0, 1.35)); aim = mid + outv * 2.0 + Vector((0, 0, 1.1))
cam_l = camera(f"cam_{DV['name']}_landscape", eye, aim, lens=24)
cam_p = camera(f"cam_{DV['name']}_portrait", eye, aim, lens=24, fit='VERTICAL')
allpts = [p for r in S['rooms'].values() for p in r['outline']] + [p for w in S['walls'] for p in w['footprint']]
xs, ys = [p[0] for p in allpts], [p[1] for p in allpts]
cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
PXM = 200                                              # top view pixels per metre (0.5 cm per pixel)
tw, th = int((max(xs) - min(xs) + 0.6) * PXM), int((max(ys) - min(ys) + 0.6) * PXM)
cam_t = camera('cam_plan_top', (cx, cy, 30), (cx, cy, 0), ortho=max(tw, th) / PXM)
cam_t.rotation_euler = (0, 0, 0)

# ---------------------------------------------------------------- render settings
r = scene.render; r.image_settings.file_format = 'PNG'; r.film_transparent = False
if ENGINE == 'cycles':
    r.engine = 'CYCLES'; scene.cycles.samples = int(opt('--samples', '24')); scene.cycles.use_denoising = True
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences; prefs.compute_device_type = 'METAL'; prefs.get_devices()
        for d in prefs.devices: d.use = True
        scene.cycles.device = 'GPU'
    except Exception as e: print('cycles gpu not set:', e)
else:
    for eng in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
        try: r.engine = eng; break
        except Exception: pass
    ee = scene.eevee; ee.taa_render_samples = 32
    for attr, val in (('use_raytracing', True), ('use_shadows', True), ('use_gtao', True)):
        try: setattr(ee, attr, val)
        except Exception: pass
    try:                                              # one light-probe volume so the room is lit by bounce, not only by the sun patch
        bpy.ops.object.lightprobe_add(type='VOLUME', location=(cx, cy, top / 2))
        pr = bpy.context.object; pr.scale = ((max(xs) - min(xs)) / 2 + 0.5, (max(ys) - min(ys)) / 2 + 0.5, top / 2 + 0.3)
        pr.data.resolution_x, pr.data.resolution_y, pr.data.resolution_z = 24, 24, 6
        for attr, val in (('bake_samples', 512), ('surfel_density', 12), ('capture_indirect', True), ('capture_world', True)):
            try: setattr(pr.data, attr, val)
            except Exception: pass
        t0 = time.time()
        with bpy.context.temp_override(object=pr, active_object=pr, selected_objects=[pr]):
            bpy.ops.object.lightprobe_cache_bake(subset='ACTIVE')
        print('light probe bake seconds: %.1f' % (time.time() - t0))
    except Exception as e: print('light probe bake skipped:', e)
try: scene.view_settings.view_transform = 'AgX'; scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception: pass
scene.view_settings.exposure = float(opt('--exposure', '1.6'))

blend = HOME / (S['home'] + '_shell.blend')
if not VARIANT and not TAG: bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)

log = {'engine': r.engine, 'blender': bpy.app.version_string, 'sun': {'date': DATE, 'hour': HOUR, 'altitude_deg': round(ALT, 1), 'azimuth_deg': round(AZ, 1)},
       'door_bearing_deg': round(math.degrees(math.atan2(outv.x, outv.y)) % 360, 1), 'frames': {}, 'placeholders': P}
def render(cam, w, h, path, label):
    scene.camera = cam; r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100; r.filepath = str(path)
    t0 = time.time(); bpy.ops.render.render(write_still=True); log['frames'][label] = {'file': str(path.relative_to(HOME)), 'px': [w, h], 'seconds': round(time.time() - t0, 2)}

shots_file = HOME / 'shots.json'
if '--shots' in argv and not shots_file.exists(): home_data.fail(f"{HOME} has no shots.json. Copy {home_data.BLANKS}shots.json into it and set the cameras.")
if '--shots' in argv:                               # one plain render per still in the shot list
    tf = S['transform']; ox_, oy_ = tf['origin_dxf_cm']; cr_, sr_ = math.cos(ROT), math.sin(ROT)
    def Mb(p): x, y = (p[0] - ox_) * tf['scale'], (p[1] - oy_) * tf['scale']; return (x * cr_ - y * sr_, x * sr_ + y * cr_)
    def spot(v, what):
        """A point on plan in scene metres. v is [x, y] in the drawing's own units, the name of a point (a planting bed's tree),
        or a place given against the home itself: {"room": name} is the middle of a room; {"room": name, "edge": i, "along": 0 to 1, "in": metres}
        is a point on the room's edge i (between its pts i and i+1), moved into the room; {"opening": id, "out": metres} is the middle of an
        opening moved outward (negative = into the room)."""
        if isinstance(v, (list, tuple)): return Mb(v)
        if isinstance(v, str):
            if v not in named_points: home_data.fail(f"{what} is '{v}', which is not a named point of this home. Named points: {', '.join(named_points) or 'none'}.")
            return named_points[v]
        if 'opening' in v:
            o_ = next((o_ for o_ in S['openings'] if o_['id'] == v['opening']), None)
            if not o_: home_data.fail(f"{what} names opening '{v['opening']}', which this home does not have. Openings: {', '.join(o_['id'] for o_ in S['openings'])}.")
            q_ = (Vector(o_['a']) + Vector(o_['b'])) / 2 + Vector(o_['out']).normalized() * v.get('out', 0.0); return (q_.x, q_.y)
        rn_ = home_data.need(v, 'room', what, "Give [x, y], a point's name, {'room': ...} or {'opening': ...}.")
        if rn_ not in S['rooms']: home_data.fail(f"{what} names room '{rn_}', which this home does not have. Rooms: {', '.join(S['rooms'])}.")
        ol_ = [Vector(q_) for q_ in S['rooms'][rn_]['outline']]
        if 'edge' not in v: q_ = sum(ol_, Vector((0, 0))) / len(ol_); return (q_.x, q_.y)
        a_, b_ = ol_[v['edge'] % len(ol_)], ol_[(v['edge'] + 1) % len(ol_)]; d_ = (b_ - a_).normalized(); n_ = Vector((-d_.y, d_.x))
        if not inside(tuple((a_ + b_) / 2 + n_ * 0.05), S['rooms'][rn_]['outline']): n_ = -n_
        q_ = a_ + (b_ - a_) * v.get('along', 0.5) + n_ * v.get('in', 0.0); return (q_.x, q_.y)
    (OUT / 'stills').mkdir(exist_ok=True); only = opt('--only', '')
    for n_ in ('walls', 'lintels', 'sills', 'ceiling') if S['floor_above'] else ():          # STAND-IN for the floor above: this floor's walls repeated one floor up, so the building does not stop at the ceiling in outside views
        if n_ in objs:
            up_ = objs[n_].copy(); up_.name = n_ + '_floor_above'; up_.location.z += H['floor_to_floor']; scene.collection.objects.link(up_)
    furn_file = HOME / 'furniture.json'
    if furn_file.exists() and '--no-furniture' not in argv:      # loose furniture: real models, imported for the stills only so the home file stays light
        import glob as _glob
        FJ = json.loads(furn_file.read_text()); mdir = _glob.glob(os.path.expanduser(FJ['models_glob']))[0]; lib = {}; fit = []
        def _instance(model):
            if model not in lib:
                before = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=os.path.join(mdir, model + '.glb')); lib[model] = new_ = [o_ for o_ in bpy.data.objects if o_ not in before]
                bpy.context.view_layer.update(); bb = [o_.matrix_world @ Vector(c_) for o_ in new_ if o_.type == 'MESH' for c_ in o_.bound_box]      # the models are not centred on their origin: centre the footprint and sit it on the floor
                off = Vector(((min(c_.x for c_ in bb) + max(c_.x for c_ in bb)) / 2, (min(c_.y for c_ in bb) + max(c_.y for c_ in bb)) / 2, min(c_.z for c_ in bb)))
                for o_ in new_:
                    if o_.parent is None: o_.matrix_world = Matrix.Translation(-off) @ o_.matrix_world
                bpy.context.view_layer.update(); return new_
            m_ = {o_: o_.copy() for o_ in lib[model]}
            for o_, c_ in m_.items():
                scene.collection.objects.link(c_)
                if o_.parent in m_: c_.parent = m_[o_.parent]
            return list(m_.values())
        for i_, pc in enumerate(FJ['pieces']):
            if pc.get('box'):                                # a plain box stand-in (the TV): width, depth, height in m, bottom at 'z'
                w_, d_, h_ = pc['box']; x_, y_ = Mb(pc['at']); fx_, fy_ = pc['facing']; fw = Vector((fx_ * cr_ - fy_ * sr_, fx_ * sr_ + fy_ * cr_)); sd = Vector((-fw.y, fw.x)); c_ = Vector((x_, y_))
                me_ = bpy.data.meshes.new('box'); q_ = [c_ + sd * (sx * w_ / 2) + fw * (sy * d_ / 2) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                me_.from_pydata([(q.x, q.y, pc['z']) for q in q_] + [(q.x, q.y, pc['z'] + h_) for q in q_], [], [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)])
                ob_ = bpy.data.objects.new('furn_box_%02d' % i_, me_); ob_.data.materials.append(mats[pc.get('mat', 'black_metal')]); scene.collection.objects.link(ob_); continue
            obs = _instance(pc['model']); e_ = bpy.data.objects.new('furn_%02d_%s' % (i_, pc['model']), None); scene.collection.objects.link(e_)
            for o_ in obs:
                if o_.parent is None or o_.parent not in obs: o_.parent = e_
            x_, y_ = Mb(pc['at']); fx_, fy_ = pc['facing']; fw = (fx_ * cr_ - fy_ * sr_, fx_ * sr_ + fy_ * cr_)
            if pc['room'] not in S['rooms']: home_data.fail(f"{HOME}/furniture.json piece {pc.get('no')} is in room '{pc['room']}', which this home does not have. Rooms: {', '.join(S['rooms'])}.")
            rm_ = S['rooms'][pc['room']]; zf = rm_.get('furniture_level', rm_.get('level', 0.0)); e_.location = (x_, y_, zf); e_.rotation_euler = (0, 0, math.atan2(fw[0], -fw[1]) + math.radians(pc.get('yaw_fix', 0)))
            bpy.context.view_layer.update(); cs = [o_.matrix_world @ Vector(c_) for o_ in obs if o_.type == 'MESH' for c_ in o_.bound_box]
            from mathutils.geometry import convex_hull_2d
            p2 = [(c_.x, c_.y) for c_ in cs]; hull = [p2[k_] for k_ in convex_hull_2d(p2)]; out_ = [q_ for q_ in hull if not inside(q_, S['rooms'][pc['room']]['outline'])]
            fit.append({'no': pc['no'], 'model': pc['model'], 'room': pc['room'], 'hull': hull, 'outside_room': len(out_), 'top': round(max(c_.z for c_ in cs), 2)})
        (CHECK / 'furniture_fit.json').write_text(json.dumps(fit)); print('FURNITURE', [(f_['no'], f_['outside_room']) for f_ in fit])
    for sh in json.loads(shots_file.read_text())['shots']:
        if only and sh['id'] not in only.split(','): continue
        if '--clay' in argv: sh = {**sh, 'clay': 1}
        if '--lines' in argv: sh = {**sh, 'lines': float(opt('--lines', '1.2'))}
        e = spot(sh['eye'], f"shots.json {sh['id']} eye"); a = spot(sh['aim'], f"shots.json {sh['id']} aim")
        cam = camera('cam_' + sh['id'], (e[0], e[1], sh['eye_z']), (a[0], a[1], sh['aim_z']), lens=sh['lens'])
        if sh.get('focus'):                              # real depth of field in the plain render: 'focus' is the sharp point [x, y, z] (x, y in DXF cm, z in m) or [place, z] with a place as in spot(), 'fstop' the aperture
            fp_ = spot(sh['focus'][:2] if isinstance(sh['focus'][0], (int, float)) else sh['focus'][0], f"shots.json {sh['id']} focus"); cam.data.dof.use_dof = True; cam.data.dof.aperture_fstop = sh.get('fstop', 2.0)
            cam.data.dof.focus_distance = (Vector((fp_[0], fp_[1], sh['focus'][-1])) - Vector((e[0], e[1], sh['eye_z']))).length
        mx.inputs['Fac'].default_value = sh.get('glass_reflect', 0.08)     # a view from outside in daylight needs the glass reflection turned down to show the room
        scene.view_settings.exposure = sh.get('exposure', float(opt('--exposure', '1.6')))   # rooms lit by one small window need a lift to read
        fmt_ = sh.get('format', 'landscape'); fw_, fh_ = {'landscape': (1920, 1080), 'portrait': (1080, 1350), 'square': (1350, 1350)}[fmt_]      # portrait is 4:5, a placeholder until the page shape is fixed
        if sh.get('ortho'): cam.data.type = 'ORTHO'; cam.data.ortho_scale = sh['ortho']      # parallel projection for architect's views (axonometric, plan, section); value is the width shown in metres
        if sh.get('clip'): cam.data.clip_start = sh['clip']                                  # cut the model this far in front of the camera, for a section
        if sh.get('clay'):                                                                   # white model: every surface one matt off-white
            cm_ = bpy.data.materials.get('clay_override') or bpy.data.materials.new('clay_override'); cm_.use_nodes = True; cm_.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.62, 0.60, 0.56, 1); cm_.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.9
            bpy.context.view_layer.material_override = cm_
        scene.render.use_freestyle = bool(sh.get('lines'))                                   # thin drawn edges
        if sh.get('lines'):
            vl_ = bpy.context.view_layer; vl_.use_freestyle = True; scene.render.line_thickness = sh['lines']
            if not vl_.freestyle_settings.linesets: vl_.freestyle_settings.linesets.new('edges')
            ls_ = vl_.freestyle_settings.linesets[0]; ls_.select_silhouette = True; ls_.select_border = True; ls_.select_crease = True
            if ls_.linestyle is None: ls_.linestyle = bpy.data.linestyles.new('edges')
            ls_.linestyle.color = (0.16, 0.15, 0.14)
        hid_ = [o_ for o_ in scene.objects if any(k_ in o_.name for k_ in sh.get('hide', [])) and not o_.hide_render]     # a dollhouse view lists what to lift off: ceiling, roof, the floor above
        for o_ in hid_: o_.hide_render = True
        if '--no-sun' in argv: sun.hide_render = True       # sky light only: the base a sun study is measured against
        sd_ = OUT / 'stills' / TAG if TAG else OUT / 'stills'; sd_.mkdir(exist_ok=True)
        render(cam, fw_, fh_, sd_ / f"{sh['id']}_{fmt_}.png", sh['id'])
        for o_ in hid_: o_.hide_render = False
        bpy.context.view_layer.material_override = None; scene.render.use_freestyle = False
        if sh.get('labels'):                             # where each label of the drawing falls in this picture, for dimensions drawn over a dollhouse view
            from bpy_extras.object_utils import world_to_camera_view as _w2c
            bpy.context.view_layer.update(); lb_ = []
            for l_ in sh['labels']:
                q_ = spot(l_['at'], f"shots.json {sh['id']} label"); c_ = _w2c(scene, cam, Vector((q_[0], q_[1], l_.get('z', 0.0)))); lb_.append({**l_, 'px': [round(c_.x * fw_, 1), round((1 - c_.y) * fh_, 1)]})
            (OUT / 'stills' / f"{sh['id']}_labels.json").write_text(json.dumps(lb_, indent=1))
        if '--masks' in argv:                              # planting mask for the finishing step: white where plants may be painted, black elsewhere, with everything in front of the bed cutting it out
            if 'black_mask' not in bpy.data.materials:
                bk, nt_, b_ = new_mat('black_mask'); em_ = nt_.nodes.new('ShaderNodeEmission'); em_.inputs['Color'].default_value = (0, 0, 0, 1); nt_.links.new(em_.outputs[0], nt_.nodes.get('Material Output').inputs['Surface'])
            bk = bpy.data.materials['black_mask']; keep = {}; hid = {}
            for o_ in scene.objects:
                if o_.type != 'MESH': continue
                hid[o_] = o_.hide_render; white = o_.name in ('planting_standin', 'planting_bed')   # the mask is grown in 2D at the finishing step, so plants can rise above the stand-ins
                if any(m_ and m_.name in ('glass', 'frosted') for m_ in o_.data.materials) and len(o_.data.materials) == 1: o_.hide_render = True
                if o_.data in keep: continue                 # copies share one mesh: save and swap its materials once
                keep[o_.data] = list(o_.data.materials)
                for i2 in range(len(o_.data.materials)): o_.data.materials[i2] = mask_mat if white else bk
            st_ = bg.inputs['Strength'].default_value; bg.inputs['Strength'].default_value = 0.0; sun.hide_render = True; vt = scene.view_settings.view_transform; ex_ = scene.view_settings.exposure
            scene.view_settings.view_transform = 'Standard'; scene.view_settings.exposure = 0.0; (OUT / 'stills' / 'masks').mkdir(exist_ok=True)
            render(cam, fw_, fh_, OUT / 'stills' / 'masks' / f"{sh['id']}_planting.png", sh['id'] + '_mask')
            for me_, ms_ in keep.items():
                for i2, m_ in enumerate(ms_): me_.materials[i2] = m_
            for o_, h_ in hid.items(): o_.hide_render = h_
            bg.inputs['Strength'].default_value = st_; sun.hide_render = False; scene.view_settings.view_transform = vt; scene.view_settings.exposure = ex_
    if not TAG: (HOME / 'render_log_stills.json').write_text(json.dumps(log['frames'], indent=1))
    print(json.dumps(log['frames'], indent=1)); sys.exit(0)
if VARIANT:
    render(cam_l, 1920, 1080, OUT / f"{S['home']}_{DV['name']}_landscape{VARIANT}.png", 'landscape'); print(log['frames']); sys.exit(0)
if '--no-render' not in argv:
    render(cam_l, 1920, 1080, OUT / f"{S['home']}_{DV['name']}_landscape{VARIANT}.png", 'landscape')
    render(cam_p, 1080, 1920, OUT / f"{S['home']}_{DV['name']}_portrait.png", 'portrait')
    render(cam_l, 1920, 1080, CHECK / '_warm_repeat.png', 'landscape_repeat_warm')     # second pass: shaders already compiled
    for n in ('ceiling', 'lintels'):
        if n in objs: objs[n].hide_render = True
    render(cam_t, tw, th, OUT / f"{S['home']}_plan_top.png", 'plan_top')
    # mask for the design check: wall footprints only, flat white on black, no filtering
    for n, ob in objs.items(): ob.hide_render = n != 'walls'
    objs['walls'].data.materials[0] = mask_mat; sun.hide_render = True; bg.inputs['Strength'].default_value = 0.0
    scene.view_settings.view_transform = 'Standard'; scene.view_settings.look = 'None'; scene.view_settings.exposure = 0
    r.filter_size = 0.01
    if ENGINE != 'cycles': scene.eevee.taa_render_samples = 1
    else: scene.cycles.samples = 1; scene.cycles.use_denoising = False
    render(cam_t, tw, th, CHECK / 'plan_mask.png', 'plan_mask')
    log['plan_camera'] = {'centre': [cx, cy], 'px_per_m': PXM, 'px': [tw, th]}
log['blend_mb'] = round(blend.stat().st_size / 1e6, 2)
(HOME / 'render_log.json').write_text(json.dumps(log, indent=1))
print(json.dumps({k: v for k, v in log.items() if k != 'placeholders'}, indent=1))
