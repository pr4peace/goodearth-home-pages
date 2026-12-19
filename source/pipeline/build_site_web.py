"""Light web model of a Cadence block, for the page's "where you are" and the film's outdoor opening. Plain, free, no AI.

    "/Applications/Blender 5.3.app/Contents/MacOS/Blender" -b --python pipeline/build_site_web.py -- homes/<home> [--budget 600000] [--shrub-every 4]

The block file and the home's placement in it come from the home's own folder: outside.json
({"block": path to the block .blend, "placement": path to the home's place_<home>.json}), or, for a home that
has one, the "outside" part of film/film.json. The storey height is the home's floor_to_floor (heights.json).

Reads Prashanth's block file by LINKING collections only (it never opens whole and is never saved). Writes, into
web/outside/data/ (shared by every home of the block):
  block.glb      the building (MasterBlock) decimated to a polygon budget, flat colours (texture -> mean colour), no images
  plants.json    every plant instance of the planting collections: prototype kind, x, y, z, rotation, height, crown
and per home, web/outside/data/<home>.json: the home's footprint and floor in the same frame, for the marker.
Frame: block-file world (metres, Z up) moved so the block's centre is at 0, 0 (offset stored in plants.json).
"""
import bpy, json, math, sys, time, random
from pathlib import Path
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
HOME = Path(argv[0]).resolve(); REPO = Path(__file__).resolve().parent.parent
def opt(name, default): return type(default)(argv[argv.index(name) + 1]) if name in argv else default
BUDGET = opt('--budget', 900000); SHRUB_EVERY = opt('--shrub-every', 4)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from home_data import need, fail
if (HOME / 'outside.json').exists(): O = json.loads((HOME / 'outside.json').read_text()); OSRC = f"{HOME}/outside.json"
elif (HOME / 'film' / 'film.json').exists(): O = need(json.loads((HOME / 'film' / 'film.json').read_text()), 'outside', f"{HOME}/film/film.json"); OSRC = f"{HOME}/film/film.json outside"
else: fail(f"{HOME} has no outside.json. It names the block file and the home's placement in it: copy kit/templates/home-blank/outside.json.")
BLOCK = Path(need(O, 'block', OSRC)).expanduser()
if not BLOCK.exists(): fail(f"{OSRC} names the block file {BLOCK}, which is not on this machine.")
S = json.loads((HOME / 'shell.json').read_text()); NAME = S['home']; STOREY = need(S['heights'], 'floor_to_floor', f"{HOME}/heights.json")
PLACE = Path(O.get('placement', f'~/Projects/cadence-l102-walkthrough/data/block_place/place_{NAME}.json')).expanduser()      # the default is where Cadence's placements are
if not PLACE.exists(): fail(f"no placement file at {PLACE}. Set 'placement' in {OSRC} to the home's place_<home>.json.")
OUT = REPO / 'web' / 'outside' / 'data'; OUT.mkdir(parents=True, exist_ok=True)
PLANT_COLLS = ['SiteTrees', 'SiteContext', 'Garden_trees_v15h', 'Courtyard', 'SiteBeds', 'NeighbourGardens', 'SiteUpper', 'Site']

bpy.ops.wm.read_factory_settings(use_empty=True); scene = bpy.context.scene
t0 = time.time()
with bpy.data.libraries.load(str(BLOCK), link=True) as (src, dst): dst.collections = ['MasterBlock'] + PLANT_COLLS
colls = {c.name: c for c in dst.collections if c}
print('LINKED %s in %.0fs' % (list(colls), time.time() - t0))

