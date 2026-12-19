// Anatomy figures: one build-up (wall first) drawn to scale from a JSON of real layers, for any home's page.
// Replaces pipeline/wall_figure.mjs. Recipe: kit/templates/anatomy-figure-recipe.md.
// usage (repo root):
//   node pipeline/anatomy_figure.mjs <figure.json> <outdir> [home.json]
// writes <outdir>/<id>_exploded.svg  the isometric figure, layers pulled apart by --e (0..1); drop-in for the page's .wallfig slot
//        <outdir>/<id>_section.svg   the cut, flat, with the dimension string
//        <outdir>/<id>_story.html    the five-step story as one fragment (needs anatomy.css and anatomy.js beside it)
//        <outdir>/<id>_preview.html  a page to look at the story on its own
// Every size comes from the JSON, in millimetres. Nothing here holds a dimension. A layer with no source in the JSON stops the build.
// home.json (per home, optional): { "still": path, "alt": "...", "frame": [x%, y%, size%], "room_still": path, "room_alt": "..." }
import { readFileSync, writeFileSync, mkdirSync, copyFileSync, existsSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join, basename } from 'node:path';
import { fileURLToPath } from 'node:url';
const k = await import(homedir() + '/.claude/skills/anatomy/kit/iso-kit.mjs');
const HERE = dirname(fileURLToPath(import.meta.url));

const E = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const f = (n) => Math.round(n * 10) / 10;
const TONE = {
  accent: 'var(--color-accent)',
  clay: 'color-mix(in oklab, var(--color-accent) 50%, var(--color-paper))',
  grey: 'color-mix(in oklab, var(--color-muted) 45%, var(--color-paper))',
  pale: 'var(--color-paper-2)',
};

export function check(fig) {
  if (!fig.layers?.length) throw new Error('no layers');
  for (const l of fig.layers) {
    if (!(l.thickness > 0)) throw new Error(`layer ${l.id}: thickness missing`);
    if (!l.source) throw new Error(`layer ${l.id}: no source for its size; nothing is drawn from a guess`);
    if (l.kind === 'block' && !(l.unit_mm?.length && l.unit_mm?.height)) throw new Error(`layer ${l.id}: block needs unit_mm`);
    if (!TONE[l.tone]) throw new Error(`layer ${l.id}: tone must be one of ${Object.keys(TONE)}`);
  }
  return fig.layers.reduce((a, l) => a + l.thickness, 0);
}

