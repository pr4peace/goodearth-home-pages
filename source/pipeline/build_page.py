"""Build one home's web page from its page.json and the shared template in web/template.
usage (from the repo root): build_page.py homes/<home>   ->  homes/<home>/out/web/index.html
Words come from page.json (brochure wording), room sizes from the plan labels build_shell exported,
section lines from sections.json. Nothing here calls an AI or a network service."""
import sys, json, os, shutil, glob, html
import numpy as np
from PIL import Image, ImageChops
home = sys.argv[1].rstrip('/'); P = json.load(open(f'{home}/page.json')); R = f'{home}/finish/r6/'; O = f'{home}/out/web/'; ST = f'{home}/out/stills/'
os.makedirs(O + 'img', exist_ok=True); E = html.escape
for f in ('tokens.css', 'base.css', 'page.css', 'page.js'): shutil.copy('web/template/' + f, O + f)

def put(src, name, widths=(2400, 1200), crop=None, trim=False, paper=None):
    im = Image.open(src).convert('RGB')
    if crop: W, H = im.size; im = im.crop((int(crop[0] * W), int(crop[1] * H), int(crop[2] * W), int(crop[3] * H)))
    if paper: im = ImageChops.multiply(im, Image.new('RGB', im.size, tuple(paper)))      # a plan drawn on white paper takes the page's paper colour
    if trim:  # cut the empty paper around a drawing
        bg = Image.new('RGB', im.size, im.getpixel((5, 5))); bb = ImageChops.difference(im, bg).point(lambda v: 255 if v > 18 else 0).getbbox()
        m = int(im.size[0] * 0.02); im = im.crop((max(bb[0] - m, 0), max(bb[1] - m, 0), min(bb[2] + m, im.size[0]), min(bb[3] + m, im.size[1])))
    out = []
    for w in widths:
        w = min(w, im.size[0]); i = im.resize((w, round(im.size[1] * w / im.size[0])), Image.LANCZOS); fn = f'img/{name}-{w}.jpg'; i.save(O + fn, quality=84, progressive=True); out.append((fn, w))
    return out, im.size
def img(src, name, alt, cls='', sizes='100vw', eager=False, style='', **kw):
    v, (w, h) = put(src, name, **kw)
    return f'<img class="{cls}" src="{v[-1][0]}" srcset="{", ".join(f"{a} {b}w" for a, b in v)}" sizes="{sizes}" width="{w}" height="{h}" alt="{E(alt)}" {"fetchpriority=high" if eager else "loading=lazy"} style="{style}">', (w, h)

L = json.load(open(ST + P['plan']['labels'])); SZ = {l['name']: l['size'] for l in L if l.get('size')}
nice = lambda n: n.capitalize() if ' ' in n and not n[-1].isdigit() else n
size = lambda n: SZ.get(n, '').replace('x', ' x ')
def fit(i):
    xs = [l['at'][i] for l in L]; ys = [l['px'][i] for l in L]; n = len(L); mx = sum(xs) / n; my = sum(ys) / n
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs); return my - b * mx, b
(ax, bx), (ay, by) = fit(0), fit(1); PX = lambda X, Y: (ax + bx * X, ay + by * Y)
SEC = json.load(open(f'{home}/sections.json'))

h = P['hero']; hero_img, _ = img(R + h['still'] + '.jpg', 'hero', f"{P['id']}: {h.get('alt', 'the home')}", 'hero__media', eager=True, style=f"object-position:{h['pos']}")
if h.get('bird'):      # a moving still in code: a small bird crosses the sky now and then (RULES, Moving stills)
    hero_img += '<svg class="bird" viewBox="0 0 40 16" aria-hidden="true"><path class="bird__a" d="M2 9 Q11 1 20 9 Q29 1 38 9"/></svg>'
