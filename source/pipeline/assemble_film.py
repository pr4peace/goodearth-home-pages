"""Animatic from the plain frames of build_film.py: scene number and name burnt into a corner, placeholder captions,
a title card where a scene has none, an end card, then one mp4 (ffmpeg). Also a contact sheet (first and last frame
of every scene) and a route map on the plan.

    .venv/bin/python pipeline/assemble_film.py homes/g-304 [--version v1] [--sheet-only]
"""
import json, math, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

REPO = Path(__file__).resolve().parent.parent; HOME = Path(sys.argv[1]).resolve(); FILM = HOME / 'film'; VER = sys.argv[sys.argv.index('--version') + 1] if '--version' in sys.argv else 'v1'
T = json.loads((FILM / 'timeline.json').read_text()); S = json.loads((HOME / 'shell.json').read_text())
FRAMES = Path(T['frames_dir']); OUT = FRAMES / 'final'; OUT.mkdir(exist_ok=True); W, H = T['size']; FPS = T['fps']
def font(size, bold=False):
    for p in ('/System/Library/Fonts/Supplemental/Arial Bold.ttf' if bold else '/System/Library/Fonts/Supplemental/Arial.ttf', '/System/Library/Fonts/Helvetica.ttc'):
        try: return ImageFont.truetype(p, size)
        except Exception: pass
    return ImageFont.load_default()
INK, PAPER = (40, 36, 30), (244, 240, 232)

def wrap(d, text, f, width):
    lines, cur = [], ''
    for w in text.split():
        if d.textlength((cur + ' ' + w).strip(), font=f) <= width: cur = (cur + ' ' + w).strip()
        else: lines.append(cur); cur = w
    return lines + [cur]

def label(img, sc, tag=None):
    """Scene number and name top left, 'plain animatic' top right, caption along the bottom."""
    d = ImageDraw.Draw(img, 'RGBA'); s = img.width / 1280; f1, f2 = font(int(22 * s), True), font(int(20 * s))
    t = '%d  %s' % (sc['no'], sc['name']) + (('   ' + tag) if tag else ''); tw = d.textlength(t, font=f1)
    d.rectangle((0, 0, tw + 28 * s, 40 * s), fill=(0, 0, 0, 170)); d.text((14 * s, 8 * s), t, font=f1, fill=(255, 255, 255))
    n = 'PLAIN ANIMATIC %s · not finished images' % VER; nw = d.textlength(n, font=font(int(14 * s)))
    d.text((img.width - nw - 12 * s, 10 * s), n, font=font(int(14 * s)), fill=(255, 255, 255, 200))
    if sc.get('caption'):
        cw = d.textlength(sc['caption'], font=f2); y = img.height - 54 * s
        d.rectangle(((img.width - cw) / 2 - 14 * s, y - 6 * s, (img.width + cw) / 2 + 14 * s, y + 30 * s), fill=(0, 0, 0, 150)); d.text(((img.width - cw) / 2, y), sc['caption'], font=f2, fill=(255, 255, 255))
    return img

def card(sc):
    img = Image.new('RGB', (W, H), PAPER); d = ImageDraw.Draw(img)
    for txt, f, y in ((sc.get('title', ''), font(110, True), 220), (sc.get('subtitle', ''), font(30), 370), (sc.get('note', ''), font(20), 440)):
        d.text(((W - d.textlength(txt, font=f)) / 2, y), txt, font=f, fill=INK)
    return label(img, sc)