// ---- the isometric figure, to scale: 1 unit = 5 mm -------------------------------------------------
export function explodedSvg(fig, { tags = false } = {}) {
  const total = check(fig), U = 1 / 5, W = 760, H = 560;
  const LEN = fig.sample_mm.length * U, TALL = fig.sample_mm.height * U, T = total * U, n = fig.layers.length, PULL = 30;
  // layers are listed outside to inside; the outside face is drawn nearest the viewer (largest y)
  let cum = 0;
  const L = fig.layers.map((l, i) => { const y1 = T - cum * U; cum += l.thickness; return { ...l, y0: T - cum * U, y1, move: ((n - 1) / 2 - i) * PULL }; });
  const far = Math.max(...L.map((l) => Math.abs(l.move)));
  const BASE = { x: -16, y: -far - 12, w: LEN + 32, d: T + 2 * far + 24, r: 3 };
  const P = k.fitProjection([...k.boxCorners(BASE, -9, 0), [0, -far, TALL], [LEN, T + far, TALL], [LEN, -far, TALL], [0, T + far, TALL]], W, H, { pad: 26, azimuth: 45 });
  const at = (p) => k.iso(p, P);
  const seg = (a, b) => { const p = at(a), q = at(b); return `M${f(p[0])} ${f(p[1])}L${f(q[0])} ${f(q[1])}`; };
  const quad = (pts) => 'M' + pts.map((p) => at(p).map(f).join(' ')).join('L') + 'Z';
  const S = (paths, style) => k.solidSvg(paths, style), Ln = (d, style) => k.lineSvg(d, style);

  const layer = (l) => {
    const out = [S(k.slabOf({ x: 0, y: l.y0, w: LEN, d: l.y1 - l.y0, r: 0.3 }, 0, TALL, P, 3, 0.3), { tone: 'mid' })];
    if (l.kind === 'block') {
      const u = l.unit_mm, course = (u.height + u.joint) * U, block = (u.length + u.joint) * U, t = l.y1 - l.y0;
      let bed = '', perp = '', top = '', holes = '';
      for (let c = 0, z0 = 0; z0 < TALL - 0.1; c++, z0 += course) {
        const z1 = Math.min(TALL, z0 + u.height * U);
        if (c) bed += seg([0, l.y1, z0], [LEN, l.y1, z0]) + seg([LEN, l.y0, z0], [LEN, l.y1, z0]);      // bed joints, round the corner
        for (let x = (c % 2 ? block / 2 : block); x < LEN - 0.1; x += block) perp += seg([x, l.y1, z0], [x, l.y1, z1]);      // staggered upright joints
        if (l.cores && z1 - z0 > u.height * U * 0.9) {      // the hollows, seen on the cut end of the wall
          const a = l.cores.across, m = l.cores.up, web = Math.max(8 * U, t * 0.06), cw = (t - web * (a + 1)) / a, ch = (u.height * U - web * (m + 1)) / m;
          for (let i = 0; i < a; i++) for (let j = 0; j < m; j++) {
            const ya = l.y0 + web + i * (cw + web), za = z0 + web + j * (ch + web);
            holes += quad([[LEN, ya, za], [LEN, ya + cw, za], [LEN, ya + cw, za + ch], [LEN, ya, za + ch]]);
          }
        }
      }
      for (let x = block; x < LEN - 0.1; x += block) top += k.lineOnTop([x, l.y0], [x, l.y1], TALL, P);
      out.push(Ln(bed, { tone: course < 15 ? 'faint' : 'lo' }), Ln(perp + top, { tone: 'faint' }), `<path class="wf-hole" d="${holes}"/>`);
    }
    if (tags) {      // a name and size that belong to the layer and move with it; the story shows one at a time
      const a = at([LEN / 2, (l.y0 + l.y1) / 2, TALL]), tx = Math.min(W - 190, Math.max(190, a[0]));
      out.push(`<g class="wf-tag" style="opacity:var(--tag,0)"><path d="M${f(a[0])} ${f(a[1] - 3)}V${f(Math.max(-8, -8))}"/><text x="${f(tx)}" y="-18" text-anchor="middle"><tspan class="wf-tn">${E(l.name)}</tspan><tspan class="wf-tm" dx="12">${l.thickness} mm</tspan></text></g>`);
    }
    const u = at([0, l.move, 0]), o = at([0, 0, 0]);
    return `<g class="wf-l" data-l="${l.id}" style="--c:${TONE[l.tone]};--dx:${f(u[0] - o[0])};--dy:${f(u[1] - o[1])}">${out.join('')}</g>`;
  };
  const base = [`<path class="iso-halo" d="${k.haloOf(BASE, -9, 9, P)}"/>`, S(k.slabOf(BASE, -9, 9, P, 6, 1.2), { tone: 'lo' }),
    Ln(k.planOutline({ x: -1, y: -1, w: LEN + 2, d: T + 2, r: 0.5 }, 0, P), { tone: 'lo' })];
  const names = fig.layers.map((l) => `${l.name} ${l.thickness} mm`).join(', ');
  return `<svg class="wallfig__svg" viewBox="0 ${tags ? -44 : 0} ${W} ${H + (tags ? 44 : 0)}" role="img" aria-label="${E(fig.title)}: the build-up pulled apart, outside to inside: ${E(names)}">${base.join('')}${[...L].reverse().map(layer).join('')}</svg>`;
}

