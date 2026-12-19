// Anatomy story: the scroll plays one animation; a few words come in and go out.
// With reduced motion nothing here runs and the beats read as plain blocks one under the other.
// The "wall" beat is one live 3D drawing: the wall opens, each layer is named, it closes, then the camera swings
// from the isometric view round to the flat section (the same drawing morphs; nothing is swapped), then the heat.
const NS = 'http://www.w3.org/2000/svg';
const mk = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; };
const clamp = (v) => Math.min(1, Math.max(0, v));
const ease = (x) => x * x * (3 - 2 * x), RAD = Math.PI / 180, PULL = 150, VW = 760;      // PULL: mm each layer moves per step when open

function wallLive(box) {
  const D = JSON.parse(box.dataset.wall), sec = box.querySelector('.anat__section');
  if (!sec) return null;
  const still = box.querySelector('.anat__fig'); if (still) still.remove();
  const VWd = Math.max(VW, D.W), minX = -(VWd - D.W) / 2;
  sec.setAttribute('viewBox', `${minX} 0 ${VWd} ${D.H}`); sec.classList.add('anat__live');
  const lead = sec.querySelector('.as-l'), world = mk('g', { class: 'wl-world' });
  lead.before(world); sec.querySelectorAll('.as-l').forEach((g) => g.remove());
  const { len: LEN, tall: TALL, total: T } = D, n = D.layers.length;
  let cum = 0;      // layers run outside to inside; the outside face has the largest y
  const L = D.layers.map((l, i) => { const y1 = T - cum; cum += l.mm; return { ...l, y0: T - cum, y1, move: ((n - 1) / 2 - i) * PULL }; });
  const far = Math.max(...L.map((l) => Math.abs(l.move))), base = mk('path', { class: 'wl-base' }, world);
  // the geometry that does not change: courses, joints, hollows (mm, relative to the layer)
  const cut = (l) => {
    if (l.kind !== 'block') return null;
    const u = l.u, course = u.height + u.joint, block = u.length + u.joint, rows = [];
    for (let c = 0, z0 = 0; z0 < TALL - 0.1; c++, z0 += course) {
      const z1 = Math.min(TALL, z0 + u.height), row = { c, z0, z1, xs: [], holes: [] };
      for (let x = c % 2 ? block / 2 : block; x < LEN - 0.1; x += block) row.xs.push(x);
      if (l.cores && z1 - z0 > u.height * 0.9) {
        const a = l.cores.across, m = l.cores.up, web = Math.max(8, l.mm * 0.06), cw = (l.mm - web * (a + 1)) / a, ch = (u.height - web * (m + 1)) / m;
        for (let i = 0; i < a; i++) for (let j = 0; j < m; j++) row.holes.push([web + i * (cw + web), z0 + web + j * (ch + web), cw, ch]);
      }
      rows.push(row);
    }
    return { rows, block, joint: u.joint };
  };
  const els = [...L].reverse().map((l) => {      // drawn back (inside) to front (outside)
    const g = mk('g', { class: 'wl-l', 'data-l': l.id, style: `--c:${l.c}` }, world);
    return { l, cut: cut(l), g, front: mk('path', { class: 'wl-front' }, g), fl: mk('path', { class: 'wl-line' }, g), top: mk('path', { class: 'wl-top' }, g),
      tl: mk('path', { class: 'wl-line' }, g), end: mk('path', { class: 'wl-end' }, g), ej: mk('path', { class: 'wl-j' }, g), eh: mk('path', { class: 'wl-hole' }, g) };
  });
  const tag = mk('g', { class: 'wl-tag' }, sec), tagPath = mk('path', {}, tag), tagText = mk('text', { 'text-anchor': 'middle', y: 30 }, tag);
  const tn = mk('tspan', { class: 'wl-tn' }, tagText), tm = mk('tspan', { class: 'wl-tm', dx: 12 }, tagText);

  // the camera: the kit's isometric (azimuth 45, elevation 30) at the start, the straight view of the cut end (0, 0) at the end,
  // where one millimetre is one unit and the outside is on the left, exactly the flat section
  const proj = (a, e, s, tx, ty) => { const sa = Math.sin(a * RAD), ca = Math.cos(a * RAD), se = Math.sin(e * RAD), ce = Math.cos(e * RAD);
    return ([x, y, z]) => [s * (x * sa - y * ca) + tx, s * ((x * ca + y * sa) * se - z * ce) + ty]; };
  const corners = [], P0 = proj(45, 30, 1, 0, 0);
  els.forEach(({ l }) => [0, LEN].forEach((x) => [l.y0 + l.move, l.y1 + l.move].forEach((y) => [0, TALL].forEach((z) => corners.push(P0([x, y, z]))))));
  corners.push(P0([-120, -far - 120, 0]), P0([LEN + 120, T + far + 120, 0]), P0([LEN + 120, -far - 120, 0]), P0([-120, T + far + 120, 0]));
  const xs = corners.map((c) => c[0]), ys = corners.map((c) => c[1]), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const s0 = Math.min((VW - 80) / (x1 - x0), (D.padT + D.tall - 80) / (y1 - y0)), cx = minX + VWd / 2, cy = 70 + (D.padT + D.tall - 80) / 2;
  const cam0 = { a: 45, e: 30, s: s0, tx: cx - s0 * (x0 + x1) / 2, ty: cy - s0 * (y0 + y1) / 2 }, cam1 = { a: 0, e: 0, s: 1, tx: D.padX + T, ty: D.padT + D.tall };
  const camAt = (th) => { const k = ease(th), m = (p) => cam0[p] + (cam1[p] - cam0[p]) * k; return proj(m('a'), m('e'), m('s'), m('tx'), m('ty')); };

  const f1 = (v) => v.toFixed(1);
  let hot = -1;
  const render = (e, th) => {
    const P = camAt(th), poly = (pts) => 'M' + pts.map((p) => P(p).map(f1).join(' ')).join('L') + 'Z', seg = (a, b) => `M${P(a).map(f1).join(' ')}L${P(b).map(f1).join(' ')}`;
    sec.style.setProperty('--sh', 1 - th); sec.style.setProperty('--b', 1 - clamp(th * 2));
    base.setAttribute('d', poly([[-120, -far - 120, 0], [LEN + 120, -far - 120, 0], [LEN + 120, T + far + 120, 0], [-120, T + far + 120, 0]]));
    for (const r of els) {
      const { l, cut: ct } = r, y0 = l.y0 + l.move * e, y1 = l.y1 + l.move * e;
      r.front.setAttribute('d', poly([[0, y1, 0], [LEN, y1, 0], [LEN, y1, TALL], [0, y1, TALL]]));
      r.top.setAttribute('d', poly([[0, y0, TALL], [LEN, y0, TALL], [LEN, y1, TALL], [0, y1, TALL]]));
      r.end.setAttribute('d', poly([[LEN, y0, 0], [LEN, y1, 0], [LEN, y1, TALL], [LEN, y0, TALL]]));
      if (!ct) continue;
      let fl = '', tl = '', ej = '', eh = '';
      for (const row of ct.rows) {
        if (row.c) { fl += seg([0, y1, row.z0], [LEN, y1, row.z0]); ej += poly([[LEN, y0, row.z0 - ct.joint], [LEN, y1, row.z0 - ct.joint], [LEN, y1, row.z0], [LEN, y0, row.z0]]); }
        for (const x of row.xs) fl += seg([x, y1, row.z0], [x, y1, row.z1]);
        for (const [dy, z, cw, ch] of row.holes) eh += poly([[LEN, y0 + dy, z], [LEN, y0 + dy + cw, z], [LEN, y0 + dy + cw, z + ch], [LEN, y0 + dy, z + ch]]);
      }
      for (let x = ct.block; x < LEN - 0.1; x += ct.block) tl += seg([x, y0, TALL], [x, y1, TALL]);
      r.fl.setAttribute('d', fl); r.tl.setAttribute('d', tl); r.ej.setAttribute('d', ej); r.eh.setAttribute('d', eh);
    }
    if (hot >= 0) {      // the name and size of the layer being looked at, on a line up from its top
      const l = L[hot], a = P([LEN / 2, (l.y0 + l.y1) / 2 + l.move * e, TALL]);
      tagPath.setAttribute('d', `M${f1(a[0])} ${f1(a[1] - 3)}V44`); tagText.setAttribute('x', f1(Math.min(minX + VWd - 190, Math.max(minX + 190, a[0]))));
    }
  };
  const look = (i) => {      // i: layer index outside to inside, or -1
    if (i === hot) return; hot = i;
    els.forEach((r) => r.g.classList.toggle('is-hl', !!L[i] && r.l.id === L[i].id));
    if (i < 0) { delete sec.dataset.hl; tag.classList.remove('is-on'); return; }
    sec.dataset.hl = L[i].id; tn.textContent = L[i].name; tm.textContent = `${L[i].mm} mm`; tag.classList.add('is-on');
  };
  render(0, 0);
  // timeline of the beat, 0..1: open, name each layer, close, swing to the section, then the heat
  return { step(t) {
    const open = clamp(t / 0.08), shut = clamp((t - 0.42) / 0.08), e = open * (1 - shut), th = clamp((t - 0.5) / 0.18);
    look(t > 0.08 && t < 0.42 ? Math.min(n - 1, Math.floor((t - 0.08) / 0.34 * n)) : -1);
    render(e, th);
    sec.style.setProperty('--lab', clamp((t - 0.68) / 0.05)); sec.style.setProperty('--h', clamp((t - 0.7) / 0.2)); sec.style.setProperty('--k', clamp((t - 0.82) / 0.15));
  } };
}

