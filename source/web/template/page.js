// Content is fully visible without this file. It adds reveals, and a scroll pass that is skipped with reduced motion.
const root = document.documentElement, q = new URLSearchParams(location.search);
root.classList.add('js');
if (q.has('review')) root.classList.add('review');
// ?shot fixes the first screen's height and turns the scroll pass off, so a full-page screenshot can be taken in one tall window.
if (q.has('shot')) root.classList.add('shot');
const still = q.has('shot') || matchMedia('(prefers-reduced-motion: reduce)').matches;
if (!still) root.classList.add('scrolly');
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];

const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), { threshold: 0.3 });
$$('[data-reveal]').forEach((el) => { if (still || !el.matches('.plan, .room')) io.observe(el); });
// A moving still plays only while it is on screen.
const vo = new IntersectionObserver((es) => es.forEach((e) => { e.isIntersecting ? e.target.play().catch(() => {}) : e.target.pause(); }), { threshold: 0.5 });
$$('video[data-moves]').forEach((v) => vo.observe(v));

if (!still) {
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const heroMedia = $('.hero__media'), heroText = $('.hero__text');
  const wtrack = $('.where-track'), za = $('.zoom__a img'), zb = $('.zoom .map__frame'), zc = $('.zoom__c'), steps = $$('.where li');
  const track = $('.plan-track'), plan = $('.plan'), scroller = $('.plan-stage .scroller'), dim = $('.plan__dim'), now = $('.plan__now');
  const rooms = $$('.plan__room'), cuts = $$('.plan__cut'), lines = $('.plan svg'), n = plan ? +plan.dataset.n : 0;
  const draws = $$('.draw'), frames = $$('.room__frame'), says = $$('.say'), dth = $('.dth-track');

  // The dimension line at the right edge: one tick per part of the page, a dot for where you are.
  const rail = document.createElement('div'); rail.className = 'rail'; rail.setAttribute('aria-hidden', 'true');
  const parts = ['#where', '#plan', '#sections', '#rooms', '#wall'].map((s) => $(s)).filter(Boolean);
  const ticks = parts.map(() => rail.appendChild(document.createElement('i'))), dot = rail.appendChild(document.createElement('b'));
  document.body.appendChild(rail);

  let step = -1;
  function planStep(idx, force) {
    if (idx === step && !force) return; step = idx;
    const k = idx - 1, cur = k < 0 ? null : rooms.find((r) => +r.dataset.i === k), done = idx > n;
    rooms.forEach((r) => r.classList.toggle('on', +r.dataset.i <= k));
    lines.classList.toggle('on', done); cuts.forEach((c) => c.classList.toggle('on', done));
    dim.classList.toggle('on', !!cur && !done);
    plan.classList.toggle('focus', !!cur && !done); rooms.forEach((r) => r.classList.toggle('cur', r === cur));
    if (cur) { dim.style.setProperty('--sx', cur.dataset.x * 100 + '%'); dim.style.setProperty('--sy', cur.dataset.y * 100 + '%'); }
    now.firstElementChild.textContent = done ? 'Sections A, B and C' : cur ? cur.firstElementChild.textContent : '';
    now.lastElementChild.textContent = done || !cur ? '' : cur.dataset.size;
    // Where the plan is wider than the screen (phones) it slides to keep the current room in view.
    const W = plan.offsetWidth, V = scroller.clientWidth, x = cur ? +cur.dataset.x : 0.5;
    plan.style.transform = matchMedia('(max-width: 40rem)').matches ? '' : W > V + 1 ? `translate3d(${clamp(V / 2 - x * W, V - W, 0)}px,0,0)` : '';
  }

  // Where it sits as one morph: every picture is a layer placed in one world (the village map's pixels); the scroll moves a camera
  // from the village to the project, to the block, tilts it, lifts the floors, and ends upright on the home.
  const mwEl = $('.mw'); let morph = null;
  if (mwEl) {
    const M = JSON.parse(mwEl.dataset.m), view = mwEl.parentElement, els = {}, ring = $('.mw__ring'), key = $('.mw__floors'), keys = key ? [...key.children].reverse() : [];
    mwEl.querySelectorAll('[data-l]').forEach((e) => { els[e.dataset.l] = e; });
    const ss = (a, d, s) => { const t = clamp((s - a) / d); return t * t * (3 - 2 * t); }, D = Math.PI / 180;
    const mix = (A, B, t) => { const F = A.F * Math.pow(B.F / A.F, t), q = Math.abs(A.F - B.F) < 1e-6 ? 1 - t : (F - B.F) / (A.F - B.F); return { F, c: [B.c[0] + (A.c[0] - B.c[0]) * q, B.c[1] + (A.c[1] - B.c[1]) * q], th: A.th + (B.th - A.th) * t }; };
    morph = (s) => {
      const W = view.clientWidth, H = view.clientHeight, C = M.cams;
      steps.forEach((li, i) => { const now = Math.min(Math.floor(s), 3); li.classList.toggle('on', i <= now); li.classList.toggle('now', i === now); });
      let cam = mix(C[0], C[1], ss(0.45, 0.9, s)); if (s > 1.75) cam = mix(C[1], C[2], ss(1.75, 0.55, s)); if (s > 3.6) cam = mix(C[2], C[3], ss(3.6, 0.36, s));
      const end = ss(3.6, 0.34, s), up = ss(2.05, 0.45, s) * (1 - end), k = W / cam.F, th = cam.th - 14 * up, co = Math.cos(th * D), si = Math.sin(th * D), hz = W * 0.085;
      mwEl.style.transform = `translateY(${up * W * 0.15}px) rotateX(${56 * up}deg)`;
      const put = (n, z, o) => { const e = els[n], l = M.L[n.startsWith('f') ? 'block' : n]; if (!e) return; if (o < 0.004) { e.style.visibility = 'hidden'; return; }
        const dx = l.p[0] - cam.c[0], dy = l.p[1] - cam.c[1];
        e.style.visibility = 'visible'; e.style.opacity = o;
        e.style.transform = `translate3d(${W / 2 + k * (co * dx - si * dy)}px,${H / 2 + k * (si * dx + co * dy)}px,${z}px) rotate(${th + l.r}deg) scale(${k * l.s * l.w / W})`; };
      put('village', 0, 1 - ss(1.3, 0.25, s)); put('plan', 0, ss(0.9, 0.4, s) * (1 - 0.45 * ss(2.5, 0.4, s) - 0.55 * end));
      let top = 0;
      for (let i = 1; i <= M.floors; i++) { const lift = ss(2.4 + 0.2 * i, 0.32, s); top = i * hz * lift; put('f' + i, top, ss(2.4 + 0.2 * i, 0.06, s) * (i < M.floors ? 1 - end : 1 - 0.7 * end)); if (keys[i]) keys[i].classList.toggle('on', lift > 0.5); }
      if (keys[0]) keys[0].classList.toggle('on', s > 2.5);
      put('home', top + 1, ss(3.32, 0.2, s));
      if (key) key.style.opacity = ss(2.5, 0.15, s) * (1 - end);
      if (ring) { const dx = M.pin[0] - cam.c[0], dy = M.pin[1] - cam.c[1]; ring.style.opacity = ss(1.3, 0.25, s) * (1 - ss(2.2, 0.25, s)); ring.style.transform = `translate(${W / 2 + k * (co * dx - si * dy)}px,${H / 2 + k * (si * dx + co * dy)}px)`; }
    };
    morph(0);
  }
  let ticking = false;
  function frame() {
    ticking = false; const vh = innerHeight, y = scrollY;
    if (y < vh * 1.2) { const p = clamp(y / vh); heroMedia.style.transform = `translate3d(0,${p * 9}%,0) scale(${1 + p * 0.05})`; heroText.style.opacity = 1 - clamp(p * 1.6); }
    if (wtrack && morph) { const r = wtrack.getBoundingClientRect(); if (r.top < vh && r.bottom > 0) morph(clamp(-r.top / (r.height - vh)) * 4); }
    else if (wtrack) { const r = wtrack.getBoundingClientRect(); if (r.top < vh && r.bottom > 0) {
      // Four steps: the eco-village, Cadence within it, the block, then up to the floor.
      const s = clamp(-r.top / (r.height - vh)) * 4, e = (a, d) => clamp((s - a) / d), now = Math.min(Math.floor(s), 3);
      steps.forEach((li, i) => { li.classList.toggle('on', i <= now); li.classList.toggle('now', i === now); });
      za.parentElement.style.opacity = 1 - e(1.25, 0.5); za.style.transform = `scale(${1 + e(0.7, 1.1) * 3.2})`;
      zb.style.opacity = e(1.3, 0.5) * (zc ? 1 - 0.85 * e(3, 0.5) : 1); zb.style.setProperty('--s', (0.72 + 0.28 * e(1.3, 0.7)) * (1 + 1.7 * e(2.05, 0.85)) * (zc ? 1 : 1 + 0.6 * e(3, 0.8)));
      if (zc) { zc.style.opacity = e(3, 0.45); zc.style.setProperty('--g', e(3, 0.8)); }   // without the stacked floors the last step goes closer on the home
    } }
    if (track) { const r = track.getBoundingClientRect(); if (r.top < vh && r.bottom > 0) planStep(Math.min(Math.floor(clamp(-r.top / (r.height - vh)) * (n + 3)), n + 2)); }
    draws.forEach((d) => { const r = d.getBoundingClientRect(); if (r.top < vh && r.bottom > 0) d.style.setProperty('--p', clamp((vh * 0.92 - r.top) / (vh * 0.55))); });
    if (dth) { const r = dth.getBoundingClientRect(); if (r.top < vh && r.bottom > 0) { const q = clamp(-r.top / (r.height - vh)), a = clamp((q - 0.15) / 0.3), b = clamp((q - 0.6) / 0.3), st = dth.querySelector('.dth'); st.style.setProperty('--a', a); st.style.setProperty('--b', b); dth.querySelectorAll('.dth__labs li').forEach((li, i) => li.classList.toggle('now', i === (b > 0.5 ? 2 : a > 0.5 ? 1 : 0))); } }
    says.forEach((el) => { const r = el.getBoundingClientRect(); if (r.top < vh && r.bottom > 0) { const w = el.querySelectorAll('.say__text span'), k = clamp((vh * 0.7 - r.top) / (vh * 0.45)) * w.length; el.classList.toggle('in', k > 0); el.style.setProperty('--c', clamp((vh * 0.92 - r.top) / (vh * 0.7))); el.style.setProperty('--q', clamp((vh - r.top) / (vh + r.height))); w.forEach((x, i) => x.classList.toggle('on', i < k)); } });
    frames.forEach((f) => { const r = f.getBoundingClientRect(); if (r.top < vh && r.bottom > 0) { const o = clamp((vh - r.top) / (vh * 0.6)); f.style.setProperty('--p', clamp((vh - r.top) / (vh + r.height))); f.style.setProperty('--o', o); const si = f.parentElement.querySelector('.sun input'); if (si && !si.dataset.touched) { const v = Math.round(clamp(((vh - r.top) / (vh + r.height) - 0.3) / 0.4) * +si.max); if (+si.value !== v) { si.value = v; si.dispatchEvent(new Event('input')); } } if (o > 0.9) f.parentElement.classList.add('in'); } });
    const max = root.scrollHeight - vh; rail.classList.toggle('on', y > vh * 0.7 && y < max - 40);
    dot.style.transform = `translateY(${clamp(y / max) * rail.offsetHeight}px)`;
  }
  function layout() { const max = root.scrollHeight - innerHeight; parts.forEach((el, i) => ticks[i].style.setProperty('--t', clamp((el.getBoundingClientRect().top + scrollY) / max) * 100 + '%')); if (plan) planStep(Math.max(step, 0), true); frame(); }
  addEventListener('scroll', () => { if (!ticking) { ticking = true; requestAnimationFrame(frame); } }, { passive: true });
  addEventListener('resize', layout); addEventListener('load', layout); layout();
}