# ---- the building: local copies of MasterBlock meshes, decimated, flat colours --------------------------------
mb = [o for o in colls['MasterBlock'].all_objects if o.type == 'MESH']
lo = Vector((1e9, 1e9, 1e9)); hi = -lo
for o in mb:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c); lo = Vector(map(min, lo, w)); hi = Vector(map(max, hi, w))
cs = list((o.matrix_world @ (sum((Vector(b) for b in o.bound_box), Vector()) / 8)) for o in mb if len(o.data.polygons) > 1000)
C = Vector((sorted(v.x for v in cs)[len(cs) // 2], sorted(v.y for v in cs)[len(cs) // 2], 0.0))   # web origin = middle of the block (median, so a stray object at 0,0 does not pull it)
print('BLOCK bounds', tuple(round(v, 1) for v in lo), tuple(round(v, 1) for v in hi))

FIXED = {'Brick_Exposed': (0.42, 0.16, 0.08), 'Parking_floor142': (0.45, 0.44, 0.42), 'Column_RCC155': (0.62, 0.6, 0.56)}   # linear RGB; Cadence brick is terracotta red (RULES 3)
METAL = ('metal', 'steel', 'iron', 'matal', 'chrome', 'bronze')
def mean_colour(mat):
    """Base colour of a material as one RGB: a fixed colour, the factor, or the mean of the image feeding it."""
    if mat and mat.name in FIXED: return FIXED[mat.name]
    if not mat or not mat.use_nodes: return (0.7, 0.7, 0.7)
    b = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if not b: return (0.7, 0.7, 0.7)
    inp = b.inputs['Base Color']
    if inp.is_linked:
        n = inp.links[0].from_node
        while n and n.type != 'TEX_IMAGE' and n.inputs and any(i.is_linked for i in n.inputs):
            n = next(i for i in n.inputs if i.is_linked).links[0].from_node
        if n and n.type == 'TEX_IMAGE' and n.image and n.image.size[0]:
            im = n.image; px = im.pixels[:]; k = max(1, len(px) // 4 // 4000)
            r = sum(px[i] for i in range(0, len(px), 4 * k)); g = sum(px[i + 1] for i in range(0, len(px), 4 * k)); bb = sum(px[i + 2] for i in range(0, len(px), 4 * k)); m = len(range(0, len(px), 4 * k))
            return (r / m, g / m, bb / m)
    return tuple(inp.default_value[:3])

flat = {}
def flat_mat(mat):
    key = mat.name if mat else '_none'
    if key not in flat:
        m = bpy.data.materials.new('web_' + key); m.use_nodes = True
        p = m.node_tree.nodes['Principled BSDF']; rgb = mean_colour(mat); p.inputs['Base Color'].default_value = (*rgb, 1)
        low = key.lower(); glass = 'glass' in low or 'window_glass' in low
        p.inputs['Roughness'].default_value = 0.35 if glass else 0.85
        p.inputs['Metallic'].default_value = 0.6 if any(k in low for k in ('metal', 'steel', 'iron', 'chrome', 'matal')) else 0.0
        flat[key] = m
    return flat[key]

def all_metal(o): return o.data.materials and all(m and any(k in m.name.lower() for k in METAL) for m in o.data.materials)
def stray(o):
    ws = [o.matrix_world @ Vector(b) for b in o.bound_box]
    return max(abs(w.x - C.x) for w in ws) > 220 or max(abs(w.y - C.y) for w in ws) > 160
strays = [o.name for o in mb if stray(o)]; print('STRAY dropped', strays)
JUNK = ('teddy', 'sconce', 'carpet', 'bulb', 'knocker', 'niraj', 'gold_10k', 'led_wall', 'twilight', '60w', 'mirror', 'cristal', 'vidrio')
def junk(o): return o.data.materials and all(m and any(k in m.name.lower() for k in JUNK) for m in o.data.materials)
keep = [o for o in mb if not stray(o) and not junk(o)]; METAL_RATIO = opt('--metal-ratio', 0.04); total = sum(len(o.data.polygons) for o in mb)
out = bpy.data.collections.new('web_block'); scene.collection.children.link(out); t1 = time.time()
for o in keep:
    me = o.data.copy(); ob = bpy.data.objects.new(o.name, me); ob['metal'] = bool(all_metal(o)); ob.matrix_world = Matrix.Translation(-C) @ o.matrix_world; out.objects.link(ob)
    for i, m in enumerate(me.materials): me.materials[i] = flat_mat(m)
    d = ob.modifiers.new('flat', 'DECIMATE'); d.decimate_type = 'DISSOLVE'; d.angle_limit = math.radians(2); d.delimit = {'MATERIAL', 'SEAM'}
def apply_all():
    bpy.ops.object.select_all(action='DESELECT')
    for ob in out.objects: ob.select_set(True)
    bpy.context.view_layer.objects.active = out.objects[0]; bpy.ops.object.convert(target='MESH')
apply_all(); mid = sum(len(o.data.polygons) for o in out.objects); ratio = min(1.0, BUDGET / max(1, mid))
if True:
    for ob in out.objects:
        n = len(ob.data.polygons)
        r = METAL_RATIO if ob.get('metal') else ratio
        if n > 3000: d = ob.modifiers.new('dec', 'DECIMATE'); d.decimate_type = 'COLLAPSE'; d.ratio = max(r, 600 / n if ob.get('metal') else 1500 / n)
    apply_all()
import bmesh
slivers = 0
for ob in out.objects:                                                             # long thin faces that streak across the site
    bm = bmesh.new(); bm.from_mesh(ob.data); bad = []
    for f in bm.faces:
        L = max(e.calc_length() for e in f.edges)
        if L > 40 and f.calc_area() < 0.02 * L * L: bad.append(f)
    if bad: bmesh.ops.delete(bm, geom=bad, context='FACES'); bm.to_mesh(ob.data); slivers += len(bad)
    bm.free()
print('SLIVERS removed', slivers)

# brochure reading (kit RULES, Cadence): walls set back behind balconies are plaster, exposed brick stays on end walls and fins.
# A brick wall face is 'set back' when, 1.2 m out in front of it, a slab or balcony sits within 3.2 m above.
from mathutils.bvhtree import BVHTree
t2 = time.time(); V, F = [], []
for ob in out.objects:
    base = len(V); mw = ob.matrix_world; V += [mw @ v.co for v in ob.data.vertices]; F += [[base + i for i in p.vertices] for p in ob.data.polygons]
tree = BVHTree.FromPolygons(V, F); del V, F
plaster = bpy.data.materials.new('web_Plaster_Recess'); plaster.use_nodes = True
plaster.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.47, 0.4, 0.27, 1)
roof = bpy.data.materials.new('web_Roof_Top_Slab'); roof.use_nodes = True
roof.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.3, 0.29, 0.2, 1)
BRICK = ('web_Color_C06', 'web_M_0037_SandyBrown', 'web_Color_C07', 'web_Brick_Exposed')
up, tagged = Vector((0, 0, 1)), 0
for ob in out.objects:
    me = ob.data; idx = [i for i, m in enumerate(me.materials) if m and m.name in BRICK]
    if not idx: continue
    me.materials.append(plaster); pi = len(me.materials) - 1; me.materials.append(roof); ti = pi + 1; mw = ob.matrix_world
    for p in me.polygons:
        if p.material_index in idx and p.normal.z > 0.7: p.material_index = ti; continue   # tops of brick walls and parapets read as the roof slab
        if p.material_index not in idx or abs(p.normal.z) > 0.3: continue
        n = (mw.to_3x3() @ p.normal).normalized(); o = mw @ p.center + n * 1.2   # deeper than a slab-edge band: a balcony
        if tree.ray_cast(o, up, 3.2)[0] is not None: p.material_index = pi; tagged += 1
print('PLASTER set-back brick faces -> plaster: %d in %.0fs' % (tagged, time.time() - t2))

# ---- the top roof (Prashanth, 19 Dec 2026): over the 4xx homes, an RCC slab at 5 deg falling from each wing's outer edge
# down to the central courtyard, a metal sheet above it (double roof for insulation), solar hot-water heaters and PV on top.
# The courtyard line is found from the gap between the wings' roofs; where the wings join (G block) both planes meet in a valley.
import bmesh
t3 = time.time(); T5 = math.tan(math.radians(5)); up_faces = []
for ob in out.objects:
    mw = ob.matrix_world
    for pg in ob.data.polygons:
        if pg.normal.z > 0.9: up_faces.append([mw @ ob.data.vertices[i].co for i in pg.vertices])
def area(f): return sum((f[i] - f[0]).cross(f[i + 1] - f[0]).length for i in range(1, len(f) - 1)) / 2
# the top roof level: the highest level carrying a large open area (> 1,000 m2); odd small items above it are ignored
hist = {}
for f in up_faces: zb = round(sum(v.z for v in f) / len(f) * 2) / 2; hist[zb] = hist.get(zb, 0) + area(f)
ROOF_LEVEL = max(z for z, a_ in hist.items() if a_ > 1000); zmax = ROOF_LEVEL + 6
# ROOF_LEVEL is the block's top floor plate (in Cadence's Block G file, the 4xx floor). In the block file the 4xx rooms have walls but almost no roof slab,
# so the new roof sits one storey up on the whole 4xx floor plate (Prashanth: the top floor has the sloping roof).
H_CUT = ROOF_LEVEL + opt('--storey', float(STOREY))
# The roof plan comes from a 0.75 m raster: a cell is roof where the 4xx storey has anything (floor, walls) under it.
# Small holes are closed, the courtyard stays open. A grid gives a clean slope: no facets, both planes meet exactly at G.
import numpy as np
CELL = opt('--roof-cell', 0.75); down = Vector((0, 0, -1)); ROOF_Z = H_CUT
fl = [f for f in up_faces if all(abs(v.z - ROOF_LEVEL) < 0.6 for v in f) and area(f) > 0.5]
X0 = min(v.x for f in fl for v in f) - 2; X1 = max(v.x for f in fl for v in f) + 2; Y0 = min(v.y for f in fl for v in f) - 2; Y1 = max(v.y for f in fl for v in f) + 2
nx, ny = int((X1 - X0) / CELL) + 1, int((Y1 - Y0) / CELL) + 1; occ = np.zeros((nx, ny), bool)
for i in range(nx):
    for j in range(ny):
        h = tree.ray_cast(Vector((X0 + (i + .5) * CELL, Y0 + (j + .5) * CELL, H_CUT + 3)), down, 3 + (H_CUT - ROOF_LEVEL) + 0.8)
        occ[i, j] = h[0] is not None
def grow(a, r):
    o = a.copy()
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1): o |= np.roll(np.roll(a, dx, 0), dy, 1)
    return o
def shrink(a, r): return ~grow(~a, r)
occ = grow(shrink(occ, 1), 1); occ = shrink(grow(occ, 3), 3)           # drop specks, close holes up to ~4 m
yv = {}
for i in range(nx):
    js = np.nonzero(occ[i])[0]
    if len(js) < 2: continue
    gaps = np.diff(js); k = int(np.argmax(gaps))
    if gaps[k] * CELL > 6: yv[i] = Y0 + (js[k] + js[k + 1] + 1) / 2 * CELL
known = sorted(yv); cols = [i for i in range(nx) if occ[i].any()]; join = [i for i in cols if i not in yv]
for i in join: yv[i] = yv[min(known, key=lambda k: abs(k - i))]
sm = {i: sum(yv.get(i + d, yv[i]) for d in range(-6, 7)) / 13 for i in yv}
def valley(x):
    i = min(max(int((x - X0) / CELL), min(sm)), max(sm)); return sm.get(i, sm[min(sm, key=lambda k: abs(k - i))])
def rise(v): return T5 * abs(v.y - valley(v.x))
tops = [[Vector((X0, Y0, 0))], [Vector((X1, Y1, 0))]]                 # bounds for the solar pass below
def roof_mesh(name, lift, mat):
    me = bpy.data.meshes.new(name); vid = {}; V, F = [], []
    def vert(i, j):
        if (i, j) not in vid:
            x, y = X0 + i * CELL, Y0 + j * CELL; vid[(i, j)] = len(V); V.append((x, y, H_CUT + lift + T5 * abs(y - valley(x))))
        return vid[(i, j)]
    for i, j in zip(*np.nonzero(occ)): F.append([vert(i, j), vert(i + 1, j), vert(i + 1, j + 1), vert(i, j + 1)])
    me.from_pydata(V, [], F); me.materials.append(mat)
    ob = bpy.data.objects.new(name, me); out.objects.link(ob); return ob
def solid(name, rgb):
    m = bpy.data.materials.new(name); m.use_nodes = True; m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*rgb, 1); return m