if h.get('film'): shutil.copy(h['film'], O + 'img/hero.mp4')      # the title film: a short silent loop that starts and ends on the hero still, so the poster and the loop match
hero_media = f'<video class="hero__media hero__media--film" src="img/hero.mp4" poster="img/hero-1200.jpg" muted loop playsinline autoplay preload="metadata" style="object-position:{h.get("pos", "50% 50%")}" aria-label="G-304: {E(h["alt"])}"></video>' if h.get('film') else hero_img

w = P['where']; map_img, _ = img(w['map'], 'map', 'Plan of Cadence with its blocks around the central garden', crop=w['map_crop'], paper=w.get('map_paper'), widths=(4800, 2400, 1200), sizes='(min-width: 60rem) 170vw, 260vw')      # the scroll goes in close on the home, so the browser is told to fetch the large file
mor = ''
if w.get('morph'):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import where_morph; mor = where_morph.make(P, w, O, E)
vil = w['village']; shutil.copy(vil['image'], O + 'img/malhar.png'); vw_, vh_ = Image.open(vil['image']).size
village = f'<img src="img/malhar.png" width="{vw_}" height="{vh_}" alt="{E(vil["alt"])}" loading="lazy" style="transform-origin:{vil["focus"][0] * 100:.1f}% {vil["focus"][1] * 100:.1f}%">'
# The floors as a stack, the home's floor lit: the page's one vertical drawing.
fl = w['floors']; slabs = ''; top = 330 - (len(fl) - 1) * 52
for i, name in enumerate(fl):
    y = 330 - i * 52; lit = i == w['floor']
    slabs += f'<g class="slab{" lit" if lit else ""}" style="--k:{i}"><polygon points="110,{y} 300,{y + 55} 300,{y + 67} 110,{y + 12}"/><polygon points="490,{y} 300,{y + 55} 300,{y + 67} 490,{y + 12}"/><polygon class="top" points="110,{y} 300,{y - 55} 490,{y} 300,{y + 55}"/><line x1="40" y1="{y + 6}" x2="58" y2="{y + 6}"/><text x="512" y="{y + (24 if lit else 10)}">{E(name)}</text>' + (f'<text class="home" x="512" y="{y + 4}">{E(P["id"])}</text>' if lit else '') + '</g>'
stack = f'<svg viewBox="0 0 700 420" role="img" aria-label="{E(P["id"])} is on the {E(fl[w["floor"]]).lower()} of {len(fl)} floors"><line class="axis" x1="49" y1="{top - 40}" x2="49" y2="350"/><polyline class="axis" points="43,{top - 30} 49,{top - 42} 55,{top - 30}"/>{slabs}</svg>'
# "where.stack": false leaves the stacked floors out: the section ends on the project plan with the home marked (Prashanth, 18 Dec 2026)
zc = f'<div class="zoom__c">{stack}</div>' if w.get('stack', True) else ''; zcap = (' ' + E(w['stack_caption'])) if w.get('stack', True) else ''
steps = ''.join(f'<li><strong>{E(a)}</strong><span>{E(b)}</span></li>' for a, b in w['steps'])