// ---- the cut, flat, 1 unit = 1 mm ---------------------------------------------------------------------
// room either side of the cut: sky with the sun outside, a calm room inside (mm, drawing units)
const PADX = 420;
export function sectionSvg(fig, { heat = false, uid = 's', dims: withDims = true, labels = false } = {}) {
  const total = check(fig), Hh = fig.sample_mm.height, padX = PADX, padT = 46, padB = withDims ? 150 : labels ? 110 : 20, W = total + padX * 2, H = Hh + padT + padB;
  const o = []; let x = padX; const xs = [x];
  for (const l of fig.layers) {
    const g = [`<rect class="as-body" x="${x}" y="${padT}" width="${l.thickness}" height="${Hh}"/>`];
    if (l.kind === 'block') {
      const u = l.unit_mm, course = u.height + u.joint;
      for (let z = 0; z < Hh - 1; z += course) {
        const h = Math.min(u.height, Hh - z), y = padT + Hh - z - h;      // courses rise from the bottom
        if (z) g.push(`<rect class="as-joint" x="${x}" y="${y + h}" width="${l.thickness}" height="${u.joint}"/>`);
        if (l.cores && h > u.height * 0.9) {
          const a = l.cores.across, m = l.cores.up, web = Math.max(8, l.thickness * 0.06), cw = (l.thickness - web * (a + 1)) / a, ch = (u.height - web * (m + 1)) / m;
          for (let i = 0; i < a; i++) for (let j = 0; j < m; j++) g.push(`<rect class="as-core" x="${f(x + web + i * (cw + web))}" y="${f(y + web + j * (ch + web))}" width="${f(cw)}" height="${f(ch)}"/>`);
        }
      }
    }
    o.push(`<g class="as-l" data-l="${l.id}" style="--c:${TONE[l.tone]}">${g.join('')}</g>`);
    x += l.thickness; xs.push(x);
  }
  if (heat && fig.heat?.steady) {
    const s = fig.heat.steady;
    o.unshift(`<defs><linearGradient id="${uid}-heat"><stop offset="0" class="as-hot"/><stop offset="1" class="as-cool"/></linearGradient></defs>`);
    // the sun, and warm dots that drift in from outside and die away at their own depth (seeded, so every build is alike)
    const sx = padX - 310, sy = padT + Hh * 0.16, rays = Array.from({ length: 10 }, (_, i) => { const a = i / 10 * 2 * Math.PI; return `<line x1="${f(sx + Math.cos(a) * 58)}" y1="${f(sy + Math.sin(a) * 58)}" x2="${f(sx + Math.cos(a) * 82)}" y2="${f(sy + Math.sin(a) * 82)}"/>`; }).join('');
    const beams = [0.1, 0.3, 0.5].map((k, i) => `<line class="as-beam" style="--i:${i}" x1="${f(sx + 56)}" y1="${f(sy + 14)}" x2="${padX - 3}" y2="${f(padT + Hh * k)}"/>`).join('');
    let seed = 7; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    const dots = Array.from({ length: 80 }, () => { const reach = total * (0.1 + 0.9 * rnd() ** 2.4), dur = 3.5 + reach / total * 4, y = padT + 8 + rnd() * (Hh - 16); return `<circle class="as-dot" cx="${padX - 28}" cy="${f(y)}" r="6" style="--rx:${f(reach + 28)}px;--dur:${f(dur)}s;--d:-${f(rnd() * dur)}s"/>`; }).join('');
    o.unshift(`<rect class="as-air as-air-out" x="0" y="${padT}" width="${padX}" height="${Hh}"/><rect class="as-air as-air-in" x="${padX + total}" y="${padT}" width="${padX}" height="${Hh}"/><text class="as-cooler" x="${padX + total + padX / 2}" y="${padT + Hh * 0.62}" text-anchor="middle">Cooler inside</text>`);
    o.push(`<g class="as-sun"><circle cx="${sx}" cy="${sy}" r="40"/><g class="as-rays">${rays}</g>${beams}</g>`);
    o.push(`<g class="as-heat"><rect x="${padX}" y="${padT}" width="${total}" height="${Hh}" fill="url(#${uid}-heat)"/>${dots}`
      + `<text class="as-temp" x="${padX - 18}" y="${padT + Hh / 2}" text-anchor="end">${s.outside_c} °C</text><text class="as-temp" x="${padX + total + 18}" y="${padT + Hh / 2}">${s.inside_c} °C</text></g>`);
  }
  const yb = padT + Hh + 34;
  let dims = '';
  fig.layers.forEach((l, i) => {
    dims += `<path class="as-dim" d="M${xs[i]} ${yb}H${xs[i + 1]}M${xs[i]} ${yb - 9}v18M${xs[i + 1]} ${yb - 9}v18"/><text class="as-num" x="${(xs[i] + xs[i + 1]) / 2}" y="${yb + (l.thickness < 40 ? 62 : 34)}" text-anchor="middle">${l.thickness}</text>`;
    if (l.thickness < 40) dims += `<path class="as-lead" d="M${(xs[i] + xs[i + 1]) / 2} ${yb + 6}v34"/>`;
  });
  dims += `<text class="as-total" x="${padX + total / 2}" y="${yb + 108}" text-anchor="middle">${total} mm</text>`;
  let labs = '';
  if (labels) fig.layers.forEach((l, i) => {      // each layer named under the cut; the thin ones on a second row
    const cx = (xs[i] + xs[i + 1]) / 2, y0 = padT + Hh, narrow = l.thickness < 40;
    labs += `<path class="as-lead" d="M${f(cx)} ${y0 + 6}v${narrow ? 46 : 14}"/><text class="as-lab" x="${f(cx)}" y="${y0 + (narrow ? 78 : 44)}" text-anchor="middle">${E(l.short || l.name)}</text>`;
  });
  const sides = fig.sides ? `<text class="as-side" x="${padX - 18}" y="${padT - 14}" text-anchor="end">${E(fig.sides[0])}</text><text class="as-side" x="${padX + total + 18}" y="${padT - 14}">${E(fig.sides[1])}</text>` : '';
  const names = fig.layers.map((l) => `${l.name} ${l.thickness} mm`).join(', ');
  return `<svg class="anat__section${heat ? ' is-heat' : ''}" viewBox="0 0 ${W} ${H}" role="img" aria-label="Section, to scale, outside to inside: ${E(names)}. ${total} mm in all.">${o.join('')}${sides}${labs}${withDims ? dims : ''}</svg>`;
}