rcc = roof_mesh('Roof_RCC_5deg', 0.2, solid('web_Roof_RCC_Slope', (0.42, 0.41, 0.38)))
sheet = roof_mesh('Roof_Metal_Sheet', 0.65, solid('web_Roof_Metal_Sheet', (0.33, 0.34, 0.33)))
# solar: rows of PV on the slope; one hot-water heater (collector and tank) every ~12 m along each wing's high side
st = BVHTree.FromPolygons([v.co.copy() for v in sheet.data.vertices], [p.vertices[:] for p in sheet.data.polygons]); bm = bmesh.new(); npv = nsw = 0
lo = Vector((min(v.x for f in tops for v in f), min(v.y for f in tops for v in f))); hi = Vector((max(v.x for f in tops for v in f), max(v.y for f in tops for v in f)))
def on_roof(x, y):
    h = st.ray_cast(Vector((x, y, zmax + 10)), Vector((0, 0, -1)), 30); return h if h[0] is not None else None
def box(c, sx, sy, sz, n, yaw=None):
    zax = n.normalized(); xax = Vector((1, 0, 0)) if yaw is None else Vector((math.cos(yaw), math.sin(yaw), 0)); yax = zax.cross(xax).normalized(); xax = yax.cross(zax)
    M = Matrix((xax, yax, zax)).transposed().to_4x4(); M.translation = c
    r = bmesh.ops.create_cube(bm, size=1.0); bmesh.ops.transform(bm, matrix=M @ Matrix.Diagonal((sx, sy, sz, 1)), verts=r['verts'])