# The plan is cut to the drawing plus its section marks, so it fills the screen; labels and lines are placed in that cut.
pim = Image.open(R + P['plan']['image'] + '.jpg').convert('RGB'); pw, ph = pim.size
bb = ImageChops.difference(pim, Image.new('RGB', pim.size, pim.getpixel((5, 5)))).convert('L').point(lambda v: 255 if v > 34 else 0).getbbox()
ends = {}
for s_ in SEC: ends[s_['id']] = (PX(s_['from'], s_['at']), PX(s_['to'], s_['at'])) if s_['axis'] == 'y' else (PX(s_['at'], s_['from']), PX(s_['at'], s_['to']))
pts = [q for v in ends.values() for q in v] + [tuple(l['px']) for l in L]
x0 = min(bb[0] * 1920 / pw, min(q[0] for q in pts) - 60) - 30; x1 = max(bb[2] * 1920 / pw, max(q[0] for q in pts) + 60) + 30
y0 = min(bb[1] * 1080 / ph, min(q[1] for q in pts) - 60) - 30; y1 = max(bb[3] * 1080 / ph, max(q[1] for q in pts) + 60) + 30
x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, 1920), min(y1, 1080); cw, ch = x1 - x0, y1 - y0
fx = lambda x: (x - x0) / cw; fy = lambda y: (y - y0) / ch
plan_img, _ = img(R + P['plan']['image'] + '.jpg', 'plan', f"Plan of {P['id']} seen from above", crop=(x0 / 1920, y0 / 1080, x1 / 1920, y1 / 1080), sizes='(min-width: 60rem) 90vw, 1040px')
order = P['plan']['order']; rooms = ''
def walk(l):  # a room's place in the walk; "Toilet@Bedroom 1" means the toilet nearest that bedroom
    for i, o in enumerate(order):
        n, _, near = o.partition('@')
        if n != l['name']: continue
        if not near: return i
        same = [m for m in L if m['name'] == n]; ref = next(m for m in L if m['name'] == near)
        if min(same, key=lambda m: (m['px'][0] - ref['px'][0]) ** 2 + (m['px'][1] - ref['px'][1]) ** 2) is l: return i
    return -1  # not in the walk (the entry): shown from the start
for l in L:
    rooms += f'<span class="plan__room" data-i="{walk(l)}" data-x="{fx(l["px"][0]):.4f}" data-y="{fy(l["px"][1]):.4f}" data-size="{E(size(l["name"]))}" style="left:{fx(l["px"][0]) * 100:.2f}%;top:{fy(l["px"][1]) * 100:.2f}%;--i:{max(walk(l), 0)}"><b>{nice(l["name"])}</b>{E(size(l["name"]))}</span>'
lines = cuts = ''
for s in SEC:
    a, b = ends[s['id']]
    lines += f'<line x1="{a[0]:.0f}" y1="{a[1]:.0f}" x2="{b[0]:.0f}" y2="{b[1]:.0f}"/>'
    for p in (a, b): cuts += f'<a class="plan__cut" href="#section-{s["id"].lower()}" style="left:{fx(p[0]) * 100:.2f}%;top:{fy(p[1]) * 100:.2f}%;--i:{len(order) + 1}" aria-label="Section {s["id"]}">{s["id"]}</a>'


def slab_bands(path):      # fractions of the image height: top of the upper cut slab, its underside, top of the lower cut slab; None if the cut is not found
    import numpy as np
    a = np.asarray(Image.open(path).convert('L')).astype(int); H, W = a.shape; got = []
    for fx in np.linspace(0.2, 0.8, 13):
        col = a[:, int(fx * W)] < 70; runs = []; st = None
        for y, v in enumerate(col):
            if v and st is None: st = y
            if (not v or y == H - 1) and st is not None:
                if y - st > H * 0.02: runs.append((st, y))
                st = None
        if len(runs) >= 2 and runs[0][0] < H * 0.25 and runs[-1][1] > H * 0.75 and runs[0][1] - runs[0][0] < H * 0.12 and runs[-1][1] - runs[-1][0] < H * 0.12: got.append((runs[0][0], runs[0][1], runs[-1][0]))
    if not got: return None, None, None
    m = np.median(np.array(got), axis=0) / H; return float(m[0]), float(m[1]), float(m[2])