def end_card(img, sc, a):
    """The last seconds of the ending: the picture darkens and the closing lines come up (logo, RERA line, disclaimer)."""
    img = ImageEnhance.Brightness(img).enhance(1 - 0.72 * a).convert('RGBA'); c = int(255 * a); y = 150
    logos = [Image.open(REPO / p).convert('RGBA') for p in sc.get('end_logos', [])]; hs = (150, 62)       # logo heights in px at 1280 wide: project wordmark, then GoodEarth
    for lg, h in zip(logos, hs):
        lg = lg.resize((int(lg.width * h / lg.height), h), Image.LANCZOS); lg.putalpha(lg.split()[3].point(lambda v: int(v * a)))
        img.alpha_composite(lg, ((W - lg.width) // 2, y)); y += h + 46
    img = img.convert('RGB'); d = ImageDraw.Draw(img, 'RGBA'); y = max(y, 230) + 6
    for i, txt in enumerate(sc.get('end_lines', [])):
        f = font(20 if i == 0 else 16)
        for ln in wrap(d, txt, f, W - 240):
            d.text(((W - d.textlength(ln, font=f)) / 2, y), ln, font=f, fill=(255, 255, 255, c)); y += f.size * 1.45
        y += 26
    return img

def src(sc, f):
    """Where a frame of this scene is on disk: the film frames, or the outdoor shot's own frames."""
    return FRAMES / 'outside' / ('o%04d.jpg' % (f - sc['f0'] + 1)) if sc.get('from_outside') else FRAMES / ('f%04d.jpg' % f)

def title_over(img, sc, a):
    """The home's name over the opening shot, fading away as the camera arrives."""
    if a <= 0 or not sc.get('title'): return img
    d = ImageDraw.Draw(img, 'RGBA'); c = int(255 * a)
    for txt, f, y in ((sc['title'], font(120, True), 240), (sc.get('subtitle', ''), font(30), 385)):
        x = (W - d.textlength(txt, font=f)) / 2; d.text((x + 2, y + 2), txt, font=f, fill=(0, 0, 0, c // 3)); d.text((x, y), txt, font=f, fill=(255, 255, 255, c))
    return img

def frame(sc, f):
    if sc.get('card'): return card(sc)
    img = Image.open(src(sc, f)).convert('RGB'); ec = sc.get('end_card_seconds')
    if sc.get('from_outside'): u = (f - sc['f0']) / max(1, sc['f1'] - sc['f0']); img = title_over(img, sc, min(1.0, max(0.0, (0.7 - u) / 0.15)))
    if ec:
        start = sc['f1'] - ec * FPS
        if f > start: img = end_card(img, sc, min(1.0, (f - start) / (0.8 * FPS)))
    return label(img, sc)

def contact_sheet():
    tw, th, pad, head = 640, 360, 14, 70; rows = math.ceil(len(T['scenes']) / 2)
    sheet = Image.new('RGB', (4 * tw + 5 * pad, head + rows * (th + pad + 30) + pad), PAPER); d = ImageDraw.Draw(sheet)
    d.text((pad, 18), '%s film · plain animatic %s · first and last frame of every scene · %d s at %d fps' % (T['home'].upper(), VER, T['frames'] // FPS, FPS), font=font(30, True), fill=INK)
    for i, sc in enumerate(T['scenes']):
        x0 = pad + (i % 2) * 2 * (tw + pad); y0 = head + (i // 2) * (th + pad + 30)
        for j, (f, tag) in enumerate(((sc['f0'], 'first'), (sc['f1'], 'last'))):
            p = src(sc, f)
            if not sc.get('card') and not p.exists(): continue
            im = (card(sc) if sc.get('card') else label(Image.open(p).convert('RGB'), {**sc, 'caption': None}, tag)).resize((tw, th), Image.LANCZOS)
            sheet.paste(im, (x0 + j * (tw + pad), y0))
        d.text((x0, y0 + th + 4), '%d  %s · %d s · %s' % (sc['no'], sc['name'], sc['seconds'], sc.get('caption', '')), font=font(17), fill=INK)
    p = FILM / ('contact_sheet_%s.jpg' % VER); sheet.save(p, quality=88); print('sheet', p)

def route_map():
    """The route on the plan (DXF axes): walls, furniture, one numbered arrow per scene."""
    tf = S['transform']; r = math.radians(tf['rot_deg']); c, s = math.cos(r), math.sin(r); ox, oy = tf['origin_dxf_cm']
    inv = lambda p: (ox + 100 * (p[0] * c + p[1] * s), oy + 100 * (-p[0] * s + p[1] * c))
    pts = [inv(p) for w in S['walls'] for p in w['footprint']] + [inv(p) for p in S['rooms']['terrace']['outline']]
    x0, x1, y0, y1 = min(p[0] for p in pts) - 60, max(p[0] for p in pts) + 60, min(p[1] for p in pts) - 60, max(p[1] for p in pts) + 60; k = 1.1
    px = lambda p: ((p[0] - x0) * k, (y1 - p[1]) * k); img = Image.new('RGB', (int((x1 - x0) * k), int((y1 - y0) * k) + 50), 'white'); d = ImageDraw.Draw(img)
    for name, room in S['rooms'].items(): d.polygon([px(inv(p)) for p in room['outline']], fill={'terrace': (214, 232, 205), 'verandah': (236, 214, 196)}.get(name, (248, 246, 240)))
    for fo in S['fitout']: d.polygon([px(inv(p)) for p in fo['footprint']], fill=(226, 214, 192))
    fit = HOME / 'check' / 'furniture_fit.json'
    if fit.exists():
        for fz in json.loads(fit.read_text()): d.polygon([px(inv(p)) for p in fz['hull']], fill=(250, 200, 120), outline=(150, 110, 50))
    for w in S['walls']: d.polygon([px(inv(p)) for p in w['footprint']], fill=(110, 110, 110))
    for o in S['openings']: d.line([px(inv(o['a'])), px(inv(o['b']))], fill=(40, 150, 90) if o['type'] in ('window', 'bay') else (200, 60, 40), width=5)
    cols = [(200, 30, 30), (30, 90, 200), (20, 140, 70), (180, 90, 0), (140, 40, 170)]
    for i, sc in enumerate(x for x in T['scenes'] if x.get('path_dxf')):
        col = cols[i % len(cols)]; P = [px(q['eye']) for q in sc['path_dxf']]; d.line(P, fill=col, width=5)
        a, b = P[-2], P[-1]; ang = math.atan2(b[1] - a[1], b[0] - a[0])
        d.polygon([b, (b[0] - 18 * math.cos(ang - 0.4), b[1] - 18 * math.sin(ang - 0.4)), (b[0] - 18 * math.cos(ang + 0.4), b[1] - 18 * math.sin(ang + 0.4))], fill=col)
        for q in (sc['path_dxf'][0], sc['path_dxf'][-1]):                      # where the camera looks at the start and at the end
            e, t = px(q['eye']), px(q['aim']); L = math.hypot(t[0] - e[0], t[1] - e[1]) or 1; d.line([e, (e[0] + (t[0] - e[0]) / L * 45, e[1] + (t[1] - e[1]) / L * 45)], fill=col, width=1)
        d.ellipse((P[0][0] - 15, P[0][1] - 15, P[0][0] + 15, P[0][1] + 15), fill=col); t = str(sc['no']); f = font(18, True)
        d.text((P[0][0] - d.textlength(t, font=f) / 2, P[0][1] - 10), t, font=f, fill='white')
    d.text((14, img.height - 40), '%s film route · numbered dot = where each scene starts, arrow = where it ends, thin line = where the camera looks' % T['home'].upper(), font=font(20), fill=INK)
    p = FILM / ('route_map_%s.jpg' % VER); img.save(p, quality=90); print('map', p)

contact_sheet(); route_map()
if '--sheet-only' in sys.argv: sys.exit(0)
missing = [f for sc in T['scenes'] if not sc.get('card') for f in range(sc['f0'], sc['f1'] + 1) if not src(sc, f).exists()]
if missing: sys.exit('%d frames not rendered yet, first f%04d' % (len(missing), missing[0]))
for sc in T['scenes']:
    still = card(sc) if sc.get('card') else None
    for f in range(sc['f0'], sc['f1'] + 1): (still or frame(sc, f)).save(OUT / ('f%04d.jpg' % f), quality=93)
mp4 = FILM / ('animatic_%s.mp4' % VER)
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS), '-start_number', '1', '-i', str(OUT / 'f%04d.jpg'), '-vf', 'fade=t=out:st=%.2f:d=0.8' % (T['frames'] / FPS - 0.8),
                '-c:v', 'libx264', '-crf', '20', '-pix_fmt', 'yuv420p', '-r', str(FPS), '-movflags', '+faststart', str(mp4)], check=True)
print('mp4', mp4, round(mp4.stat().st_size / 1e6, 1), 'MB', T['frames'] / FPS, 's')