document.querySelectorAll('[data-anat]').forEach((root) => {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  root.classList.add('anat--live');
  const wallBox = root.querySelector('.anat__wall'), wall = wallBox ? wallLive(wallBox) : null;
  const track = root.querySelector('.anat__track'), steps = [...root.querySelectorAll('.anat__step')];
  const w = steps.map((s) => parseFloat(s.dataset.w) || 1), sum = w.reduce((a, b) => a + b, 0);
  root.style.setProperty('--len', sum + 1);
  const zoom = root.querySelector('.anat__zoom'), heat = root.querySelector('.anat__section.is-heat:not(.anat__live)'), fig = root.querySelector('.anat__fig');
  const layers = fig ? [...fig.querySelectorAll('.wf-l')].reverse() : [];      // drawn back to front; the story goes outside to inside
  let last = -1;
  const show = (s, k) => s.querySelectorAll('.anat__cap').forEach((c, j) => c.classList.toggle('is-cap', j === k));
  const onScroll = () => {
    const r = track.getBoundingClientRect(), vh = window.innerHeight;
    if (r.bottom < -vh || r.top > 2 * vh) return;
    let p = clamp(-r.top / (r.height - vh)) * sum, i = 0;
    while (i < steps.length - 1 && p >= w[i]) { p -= w[i]; i++; }
    const t = clamp(p / w[i]), s = steps[i], kind = s.dataset.s, caps = [...s.querySelectorAll('.anat__cap')], n = caps.length, cf = parseFloat(s.dataset.cf) || 0.12;   // i: beat on screen, t: how far through it
    if (i !== last) { steps.forEach((x, j) => { x.classList.toggle('is-on', j === i); if (j !== i) show(x, -1); }); last = i; }
    if (kind === 'wall' && wall) wall.step(t);
    if (kind === 'home' && zoom) zoom.style.setProperty('--z', clamp((t - 0.35) / 0.65) ** 2);      // push in to the wall
    if (kind === 'build' && fig) {      // the wall opens, each layer is named in turn, then it closes up
      const open = clamp(t / 0.12), shut = clamp((t - 0.86) / 0.12);
      fig.style.setProperty('--e', t < 0.86 ? open : 1 - shut);
      const at = t > 0.12 && t < 0.86 ? Math.min(layers.length - 1, Math.floor((t - 0.12) / 0.74 * layers.length)) : -1;
      layers.forEach((g, j) => g.classList.toggle('is-hl', j === at));
      if (at < 0) delete fig.dataset.hl; else fig.dataset.hl = layers[at].dataset.l;
    }
    if (kind === 'heat' && heat) { heat.style.setProperty('--lab', clamp(t / 0.08)); heat.style.setProperty('--h', clamp((t - 0.06) / 0.2)); heat.style.setProperty('--k', clamp((t - 0.5) / 0.25)); }
    // lines with their own windows (data-at) show in them; otherwise they share the beat in order; the home line leaves before the push-in ends
    let k = -1;
    if (kind === 'home') k = t < 0.7 ? 0 : -1;
    else if (caps.some((c) => c.dataset.at)) k = caps.findIndex((c) => { const [a, b] = c.dataset.at.split(',').map(Number); return t >= a && (t < b || b >= 1); });
    else if (n && t > cf) k = Math.min(n - 1, Math.floor((t - cf) / (1 - cf) * n));
    show(s, k);
  };
  window.addEventListener('scroll', onScroll, { passive: true }); window.addEventListener('resize', onScroll); onScroll();
});