secs = ''
for s in SEC:
    c = P['sections'][s['id']]; im, _ = img(R + c['image'] + '.jpg', 'section-' + s['id'].lower(), f"Section {s['id']} through {s['through']}", trim=True, sizes='(min-width: 60rem) 90vw, 720px')
    facts = ''.join(f'<div class="tall"><dt>{E(k)}</dt><dd>{E(v)}</dd></div>' for k, v in P['heights'].items()) + ''.join(f'<div><dt>{nice(r)}</dt><dd>{E(size(r))}</dd></div>' for r in c['rooms'])
    yt, yc, yf = slab_bands(O + im.split('src="')[1].split('"')[0])      # the cut slabs, read from the drawing itself: top of the upper slab, underside of it, top of the floor slab
    dims = ''
    if yt is not None:      # heights drawn beside the cut and drawn in by the scroll (Prashanth, 18 Dec 2026, points 14 and 35)
        dims = (f'<div class="dims" aria-hidden="true" style="--t:{yt:.4f};--c:{yc:.4f};--f:{yf:.4f}">'
                f'<div class="dim dim--clear"><i></i><span>{E(P["heights"].get("Floor to ceiling", ""))}<small>Floor to ceiling</small></span></div></div>')
    secs += f'<figure class="draw" data-reveal id="section-{s["id"].lower()}"><div class="draw__top"><h3>Section {s["id"]}</h3><span class="label">through {E(s["through"])}</span></div><div class="draw__fig">{dims}<div class="scroller">{im}</div></div></figure>'

