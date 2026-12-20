// Shapes for the icon set (scripts/icon-set.mjs), compiled to one SVG path per icon.
//
// An icon is a list of shapes. A shape is solid; cut() turns shapes into holes. compile()
// rewinds every subpath so solids run clockwise and holes counter-clockwise. Under SVG's
// default nonzero fill a hole then cancels the one solid under it, so it shows the real
// background (a white key, an ink latched key, the dark display), and solids that overlap
// stay solid. That only matches painting the shapes in order where the counts agree (a
// hole over two solids stays filled), so tests/icons.test.tsx compares the two at every
// point of a fine grid, for every icon.

/** A coordinate, rounded to two decimals. */
export const fmt = (n) => {
  const v = Math.round(n * 100) / 100;
  return Object.is(v, -0) ? '0' : String(v);
};
const pt = (x, y) => `${fmt(x)} ${fmt(y)}`;

const TOKEN = /[MmLlHhVvAaCcSsZz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?/g;
const ARITY = { M: 2, L: 2, H: 1, V: 1, A: 7, C: 6, S: 4, Z: 0 };

/**
 * The subpaths of path data as { start, segs }, every segment absolute: { type: 'L', to },
 * { type: 'C', c1, c2, to } or { type: 'A', rx, ry, rot, large, sweep, to }.
 * Reads M, L, H, V, C, S, A and Z, absolute and relative.
 */
export function parse(d) {
  const tokens = d.match(TOKEN) ?? [];
  const subpaths = [];
  let cmd = null;
  let x = 0;
  let y = 0;
  let current = null;
  let lastCtrl = null;
  const push = (seg) => {
    if (!current) {
      current = { start: [x, y], segs: [] };
      subpaths.push(current);
    }
    current.segs.push(seg);
  };
  for (let i = 0; i < tokens.length;) {
    if (/[a-z]/i.test(tokens[i])) cmd = tokens[i++];
    else if (!cmd) throw new Error(`Path data must start with a command: ${d}`);
    const type = cmd.toUpperCase();
    if (type === 'Z') {
      if (current) [x, y] = current.start;
      current = null;
      cmd = null;
      lastCtrl = null;
      continue;
    }
    const args = tokens.slice(i, i + ARITY[type]).map(Number);
    if (args.length < ARITY[type] || args.some(Number.isNaN)) {
      throw new Error(`${cmd} needs ${ARITY[type]} numbers: ${d}`);
    }
    i += ARITY[type];
    const [ox, oy] = cmd === type ? [0, 0] : [x, y];
    if (type === 'M') {
      [x, y] = [ox + args[0], oy + args[1]];
      current = { start: [x, y], segs: [] };
      subpaths.push(current);
      cmd = cmd === 'M' ? 'L' : 'l';
      lastCtrl = null;
    } else if (type === 'L' || type === 'H' || type === 'V') {
      if (type !== 'V') x = (type === 'L' ? ox : cmd === 'H' ? 0 : x) + args[0];
      if (type === 'L') y = oy + args[1];
      if (type === 'V') y = (cmd === 'V' ? 0 : y) + args[0];
      push({ type: 'L', to: [x, y] });
      lastCtrl = null;
    } else if (type === 'C' || type === 'S') {
      const c1 =
        type === 'C'
          ? [ox + args[0], oy + args[1]]
          : lastCtrl
            ? [2 * x - lastCtrl[0], 2 * y - lastCtrl[1]]
            : [x, y];
      const rest = type === 'C' ? args.slice(2) : args;
      const c2 = [ox + rest[0], oy + rest[1]];
      [x, y] = [ox + rest[2], oy + rest[3]];
      push({ type: 'C', c1, c2, to: [x, y] });
      lastCtrl = c2;
    } else {
      const [rx, ry, rot, large, sweep] = args;
      [x, y] = [ox + args[5], oy + args[6]];
      push({ type: 'A', rx, ry, rot, large: Boolean(large), sweep: Boolean(sweep), to: [x, y] });
      lastCtrl = null;
    }
  }
  return subpaths;
}

/** Points along an arc segment, after `from` (SVG 1.1 implementation notes, F.6.5). */
function arcPoints(from, seg, steps = 24) {
  const [x1, y1] = from;
  const [x2, y2] = seg.to;
  let rx = Math.abs(seg.rx);
  let ry = Math.abs(seg.ry);
  if (rx === 0 || ry === 0) return [seg.to];
  const phi = (seg.rot * Math.PI) / 180;
  const [cos, sin] = [Math.cos(phi), Math.sin(phi)];
  const [dx, dy] = [(x1 - x2) / 2, (y1 - y2) / 2];
  const x1p = cos * dx + sin * dy;
  const y1p = -sin * dx + cos * dy;
  const lambda = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry);
  if (lambda > 1) [rx, ry] = [rx * Math.sqrt(lambda), ry * Math.sqrt(lambda)];
  const num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p;
  const den = rx * rx * y1p * y1p + ry * ry * x1p * x1p;
  const coef = (seg.large === seg.sweep ? -1 : 1) * Math.sqrt(Math.max(0, num / den));
  const cxp = (coef * rx * y1p) / ry;
  const cyp = (-coef * ry * x1p) / rx;
  const cx = cos * cxp - sin * cyp + (x1 + x2) / 2;
  const cy = sin * cxp + cos * cyp + (y1 + y2) / 2;
  const angle = (ux, uy, vx, vy) => Math.atan2(ux * vy - uy * vx, ux * vx + uy * vy);
  const [ux, uy] = [(x1p - cxp) / rx, (y1p - cyp) / ry];
  const t1 = angle(1, 0, ux, uy);
  let dt = angle(ux, uy, (-x1p - cxp) / rx, (-y1p - cyp) / ry);
  if (!seg.sweep && dt > 0) dt -= 2 * Math.PI;
  if (seg.sweep && dt < 0) dt += 2 * Math.PI;
  return Array.from({ length: steps }, (_, k) => {
    const t = t1 + (dt * (k + 1)) / steps;
    return [
      cos * rx * Math.cos(t) - sin * ry * Math.sin(t) + cx,
      sin * rx * Math.cos(t) + cos * ry * Math.sin(t) + cy,
    ];
  });
}