// ---- the story: one animation, driven by the scroll; a few words come in and go out ---------------
// Prashanth, 18 Dec 2026: "keep everything into animation. Reduce text as much as possible. Just have important text come in and go out."
// 19 Dec 2026: story 1, a hot afternoon. Beats come from fig.story: kind "home" (a still, the sun, a push-in to the wall),
// "heat" (the cut, sun, warm dots drifting in and dying away), "photo" (a still from home.images, optionally with a breeze).
export function storyHtml(fig, home = {}) {
  const total = check(fig);
  const imgs = home.images || {}, steady = fig.heat?.steady;
  const beatsIn = fig.story || [{ kind: 'wall', caps: [{ big: '{total} mm thick.' }] }];
  const cap = (c) => `<p class="anat__cap"${c.at ? ` data-at="${c.at.join(',')}"` : ''}><strong>${E(String(c.big).replace('{total}', total))}</strong>${c.small ? `<span>${E(c.small)}</span>` : ''}</p>`;
  const photo = (key, fx) => {
    const m = imgs[key]; if (!m) return `<div class="anat__slot">Still of ${E(key)} to come</div>`;
    const breeze = fx === 'breeze' ? `<svg class="anat__breeze" viewBox="0 0 160 90" preserveAspectRatio="none" aria-hidden="true">${[16, 34, 52, 70].map((y, i) => `<path style="--i:${i}" d="M-10 ${y} q25 -8 50 0 t50 0 t50 0 t50 0"/>`).join('')}</svg>` : '';
    return `<div class="anat__photo"><img src="${E(m.src)}" alt="${E(m.alt || '')}" loading="lazy">${breeze}</div>`;
  };
  const fr = home.frame || [50, 50, 12];
  // Beats that show no house (build, heat) work for any building. "home" and "photo" are optional and need home.json.
  // the live wall: the JS draws the wall in 3D and swings the camera from the isometric view round to the section; without it both stay as plain pictures
  const wd = { len: fig.sample_mm.length, tall: fig.sample_mm.height, total, W: total + PADX * 2, H: fig.sample_mm.height + 46 + 110, padX: PADX, padT: 46,
    layers: fig.layers.map((l) => ({ id: l.id, name: l.name, mm: l.thickness, kind: l.kind || 'plain', c: TONE[l.tone], u: l.unit_mm || null, cores: l.cores || null })) };
  const view = { wall: () => `<div class="anat__wall" data-wall="${E(JSON.stringify(wd))}"><div class="anat__fig">${explodedSvg(fig, { tags: true })}</div>${sectionSvg(fig, { heat: true, uid: fig.id + 'w', dims: false, labels: true })}</div>`,
    build: () => `<div class="anat__fig">${explodedSvg(fig, { tags: true })}</div>`,
    heat: () => sectionSvg(fig, { heat: true, uid: fig.id + 'h', dims: false, labels: true }),
    home: () => home.still ? `<div class="anat__zoom" style="--fx:${fr[0]}%;--fy:${fr[1]}%"><img src="${E(home.still)}" alt="${E(home.alt || '')}" loading="lazy"><span class="anat__sunglow" aria-hidden="true"></span><span class="anat__frame" style="left:${fr[0]}%;top:${fr[1]}%;width:${fr[2]}%"></span></div>` : '<div class="anat__slot">Still of the home to come</div>',
    photo: (b) => photo(b.image, b.fx) };
  const beats = beatsIn.filter((b) => view[b.kind]).map((b) => `<article class="anat__step" data-s="${b.kind}" data-w="${b.weight || 0.8 + 0.7 * b.caps.length}"${b.cap_from ? ` data-cf="${b.cap_from}"` : ''}><figure class="anat__v">${view[b.kind](b)}</figure><div class="anat__caps">${b.caps.map(cap).join('')}</div></article>`);
  return `<section class="anat" id="${E(fig.id)}-story" data-anat><div class="anat__track"><div class="anat__stage">${beats.join('')}</div></div></section>`;
}