def room(r, sizes='100vw'):
    src = R + r['img'] + '.jpg'; W, H = Image.open(src).size; port = H > W
    style = f"--ar:{W}/{H};" + ('' if port or r.get('phone_full') else f"--ar-phone:4/5;--pos:{r.get('pos', '50% 50%')};")
    if r.get('clip'): media = f'<video class="room__media" data-moves src="{r["clip"]}" poster="img/{r["img"]}-1200.jpg" muted loop playsinline></video>'; put(src, r['img'])
    else: media, _ = img(src, r['img'], r.get('alt') or f"{r['name']} in {P['id']}", 'room__media', sizes=sizes, widths=(1600, 900) if port else (2400, 1200))
    notes = ''.join(f'<p class="note{" note--left" if n.get("left") else ""}" style="--x:{n["x"]}%;--y:{n["y"]}%"><i></i><span>{E(n["text"])}</span></p>' for n in r.get('notes', []))
    sun = ''
    if r.get('sun'):      # the sun through the day: the model's own sun at each hour laid over this still (pipeline/sun_day.py); the slider fades between them
        su = r['sun']; hr = lambda t: f"{(int(t[:2]) - 1) % 12 + 1}{':' + t[2:].replace('50', '30') if t[2:] != '00' else ''} {'am' if int(t[:2]) < 12 else 'pm'}"
        for t in su['times']:
            if t == su['base']: continue
            v, _ = put(f"{su['dir']}/{t}.jpg", f"{r['img']}-sun-{t}", widths=(1600,)); media += f'<img class="room__media sun__f" data-t="{t}" src="{v[-1][0]}" alt="" loading="lazy">'
        sun = f'<label class="sun"><span>{E(su["label"])}</span><input type="range" min="0" max="{len(su["times"]) - 1}" step="1" value="{su["times"].index(su["base"])}" data-times="{",".join(su["times"])}" data-names="{",".join(hr(t) for t in su["times"])}"><output>{hr(su["base"])}</output></label>'
    if r.get('sway'):      # a moving still in code: the curtain stirs. A copy of the photograph, shown only over the curtain, is pushed a few pixels by slow noise
        for a0, a1, b0, b1 in r['sway']:
            media += f'<img class="room__media sway" src="img/{r["img"]}-2400.jpg" alt="" loading="lazy" style="--x0:{a0}%;--x1:{a1}%;--y0:{b0}%;--y1:{b1}%">'
    if r.get('moods'):      # day, dusk, rain: the same still relit (finish/moods), switched by three buttons; day is the still itself
        mo = r['moods']
        for k_m, _n in mo['names'][1:]:
            v, _ = put(f"{mo['dir']}/{r['img']}_{k_m}.jpg", f"{r['img']}-{k_m}", widths=(1600,)); media += f'<img class="room__media sun__f mood__f" data-m="{k_m}" src="{v[-1][0]}" alt="" loading="lazy">'
        sun += f'<div class="moods" role="group" aria-label="{E(mo["label"])}"><span>{E(mo["label"])}</span>' + ''.join(f'<button type="button" data-m="{k_m}" aria-pressed="{"true" if i_m == 0 else "false"}">{E(n_m)}</button>' for i_m, (k_m, n_m) in enumerate(mo['names'])) + '</div>'
    if r.get('lamp'):      # a floor lamp that flickers a little: a soft warm glow made from the still itself, same crop as the still so it stays on the lamp on a phone
        lx, ly, lr_ = r['lamp']; base_ = Image.open(src).convert('RGB'); gw, gh = 1400, int(1400 * base_.size[1] / base_.size[0])
        yy, xx = np.mgrid[0:gh, 0:gw]; dx, dy = (xx / gw - lx), (yy / gh - ly) * gh / gw
        a_ = 0.50 * np.exp(-((dx / (0.055 * lr_)) ** 2 + ((dy - 0.02) / (0.075 * lr_)) ** 2)) + 0.75 * np.exp(-((dx / (0.013 * lr_)) ** 2 + ((dy + 0.004) / (0.011 * lr_)) ** 2))
        g_ = np.zeros((gh, gw, 4), np.uint8); g_[..., 0], g_[..., 1], g_[..., 2] = 255, 214, 150; g_[..., 3] = (np.clip(a_, 0, 1) * 255).astype(np.uint8)
        Image.fromarray(g_, 'RGBA').save(O + f'img/{r["img"]}-lamp.webp', quality=82); media += f'<img class="room__media lamp" src="img/{r["img"]}-lamp.webp" alt="" aria-hidden="true">'
    if r.get('air'):      # light and air: a slow breath of light from the windows and a few streaks of air crossing the room
        media += '<div class="air" aria-hidden="true">' + ''.join(f'<i style="--y:{a_[0]}%;--d:{a_[1]}s;--t:{a_[2]}s;--w:{a_[3]}%"></i>' for a_ in r['air']) + '</div>'
    if r.get('bird'): media += '<svg class="bird" viewBox="0 0 40 16" aria-hidden="true"><path class="bird__a" d="M2 9 Q11 1 20 9 Q29 1 38 9"/></svg>'
    # pictures that move and pictures the reader can change are marked differently, so the reader stops at them (Prashanth, 18 Dec 2026)
    act = 'Move the sun' if r.get('sun') else 'Change the light' if r.get('moods') else ''
    tag = f'<span class="tag tag--act">{act}</span>' if act else '<span class="tag tag--moves">Moving picture</span>' if (r.get('bird') or r.get('sway') or r.get('lamp') or r.get('air')) else ''
    mv = f'<span class="moves">Will move: {E(r["moves"])}</span>' if r.get('moves') and not r.get('clip') else ''
    return f'<figure class="room{" room--noted" if r.get("notes") else ""}{r.get("_in", "")}{" room--sun" if r.get("sun") else ""}{" room--act" if act else ""}" data-reveal style="{style}"><div class="room__frame">{media}</div>{mv}{tag}<div class="notes">{notes}</div><figcaption><h3>{E(r["name"])}</h3><p>{E(r["line"])}</p>{sun}</figcaption></figure>'