/** A subpath as a closed polygon, curves and arcs sampled. */
export function flatten(sub) {
  const points = [sub.start];
  for (const seg of sub.segs) {
    const from = points[points.length - 1];
    if (seg.type === 'L') points.push(seg.to);
    else if (seg.type === 'A') points.push(...arcPoints(from, seg));
    else {
      for (let k = 1; k <= 16; k++) {
        const t = k / 16;
        const u = 1 - t;
        const at = (i) =>
          u * u * u * from[i] +
          3 * u * u * t * seg.c1[i] +
          3 * u * t * t * seg.c2[i] +
          t * t * t * seg.to[i];
        points.push([at(0), at(1)]);
      }
    }
  }
  return points;
}

/** Signed area of a subpath; positive when it runs clockwise on screen (y down). */
export function area(sub) {
  const pts = flatten(sub);
  let sum = 0;
  for (let i = 0; i < pts.length; i++) {
    const [ax, ay] = pts[i];
    const [bx, by] = pts[(i + 1) % pts.length];
    sum += ax * by - bx * ay;
  }
  return sum / 2;
}

const same = (a, b) => Math.abs(a[0] - b[0]) < 1e-6 && Math.abs(a[1] - b[1]) < 1e-6;

/** The same subpath, run the other way round. */
export function reverse(sub) {
  const segs = same(sub.segs.at(-1)?.to ?? sub.start, sub.start)
    ? sub.segs
    : [...sub.segs, { type: 'L', to: sub.start }];
  const points = [sub.start, ...segs.map((s) => s.to)];
  const reversed = segs
    .map((seg, i) => {
      const to = points[i];
      if (seg.type === 'L') return { type: 'L', to };
      if (seg.type === 'C') return { type: 'C', c1: seg.c2, c2: seg.c1, to };
      return { ...seg, sweep: !seg.sweep, to };
    })
    .reverse();
  return { start: sub.start, segs: reversed };
}

/** A subpath as compact absolute path data, closed. */
export function serialize(sub) {
  let out = `M${pt(...sub.start)}`;
  let [x, y] = sub.start;
  sub.segs.forEach((seg, i) => {
    const last = i === sub.segs.length - 1;
    if (seg.type === 'L') {
      if (last && same(seg.to, sub.start)) return;
      if (fmt(seg.to[1]) === fmt(y)) out += `H${fmt(seg.to[0])}`;
      else if (fmt(seg.to[0]) === fmt(x)) out += `V${fmt(seg.to[1])}`;
      else out += `L${pt(...seg.to)}`;
    } else if (seg.type === 'C') {
      out += `C${pt(...seg.c1)} ${pt(...seg.c2)} ${pt(...seg.to)}`;
    } else {
      out += `A${fmt(seg.rx)} ${fmt(seg.ry)} ${fmt(seg.rot)} ${+seg.large} ${+seg.sweep} ${pt(...seg.to)}`;
    }
    [x, y] = seg.to;
  });
  return `${out}Z`;
}

