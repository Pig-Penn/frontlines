// Map geometry: centres, shared borders (for the front line) and the fallback
// layouts used when a map has no polygons or no centres.

function validPolygon(p) {
  return Array.isArray(p) && p.length >= 3 &&
    p.every((pt) => Array.isArray(pt) && isFinite(pt[0]) && isFinite(pt[1]));
}

function validPoint(c) {
  return Array.isArray(c) && c.length >= 2 && isFinite(c[0]) && isFinite(c[1]);
}

export function polygonCentroid(poly) {
  let a = 0, cx = 0, cy = 0;
  for (let i = 0; i < poly.length; i++) {
    const [x1, y1] = poly[i];
    const [x2, y2] = poly[(i + 1) % poly.length];
    const f = x1 * y2 - x2 * y1;
    a += f; cx += (x1 + x2) * f; cy += (y1 + y2) * f;
  }
  if (Math.abs(a) < 1e-9) {
    const n = poly.length;
    return [poly.reduce((t, p) => t + p[0], 0) / n, poly.reduce((t, p) => t + p[1], 0) / n];
  }
  return [cx / (3 * a), cy / (3 * a)];
}

export function polygonBBox(poly) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const [x, y] of poly) {
    if (x < x0) x0 = x; if (x > x1) x1 = x;
    if (y < y0) y0 = y; if (y > y1) y1 = y;
  }
  return { x0, y0, x1, y1, w: x1 - x0, h: y1 - y0 };
}

/** Segments where two polygons share (collinear, overlapping) boundary. */
export function sharedSegments(polyA, polyB, tol) {
  const out = [];
  for (let i = 0; i < polyA.length; i++) {
    const p1 = polyA[i], p2 = polyA[(i + 1) % polyA.length];
    const dx = p2[0] - p1[0], dy = p2[1] - p1[1];
    const len2 = dx * dx + dy * dy;
    if (len2 < 1e-9) continue;
    const len = Math.sqrt(len2);
    for (let j = 0; j < polyB.length; j++) {
      const q1 = polyB[j], q2 = polyB[(j + 1) % polyB.length];
      const d1 = Math.abs((q1[0] - p1[0]) * dy - (q1[1] - p1[1]) * dx) / len;
      const d2 = Math.abs((q2[0] - p1[0]) * dy - (q2[1] - p1[1]) * dx) / len;
      if (d1 > tol || d2 > tol) continue;
      const t1 = ((q1[0] - p1[0]) * dx + (q1[1] - p1[1]) * dy) / len2;
      const t2 = ((q2[0] - p1[0]) * dx + (q2[1] - p1[1]) * dy) / len2;
      const lo = Math.max(0, Math.min(t1, t2));
      const hi = Math.min(1, Math.max(t1, t2));
      if ((hi - lo) * len < tol) continue;
      out.push([p1[0] + dx * lo, p1[1] + dy * lo, p1[0] + dx * hi, p1[1] + dy * hi]);
    }
  }
  return out;
}

/** Deterministic layered layout: BFS depth from the first capital is x, id order is y. */
function computeLayout(regions, nations, width, height) {
  const ids = regions.map((r) => r.id).sort();
  const byId = new Map(regions.map((r) => [r.id, r]));
  const start = (nations[0] && byId.has(nations[0].capital)) ? nations[0].capital : ids[0];
  const depth = new Map([[start, 0]]);
  const queue = [start];
  while (queue.length) {
    const id = queue.shift();
    for (const nb of [...((byId.get(id) || {}).neighbors || [])].sort()) {
      if (byId.has(nb) && !depth.has(nb)) { depth.set(nb, depth.get(id) + 1); queue.push(nb); }
    }
  }
  let maxD = Math.max(0, ...depth.values());
  for (const id of ids) if (!depth.has(id)) depth.set(id, ++maxD); // disconnected leftovers
  const layers = [];
  for (const id of ids) (layers[depth.get(id)] = layers[depth.get(id)] || []).push(id);
  const pos = {};
  const cols = layers.length;
  layers.forEach((layer, c) => {
    if (!layer) return;
    layer.forEach((id, i) => {
      pos[id] = [
        width * (0.08 + 0.84 * (cols > 1 ? c / (cols - 1) : 0.5)),
        height * (0.1 + 0.8 * ((i + 0.5) / layer.length)),
      ];
    });
  });
  return pos;
}

/**
 * Everything the renderer needs about the static map.
 *   mode: 'polygon' (every region has a polygon) or 'graph' (circles + neighbor lines)
 */
