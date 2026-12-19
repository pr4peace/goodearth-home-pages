// SUPERSEDED 18 Dec 2026 by pipeline/anatomy_figure.mjs (to scale, driven by homes/figures/wall.json). Kept only until the G-304 page uses the new figure.
// A sample of the wall figure: the external wall pulled apart into its two layers (Prashanth, 18 Dec 2026: there is no separate hollow block; the hollow clay block is the Porotherm) (kit/RULES, external wall build-up).
// usage (repo root): node pipeline/wall_figure.mjs <out.svg>
// Drawn with the anatomy kit (~/.claude/skills/anatomy). NOT TO SCALE: thicknesses, block sizes and coursing here are
// placeholders for the look only. Real sizes and fixing come from the wall section drawing; replace the constants below then.
import { writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
const k = await import(homedir() + '/.claude/skills/anatomy/kit/iso-kit.mjs');

const W = 760, H = 520, LEN = 150, TALL = 96, PULL = 36;
const LAYERS = [      // back (room side) to front (the face that is seen); y0..y1 is the thickness, placeholder
  { id: 'poro', y0: 0, y1: 30, course: 24, block: 50, move: -1, cells: 'grid' },
  { id: 'face', y0: 30, y1: 38, course: 4.8, block: 30, move: 1, cells: null },
];
const BASE = { x: -16, y: -PULL - 12, w: LEN + 32, d: 38 + 2 * PULL + 24, r: 3 };
const P = k.fitProjection([...k.boxCorners(BASE, -9, 0), [0, -PULL, TALL], [LEN, 38 + PULL, TALL], [LEN, -PULL, TALL], [0, 38 + PULL, TALL]], W, H, { pad: 26, azimuth: 45 });
const at = (p) => k.iso(p, P), f = (n) => Math.round(n * 10) / 10;
const seg = (a, b) => { const p = at(a), q = at(b); return `M${f(p[0])} ${f(p[1])}L${f(q[0])} ${f(q[1])}`; };
const S = (paths, style) => k.solidSvg(paths, style), L = (d, style) => k.lineSvg(d, style);

function layer(l) {
  const out = [], plan = { x: 0, y: l.y0, w: LEN, d: l.y1 - l.y0, r: 0.5 };
  out.push(S(k.slabOf(plan, 0, TALL, P, 3, 0.4), { tone: 'mid' }));
  let bed = '', perp = '', end = '';
  const n = Math.round(TALL / l.course);
  for (let c = 0; c < n; c++) {
    const z0 = c * l.course, z1 = z0 + l.course;
    if (c) { bed += seg([0, l.y1, z0], [LEN, l.y1, z0]); end += seg([LEN, l.y0, z0], [LEN, l.y1, z0]); }      // bed joints run edge to edge and round the corner
    for (let x = (c % 2 ? l.block / 2 : l.block); x < LEN - 0.1; x += l.block) perp += seg([x, l.y1, z0], [x, l.y1, z1]);      // staggered upright joints, course to course
  }
  out.push(L(bed + end, { tone: 'lo' }), L(perp, { tone: 'faint' }));
  if (l.cells) {      // the hollows, seen on the top of the last course
    let holes = '';
    for (let x = 0; x < LEN - 0.1; x += l.block) {
      if (x) out.push(L(k.lineOnTop([x, l.y0], [x, l.y1], TALL, P), { tone: 'lo' }));
      if (l.cells === 'two') for (const i of [0, 1]) holes += k.planOutline({ x: x + 3 + i * (l.block / 2 - 1.5), y: l.y0 + 3.5, w: l.block / 2 - 4.5, d: l.y1 - l.y0 - 7, r: 1 }, TALL, P, 3);
      else for (let i = 0; i < 6; i++) for (let j = 0; j < 4; j++) holes += k.planOutline({ x: x + 3 + i * 7.6, y: l.y0 + 3 + j * 6.4, w: 5.4, d: 4.4, r: 0.8 }, TALL, P, 2);
    }
    out.push(`<path class="wf-hole" d="${holes}"/>`);
  }
  const u = at([0, PULL * l.move, 0]), o = at([0, 0, 0]);
  return `<g class="wf-l" data-l="${l.id}" style="--dx:${f(u[0] - o[0])};--dy:${f(u[1] - o[1])}">${out.join('')}</g>`;
}

const base = [`<path class="iso-halo" d="${k.haloOf(BASE, -9, 9, P)}"/>`, S(k.slabOf(BASE, -9, 9, P, 6, 1.2), { tone: 'lo' }), L(k.planOutline(k.insetPlan(BASE, 5), 0, P), { tone: 'faint' }),
  L(k.planOutline({ x: -1, y: -1, w: LEN + 2, d: 40, r: 0.5 }, 0, P), { tone: 'lo' })];      // the footprint the wall stands on, seen when the layers part
const svg = `<svg class="wallfig__svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="The external wall pulled apart into two layers">${base.join('')}${LAYERS.map(layer).join('')}</svg>`;
writeFileSync(process.argv[2], svg); console.log(process.argv[2], svg.length);