const parts = (shapes) =>
  [shapes].flat(Infinity).map((s) => (typeof s === 'string' ? { d: s, hole: false } : s));

/** The shapes as holes: what they cover shows through. */
export const cut = (...shapes) => parts(shapes).map(({ d, hole }) => ({ d, hole: !hole }));

/** An icon's shapes as one path: solids clockwise, holes counter-clockwise. */
export function compile(shapes) {
  return parts(shapes)
    .flatMap(({ d, hole }) =>
      parse(d).map((sub) => serialize(area(sub) > 0 === !hole ? sub : reverse(sub)))
    )
    .join('');
}

// ---------------------------------------------------------------------------- shapes

/** A closed polygon through the points. */
export const poly = (...points) => `M${points.map(([x, y]) => pt(x, y)).join('L')}Z`;

/** A rectangle, its corners rounded by r. */
export function rect(x, y, w, h, r = 0) {
  if (!r) return poly([x, y], [x + w, y], [x + w, y + h], [x, y + h]);
  const a = `A${fmt(r)} ${fmt(r)} 0 0 1`;
  return (
    `M${pt(x + r, y)}H${fmt(x + w - r)}${a} ${pt(x + w, y + r)}V${fmt(y + h - r)}` +
    `${a} ${pt(x + w - r, y + h)}H${fmt(x + r)}${a} ${pt(x, y + h - r)}V${fmt(y + r)}${a} ${pt(x + r, y)}Z`
  );
}

export function circle(cx, cy, r) {
  const a = `A${fmt(r)} ${fmt(r)} 0 1 1`;
  return `M${pt(cx - r, cy)}${a} ${pt(cx + r, cy)}${a} ${pt(cx - r, cy)}Z`;
}

/** A circle drawn as a stroke of width w along radius r. */
export const ring = (cx, cy, r, w) => [circle(cx, cy, r + w / 2), cut(circle(cx, cy, r - w / 2))];

/** A rectangle drawn as a stroke of width sw along its edges. */
export const frame = (x, y, w, h, sw) => [
  rect(x - sw / 2, y - sw / 2, w + sw, h + sw),
  cut(rect(x + sw / 2, y + sw / 2, w - sw, h - sw)),
];

/** A plus sign of the given size and bar width. */
export function cross(cx, cy, size, w) {
  const [a, b] = [size / 2, w / 2];
  return poly(
    [cx - b, cy - a],
    [cx + b, cy - a],
    [cx + b, cy - b],
    [cx + a, cy - b],
    [cx + a, cy + b],
    [cx + b, cy + b],
    [cx + b, cy + a],
    [cx - b, cy + a],
    [cx - b, cy + b],
    [cx - a, cy + b],
    [cx - a, cy - b],
    [cx - b, cy - b]
  );
}

/** A stroke of width w from one point to another; square ends, or round ones. */
export function line(x1, y1, x2, y2, w, { round = false } = {}) {
  const len = Math.hypot(x2 - x1, y2 - y1);
  const [nx, ny] = [(-(y2 - y1) / len) * (w / 2), ((x2 - x1) / len) * (w / 2)];
  if (!round)
    return poly([x1 + nx, y1 + ny], [x2 + nx, y2 + ny], [x2 - nx, y2 - ny], [x1 - nx, y1 - ny]);
  const a = `A${fmt(w / 2)} ${fmt(w / 2)} 0 0 0`;
  return (
    `M${pt(x1 + nx, y1 + ny)}L${pt(x2 + nx, y2 + ny)}${a} ${pt(x2 - nx, y2 - ny)}` +
    `L${pt(x1 - nx, y1 - ny)}${a} ${pt(x1 + nx, y1 + ny)}Z`
  );
}