x = lo.x
while x < hi.x:
    y = lo.y
    while y < hi.y:
        h = on_roof(x, y)
        if h and all(on_roof(x + dx, y + dy) for dx, dy in ((1.6, 0), (-1.6, 0), (0, 1.4), (0, -1.4))) and abs(y - valley(x)) > 2.5:
            if x % 40 < 9 and 4 < abs(y - valley(x)) < 8.5:   # a few small arrays only (Prashanth: solar only a little, don't fill the roof)
                box(h[0] + h[1] * 0.12, 2.0, 1.1, 0.06, h[1]); npv += 1
        y += 1.3
    x += 2.2
for b in sorted(sm)[16::43]:
    for side in (1, -1):
        xx = X0 + b * CELL; yy = valley(xx) + side * 7.5; h = on_roof(xx, yy)
        if not h: continue
        tilt = Vector((0, -side * math.sin(math.radians(20)), math.cos(math.radians(20))))
        box(h[0] + Vector((0, 0, 0.7)), 2.0, 1.0, 0.08, tilt); box(h[0] + Vector((0, side * 0.9, 1.3)), 1.6, 0.5, 0.5, Vector((0, 0, 1))); nsw += 1
me = bpy.data.meshes.new('Roof_Solar'); bm.to_mesh(me); bm.free(); me.materials.append(solid('web_Solar_PV', (0.03, 0.05, 0.09)))
out.objects.link(bpy.data.objects.new('Roof_Solar', me))
print('ROOF top band z>%.1f faces %d, valley cols %d (join cols %d), PV %d, hot-water %d in %.0fs' % (ROOF_Z, int(occ.sum()), len(known), len(join), npv, nsw, time.time() - t3))
kept = sum(len(o.data.polygons) for o in out.objects)
print('DECIMATED %d -> %d (no metal, flat faces merged) -> %d polys (ratio %.3f) in %.0fs' % (total, mid, kept, ratio, time.time() - t1))
for ob in out.objects: ob.select_set(True)                                          # the new roof and solar objects too
bpy.ops.export_scene.gltf(filepath=str(OUT / 'block.glb'), export_format='GLB', use_selection=True, export_apply=True, export_yup=True,
                          export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6, export_image_format='NONE',
                          export_materials='EXPORT', export_normals=False, export_texcoords=False)
