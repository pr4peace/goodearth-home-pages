"""Film file and plain animatic frames for one home. No AI, no paid service.

    blender -b --python pipeline/build_film.py -- homes/g-304            build film/<home>_film.blend only
    ... -- homes/g-304 --test                                            also render first, middle and last frame of every scene
    ... -- homes/g-304 --render                                          also render every frame (skips frames already there)
    options: --scenes 3,4   --samples 24   --frames-dir <folder>   --rebuild-furniture

The home model stays the single source: every object and the sky of <home>_shell.blend is LINKED, not copied.
Loose furniture is not in the shell file (build_shell.py imports it per still), so it is placed once from
furniture.json into film/<home>_furniture.blend and linked from there. Scenes, seconds and camera points are
data in film/film.json (DXF cm, like shots.json), so the same script serves every home.
Frames go to a local folder (.cache/film/<home>/), not to Drive; pipeline/assemble_film.py makes the mp4.
"""
import bpy, json, math, os, sys, time, glob
from pathlib import Path
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:]
HOME = Path(argv[0]).resolve(); REPO = Path(__file__).resolve().parent.parent
def opt(name, default): return argv[argv.index(name) + 1] if name in argv else default
S = json.loads((HOME / 'shell.json').read_text()); H = S['heights']; NAME = S['home']
FILM = HOME / 'film'; FJ = json.loads((FILM / 'film.json').read_text())
SHELL = HOME / f'{NAME}_shell.blend'; FURN_LIB = FILM / f'{NAME}_furniture.blend'; BLEND = FILM / f'{NAME}_film.blend'
FRAMES = Path(opt('--frames-dir', REPO / '.cache' / 'film' / NAME)); FRAMES.mkdir(parents=True, exist_ok=True)
FPS = int(FJ['fps']); W, HPX = FJ['size']
tf = S['transform']; ROT = math.radians(tf['rot_deg']); ox_, oy_ = tf['origin_dxf_cm']; cr_, sr_ = math.cos(ROT), math.sin(ROT)
def Mb(p): x, y = (p[0] - ox_) * tf['scale'], (p[1] - oy_) * tf['scale']; return (x * cr_ - y * sr_, x * sr_ + y * cr_)
LEVELS = {'verandah': H.get('verandah_level', -0.05)}      # floor level of a room where it is not 0 (same values as build_shell.py)

# ---------------------------------------------------------------- furniture library (built once, then linked)
def build_furniture_lib():
    """Noku models placed as furniture.json says, with the same placing as build_shell.py, written as one collection."""
    bpy.ops.wm.read_factory_settings(use_empty=True); scene = bpy.context.scene
    F = json.loads((HOME / 'furniture.json').read_text()); mdir = glob.glob(os.path.expanduser(F['models_glob']))[0]
    coll = bpy.data.collections.new(f'furniture_{NAME}'); scene.collection.children.link(coll); lib = {}
    def instance(model):
        if model not in lib:
            before = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=os.path.join(mdir, model + '.glb')); new_ = [o for o in bpy.data.objects if o not in before]
            for o in new_:
                for c in list(o.users_collection): c.objects.unlink(o)
                coll.objects.link(o)
            bpy.context.view_layer.update(); bb = [o.matrix_world @ Vector(c) for o in new_ if o.type == 'MESH' for c in o.bound_box]
            off = Vector(((min(c.x for c in bb) + max(c.x for c in bb)) / 2, (min(c.y for c in bb) + max(c.y for c in bb)) / 2, min(c.z for c in bb)))
            for o in new_:
                if o.parent is None: o.matrix_world = Matrix.Translation(-off) @ o.matrix_world
            bpy.context.view_layer.update(); lib[model] = new_; return new_
        m = {o: o.copy() for o in lib[model]}
        for o, c in m.items():
            coll.objects.link(c)
            if o.parent in m: c.parent = m[o.parent]
        return list(m.values())
    for i, pc in enumerate(F['pieces']):
        if pc.get('box'): continue                           # plain box stand-ins are made in the film file, where the shell's materials are
        obs = instance(pc['model']); e = bpy.data.objects.new('furn_%02d_%s' % (i, pc['model']), None); coll.objects.link(e)
        for o in obs:
            if o.parent is None or o.parent not in obs: o.parent = e
        x, y = Mb(pc['at']); fx, fy = pc['facing']; fw = (fx * cr_ - fy * sr_, fx * sr_ + fy * cr_)
        e.location = (x, y, LEVELS.get(pc['room'], 0.0)); e.rotation_euler = (0, 0, math.atan2(fw[0], -fw[1]) + math.radians(pc.get('yaw_fix', 0)))
    bpy.data.libraries.write(str(FURN_LIB), {coll}, compress=True)
    print('FURNITURE LIB', FURN_LIB.name, round(FURN_LIB.stat().st_size / 1e6, 1), 'MB')

