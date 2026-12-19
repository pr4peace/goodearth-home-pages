"""Outdoor opening shot for one home: the whole block, light, with a fast camera move to the home. Plain, no AI.

    "/Applications/Blender 5.3.app/Contents/MacOS/Blender" -b --python pipeline/build_outside.py -- homes/g-304 [--test | --render] [--no-home]

The block is Prashanth's big file (205,583 objects; it does not open whole). Only the building collection is LINKED
from it (430 objects, 4 s) and stood in the home's own frame, so the home, the sun and the film cameras stay as they are.
What to link and where the home sits in the block is data: film/film.json, "outside". The home's shell is linked too,
so the shot ends on the real home. Frames go to .cache/film/<home>/outside/.
"""
import bpy, json, math, sys, time
from pathlib import Path
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:]
HOME = Path(argv[0]).resolve(); REPO = Path(__file__).resolve().parent.parent
S = json.loads((HOME / 'shell.json').read_text()); NAME = S['home']; FILM = HOME / 'film'; FJ = json.loads((FILM / 'film.json').read_text()); O = FJ['outside']
FRAMES = REPO / '.cache' / 'film' / NAME / 'outside'; FRAMES.mkdir(parents=True, exist_ok=True); FPS = int(FJ['fps']); W, HPX = FJ['size']
tf = S['transform']; ROT = math.radians(tf['rot_deg']); ox_, oy_ = tf['origin_dxf_cm']
def Mb(p): x, y = (p[0] - ox_) * tf['scale'], (p[1] - oy_) * tf['scale']; c, s = math.cos(ROT), math.sin(ROT); return (x * c - y * s, x * s + y * c)

bpy.ops.wm.read_factory_settings(use_empty=True); scene = bpy.context.scene
def link(path, kind, names=None):
    with bpy.data.libraries.load(str(path), link=True) as (src, dst): setattr(dst, kind, [n for n in getattr(src, kind) if names is None or n in names])
    return [d for d in getattr(dst, kind) if d]

# the home: same linked shell as the film file (sun and sky come with it)
if '--no-home' not in argv:
    home = bpy.data.collections.new('home (linked)'); scene.collection.children.link(home)
    for o in link(HOME / f'{NAME}_shell.blend', 'objects'):
        if o.type != 'CAMERA': home.objects.link(o)
else:
    for o in link(HOME / f'{NAME}_shell.blend', 'objects', ['sun']): scene.collection.objects.link(o)
scene.world = link(HOME / f'{NAME}_shell.blend', 'worlds')[0]

# the block: site = R(rot) . (dxf * 0.01) + T  (place_<home>.json of the walkthrough project), so in the home's frame:
#   model = R(model_rot - rot) . (site - T) - R(model_rot) . origin_dxf * 0.01, and the home's floor level comes down to 0
P = O['place']; t0 = time.time(); colls = link(Path(O['block']).expanduser(), 'collections', O['collections'])
a = ROT - math.radians(P['rot_deg']); og = Vector(Mb((0, 0)))                      # where DXF (0, 0) falls in the home's frame
M = Matrix.Translation((og.x, og.y, -P['floor_z'] + O.get('dz', 0.0))) @ Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((-P['T'][0], -P['T'][1], 0))
for c in colls:
    e = bpy.data.objects.new('block_' + c.name, None); e.instance_type = 'COLLECTION'; e.instance_collection = c; e.matrix_world = M; scene.collection.objects.link(e)
print('BLOCK linked %s in %.0fs' % ([c.name for c in colls], time.time() - t0))

# the camera: a key on every frame, fast at the start and settling at the end
def ease_out(u, p): return 1 - (1 - u) ** p
sh = O['shot']; n = int(round(sh['seconds'] * FPS)); cd = bpy.data.cameras.new('cam_outside'); cam = bpy.data.objects.new('cam_outside', cd); scene.collection.objects.link(cam)
cd.lens = sh.get('lens', 24); cd.clip_start = 0.1; cd.clip_end = 3000; scene.camera = cam; prev = None
def pt(k, key, zkey): q = Mb(k[key]); return Vector((q[0], q[1], k[zkey]))
k0, k1 = sh['keys']; e0, e1, a0, a1 = pt(k0, 'eye', 'eye_z'), pt(k1, 'eye', 'eye_z'), pt(k0, 'aim', 'aim_z'), pt(k1, 'aim', 'aim_z')
for i in range(n):
    u = ease_out(i / (n - 1), sh.get('ease', 2.2)); eye = e0.lerp(e1, u); aim = a0.lerp(a1, u)
    q = (aim - eye).to_track_quat('-Z', 'Y'); eu = q.to_euler('XYZ', prev) if prev else q.to_euler('XYZ'); prev = eu
    cam.location = eye; cam.rotation_euler = eu; cam.keyframe_insert('location', frame=i + 1); cam.keyframe_insert('rotation_euler', frame=i + 1)
scene.frame_start, scene.frame_end = 1, n; scene.render.fps = FPS

r = scene.render; r.engine = 'CYCLES'; r.resolution_x, r.resolution_y, r.resolution_percentage = W, HPX, 100; r.image_settings.file_format = 'JPEG'; r.image_settings.quality = 92; r.use_persistent_data = True
scene.cycles.samples = 24; scene.cycles.use_denoising = True
try:
    pr = bpy.context.preferences.addons['cycles'].preferences; pr.compute_device_type = 'METAL'; pr.get_devices()
    for d in pr.devices: d.use = True
    scene.cycles.device = 'GPU'
except Exception as e: print('cycles gpu not set:', e)
try: scene.view_settings.view_transform = 'AgX'; scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception: pass
scene.view_settings.exposure = sh.get('exposure', 0.6)                              # outdoors in full sun: lower than the rooms
if '--motion-blur' in argv or sh.get('motion_blur'): r.use_motion_blur = True; r.motion_blur_shutter = 0.5
bpy.ops.wm.save_as_mainfile(filepath=str(FILM / f'{NAME}_outside.blend'), compress=True)
print('OUTSIDE', n, 'frames; blend %.2f MB' % ((FILM / f'{NAME}_outside.blend').stat().st_size / 1e6))

if '--test' in argv or '--render' in argv:
    fr = range(1, n + 1) if '--render' in argv else sorted({1, n // 4, n // 2, 3 * n // 4, n}); ts = []
    for f in fr:
        scene.frame_set(f); r.filepath = str(FRAMES / ('o%04d.jpg' % f)); t1 = time.time(); bpy.ops.render.render(write_still=True); ts.append(time.time() - t1)
    print('RENDERED %d frames, mean %.1fs, total %.0fs' % (len(ts), sum(ts) / len(ts), sum(ts)))