/** A stroke of width w through the points: square ends, mitred corners (bevelled when sharp). */
export function polyline(points, w, miterLimit = 4) {
  const h = w / 2;
  const normal = (a, b, sign) => {
    const len = Math.hypot(b[0] - a[0], b[1] - a[1]);
    return [(-(b[1] - a[1]) / len) * h * sign, ((b[0] - a[0]) / len) * h * sign];
  };
  const offset = (p, n) => [p[0] + n[0], p[1] + n[1]];
  const side = (sign) =>
    points.flatMap((cur, i) => {
      const [prev, next] = [points[i - 1], points[i + 1]];
      if (!prev) return [offset(cur, normal(cur, next, sign))];
      if (!next) return [offset(cur, normal(prev, cur, sign))];
      const [n1, n2] = [normal(prev, cur, sign), normal(cur, next, sign)];
      const [a1, a2] = [offset(prev, n1), offset(cur, n2)];
      const d1 = [cur[0] - prev[0], cur[1] - prev[1]];
      const d2 = [next[0] - cur[0], next[1] - cur[1]];
      const crossZ = d1[0] * d2[1] - d1[1] * d2[0];
      if (Math.abs(crossZ) < 1e-9) return [a2];
      const t = ((a2[0] - a1[0]) * d2[1] - (a2[1] - a1[1]) * d2[0]) / crossZ;
      const miter = [a1[0] + d1[0] * t, a1[1] + d1[1] * t];
      const outer = sign * crossZ < 0;
      const tooLong = Math.hypot(miter[0] - cur[0], miter[1] - cur[1]) > miterLimit * h;
      return outer && tooLong ? [offset(cur, n1), a2] : [miter];
    });
  return poly(...side(1), ...side(-1).reverse());
}

/** A stroke of width w along a circle of radius r, from angle a0 to a1 (degrees, clockwise from east). */
export function arcBand(cx, cy, r, a0, a1, w) {
  const at = (rad, deg) =>
    pt(cx + rad * Math.cos((deg * Math.PI) / 180), cy + rad * Math.sin((deg * Math.PI) / 180));
  const [ro, ri, large] = [r + w / 2, r - w / 2, a1 - a0 > 180 ? 1 : 0];
  return (
    `M${at(ro, a0)}A${fmt(ro)} ${fmt(ro)} 0 ${large} 1 ${at(ro, a1)}` +
    `L${at(ri, a1)}A${fmt(ri)} ${fmt(ri)} 0 ${large} 0 ${at(ri, a0)}Z`
  );
}

/** The part of a disc between two horizontal lines, y0 above y1. */
export function discSlice(cx, cy, r, y0, y1) {
  const half = (y) => Math.sqrt(Math.max(0, r * r - (y - cy) ** 2));
  const a = `A${fmt(r)} ${fmt(r)} 0 0 1`;
  return (
    `M${pt(cx - half(y0), y0)}L${pt(cx + half(y0), y0)}${a} ${pt(cx + half(y1), y1)}` +
    `L${pt(cx - half(y1), y1)}${a} ${pt(cx - half(y0), y0)}Z`
  );
}

/** The same path data, mirrored left to right across a box `size` wide. */
export function mirror(d, size = 24) {
  const flip = ([x, y]) => [size - x, y];
  return parse(d)
    .map((sub) =>
      serialize({
        start: flip(sub.start),
        segs: sub.segs.map((seg) =>
          seg.type === 'L'
            ? { type: 'L', to: flip(seg.to) }
            : seg.type === 'C'
              ? { type: 'C', c1: flip(seg.c1), c2: flip(seg.c2), to: flip(seg.to) }
              : { ...seg, rot: -seg.rot, sweep: !seg.sweep, to: flip(seg.to) }
        ),
      })
    )
    .join('');
}

// ---------------------------------------------------------------------------- checks

/** The winding number of polygons at a point; the point is filled where it isn't 0. */
function winding(polygons, x, y) {
  let w = 0;
  for (const pts of polygons) {
    for (let i = 0; i < pts.length; i++) {
      const [ax, ay] = pts[i];
      const [bx, by] = pts[(i + 1) % pts.length];
      const side = (bx - ax) * (y - ay) - (x - ax) * (by - ay);
      if (ay <= y) {
        if (by > y && side > 0) w++;
      } else if (by <= y && side < 0) w--;
    }
  }
  return w;
}

const polygons = (d) => parse(d).map(flatten);

/** The winding number of path data at a point; the point is filled where it isn't 0. */
export const windingAt = (d, x, y) => winding(polygons(d), x, y);

/**
 * The points of a grid over the 24 box where compile(shapes), filled nonzero, differs
 * from painting the shapes in order with holes in white. The grid is offset so its
 * points don't sit on the half-unit lines most edges are drawn on.
 */
export function mismatches(shapes, step = 0.25) {
  const painted = parts(shapes).map(({ d, hole }) => ({ polys: polygons(d), hole }));
  const compiled = polygons(compile(shapes));
  const out = [];
  for (let y = 0.137; y < 24; y += step) {
    for (let x = 0.113; x < 24; x += step) {
      let filled = false;
      for (const { polys, hole } of painted) if (winding(polys, x, y) !== 0) filled = !hole;
      if (filled !== (winding(compiled, x, y) !== 0)) out.push([fmt(x), fmt(y)]);
    }
  }
  return out;
}