src_time = max((HOME / 'furniture.json').stat().st_mtime, 0)
if '--rebuild-furniture' in argv or not FURN_LIB.exists() or FURN_LIB.stat().st_mtime < src_time: build_furniture_lib()

# ---------------------------------------------------------------- the film file: link the home, the sky and the furniture
bpy.ops.wm.read_factory_settings(use_empty=True); scene = bpy.context.scene
def link_from(path, what, tries=15, wait=20):
    """Link datablocks by kind. If the file is open or mid-save elsewhere, wait and retry: never copy the model."""
    for k in range(tries):
        try:
            with bpy.data.libraries.load(str(path), link=True) as (src, dst):
                for kind in what: setattr(dst, kind, list(getattr(src, kind)))
            got = {kind: [d for d in getattr(dst, kind) if d is not None] for kind in what}
            if all(got[kind] for kind in what): return got
            raise RuntimeError('nothing linked')
        except Exception as e:
            print(f'link of {Path(path).name} failed ({e}); retry {k + 1}/{tries} in {wait}s'); time.sleep(wait)
    raise SystemExit(f'could not link {path}')

got = link_from(SHELL, ('objects', 'worlds'))
home = bpy.data.collections.new(f'home (linked from {SHELL.name})'); scene.collection.children.link(home); objs = {}
for o in got['objects']:
    if o.type == 'CAMERA': continue                          # the shell's own still cameras are not used
    home.objects.link(o); objs[o.name] = o
scene.world = got['worlds'][0]
above = bpy.data.collections.new('floor above (stand-in, same as the stills)'); scene.collection.children.link(above)
for n in ('walls', 'lintels', 'sills', 'ceiling'):           # this floor's walls repeated one floor up, as build_shell.py does for the stills
    if n in objs:
        up = bpy.data.objects.new(n + '_floor_above', objs[n].data); up.matrix_world = Matrix.Translation((0, 0, H['floor_to_floor'])) @ objs[n].matrix_world; above.objects.link(up)
fcoll = link_from(FURN_LIB, ('collections',))['collections'][0]; scene.collection.children.link(fcoll)

boxes = bpy.data.collections.new('stand-in boxes (from furniture.json)'); scene.collection.children.link(boxes)
for i, pc in enumerate(json.loads((HOME / 'furniture.json').read_text())['pieces']):
    if not pc.get('box'): continue
    w, d, h = pc['box']; x, y = Mb(pc['at']); fx, fy = pc['facing']; fw = Vector((fx * cr_ - fy * sr_, fx * sr_ + fy * cr_)); sd = Vector((-fw.y, fw.x)); c = Vector((x, y))
    me = bpy.data.meshes.new('box'); q = [c + sd * (sx * w / 2) + fw * (sy * d / 2) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    me.from_pydata([(p.x, p.y, pc['z']) for p in q] + [(p.x, p.y, pc['z'] + h) for p in q], [], [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)])
    ob = bpy.data.objects.new('furn_box_%02d' % i, me); mat = bpy.data.materials.get(pc.get('mat', 'black_metal')) or bpy.data.materials.get('black_metal')
    if mat: me.materials.append(mat)
    boxes.objects.link(ob)