print('GLB %.1f MB' % ((OUT / 'block.glb').stat().st_size / 1e6))

# ---- the planting: one row per instance --------------------------------------------------------------------
TREE_WORDS = ('tree', 'raintree', 'neem', 'jacaranda', 'ai_', 'bloom_', 'frangipani', 'searsia', 'banana', 'golden', 'slender', 'cordyline')
def kind(lib):
    l = lib.lower()
    if 'grass' in l or 'turf' in l or 'moss' in l: return 'grass'
    if any(w in l for w in TREE_WORDS): return 'tree'
    if 'boulder' in l or 'rock' in l: return 'rock'
    if 'bark' in l or 'root' in l or 'vase' in l or 'pot' in l or 'bowl' in l or 'chair' in l or 'tea' in l or 'jug' in l or 'bottle' in l: return None
    return 'shrub'
proto = {}
def world(o):
    """An object's placement from its own channels and its parents': matrix_world is not filled in for objects of a linked
    collection that is not in the scene (every plant came out at 0, 0)."""
    m = o.matrix_basis.copy()
    while o.parent: m = world(o.parent) @ o.matrix_parent_inverse @ m; break
    return m
def proto_size(c):
    if c.name not in proto:
        lo_ = Vector((1e9, 1e9, 1e9)); hi_ = -lo_
        for o in c.all_objects:
            if o.type != 'MESH': continue
            for b in o.bound_box:
                w = o.matrix_world @ Vector(b); lo_ = Vector(map(min, lo_, w)); hi_ = Vector(map(max, hi_, w))
        proto[c.name] = (max(0.05, hi_.z - lo_.z), max(0.05, (hi_.x - lo_.x + hi_.y - lo_.y) / 4)) if hi_.z > lo_.z else (1.0, 0.5)
    return proto[c.name]