// the scroll cue goes once the reader has moved
addEventListener('scroll', () => root.classList.toggle('scrolled', scrollY > 40), { passive: true });

// The sun through the day: the slider fades between the model's sun at each hour; the base hour is the still itself.
document.querySelectorAll('.sun:not(.pull) input').forEach((inp) => {
  const fig = inp.closest('.room'), times = inp.dataset.times.split(','), names = inp.dataset.names.split(','), out = inp.parentElement.querySelector('output');
  const set = () => { const t = times[+inp.value]; fig.querySelectorAll('.sun__f').forEach((f) => f.classList.toggle('on', f.dataset.t === t)); out.textContent = names[+inp.value]; inp.setAttribute('aria-valuetext', names[+inp.value]); };
  inp.addEventListener('input', (e) => { if (e.isTrusted) inp.dataset.touched = 1; set(); }); set();   // until the reader takes the slider, the scroll moves the sun through the day (Prashanth, 18 Dec 2026)
});

// Day, dusk, rain: three buttons fade between the same still relit.
document.querySelectorAll('.moods').forEach((g) => {
  const fig = g.closest('.room');
  g.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => {
    g.querySelectorAll('button').forEach((x) => x.setAttribute('aria-pressed', x === b ? 'true' : 'false'));
    fig.querySelectorAll('.mood__f').forEach((f) => f.classList.toggle('on', f.dataset.m === b.dataset.m));
    fig.classList.toggle('is-rain', b.dataset.m === 'rain');
  }));
});