# ---------------------------------------------------------------- one camera per scene, a key on every frame
def smooth(u, k=0.5): return u * (1 - k) + (u * u * (3 - 2 * u)) * k          # gentle start and stop, never a jerk
def along(keys, u, field):
    """Point at time u on the smooth curve through the keys (Catmull-Rom; a straight line for two keys)."""
    ts = [k['t'] for k in keys]; P = [Vector(k[field]) for k in keys]
    j = max(i for i in range(len(ts) - 1) if ts[i] <= u or i == 0); j = min(j, len(ts) - 2)
    w = (u - ts[j]) / (ts[j + 1] - ts[j]); p0 = P[max(j - 1, 0)]; p1 = P[j]; p2 = P[j + 1]; p3 = P[min(j + 2, len(P) - 1)]
    if len(P) == 2: return p1.lerp(p2, w)
    return 0.5 * ((2 * p1) + (-p0 + p2) * w + (2 * p0 - 5 * p1 + 4 * p2 - p3) * w * w + (-p0 + 3 * p1 - 3 * p2 + p3) * w ** 3)

cams = bpy.data.collections.new('film cameras'); scene.collection.children.link(cams)
scene.render.fps = FPS; frame = 1; timeline = []; only = [int(x) for x in opt('--scenes', '').split(',') if x]
for sc in FJ['scenes']:
    n = int(round(sc['seconds'] * FPS)); f0, f1 = frame, frame + n - 1; frame += n
    row = {k: sc[k] for k in ('no', 'id', 'name', 'seconds', 'caption', 'follows') if k in sc}; row.update(f0=f0, f1=f1)
    for k in ('card', 'title', 'subtitle', 'note', 'end_lines', 'end_logos', 'end_card_seconds', 'outdoor', 'caption_source', 'from_outside'):
        if k in sc: row[k] = sc[k]
    timeline.append(row)
    if sc.get('card') or sc.get('from_outside'): continue     # no camera here: a held card, or frames made by build_outside.py
    keys = []
    for k in sc['keys']:
        e = Mb(k['eye']); a = Mb(k['aim']); ez = k.get('eye_z', FJ['eye_height']) + k.get('eye_level', 0.0)
        keys.append({'t': k['t'], 'eye': (e[0], e[1], ez), 'aim': (a[0], a[1], k['aim_z'])})
    cd = bpy.data.cameras.new('cam_%02d_%s' % (sc['no'], sc['id'])); cam = bpy.data.objects.new(cd.name, cd); cams.objects.link(cam)
    cd.lens = sc.get('lens', 24); cd.clip_start = 0.05; cd.clip_end = 500; cam.rotation_mode = 'XYZ'; prev = None; path = []
    for i in range(n):
        u = smooth(i / (n - 1)); eye = along(keys, u, 'eye'); aim = along(keys, u, 'aim')
        q = (aim - eye).to_track_quat('-Z', 'Y'); eu = q.to_euler('XYZ', prev) if prev else q.to_euler('XYZ'); prev = eu
        cam.location = eye; cam.rotation_euler = eu
        cam.keyframe_insert('location', frame=f0 + i); cam.keyframe_insert('rotation_euler', frame=f0 + i); path.append((eye, aim))
    m = scene.timeline_markers.new('%02d %s' % (sc['no'], sc['name']), frame=f0); m.camera = cam
    row['cam'] = cam.name; row['exposure'] = sc.get('exposure', FJ['exposure']); row['_path'] = path
scene.frame_start, scene.frame_end = 1, frame - 1

# ---------------------------------------------------------------- render settings: the same light and look as the stills
r = scene.render; r.engine = 'CYCLES'; r.resolution_x, r.resolution_y, r.resolution_percentage = W, HPX, 100
r.image_settings.file_format = 'JPEG'; r.image_settings.quality = 92; r.use_persistent_data = True
scene.cycles.samples = int(opt('--samples', '24')); scene.cycles.use_denoising = True
try:
    prefs = bpy.context.preferences.addons['cycles'].preferences; prefs.compute_device_type = 'METAL'; prefs.get_devices()
    for d in prefs.devices: d.use = True
    scene.cycles.device = 'GPU'
except Exception as e: print('cycles gpu not set:', e)
try: scene.view_settings.view_transform = 'AgX'; scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception: pass
scene.view_settings.exposure = FJ['exposure']