rows = []; counts = {}; rnd = random.Random(7)
for cn in PLANT_COLLS:
    for o in colls[cn].all_objects:
        ic = o.instance_collection if o.instance_type == 'COLLECTION' else None
        if not ic: continue
        k = kind(ic.name)
        if k is None or k == 'grass': continue
        if k != 'tree' and rnd.random() * SHRUB_EVERY >= 1: continue
        h, r = proto_size(ic); loc, rot, sc = world(o).decompose(); s = (sc.x + sc.y) / 2
        p = loc - C
        rows.append([k[0], ic.name.replace('LIB_', ''), round(p.x, 2), round(p.y, 2), round(p.z, 2), round(rot.to_euler().z, 2), round(h * sc.z, 2), round(r * s, 2)])
        counts[(cn, k)] = counts.get((cn, k), 0) + 1
# plants raised above the ground must stand on something in the block (terraces, planters); drop the ones left floating
zs = sorted(r[4] for r in rows); zg = zs[len(zs) // 10]; down = Vector((0, 0, -1)); n0 = len(rows)
rows = [r for r in rows if r[4] < zg + 2 or tree.ray_cast(Vector((r[2], r[3], r[4] + 0.6)), down, 2.5)[0] is not None]
print('FLOATING plants dropped', n0 - len(rows), 'ground z', zg)
(OUT / 'plants.json').write_text(json.dumps({'frame': 'block-file world minus centre, metres, Z up', 'centre': [round(C.x, 3), round(C.y, 3)],
    'fields': ['kind t/s/r', 'prototype', 'x', 'y', 'z', 'rot_z', 'height', 'crown_radius'], 'shrub_every': SHRUB_EVERY, 'rows': rows}, separators=(',', ':')))
print('PLANTS', len(rows), sorted(counts.items()), '%.1f MB' % ((OUT / 'plants.json').stat().st_size / 1e6))

# ---- the home: footprint in the same frame (inverse of build_outside.py's placement) ------------------------
P = json.loads(PLACE.read_text())
for k_ in ('rot_deg', 'floor_z', 'T', 'site_centre'): need(P, k_, str(PLACE))
tf = S['transform']; ROT = math.radians(tf['rot_deg']); ox_, oy_ = tf['origin_dxf_cm']
def Mb(p): x, y = (p[0] - ox_) * tf['scale'], (p[1] - oy_) * tf['scale']; c, s = math.cos(ROT), math.sin(ROT); return (x * c - y * s, x * s + y * c)
a = ROT - math.radians(P['rot_deg']); og = Vector(Mb((0, 0)))
Minv = (Matrix.Translation((og.x, og.y, -P['floor_z'])) @ Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((-P['T'][0], -P['T'][1], 0))).inverted()
ext = [w for w in S['walls'] if w.get('kind') == 'external']
pts = [Minv @ Vector((x, y, 0)) - C for w in ext for x, y in w['footprint']]
xs = [p.x for p in pts]; ys = [p.y for p in pts]
home = {'home': NAME, 'floor': P.get('floor'), 'floor_z': round(P['floor_z'] - C.z, 3), 'storey_m': STOREY,
        'centre': [round(sum(xs) / len(xs), 2), round(sum(ys) / len(ys), 2)],
        'walls': [[[round(q.x, 2), round(q.y, 2)] for q in [Minv @ Vector((x, y, 0)) - C for x, y in w['footprint']]] for w in ext]}
(OUT / f'{NAME}.json').write_text(json.dumps(home, separators=(',', ':')))
print('HOME', NAME, 'centre', home['centre'], 'floor_z', home['floor_z'], 'site_centre check', [round(P['site_centre'][0] - C.x, 2), round(P['site_centre'][1] - C.y, 2)])
print('DONE %.0fs' % (time.time() - t0))