// The wall pulled apart: the scroll opens it as it comes up the screen, until the reader takes the slider.
document.querySelectorAll('.wallfig').forEach((fig) => {
  const inp = fig.querySelector('.pull input'); let touched = false;
  const set = (v) => { fig.style.setProperty('--e', v); inp.value = Math.round(v * 100); };
  inp.addEventListener('input', (e) => { if (e.isTrusted) touched = true; fig.style.setProperty('--e', inp.value / 100); });
  // the drawing itself can be pulled with the mouse or a finger (Prashanth, 18 Dec 2026: "I'm trying to use my mouse to pull it apart")
  const svg = fig.querySelector('.wallfig__svg'); let drag = null;
  if (svg) {
    svg.style.cursor = 'grab'; svg.style.touchAction = 'pan-y';
    svg.addEventListener('pointerdown', (e) => { drag = { x: e.clientX, v: inp.value / 100 }; touched = true; svg.setPointerCapture(e.pointerId); svg.style.cursor = 'grabbing'; });
    svg.addEventListener('pointermove', (e) => { if (drag) set(Math.min(1, Math.max(0, drag.v + Math.abs(e.clientX - drag.x) / (svg.getBoundingClientRect().width * 0.35) * (drag.v > 0.5 ? -1 : 1)))); });
    const end = () => { drag = null; svg.style.cursor = 'grab'; }; svg.addEventListener('pointerup', end); svg.addEventListener('pointercancel', end);
  }
  const onScroll = () => { if (touched) return; const r = fig.getBoundingClientRect(), vh = window.innerHeight; if (r.top < vh && r.bottom > 0) set(Math.min(1, Math.max(0, (vh * 0.85 - r.top) / (vh * 0.6)))); };
  set(0);      // opens only by hand: the slider or pulling the drawing (Prashanth, 18 Dec 2026, point 26)
});