// ---- command line --------------------------------------------------------------------------------
if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const [figPath, out, homePath] = process.argv.slice(2);
  if (!figPath || !out) { console.error('usage: node pipeline/anatomy_figure.mjs <figure.json> <outdir> [home.json]'); process.exit(1); }
  const fig = JSON.parse(readFileSync(figPath, 'utf8')), home = homePath ? JSON.parse(readFileSync(homePath, 'utf8')) : {};
  mkdirSync(join(out, 'img'), { recursive: true });
  const take = (o, key) => { if (o[key] && existsSync(o[key])) { const to = 'img/' + basename(o[key]); copyFileSync(o[key], join(out, to)); o[key] = to; } };
  take(home, 'still'); for (const m of Object.values(home.images || {})) take(m, 'src');
  for (const a of ['anatomy.css', 'anatomy.js']) copyFileSync(join(HERE, 'anatomy', a), join(out, a));
  const w = (name, s) => { writeFileSync(join(out, name), s); console.log(join(out, name), s.length); };
  w(`${fig.id}_exploded.svg`, explodedSvg(fig));
  w(`${fig.id}_section.svg`, sectionSvg(fig).replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" '));
  const story = storyHtml(fig, home);
  w(`${fig.id}_story.html`, story);
  const tokens = readFileSync(join(HERE, '..', 'web', 'template', 'tokens.css'), 'utf8');
  w(`${fig.id}_preview.html`, `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex, nofollow"><title>${E(fig.title)}: preview</title>
<link href="https://api.fontshare.com/v2/css?f[]=gambetta@400,500&f[]=switzer@400,500&display=swap" rel="stylesheet"><style>${tokens}
body{margin:0;background:var(--color-paper);color:var(--color-ink);font-family:var(--font-body);line-height:1.5}.pv{max-width:60rem;margin:0 auto;padding:22vh 1.5rem;color:var(--color-muted)}.pv h1{font:400 var(--text-section)/1.05 var(--font-display);color:var(--color-ink);margin:0 0 1rem}</style>
<link rel="stylesheet" href="anatomy.css"></head><body><div class="pv"><h1>${E(fig.title)}</h1><p>Preview of the anatomy story for ${E(fig.project || '')}. Local only. Scroll down.</p></div>${story}<div class="pv"><p>End of the preview.</p></div><script src="anatomy.js"></script></body></html>`);
}