# Between the photographs, a thought in words (Prashanth, 18 Dec 2026: the knowledge and the ethos woven through, not kept for the end). Each word lights as it is scrolled to.
def say(r):      # the words sit beside a piece cut out of one of the photographs: the thing being spoken of (Prashanth, 18 Dec 2026: woven, not bands of text)
    words = ''.join(f'<span>{E(w_)}</span> ' for w_ in r['text'].split()) + ('<span>*</span>' if r.get('draft') else '')
    cut = ''
    extra = ''
    if r.get('cut_sun'):      # a moving still in code: the model's own shadows a little earlier and later, fading slowly one into the other
        for k_s, t_s in enumerate(r['cut_sun']['times']): v_s, _ = put(f"{r['cut_sun']['dir']}/{t_s}.jpg", f"cut-{r['cut'][0]}-{t_s}", crop=r['cut'][1], widths=(1400,)); extra += f'<img class="shade shade--{k_s}" src="{v_s[-1][0]}" alt="" loading="lazy">'
    if r.get('cut'): cut = '<div class="say__cut">' + img(R + r['cut'][0] + '.jpg', 'cut-' + r['cut'][0], f"Detail: {r['say'].lower()}", crop=r['cut'][1], sizes='(min-width: 60rem) 45vw, 100vw', widths=(1400, 800))[0] + extra + ('<span class="tag tag--moves">Moving picture</span>' if r.get('cut_sun') else '') + '</div>'
    return f'<div class="say container{" say--cut" if cut else ""}{" say--hold" if r.get("hold") else ""}">{cut}<div class="say__words"><span class="rule"></span><h3>{E(r["say"])}</h3><p class="say__text">{words}</p></div></div>'
k_ = 0; rooms_html = ''
for r in P['rooms']:      # the photographs do not all arrive the same way: open, slide in from the side, push in, in turn
    if 'say' in r: rooms_html += say(r); continue
    if 'pair' in r: rooms_html += f'<div class="pair">{"".join(room(x, "(min-width: 60rem) 50vw, 100vw") for x in r["pair"])}</div>'; continue
    r['_in'] = ('', ' room--side', ' room--push')[k_ % 3]; k_ += 1; rooms_html += room(r)

dr = P.get('draw'); draw_html = ''
if dr:      # drawing to home, once: three pictures from one camera, held on screen and wiped one over the other by the scroll
    lay = ''.join(img(src, f'draw-{i}', f'{lab}: {dr.get("alt", "a view")} of {P["id"]}', 'dth__img', widths=(2000, 1100))[0].replace('<img ', f'<img data-k="{i}" ') for i, (src, lab) in enumerate(dr['steps']))
    labs = ''.join(f'<li>{E(lab)}</li>' for _, lab in dr['steps'])
    draw_html = f'<section class="part" id="drawn"><div class="container part__head"><span class="rule"></span><h2>{E(dr["title"])}</h2><p class="lede">{E(dr["line"])}</p></div><div class="dth-track"><div class="dth-stage"><div class="dth">{lay}</div><ol class="dth__labs container">{labs}</ol></div></div></section>'
def wallfig(wl):      # the wall pulled apart: an isometric figure from pipeline/wall_figure.mjs, opened by the scroll or by its slider
    if not (wl.get('figure') and os.path.exists(wl['figure'])): return f'<div class="wall__slot">{E(wl["slot"])}</div>'
    key = ''.join(f'<li data-l="{a}"><strong>{E(b)}</strong> {E(c)}</li>' for a, b, c in wl['layers'])
    return f'<figure class="wallfig"><span class="tag tag--act">{E(wl["pull"])}</span>{open(wl["figure"]).read()}<ol class="wallfig__key">{key}</ol><label class="sun pull"><span>{E(wl["pull"])}</span><input type="range" min="0" max="100" step="1" value="0"><output></output></label><p class="label">{E(wl["note"])}</p></figure>'
wl = P['wall']; wall_fig = wallfig(wl)
story_dir = wl.get('story')      # the anatomy story (pipeline/anatomy_figure.mjs): one scroll animation, drawn to scale; replaces the sample wall figure
wall_story = ''
if story_dir and os.path.exists(story_dir + '/wall_story.html'):
    for f_ in ('anatomy.css', 'anatomy.js'): shutil.copy(f'{story_dir}/{f_}', O + f_)
    wall_story = open(story_dir + '/wall_story.html').read()