# ---------------------------------------------------------------- check: nothing in the way of any camera
bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); dirs = [Vector((math.cos(a), math.sin(a), 0)) for a in (i * math.pi / 8 for i in range(16))]
for row in timeline:
    path = row.pop('_path', None)
    if not path: continue
    clear = 9.0; hits = 0
    for i, (eye, aim) in enumerate(path):
        for d in dirs:
            ok, loc, *_ = scene.ray_cast(dg, eye, d, distance=3.0)
            if ok: clear = min(clear, (loc - eye).length)
        if i:                                                # the step from the last frame to this one, at eye height and at knee height
            for z in (0.0, -1.0):
                a_ = path[i - 1][0] + Vector((0, 0, z)); b_ = eye + Vector((0, 0, z)); seg = b_ - a_
                if seg.length > 1e-6 and scene.ray_cast(dg, a_, seg.normalized(), distance=seg.length)[0]: hits += 1
    dist = sum((path[i][0] - path[i - 1][0]).length for i in range(1, len(path)))
    def heading(p): v = p[1] - p[0]; return math.degrees(math.atan2(v.y, v.x))
    turn = max(abs((heading(path[i]) - heading(path[i - 1]) + 180) % 360 - 180) for i in range(1, len(path))) * FPS
    row.update(clearance_m=round(clear, 2), passes_through=hits, travel_m=round(dist, 2), speed_m_s=round(dist / row['seconds'], 2), max_turn_deg_s=round(turn, 1))
    inv = lambda p: [round(ox_ + 100 * (p.x * cr_ + p.y * sr_)), round(oy_ + 100 * (-p.x * sr_ + p.y * cr_))]
    step = max(1, len(path) // 12); row['path_dxf'] = [{'eye': inv(e), 'aim': inv(a)} for e, a in path[::step] + [path[-1]]]
    print('CHECK %02d %-16s clearance %.2f m  passes through %d  speed %.2f m/s  max turn %.1f deg/s' % (row['no'], row['name'], clear, hits, row['speed_m_s'], row['max_turn_deg_s']))

bpy.ops.wm.save_as_mainfile(filepath=str(BLEND), compress=True)
for lib in bpy.data.libraries: lib.filepath = bpy.path.relpath(bpy.path.abspath(lib.filepath))      # relative links, so the Drive folder works on any Mac
bpy.ops.wm.save_mainfile()
tl = {'home': NAME, 'fps': FPS, 'size': [W, HPX], 'frames': frame - 1, 'frames_dir': str(FRAMES), 'blend_mb': round(BLEND.stat().st_size / 1e6, 2), 'scenes': timeline}
(FILM / 'timeline.json').write_text(json.dumps(tl, indent=1))
print('FILM', BLEND.name, tl['blend_mb'], 'MB;', frame - 1, 'frames at', FPS, 'fps; libraries', [l.filepath for l in bpy.data.libraries])

# ---------------------------------------------------------------- render
if '--test' in argv or '--render' in argv:
    log_file = FRAMES / 'render_log.json'; log = json.loads(log_file.read_text()) if log_file.exists() else {}
    todo = []
    for row in timeline:
        if row.get('card') or row.get('from_outside') or (only and row['no'] not in only): continue
        fr = range(row['f0'], row['f1'] + 1) if '--render' in argv else (row['f0'], (row['f0'] + row['f1']) // 2, row['f1'])
        todo += [(f, row) for f in fr if not (FRAMES / ('f%04d.jpg' % f)).exists()]
    print('RENDER', len(todo), 'frames to', FRAMES); t_all = time.time()
    for k, (f, row) in enumerate(todo):
        scene.frame_set(f); scene.camera = bpy.data.objects[row['cam']]; scene.view_settings.exposure = row['exposure']
        r.filepath = str(FRAMES / ('f%04d.jpg' % f)); t0 = time.time(); bpy.ops.render.render(write_still=True); log['f%04d' % f] = round(time.time() - t0, 2)
        if k % 10 == 0 or k == len(todo) - 1:
            log_file.write_text(json.dumps(log)); el = time.time() - t_all
            print('PROGRESS %d/%d  last %.1fs  mean %.1fs  left %.0f min' % (k + 1, len(todo), log['f%04d' % f], el / (k + 1), el / (k + 1) * (len(todo) - k - 1) / 60), flush=True)
    log_file.write_text(json.dumps(log))