export function buildGeometry(map) {
  const regions = Array.isArray(map.regions) ? map.regions : [];
  const width = Number(map.width) > 0 ? Number(map.width) : 1000;
  const height = Number(map.height) > 0 ? Number(map.height) : 700;
  const mode = regions.length > 0 && regions.every((r) => validPolygon(r.polygon)) ? 'polygon' : 'graph';

  const centers = {};
  const polygons = {};
  let needLayout = false;
  for (const r of regions) {
    if (mode === 'polygon') {
      polygons[r.id] = r.polygon;
      centers[r.id] = validPoint(r.center) ? [r.center[0], r.center[1]] : polygonCentroid(r.polygon);
    } else if (validPoint(r.center)) {
      centers[r.id] = [r.center[0], r.center[1]];
    } else if (validPolygon(r.polygon)) {
      centers[r.id] = polygonCentroid(r.polygon);
    } else {
      needLayout = true;
    }
  }
  if (needLayout) {
    const layout = computeLayout(regions, map.nations || [], width, height);
    for (const r of regions) if (!centers[r.id]) centers[r.id] = layout[r.id];
  }

  // Shared borders between neighbouring regions (polygon mode) or the straight
  // link between their centres (graph mode); both as [x1,y1,x2,y2] segments.
  const tol = Math.max(0.6, 0.0008 * Math.max(width, height));
  const edges = new Map();
  const byId = new Map(regions.map((r) => [r.id, r]));
  for (const r of regions) {
    for (const nb of r.neighbors || []) {
      if (!byId.has(nb) || r.id >= nb) continue;
      let segs = [];
      if (mode === 'polygon') segs = sharedSegments(polygons[r.id], polygons[nb], tol);
      if (!segs.length && centers[r.id] && centers[nb]) {
        const [ax, ay] = centers[r.id], [bx, by] = centers[nb];
        if (mode === 'graph') {
          segs = [[ax, ay, bx, by]]; // link the centres
        } else {
          // Hand-drawn borders that do not coincide: a short bar across the
          // midpoint between the centres, perpendicular to the line joining them.
          const dx = bx - ax, dy = by - ay, d = Math.hypot(dx, dy) || 1;
          const half = Math.min(30 * Math.sqrt((width * height) / 700000), d * 0.3);
          const mx = (ax + bx) / 2, my = (ay + by) / 2, nx = -dy / d, ny = dx / d;
          segs = [[mx - nx * half, my - ny * half, mx + nx * half, my + ny * half]];
        }
      }
      edges.set(`${r.id}|${nb}`, { a: r.id, b: nb, segs });
    }
  }
  const s = Math.sqrt((width * height) / 700000);
  return { mode, width, height, centers, polygons, edges, scale: s > 0 ? s : 1 };
}

/** SVG path data for every border between differently-owned regions. */
export function frontPath(geom, owners) {
  const parts = [];
  for (const e of geom.edges.values()) {
    if (owners[e.a] && owners[e.b] && owners[e.a] !== owners[e.b]) {
      for (const [x1, y1, x2, y2] of e.segs) {
        parts.push(`M${x1.toFixed(1)} ${y1.toFixed(1)}L${x2.toFixed(1)} ${y2.toFixed(1)}`);
      }
    }
  }
  return parts.join('');
}

/**
 * Outer edges of the land (polygon mode only): the parts of every region's
 * boundary that no other region shares. Returned as [x1,y1,x2,y2] segments.
 */
export function coastSegments(geom) {
  if (geom.mode !== 'polygon') return [];
  const tol = Math.max(0.6, 0.0008 * Math.max(geom.width, geom.height));
  const ids = Object.keys(geom.polygons).sort();
  const boxes = new Map(ids.map((id) => [id, polygonBBox(geom.polygons[id])]));
  const near = (a, b) => a.x0 <= b.x1 + tol && b.x0 <= a.x1 + tol && a.y0 <= b.y1 + tol && b.y0 <= a.y1 + tol;
  const out = [];
  for (const id of ids) {
    const A = geom.polygons[id];
    const others = ids.filter((o) => o !== id && near(boxes.get(id), boxes.get(o)));
    for (let i = 0; i < A.length; i++) {
      const p1 = A[i], p2 = A[(i + 1) % A.length];
      const dx = p2[0] - p1[0], dy = p2[1] - p1[1];
      const len2 = dx * dx + dy * dy;
      if (len2 < 1e-9) continue;
      const len = Math.sqrt(len2);
      const cover = [];
      for (const o of others) {
        const B = geom.polygons[o];
        for (let j = 0; j < B.length; j++) {
          const q1 = B[j], q2 = B[(j + 1) % B.length];
          const d1 = Math.abs((q1[0] - p1[0]) * dy - (q1[1] - p1[1]) * dx) / len;
          const d2 = Math.abs((q2[0] - p1[0]) * dy - (q2[1] - p1[1]) * dx) / len;
          if (d1 > tol || d2 > tol) continue;
          const t1 = ((q1[0] - p1[0]) * dx + (q1[1] - p1[1]) * dy) / len2;
          const t2 = ((q2[0] - p1[0]) * dx + (q2[1] - p1[1]) * dy) / len2;
          const lo = Math.max(0, Math.min(t1, t2)), hi = Math.min(1, Math.max(t1, t2));
          if (hi > lo) cover.push([lo, hi]);
        }
      }
      cover.sort((a, b) => a[0] - b[0]);
      let t = 0;
      const emit = (lo, hi) => {
        if ((hi - lo) * len > tol) out.push([p1[0] + dx * lo, p1[1] + dy * lo, p1[0] + dx * hi, p1[1] + dy * hi]);
      };
      for (const [lo, hi] of cover) {
        if (lo > t) emit(t, lo);
        if (hi > t) t = hi;
      }
      if (t < 1) emit(t, 1);
    }
  }
  return out;
}