wall = ''.join(f'<div><h3>{E(a)}</h3><p>{E(b)}</p></div>' for a, b in wl['paras'])
if wall_story: wall_html = f'<section class="part container" id="wall"><div class="part__head"><span class="rule"></span><h2>{E(wl["title"])}</h2></div></section>{wall_story}'
else: wall_html = f'<section class="part container" id="wall"><div class="part__head"><span class="rule"></span><h2>{E(wl["title"])}</h2></div><div class="wall"><div class="wall__text">{wall}</div>{wall_fig}</div></section>'
c = P['close']; wordmark = f'<span class="wordmark">{E(c["wordmark"])}</span>'
if c.get('wordmark_image') and os.path.exists(c['wordmark_image']):      # the project's wordmark, recoloured to the page's ink (the file from the brochure is white)
    wm = Image.open(c['wordmark_image']).convert('RGBA'); bb_ = wm.getchannel('A').getbbox(); wm = wm.crop(bb_); ink_ = Image.new('RGBA', wm.size, (38, 36, 34, 255)); ink_.putalpha(wm.getchannel('A')); ink_.thumbnail((640, 240)); ink_.save(O + 'img/wordmark.png')
    wordmark = f'<img class="wordmark-img" src="img/wordmark.png" width="{ink_.size[0]}" height="{ink_.size[1]}" alt="{E(c["wordmark"])}" loading="lazy">'
lg = glob.glob(os.path.expanduser('~/Library/CloudStorage/*/My Drive/domain-studio/01 brand kit/' + c['logo'])); logo = ''
if lg and lg[0].endswith('.svg'):      # a vector logo is used as it is
    import re as _re; vb = [float(x) for x in _re.search(r'viewBox="([^"]+)"', open(lg[0]).read(4000)).group(1).split()]; _svg = open(lg[0]).read()
    if c.get('logo_ink'): _svg = _re.sub(r'fill:\s*#[0-9a-fA-F]{3,6}', 'fill:' + c['logo_ink'], _svg)      # one colour, the page's ink (Prashanth, 18 Dec 2026: "make goodearth logo black")
    open(O + 'img/goodearth.svg', 'w').write(_svg)
    logo = f'<img src="img/goodearth.svg" width="{vb[2]:.0f}" height="{vb[3]:.0f}" alt="GoodEarth, building sustainable communities" loading="lazy">'
elif lg: l = Image.open(lg[0]).convert('RGBA'); l.thumbnail((600, 300)); l.save(O + 'img/goodearth.png'); logo = f'<img src="img/goodearth.png" width="{l.size[0]}" height="{l.size[1]}" alt="GoodEarth" loading="lazy">'
fine = ''.join(f'<p>{E(t)}</p>' for t in c['fine'])
hero_mark = ''
if c.get('wordmark_image') and os.path.exists(c['wordmark_image']):      # the Malhar Cadence mark at the top of the title, white on the picture (Prashanth, 18 Dec 2026, point 63)
    _w = Image.open(c['wordmark_image']).convert('RGBA'); _w = _w.crop(_w.getchannel('A').getbbox()); _w.thumbnail((560, 200)); _w.save(O + 'img/wordmark-white.png')
    hero_mark = f'<img class="hero__mark" src="img/wordmark-white.png" width="{_w.size[0]}" height="{_w.size[1]}" alt="{E(c["wordmark"])}">'

page = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><meta name="description" content="{E(P["title"])}: {E(P["type"])}. Plan, sections and rooms."><title>{E(P["title"])}</title>
<link rel="preconnect" href="https://api.fontshare.com"><link href="https://api.fontshare.com/v2/css?f[]=gambetta@400,500&f[]=switzer@400,500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="page.css">{'<link rel="stylesheet" href="anatomy.css">' if wall_story else ''}</head><body>
<header class="nav"><a class="nav__name" href="#top">{E(P["id"])}</a><ul><li><a href="#plan">Plan</a></li><li><a href="#rooms">Rooms</a></li><li><a href="#where">Where it sits</a></li><li><a href="#sections">Sections</a></li></ul></header>
<svg width="0" height="0" aria-hidden="true" style="position:absolute"><filter id="sway" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" baseFrequency="0.014 0.005" numOctaves="1" seed="4" result="n"/><feColorMatrix in="n" type="matrix" values="3.2 0 0 0 -1.1  0 0 0 0 0.5  0 0 0 0 0.5  0 0 0 1 0" result="m"/><feDisplacementMap in="SourceGraphic" in2="m" scale="0" xChannelSelector="R" yChannelSelector="G"><animate attributeName="scale" values="0;20;4;-14;0" dur="7s" repeatCount="indefinite" calcMode="spline" keySplines="0.4 0 0.6 1;0.4 0 0.6 1;0.4 0 0.6 1;0.4 0 0.6 1"/></feDisplacementMap></filter></svg>
<main id="top">
<section class="hero">{hero_media}<div class="hero__text">{hero_mark}<h1>{E(P["id"])}<span class="sr">, {E(c["wordmark"])}</span></h1><p>{E(h["sentence"])}</p><span class="label" style="color:inherit">{E(P["type"])}, {E(P["where_line"]).lower().replace("block g", "Block G")}</span></div><a class="cue" href="#where" aria-label="Scroll down"><span class="sr">Scroll</span><i aria-hidden="true"></i></a></section>
<section class="part container" id="where"><div class="part__head"><span class="rule"></span><h2>Where it sits</h2></div>
<div class="where-track{"" if w.get("stack", True) else " where-track--plan"}"><div class="where-stage"><span class="tag tag--act cue-tag" role="img" aria-label="Keep scrolling"></span><div class="where"><ol>{steps}</ol><figure class="map zoom{" zoom--morph" if mor else ""}" data-reveal><div class="zoom__view">{mor}<div class="zoom__a">{village}</div><div class="map__frame"><div class="map__inner" style="transform-origin:{w["pin"][0] * 100:.1f}% {w["pin"][1] * 100:.1f}%">{map_img}<span class="map__pin" style="left:{w["pin"][0] * 100:.1f}%;top:{w["pin"][1] * 100:.1f}%"></span></div></div>{zc}</div><figcaption class="label">{E(w["map_caption"])}{zcap}</figcaption></figure></div></div></div></section>
<section class="part container" id="plan"><div class="part__head"><span class="rule"></span><h2>The plan</h2><p class="lead">{E(P["plan"]["lead"])}</p></div>
<div class="plan-track"><div class="plan-stage"><span class="tag tag--act cue-tag" role="img" aria-label="Scroll to walk the plan. Tap a circle for its cut."></span><div class="scroller" style="--par:{cw / ch:.4f}"><figure class="plan" data-reveal data-n="{len(order)}" style="--par:{cw / ch:.4f}">{plan_img}<span class="plan__north" style="--n:{P['plan'].get('north', 0)}deg" role="img" aria-label="North"><svg viewBox="0 0 24 40" aria-hidden="true"><path d="M12 6 L19 34 L12 28 L5 34 Z"/></svg><b>N</b></span><span class="plan__dim"></span><svg viewBox="{x0:.0f} {y0:.0f} {cw:.0f} {ch:.0f}" preserveAspectRatio="none" aria-hidden="true" style="--i:{len(order)}">{lines}</svg>{rooms}{cuts}</figure></div><p class="plan__now" aria-hidden="true"><b></b><span></span></p></div></div></section>
<section class="part container" id="sections"><div class="part__head"><span class="rule"></span><h2>Cut through the home</h2></div>{secs}</section>
{draw_html}
<section id="rooms">{rooms_html}{'<p class="label container draftnote">' + E(P['draft_note']) + '</p>' if P.get('draft_note') else ''}</section>
{wall_html}
</main>
<footer class="close"><div class="container"><div class="close__marks">{logo}{wordmark}</div><div class="fine">{fine}</div><a class="totop" href="#top">Back to the top</a></div></footer>
<script src="page.js"></script>{'<script src="anatomy.js"></script>' if wall_story else ''}</body></html>'''
open(O + 'index.html', 'w').write(page); print(O + 'index.html', len(page) // 1024, 'KB')