/** Segments of one river border (a, b in any order); empty if the border is unknown. */
export function riverSegments(geom, a, b) {
  const e = geom.edges.get(a < b ? `${a}|${b}` : `${b}|${a}`);
  return e ? e.segs : [];
}

/**
 * Sea zones (naval step), polygon maps only: for each zone with polygons, its
 * centre, its cells, and the outline of its cells joined (the parts of a cell's
 * edge that no other cell of the same zone shares), as [x1,y1,x2,y2] segments.
 * A zone without polygons or without a usable centre is left out.
 */
export function zoneGeometry(map, geom) {
  const out = new Map();
  if (geom.mode !== 'polygon' || !Array.isArray(map.sea_zones)) return out;
  const tol = Math.max(0.6, 0.0008 * Math.max(geom.width, geom.height));
  for (const z of map.sea_zones) {
    if (!z || typeof z.id !== 'string') continue;
    const cells = (Array.isArray(z.polygons) ? z.polygons : []).filter(validPolygon);
    if (!cells.length) continue;
    let center = validPoint(z.center) ? [z.center[0], z.center[1]] : null;
    if (!center) {
      let big = cells[0], ba = -1;
      for (const c of cells) { const b = polygonBBox(c); if (b.w * b.h > ba) { ba = b.w * b.h; big = c; } }
      center = polygonCentroid(big);
    }
    const boxes = cells.map(polygonBBox);
    const near = (a, b) => a.x0 <= b.x1 + tol && b.x0 <= a.x1 + tol && a.y0 <= b.y1 + tol && b.y0 <= a.y1 + tol;
    const segs = [];
    cells.forEach((A, ci) => {
      const others = cells.filter((_, oi) => oi !== ci && near(boxes[ci], boxes[oi]));
      for (let i = 0; i < A.length; i++) {
        const p1 = A[i], p2 = A[(i + 1) % A.length];
        const dx = p2[0] - p1[0], dy = p2[1] - p1[1];
        const len2 = dx * dx + dy * dy;
        if (len2 < 1e-9) continue;
        const len = Math.sqrt(len2);
        const cover = [];
        for (const B of others) {
          for (let j = 0; j < B.length; j++) {
            const q1 = B[j], q2 = B[(j + 1) % B.length];
            const d1 = Math.abs((q1[0] - p1[0]) * dy - (q1[1] - p1[1]) * dx) / len;
            const d2 = Math.abs((q2[0] - p1[0]) * dy - (q2[1] - p1[1]) * dx) / len;
            if (d1 > tol || d2 > tol) continue;
            const t1 = ((q1[0] - p1[0]) * dx + (q1[1] - p1[1]) * dy) / len2;
            const t2 = ((q2[0] - p1[0]) * dx + (q2[1] - p1[1]) * dy) / len2;
            const lo = Math.max(0, Math.min(t1, t2)), hi = Math.min(1, Math.max(t1, t2));
            if (hi > lo) cover.push([lo, hi]);
          }
        }
        cover.sort((a, b) => a[0] - b[0]);
        let t = 0;
        const emit = (lo, hi) => {
          if ((hi - lo) * len > tol) segs.push([p1[0] + dx * lo, p1[1] + dy * lo, p1[0] + dx * hi, p1[1] + dy * hi]);
        };
        for (const [lo, hi] of cover) { if (lo > t) emit(t, lo); if (hi > t) t = hi; }
        if (t < 1) emit(t, 1);
      }
    });
    out.set(z.id, { id: z.id, center, cells, outline: segs, bbox: cells.map(polygonBBox).reduce((a, b) => ({ x0: Math.min(a.x0, b.x0), y0: Math.min(a.y0, b.y0), x1: Math.max(a.x1, b.x1), y1: Math.max(a.y1, b.y1) })) });
  }
  return out;
}
