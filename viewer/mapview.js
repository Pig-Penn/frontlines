// SVG map renderer. Static layers (regions, labels, terrain texture) are built
// once; render(view) repaints ownership, the front line, unit stacks and the
// overlay of this turn's action. A second instance can be created with a
// different `view` (e.g. what one side believes) in the next phase.

import { s, clear, clamp, safeColor } from './util.js';
import { frontPath, polygonBBox, coastSegments, riverSegments, zoneGeometry } from './geometry.js';
import { generalColor, isOutOfSupply } from './model.js';
import { signPaths } from './signs.js';

// The theme's colours (themes.css), as far as they are given here and not in viewer.css.
const INK = 'var(--bg)', TEXT = 'var(--text)';

/** <defs> with one pattern per terrain. `k` scales the texture; `prefix` namespaces ids. */
export function terrainDefs(prefix, k = 1) {
  const pt = `scale(${k})`;
  const ink = { stroke: INK, fill: 'none', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' };
  return s('defs', null,
    s('pattern', { id: `${prefix}-plains`, width: 18, height: 18, patternUnits: 'userSpaceOnUse', patternTransform: pt },
      s('g', { fill: INK, opacity: 0.5 },
        s('circle', { cx: 4, cy: 5, r: 0.6 }), s('circle', { cx: 13, cy: 12, r: 0.6 }), s('circle', { cx: 9, cy: 16, r: 0.45 }))),
    s('pattern', { id: `${prefix}-forest`, width: 22, height: 22, patternUnits: 'userSpaceOnUse', patternTransform: pt },
      s('g', { ...ink, 'stroke-width': 0.9, opacity: 0.6 },
        s('circle', { cx: 6, cy: 7, r: 3.2 }), s('path', { d: 'M6 10.2v3.4' }),
        s('circle', { cx: 17, cy: 17, r: 3.2 }), s('path', { d: 'M17 20.2v2' }))),
    s('pattern', { id: `${prefix}-hills`, width: 24, height: 20, patternUnits: 'userSpaceOnUse', patternTransform: pt },
      s('g', { ...ink, 'stroke-width': 0.95, opacity: 0.6 },
        s('path', { d: 'M2 9Q7 2 12 9' }), s('path', { d: 'M5 8.2v2.6M9 8.2v2.6' }),
        s('path', { d: 'M14 19Q19 12 24 19' }), s('path', { d: 'M17 18.2v2.6M21 18.2v2.6' }))),
    s('pattern', { id: `${prefix}-mountains`, width: 26, height: 24, patternUnits: 'userSpaceOnUse', patternTransform: pt },
      s('g', { ...ink, 'stroke-width': 1, opacity: 0.5 },
        s('path', { d: 'M2 14L8 4L14 14' }), s('path', { d: 'M8 4L14 14H8Z', fill: INK, 'fill-opacity': 0.45 }),
        s('path', { d: 'M14 23L20 13L26 23' }), s('path', { d: 'M20 13L26 23H20Z', fill: INK, 'fill-opacity': 0.45 }))),
    s('pattern', { id: `${prefix}-peaks`, width: 14, height: 14, patternUnits: 'userSpaceOnUse', patternTransform: pt },
      s('rect', { width: 14, height: 14, fill: 'var(--raised)' }),
      s('path', { d: 'M-1 15L15 -1M-1 8L8 -1M6 15L15 6', stroke: INK, 'stroke-width': 1.1, 'stroke-opacity': 0.7, fill: 'none' })),
    s('pattern', { id: `${prefix}-fog`, width: 9, height: 9, patternUnits: 'userSpaceOnUse', patternTransform: `rotate(45) scale(${k})` },
      s('rect', { width: 9, height: 9, fill: INK, 'fill-opacity': 0.5 }),
      s('path', { d: 'M0 4.5H9', stroke: TEXT, 'stroke-width': 1, 'stroke-opacity': 0.13 })),
    s('pattern', { id: `${prefix}-urban`, width: 8, height: 8, patternUnits: 'userSpaceOnUse', patternTransform: pt },
      s('rect', { x: 1, y: 1, width: 4.4, height: 4.4, fill: INK, opacity: 0.3 })));
}

// Units on the map stand together by kind: which sign each type wears.
const SIGN_OF = {
  infantry: 'rifles', motorized: 'rifles', machinegun: 'rifles', mechanized: 'car', cavalry: 'cavalry', tank: 'tank', medium_tank: 'tank', heavy_tank: 'tank',
  artillery: 'artillery', howitzer: 'artillery', sp_gun: 'artillery', antitank: 'gun', transport: 'craft', destroyer: 'ship', cruiser: 'ship', battleship: 'ship',
};
const HIGH = 24;         // a marker's height

/** The sign of a type; a design of a nation's own wears its base's (contract 19.11). */
function signOf(model, type, ship = false) {
  const def = ship ? null : model.unitDef(type);
  return SIGN_OF[def && def.design ? def.base : type] || (ship ? 'ship' : 'rifles');
}

/** The signs of a group of units or ships, the strongest first and three at most. */
function signsOf(model, units, ship = false) {
  const sums = new Map();
  for (const u of units) { const k = signOf(model, u.type, ship); sums.set(k, (sums.get(k) || 0) + (Number(u.strength) || 0)); }
  return [...sums].sort((p, q) => q[1] - p[1] || (p[0] < q[0] ? -1 : 1)).slice(0, 3).map(([k]) => k);
}

/** A marker: signs and a number on a side's colour, from its top left corner. Its width is `markerWidth`. */
function marker({ signs, text, color, ring = null, cls = '' }, k) {
  const w = markerWidth({ signs, text });
  return s('g', { class: `marker ${cls}`, transform: `scale(${k})`, style: { '--nc': color } },
    s('rect', { class: 'mk-plate', width: w, height: HIGH, rx: 4 }), ring ? s('rect', { class: 'general-ring', x: -1, y: -1, width: w + 2, height: HIGH + 2, rx: 5, stroke: ring, 'stroke-width': 3 }) : null,
    signs.map((kind, i) => s('g', { transform: `translate(${5 + i * 24} 4.7) scale(0.92)` }, signPaths(kind))),
    s('text', { class: 'mk-n', x: w - 6, y: 17.4, 'font-size': 15.5, 'text-anchor': 'end' }, text));
}
const markerWidth = ({ signs, text }) => 11 + signs.length * 24 + text.length * 9;

function arrowGeometry(a, b, bend, cutA, cutB) {
  const dx = b[0] - a[0], dy = b[1] - a[1];
  const len = Math.hypot(dx, dy) || 1;
  const ux = dx / len, uy = dy / len;
  const ca = Math.min(cutA, len * 0.3), cb = Math.min(cutB, len * 0.3);
  const p0 = [a[0] + ux * ca, a[1] + uy * ca];
  const p2 = [b[0] - ux * cb, b[1] - uy * cb];
  const nx = -uy, ny = ux;
  const c = [(p0[0] + p2[0]) / 2 + nx * bend, (p0[1] + p2[1]) / 2 + ny * bend];
  const mid = [0.25 * p0[0] + 0.5 * c[0] + 0.25 * p2[0], 0.25 * p0[1] + 0.5 * c[1] + 0.25 * p2[1]];
  const ang = Math.atan2(p2[1] - c[1], p2[0] - c[0]);
  return { p0, p2, c, mid, ang };
}

const fmt = (n) => (Math.round(n * 10) / 10).toString();

export class MapView {
  /**
   * @param host     element that will contain the svg
   * @param model    RunModel
   * @param geom     result of buildGeometry(map)
   * @param handlers {onHover(rid|null), onSelect(rid|null), onBattle(seq), onViewChange(viewBox)}
   * @param opts     {prefix}: id prefix for the svg patterns, unique per instance
   */
  constructor(host, model, geom, handlers = {}, opts = {}) {
    this.pid = opts.prefix || 't';
    this.host = host;
    this.model = model;
    this.geom = geom;
    this.handlers = handlers;
    this.k = geom.scale;
    this.regionEls = new Map();
    this.labelEls = new Map();
    this.selected = null;
    this.hover = null;
    this._build();
    this._bindInteraction();
  }

  // ---- static construction ------------------------------------------------
  _build() {
    const { width: W, height: H } = this.geom;
    const k = this.k;
    const m = 26 * k;
    this.base = { x: -m, y: -m, w: W + 2 * m, h: H + 2 * m };
    this.view = { ...this.base };
    this.svg = s('svg', { class: 'map', xmlns: 'http://www.w3.org/2000/svg', role: 'img', 'aria-label': 'Map of the war' });
    this._applyViewBox();

    this.svg.appendChild(terrainDefs(this.pid, 0.9 * k));
    this.svg.appendChild(this._cutDefs());
    this.svg.appendChild(s('rect', { class: 'sea', x: this.base.x - 5000, y: this.base.y - 5000, width: this.base.w + 10000, height: this.base.h + 10000 }));
    const geo = this._geography();
    if (geo.sea) this.svg.classList.add('has-sea');
    else this.svg.appendChild(s('rect', { class: 'land', x: 0, y: 0, width: W, height: H }));
    // Sea zones (naval step): built when the map has them, shown only for turns whose state has ships.
    this.zoneGeo = zoneGeometry(this.model.map, this.geom);
    this.gZones = s('g', { class: 'zones' });
    this.gZones.style.display = 'none';
    this.svg.appendChild(this.gZones);
    this.gShore = s('g', { class: 'shore' });
    this.svg.appendChild(this.gShore);

    this.gRegions = s('g', { class: 'regions' });
    this.gFeatures = s('g', { class: 'features' });
    this.gCoast = s('g', { class: 'coast' });
    this.gFog = s('g', { class: 'fog' });
    this.gRivers = s('g', { class: 'rivers' });
    this.gLinks = s('g', { class: 'links' });
    this.gFront = s('g', { class: 'front' });
    this.gHl = s('g', { class: 'hl' });
    this.gLabels = s('g', { class: 'labels' });
    this.gBuildings = s('g', { class: 'buildings' });
    this.gArrows = s('g', { class: 'arrows' });
    this.gTrays = s('g', { class: 'trays' });
    this.gZoneNames = s('g', { class: 'zone-names' });
    this.gFleets = s('g', { class: 'fleets' });
    this.gMarks = s('g', { class: 'marks' });
    this.svg.append(this.gRegions, this.gFeatures, this.gCoast, this.gFog, this.gLinks, this.gRivers, this.gFront, this.gHl, this.gLabels, this.gZoneNames, this.gBuildings, this.gArrows, this.gTrays, this.gFleets, this.gMarks);

    const graph = this.geom.mode === 'graph';
    const R = 40 * k;
    for (const r of this.model.map.regions || []) {
      const c = this.geom.centers[r.id];
      if (!c) continue;
      let tint, terr = null;
      if (graph) {
        tint = s('circle', { class: 'tint', cx: c[0], cy: c[1], r: R });
        terr = s('circle', { class: 'terr', cx: c[0], cy: c[1], r: R, fill: `url(#${this.pid}-${r.terrain})` });
      } else {
        const pts = this.geom.polygons[r.id].map((p) => `${p[0]},${p[1]}`).join(' ');
        tint = s('polygon', { class: 'tint', points: pts });
        terr = s('polygon', { class: 'terr', points: pts, fill: `url(#${this.pid}-${r.terrain})` });
      }
      const cut = graph
        ? s('circle', { class: 'cut', cx: c[0], cy: c[1], r: R })
        : s('polygon', { class: 'cut', points: this.geom.polygons[r.id].map((p) => `${p[0]},${p[1]}`).join(' ') });
      const g = s('g', { class: 'region', 'data-region': r.id }, tint, terr, cut);
      this.gRegions.appendChild(g);
      this.regionEls.set(r.id, { g, tint, cut });
    }
    if (graph) {
      for (const e of this.geom.edges.values()) {
        for (const [x1, y1, x2, y2] of e.segs) this.gLinks.appendChild(s('line', { class: 'link', x1, y1, x2, y2 }));
      }
    }
    this._buildGeography(geo);
    this._buildLabels();
    this._buildZones();
  }

  /** Static parts of the sea zones: cells (tinted by sea control later), their outline, and the name. */
  _buildZones() {
    const k = this.k;
    this.zoneEls = new Map();
    for (const [id, z] of this.zoneGeo) {
      const cells = s('g', { class: 'zone-cells' });
      for (const c of z.cells) cells.appendChild(s('polygon', { points: c.map((p) => `${p[0]},${p[1]}`).join(' ') }));
      const d = z.outline.map(([x1, y1, x2, y2]) => `M${fmt(x1)} ${fmt(y1)}L${fmt(x2)} ${fmt(y2)}`).join('');
      const line = s('path', { class: 'zone-line', d, 'stroke-width': 1.6 * k, 'stroke-dasharray': `${7 * k} ${5 * k}` });
      const g = s('g', { class: 'zone', 'data-region': id }, cells, line);
      this.gZones.appendChild(g);
      const name = String(this.model.zoneName(id));
      const text = s('text', { class: 'zname', x: z.center[0], y: z.center[1], 'font-size': 13 * k, 'text-anchor': 'middle' }, name);
      this.gZoneNames.appendChild(text);
      this.zoneEls.set(id, { g, cells, line, text });
    }
  }

  /** The optional geography fields of the map; bad entries are skipped. */
  _geography() {
    const map = this.model.map || {};
    const poly = this.geom.mode === 'polygon';
    const pts = (p) => Array.isArray(p) && p.length >= 3 && p.every((q) => Array.isArray(q) && Number.isFinite(q[0]) && Number.isFinite(q[1]));
    const features = (Array.isArray(map.features) ? map.features : [])
      .filter((f) => f && (f.kind === 'peaks' || f.kind === 'lake') && pts(f.polygon));
    const known = new Set((map.regions || []).map((r) => r.id));
    const rivers = (Array.isArray(map.rivers) ? map.rivers : []).filter((r) => r && Array.isArray(r.borders))
      .map((r) => ({ name: String(r.name || 'River'), borders: r.borders.filter((b) => Array.isArray(b) && known.has(b[0]) && known.has(b[1])) }))
      .filter((r) => r.borders.length);
    // In the fallback (graph) layout there is no land outline to put a sea around, and features are ignored.
    return { sea: map.sea === true && poly, features: poly ? features : [], rivers };
  }

  _buildGeography(geo) {
    const k = this.k;
    if (geo.sea) {
      // Shallows: a pale halo under the regions; only its outer half shows.
      for (const r of this.model.map.regions || []) {
        const poly = this.geom.polygons[r.id];
        if (!poly) continue;
        this.gShore.appendChild(s('polygon', { class: 'shore-halo', points: poly.map((p) => `${p[0]},${p[1]}`).join(' '), 'stroke-width': 16 * k }));
      }
      const segs = coastSegments(this.geom);
      if (segs.length) {
        const d = segs.map(([x1, y1, x2, y2]) => `M${fmt(x1)} ${fmt(y1)}L${fmt(x2)} ${fmt(y2)}`).join('');
        this.gCoast.appendChild(s('path', { class: 'coast-line', d, 'stroke-width': 2.8 * k }));
      }
    }
    for (const f of geo.features) {
      const pts = f.polygon.map((p) => `${p[0]},${p[1]}`).join(' ');
      const g = s('g', { class: `feature ${f.kind}` });
      if (f.kind === 'lake') {
        g.appendChild(s('polygon', { class: 'lake-shore', points: pts, 'stroke-width': 7 * k }));
        g.appendChild(s('polygon', { class: 'lake', points: pts, 'stroke-width': 1.6 * k }));
      } else {
        g.appendChild(s('polygon', { class: 'peaks', points: pts, fill: `url(#${this.pid}-peaks)`, 'stroke-width': 1.8 * k }));
      }
      if (f.name) g.appendChild(s('title', null, String(f.name)));
      this.gFeatures.appendChild(g);
    }
    for (const rv of geo.rivers) {
      const d = rv.borders.flatMap(([a, b]) => riverSegments(this.geom, a, b))
        .map(([x1, y1, x2, y2]) => `M${fmt(x1)} ${fmt(y1)}L${fmt(x2)} ${fmt(y2)}`).join('');
      if (!d) continue;
      this.gRivers.appendChild(s('g', { class: 'river' },
        s('path', { class: 'river-case', d, 'stroke-width': 10 * k }),
        s('path', { class: 'river-core', d, 'stroke-width': 5.5 * k }),
        s('title', null, rv.name)));
    }
  }

  _buildLabels() {
    const k = this.k;
    const fs = 14.5 * k;
    this.fs = fs;
    for (const r of this.model.map.regions || []) {
      const c = this.geom.centers[r.id];
      if (!c) continue;
      const name = String(r.name || r.id);
      const text = s('text', { class: 'rname', x: c[0], y: c[1], 'font-size': fs, 'text-anchor': 'middle' }, name);
      const marker = s('g', { class: 'rmark' });
      this.gLabels.appendChild(marker);
      this.gLabels.appendChild(text);
      this.labelEls.set(r.id, { text, marker, name, capital: this.model.isCapital(r.id), city: !!r.city });
    }
    this._measured = false; // measured lazily once the svg is attached
  }

  _measureLabels() {
    if (this._measured || !this.svg.isConnected || !this.svg.getClientRects().length) return;
    this._measured = true;
    for (const [rid, l] of this.labelEls) {
      let w;
      try { w = l.text.getComputedTextLength(); } catch (e) { w = 0; }
      if (!w) w = l.name.length * this.fs * 0.62;
      l.width = w;
      if (this.geom.mode === 'polygon') {
        // A name too long for a small region is written smaller, but not so small that it cannot be read.
        const bb = polygonBBox(this.geom.polygons[rid]), size = Math.max(0.8, Math.min(1, (bb.w * 0.9) / w));
        if (size < 1) l.text.setAttribute('font-size', this.fs * size);
        l.width = w * size;
        l.fits = l.width <= bb.w * 0.98;
      } else {
        l.fits = w <= 135 * this.k;
      }
    }
  }

  // ---- interaction ----------------------------------------------------------
  _applyViewBox() {
    const v = this.view;
    this.svg.setAttribute('viewBox', `${v.x} ${v.y} ${v.w} ${v.h}`);
    if (!this._silent && this.handlers.onViewChange) this.handlers.onViewChange({ ...v });
  }

  /** Adopt another map's viewBox (zoom/pan linking) without echoing it back. */
  setViewBox(v) {
    this.view = { ...v };
    this._silent = true;
    this._applyViewBox();
    this._silent = false;
  }

  /** Highlight a hovered region without firing the hover handler. */
  setHover(rid) {
    if (rid === this.hover) return;
    this.hover = rid;
    this._updateHighlight();
  }

  _toSvg(clientX, clientY) {
    const r = this.svg.getBoundingClientRect();
    const v = this.view;
    const sc = Math.min(r.width / v.w, r.height / v.h); // preserveAspectRatio meet
    const offX = (r.width - v.w * sc) / 2, offY = (r.height - v.h * sc) / 2;
    return { x: v.x + (clientX - r.left - offX) / sc, y: v.y + (clientY - r.top - offY) / sc, sc };
  }

  _clampView() {
    const b = this.base, v = this.view;
    v.w = clamp(v.w, b.w / 8, b.w);
    v.h = v.w * (b.h / b.w);
    v.x = clamp(v.x, b.x, b.x + b.w - v.w);
    v.y = clamp(v.y, b.y, b.y + b.h - v.h);
  }

  zoomBy(factor, cx, cy) {
    const v = this.view;
    const px = cx ?? v.x + v.w / 2, py = cy ?? v.y + v.h / 2;
    const nw = clamp(v.w * factor, this.base.w / 8, this.base.w);
    const f = nw / v.w;
    v.x = px - (px - v.x) * f;
    v.y = py - (py - v.y) * f;
    v.w = nw;
    this._clampView();
    this._applyViewBox();
  }

  resetView() {
    this.view = { ...this.base };
    this._applyViewBox();
  }

  _bindInteraction() {
    const svg = this.svg;
    svg.addEventListener('wheel', (e) => {
      e.preventDefault();
      const p = this._toSvg(e.clientX, e.clientY);
      this.zoomBy(Math.exp(clamp(e.deltaY * (e.deltaMode ? 0.05 : 0.0016), -1, 1)), p.x, p.y);
    }, { passive: false });

    let drag = null;
    svg.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) return;
      drag = { x: e.clientX, y: e.clientY, vx: this.view.x, vy: this.view.y, moved: false, id: e.pointerId };
    });
    svg.addEventListener('pointermove', (e) => {
      if (!drag) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (!drag.moved && Math.hypot(dx, dy) > 5) {
        drag.moved = true;
        try { svg.setPointerCapture(drag.id); } catch (err) { /* ignore */ }
        svg.classList.add('dragging');
      }
      if (drag.moved) {
        const sc = this._toSvg(0, 0).sc;
        this.view.x = drag.vx - dx / sc;
        this.view.y = drag.vy - dy / sc;
        this._clampView();
        this._applyViewBox();
      }
    });
    const end = () => {
      if (drag && drag.moved) this._suppressClick = true;
      drag = null;
      svg.classList.remove('dragging');
    };
    svg.addEventListener('pointerup', end);
    svg.addEventListener('pointercancel', end);
    svg.addEventListener('dblclick', () => this.resetView());

    svg.addEventListener('click', (e) => {
      if (this._suppressClick) { this._suppressClick = false; return; }
      if (e.target.closest && e.target.closest('[data-battle]')) return;
      const g = e.target.closest && e.target.closest('[data-region]');
      if (this.handlers.onSelect) this.handlers.onSelect(g ? g.getAttribute('data-region') : null);
    });
    svg.addEventListener('mouseover', (e) => {
      const g = e.target.closest && e.target.closest('[data-region]');
      const rid = g ? g.getAttribute('data-region') : null;
      if (rid !== this.hover) { this.hover = rid; this._updateHighlight(); if (this.handlers.onHover) this.handlers.onHover(rid); }
    });
    svg.addEventListener('mouseleave', () => {
      if (this.hover !== null) { this.hover = null; this._updateHighlight(); if (this.handlers.onHover) this.handlers.onHover(null); }
    });
  }

  setSelected(rid) {
    this.selected = rid;
    this._updateHighlight();
  }

  _outline(rid, cls) {
    const z = this.zoneGeo.get(rid);
    if (z) {
      const d = z.outline.map(([x1, y1, x2, y2]) => `M${fmt(x1)} ${fmt(y1)}L${fmt(x2)} ${fmt(y2)}`).join('');
      return s('g', null,
        ...z.cells.map((c) => s('polygon', { class: 'hl-zone-fill', points: c.map((p) => `${p[0]},${p[1]}`).join(' ') })),
        s('path', { class: cls, d, fill: 'none' }));
    }
    const c = this.geom.centers[rid];
    if (!c) return null;
    if (this.geom.mode === 'graph') return s('circle', { class: cls, cx: c[0], cy: c[1], r: 40 * this.k });
    const pts = this.geom.polygons[rid].map((p) => `${p[0]},${p[1]}`).join(' ');
    return s('polygon', { class: cls, points: pts });
  }

  /** One hatch pattern per nation, drawn over regions cut off from their capital (stage C). */
  _cutDefs() {
    const k = this.k;
    const defs = s('defs', null);
    for (const nid of this.model.nationIds) {
      defs.appendChild(s('pattern', { id: `${this.pid}-cut-${nid}`, width: 9, height: 9, patternUnits: 'userSpaceOnUse', patternTransform: `rotate(45) scale(${k})` },
        s('path', { d: 'M0 4.5H9', stroke: INK, 'stroke-width': 4.4, 'stroke-opacity': 0.7 }),
        s('path', { d: 'M0 4.5H9', stroke: safeColor(this.model.nationColor(nid)), 'stroke-width': 2.6 })));
    }
    return defs;
  }

  _updateHighlight() {
    clear(this.gHl);
    for (const [rid, cls] of [[this.hover, 'hl-hover'], [this.selected, 'hl-sel']]) {
      if (rid) { const o = this._outline(rid, cls); if (o) this.gHl.appendChild(o); }
    }
  }

  // ---- dynamic rendering ----------------------------------------------------
  render(view) {
    this._measureLabels();
    const k = this.k;
    const { model, geom } = this;
    this.lastView = view;

    for (const [rid, el] of this.regionEls) {
      const owner = view.owners[rid];
      el.tint.style.setProperty('--nc', owner ? safeColor(model.nationColor(owner)) : '#777777');
      const isCut = !!(view.hasSupply && owner && view.cutOff.get(owner) && view.cutOff.get(owner).has(rid));
      if (isCut) el.cut.setAttribute('fill', `url(#${this.pid}-cut-${owner})`);
      el.cut.style.display = isCut ? 'inline' : 'none';
    }

    clear(this.gFront);
    const d = frontPath(geom, view.owners);
    if (d) {
      this.gFront.appendChild(s('path', { class: 'front-case', d, 'stroke-width': 8.5 * k }));
      this.gFront.appendChild(s('path', { class: 'front-core', d, 'stroke-width': 4 * k }));
    }

    this._renderFog(view);
    clear(this.gArrows); clear(this.gTrays); clear(this.gMarks); clear(this.gBuildings); clear(this.gFleets);
    this._renderZones(view);
    this._renderTrays(view);
    this._renderBuildings(view);
    this._renderDeposits(view);
    this._renderLabels(view);
    this._renderBombs(view);
    this._renderAction(view);
    this._renderSeaAction(view);
  }

  /** Zone cells tinted by sea control, names, and the fleet markers (only when the turn has ships). */
  _renderZones(view) {
    const on = !!view.hasShips && this.zoneGeo.size > 0;
    this.gZones.style.display = on ? '' : 'none';
    this.gZoneNames.style.display = on ? '' : 'none';
    this.fleetBox = new Map();
    if (!on) return;
    const k = this.k;
    for (const [id, el] of this.zoneEls) {
      const owner = view.seaControl && view.seaControl[id];
      const col = owner ? safeColor(this.model.nationColor(owner)) : null;
      for (const c of el.cells.childNodes) { c.setAttribute('fill', col || 'none'); c.setAttribute('stroke', col || 'none'); c.setAttribute('stroke-width', 0.8 * k); }
      el.cells.setAttribute('opacity', col ? 0.28 : 0);
      el.line.style.stroke = col || TEXT;
      el.line.setAttribute('stroke-opacity', col ? 0.9 : 0.12);
      el.line.setAttribute('stroke-width', (col ? 2.2 : 1.5) * k);
      el.g.classList.toggle('controlled', !!col);
    }
    this._renderFleets(view);
  }

  /** The ships in a zone: a marker for each nation, and one for each turn on which it saw others last. */
  _renderFleets(view) {
    const k = this.k, model = this.model;
    for (const [zid, ships] of view.shipsByZone || []) {
      const z = this.zoneGeo.get(zid);
      if (!z || !ships.length) continue;
      const fleet = s('g', { class: 'fleet', 'data-fleet': zid }), blocks = this._blocks(ships, null, true);
      this.fleetBox.set(zid, this._stack(fleet, blocks, z.center[0], z.center[1] - blocks.length * (HIGH + 3) * k / 2));
      fleet.appendChild(s('title', null, blocks.map((b) => `${model.nationName(b.nation)}: ${b.list.length} ship(s), strength ${b.text}${b.seen === null ? '' : ` (last seen turn ${b.seen})`}`).join('\n')));
      this.gFleets.appendChild(fleet);
    }
    // Zone names sit just above a fleet marker, or on the zone's centre when nothing is there.
    for (const [id, el] of this.zoneEls) {
      const box = this.fleetBox.get(id), c = this.zoneGeo.get(id).center;
      el.text.setAttribute('y', box ? box.y - 4 * k : c[1] + 4 * k);
    }
  }

  /** Landing arrows, fleet moves and sea battle marks of this turn. */
  _renderSeaAction(view) {
    if (!view.hasShips || !this.zoneGeo.size) return;
    const k = this.k, model = this.model;
    const C = (rid) => this.geom.centers[rid];
    const Z = (zid) => (this.zoneGeo.get(zid) || {}).center;
    const nIndex = (nid) => Math.max(0, model.nationIds.indexOf(nid));
    const edge = (from, toward, cut) => {
      const dx = toward[0] - from[0], dy = toward[1] - from[1], len = Math.hypot(dx, dy) || 1, c = Math.min(cut, len * 0.35);
      return [from[0] + dx / len * c, from[1] + dy / len * c];
    };
    for (const it of view.items) {
      if (it.kind === 'ship_move') {
        const ev = it.ev, a = Z(ev.from), b = Z(ev.to);
        if (!a || !b || ev.from === ev.to) continue;
        const col = safeColor(model.nationColor(ev.nation));
        const side = nIndex(ev.nation) % 2 === 0 ? 1 : -1;
        const g = arrowGeometry(a, b, side * (Math.hypot(b[0] - a[0], b[1] - a[1]) * 0.1 + 4 * k), 26 * k, 30 * k);
        const grp = s('g', { style: { '--nc': col }, class: 'arrow sail', 'data-seq': it.seq });
        const d = `M${g.p0[0]} ${g.p0[1]}Q${g.c[0]} ${g.c[1]} ${g.p2[0]} ${g.p2[1]}`;
        grp.appendChild(s('path', { class: 'sail-case', d, 'stroke-width': 4.4 * k }));
        grp.appendChild(s('path', { class: 'sail-line', d, stroke: col, 'stroke-width': 2.2 * k, 'stroke-dasharray': `${2 * k} ${4.5 * k}` }));
        grp.appendChild(s('path', { class: 'head', d: headPath(g.p2, g.ang, 8 * k, 0.62), fill: col, 'stroke-width': 1 * k }));
        grp.appendChild(s('title', null, `${model.nationName(ev.nation)}: ${(ev.ships || []).length} ship(s) sailed ${model.zoneName(ev.from)} to ${model.zoneName(ev.to)}`));
        this.gArrows.appendChild(grp);
      } else if (it.kind === 'landing' || it.kind === 'landing_cancelled') {
        const ev = it.ev, port = C(ev.from), target = C(ev.to), zc = Z(ev.zone);
        if (!port || !zc) continue;
        const col = safeColor(model.nationColor(ev.nation));
        const cnt = Math.max(1, (ev.units || []).length);
        const p0 = edge(port, zc, 18 * k);
        const grp = s('g', { style: { '--nc': col }, class: `arrow landing${it.kind === 'landing' ? '' : ' cancelled'}`, 'data-seq': it.seq });
        let at;
        if (it.kind === 'landing' && target) {
          const p2 = edge(target, zc, 30 * k);
          const c = [2 * zc[0] - (p0[0] + p2[0]) / 2, 2 * zc[1] - (p0[1] + p2[1]) / 2];
          const d = `M${p0[0]} ${p0[1]}Q${c[0]} ${c[1]} ${p2[0]} ${p2[1]}`;
          const w = (2.6 + Math.min(cnt, 6) * 0.4) * k;
          grp.appendChild(s('path', { class: 'shaft-case', d, 'stroke-width': w + 2.2 * k }));
          grp.appendChild(s('path', { class: 'shaft land-line', d, stroke: col, 'stroke-width': w, 'stroke-dasharray': `${10 * k} ${4.5 * k}` }));
          grp.appendChild(s('path', { class: 'head', d: headPath(p2, Math.atan2(p2[1] - c[1], p2[0] - c[0]), 10 * k, 0.62), fill: col, 'stroke-width': 1 * k }));
          at = [0.5625 * p0[0] + 0.375 * c[0] + 0.0625 * p2[0], 0.5625 * p0[1] + 0.375 * c[1] + 0.0625 * p2[1]]; // the curve at t = 0.25
        } else {
          const d = `M${p0[0]} ${p0[1]}L${zc[0]} ${zc[1]}`;
          grp.appendChild(s('path', { class: 'shaft blocked-line', d, stroke: col, 'stroke-width': 2.2 * k, 'stroke-dasharray': `${3 * k} ${3 * k}` }));
          const ang = Math.atan2(zc[1] - p0[1], zc[0] - p0[0]), nx = -Math.sin(ang), ny = Math.cos(ang);
          grp.appendChild(s('path', { class: 'blockbar', d: `M${zc[0] - nx * 7 * k} ${zc[1] - ny * 7 * k}L${zc[0] + nx * 7 * k} ${zc[1] + ny * 7 * k}`, 'stroke-width': 2.8 * k }));
          at = [(p0[0] + zc[0]) / 2, (p0[1] + zc[1]) / 2];
        }
        if (cnt > 1) {
          grp.appendChild(s('circle', { class: 'cnt', cx: at[0], cy: at[1], r: 6 * k, stroke: col, 'stroke-width': 1.3 * k }));
          grp.appendChild(s('text', { class: 'cnt-n', x: at[0], y: at[1] + 3.3 * k, 'font-size': 9 * k, 'text-anchor': 'middle' }, String(cnt)));
        }
        const why = it.kind === 'landing' ? '' : ` called off (${ev.reason || 'unknown'})`;
        grp.appendChild(s('title', null, `${model.nationName(ev.nation)}: landing ${model.regionName(ev.from)} to ${model.regionName(ev.to)} via ${model.zoneName(ev.zone)} (${cnt})${why}`));
        this.gArrows.appendChild(grp);
      } else if (it.kind === 'battle' && it.ev && it.ev.bombard && typeof it.ev.bombard === 'object') {
        // Shore bombardment (16.6): from each bombarding ship's zone to the battle's region. A ship not in the state is skipped.
        const target = C(it.ev.region);
        if (!target) continue;
        const shipZone = new Map(view.ships.map((x) => [x.id, x.zone]));
        for (const nid of Object.keys(it.ev.bombard).sort()) {
          const zones = [...new Set((Array.isArray(it.ev.bombard[nid]) ? it.ev.bombard[nid] : []).map((id) => shipZone.get(id)).filter((z) => Z(z)))].sort();
          const col = safeColor(model.nationColor(nid));
          const side = nIndex(nid) % 2 === 0 ? 1 : -1;
          for (const zid of zones) {
            const zc = Z(zid), p2 = edge(target, zc, 16 * k);
            const mid = [(zc[0] + p2[0]) / 2 - (p2[1] - zc[1]) * 0.1 * side, (zc[1] + p2[1]) / 2 + (p2[0] - zc[0]) * 0.1 * side];
            const d = `M${zc[0]} ${zc[1]}Q${mid[0]} ${mid[1]} ${p2[0]} ${p2[1]}`;
            const grp = s('g', { style: { '--nc': col }, class: 'arrow bombard', 'data-seq': it.seq });
            grp.appendChild(s('path', { class: 'bombard-case', d, 'stroke-width': 4.6 * k }));
            grp.appendChild(s('path', { class: 'bombard-line', d, stroke: col, 'stroke-width': 2.4 * k, 'stroke-dasharray': `${1.2 * k} ${4 * k}` }));
            let burst = '';
            for (let i = 0; i < 8; i++) {
              const a = (i * Math.PI) / 4, r = (i % 2 ? 4.5 : 8) * k;
              burst += `${i ? 'L' : 'M'}${(p2[0] + Math.cos(a) * r).toFixed(2)} ${(p2[1] + Math.sin(a) * r).toFixed(2)}`;
            }
            grp.appendChild(s('path', { class: 'bombard-burst', d: burst + 'Z', fill: col, 'stroke-width': 1 * k }));
            grp.appendChild(s('title', null, `${model.nationName(nid)}: ${(it.ev.bombard[nid] || []).length} ship(s) bombarded ${model.regionName(it.ev.region)} from ${model.zoneName(zid)}`));
            this.gArrows.appendChild(grp);
          }
        }
      } else if (it.kind === 'sea_battle') {
        const ev = it.ev, zc = Z(ev.zone);
        if (!zc) continue;
        const box = this.fleetBox.get(ev.zone);
        const pos = box ? [box.x + box.w + 15 * k, zc[1]] : [zc[0], zc[1]];
        const grp = s('g', { class: 'battle sea-battle', 'data-seq': it.seq, 'data-battle': it.seq, transform: `translate(${pos[0]} ${pos[1]})` });
        const wcol = ev.winner ? safeColor(model.nationColor(ev.winner)) : 'var(--soft)';
        grp.appendChild(s('circle', { class: 'clash-ring', r: 11.5 * k, stroke: wcol, 'stroke-width': 3.6 * k }));
        grp.appendChild(s('path', { class: 'clash-x', d: `M${-6 * k} ${-6 * k}L${6 * k} ${6 * k}M${6 * k} ${-6 * k}L${-6 * k} ${6 * k}`, 'stroke-width': 2.4 * k }));
        const wx = 0, wy = 17 * k;
        grp.appendChild(s('path', { class: 'wave', d: `M${wx - 8 * k} ${wy}q${2 * k} ${-4 * k} ${4 * k} 0t${4 * k} 0t${4 * k} 0t${4 * k} 0`, 'stroke-width': 1.9 * k }));
        grp.appendChild(s('title', null, `Sea battle in ${model.zoneName(ev.zone)}${ev.winner ? `: ${model.nationName(ev.winner)} won` : ': no winner'}`));
        grp.addEventListener('click', (e) => { e.stopPropagation(); if (this.handlers.onBattle) this.handlers.onBattle(it.seq); });
        this.gMarks.appendChild(grp);
      }
    }
  }

  /** A bomb mark on each region bombed this turn; from the turn's events, so belief views get it too. */
  _renderBombs(view) {
    const k = this.k;
    const evs = view.record && Array.isArray(view.record.events) ? view.record.events : [];
    const seen = new Map();
    for (const ev of evs) {
      if (!ev || ev.type !== 'bombing' || !this.geom.centers[ev.region]) continue;
      const e = seen.get(ev.region) || [];
      e.push(ev);
      seen.set(ev.region, e);
    }
    for (const [rid, list] of seen) {
      const c = this.geom.centers[rid];
      const g = s('g', { class: 'bomb-mark', transform: `translate(${c[0] - 46 * k} ${c[1] - 34 * k})` });
      let d = '';
      for (let i = 0; i < 8; i++) {
        const a = (i * Math.PI) / 4, r = (i % 2 ? 6.5 : 10) * k;
        d += `${i ? 'L' : 'M'}${(Math.cos(a) * r).toFixed(2)} ${(Math.sin(a) * r).toFixed(2)}`;
      }
      g.appendChild(s('path', { d: d + 'Z', 'stroke-width': 1 * k }));
      g.appendChild(s('circle', { cx: 0, cy: 0, r: 2.6 * k }));
      g.appendChild(s('title', null, list.map((ev) => `${this.model.nationName(ev.nation)} bombed ${this.model.regionName(rid)}`).join(', ')));
      this.gMarks.appendChild(g);
    }
  }

  /** Fog wash over regions the nation cannot see; dashed ring and mark on recon cover. */
  _renderFog(view) {
    const k = this.k;
    clear(this.gFog);
    const fog = view.fog;
    if (!fog) return;
    if (view.hasShips) {
      for (const [zid, z] of this.zoneGeo) {
        if (fog.visibleZones && fog.visibleZones.has(zid)) continue;
        for (const cell of z.cells) {
          this.gFog.appendChild(s('polygon', { class: 'fog-wash', points: cell.map((p) => `${p[0]},${p[1]}`).join(' '), fill: `url(#${this.pid}-fog)` }));
        }
      }
    }
    for (const r of this.model.map.regions || []) {
      const rid = r.id;
      if (!this.geom.centers[rid]) continue;
      if (!fog.visible.has(rid)) {
        const o = this._outline(rid, 'fog-wash');
        if (o) { o.setAttribute('fill', `url(#${this.pid}-fog)`); this.gFog.appendChild(o); }
      }
      if (fog.recon.has(rid)) {
        const cs = this._outline(rid, 'recon-case');
        if (cs) { cs.setAttribute('stroke-width', 7 * k); this.gFog.appendChild(cs); }
        const o = this._outline(rid, 'recon-ring');
        if (o) { o.setAttribute('stroke-width', 3.6 * k); o.setAttribute('stroke-dasharray', `${6 * k} ${4 * k}`); this.gFog.appendChild(o); }
        const c = this.geom.centers[rid];
        const mx = c[0] + 46 * k, my = c[1] - 36 * k, d = 8 * k;
        const mark = s('g', { class: 'recon-mark' },
          s('path', { d: `M${mx - d} ${my}L${mx} ${my - d}L${mx + d} ${my}L${mx} ${my + d}Z`, 'stroke-width': 1 * k }),
          s('circle', { cx: mx, cy: my, r: 1.9 * k }),
          s('title', null, `${this.model.regionName(rid)}: covered by recon this turn`));
        this.gFog.appendChild(mark);
      }
    }
  }

  _renderLabels(view) {
    const k = this.k;
    for (const [rid, l] of this.labelEls) {
      const c = this.geom.centers[rid];
      if (!c) continue;
      const has = view.unitsByRegion.has(rid);
      const y = has ? c[1] - 8 * k : c[1] + 4 * k;
      l.text.setAttribute('y', y);
      l.text.classList.toggle('hidden', !l.fits);
      clear(l.marker);
      if (l.capital || l.city) {
        const mx = l.fits ? c[0] - l.width / 2 - 8 * k : c[0];
        const my = y - 4 * k;
        if (l.capital) {
          const col = safeColor(this.model.nationColor(l.capital));
          l.marker.appendChild(s('path', { class: 'star', d: starPath(mx, my, 7.5 * k, 3.1 * k), fill: col, 'stroke-width': 0.9 * k }));
        } else {
          l.marker.appendChild(s('circle', { class: 'city', cx: mx, cy: my, r: 4.4 * k, 'stroke-width': 1 * k }));
          l.marker.appendChild(s('circle', { class: 'city-dot', cx: mx, cy: my, r: 1.7 * k }));
        }
      }
    }
  }

  /** A small plate per region with buildings (economy runs only): glyph and level per kind. */
  _renderBuildings(view) {
    if (!view.buildings || typeof view.buildings !== 'object') return;
    const k = this.k, cat = this.model.catalog.buildings || {};
    const order = ['fort', 'factory', 'rail', 'port'];
    for (const rid of Object.keys(view.buildings).sort()) {
      const c = this.geom.centers[rid];
      const kinds = view.buildings[rid];
      if (!c || !kinds || typeof kinds !== 'object') continue;
      const list = Object.keys(kinds).filter((n) => Number(kinds[n]) > 0)
        .sort((a, b) => (order.indexOf(a) + 1 || 99) - (order.indexOf(b) + 1 || 99) || (a < b ? -1 : 1));
      if (!list.length) continue;
      const pw = 28 * k, ph = 16 * k, gap = 2 * k;
      const total = list.length * pw + (list.length - 1) * gap;
      const stale = !!(view.fog && !view.fog.visible.has(rid) && view.owners[rid] !== view.fog.nation);
      const g = s('g', { class: 'bld' + (stale ? ' stale' : ''), 'data-bld': rid });
      list.forEach((kind, i) => {
        const x = c[0] - total / 2 + i * (pw + gap), y = c[1] - 47 * k;
        const sub = s('g', { transform: `translate(${x} ${y})` });
        sub.appendChild(s('rect', { class: 'bld-plate', width: pw, height: ph, rx: 2.4 * k, 'stroke-width': 1 * k }));
        sub.appendChild(buildingGlyph(kind, 3 * k, 4 * k, k * 1.1));
        sub.appendChild(s('text', { class: 'bld-n', x: pw - 3.5 * k, y: ph - 3.6 * k, 'font-size': 11.5 * k, 'text-anchor': 'end' }, String(kinds[kind])));
        const def = cat[kind];
        // A blockaded port: ringed in the blockader's colour and struck through.
        const blockader = kind === 'port' && view.blockaded && view.blockaded.get(rid);
        if (blockader) {
          sub.appendChild(s('rect', { class: 'bld-blockade', x: -1.5 * k, y: -1.5 * k, width: pw + 3 * k, height: ph + 3 * k, rx: 3.2 * k, stroke: safeColor(this.model.nationColor(blockader)), 'stroke-width': 2.6 * k }));
          sub.appendChild(s('path', { class: 'bld-strike', d: `M${2 * k} ${ph - 2 * k}L${pw - 2 * k} ${2 * k}`, 'stroke-width': 2.2 * k }));
        }
        sub.appendChild(s('title', null, `${this.model.regionName(rid)}: ${(def && def.name) || kind} level ${kinds[kind]}${blockader ? `, blockaded by ${this.model.nationName(blockader)}` : ''}${stale ? ' (as last seen)' : ''}`));
        g.appendChild(sub);
      });
      this.gBuildings.appendChild(g);
    }
  }

  /** Oil and steel deposit chips from the map (public, never fogged), beside the building plates on the top row. */
  _renderDeposits(view) {
    if (!view.hasEconomy) return;   // deposits do nothing in an economy-off game
    const k = this.k, cw = 17 * k, gap = 2 * k;
    const bplates = (rid) => {
      const kinds = view.buildings && view.buildings[rid];
      return kinds && typeof kinds === 'object' ? Object.keys(kinds).filter((n) => Number(kinds[n]) > 0).length : 0;
    };
    for (const r of this.model.map.regions || []) {
      const c = this.geom.centers[r.id];
      const res = r.resources;
      if (!c || !res || typeof res !== 'object') continue;
      const list = DEPOSITS.filter((d) => Number(res[d]) > 0);
      if (!list.length) continue;
      const np = bplates(r.id);
      const pw = 28 * k, bw = np ? np * pw + (np - 1) * gap : 0;
      const total = list.length * cw + (list.length - 1) * gap;
      const x0 = np ? c[0] + bw / 2 + 4 * k : c[0] - total / 2;
      const g = s('g', { class: 'dep', 'data-dep': r.id });
      list.forEach((kind, i) => {
        const amount = Number(res[kind]);
        const sub = s('g', { transform: `translate(${x0 + i * (cw + gap)} ${c[1] - 47 * k})` });
        sub.appendChild(s('rect', { class: 'dep-plate', width: cw, height: 16 * k, rx: 2.4 * k, 'stroke-width': 1 * k }));
        sub.appendChild(depositGlyph(kind, 4 * k, 3.6 * k, k * 0.95));
        if (amount > 1) sub.appendChild(s('text', { class: 'bld-n', x: cw - 2 * k, y: 16 * k - 2.4 * k, 'font-size': 8.5 * k, 'text-anchor': 'end' }, String(amount)));
        sub.appendChild(s('title', null, `${this.model.regionName(r.id)}: ${kind} deposit, ${amount} a turn`));
        g.appendChild(sub);
      });
      this.gBuildings.appendChild(g);
    }
  }

  /** Units or ships of one place as markers: by nation, by general, and by the turn on which they were last seen. */
  _blocks(units, view, ship = false) {
    const { model } = this, groups = new Map(), order = [...new Set([...model.nationIds, ...units.map((u) => u.nation)])];
    for (const u of units) {
      const seen = u.stale ? u.seen_turn : null, general = typeof u.general === 'string' ? u.general : null, key = JSON.stringify([u.nation, seen, general]);
      if (!groups.has(key)) groups.set(key, { nation: u.nation, seen, general, list: [] });
      groups.get(key).list.push(u);
    }
    return [...groups.values()].sort((p, q) => order.indexOf(p.nation) - order.indexOf(q.nation) || (p.seen !== null) - (q.seen !== null) || q.seen - p.seen
      || (p.general === null) - (q.general === null) || String(p.general).localeCompare(String(q.general), 'en', { numeric: true })).map((b) => ({ ...b,
      signs: signsOf(model, b.list, ship), text: String(Math.round(b.list.reduce((sum, u) => sum + (Number(u.strength) || 0), 0))), color: safeColor(model.nationColor(b.nation)),
      ring: b.general && view ? generalColor(b.general, view) : null, cls: `${b.seen === null ? '' : 'stale'}${view && b.list.every((u) => isOutOfSupply(view, u)) ? ' oos' : ''}` }));
  }

  /** Markers one under the other, two abreast if they are many, from `y` down round `x`. Returns the box they fill. */
  _stack(into, blocks, x, y) {
    const k = this.k, cols = blocks.length > 3 ? 2 : 1, wide = Math.max(...blocks.map(markerWidth));
    blocks.forEach((b, i) => {
      const w = markerWidth(b), left = x + (cols === 1 ? -w / 2 : i % 2 ? 1.5 : -w - 1.5) * k, top = y + Math.floor(i / cols) * (HIGH + 3) * k;
      into.appendChild(s('g', { transform: `translate(${left} ${top})` }, marker(b, k),
        b.seen === null ? null : s('g', { transform: `translate(${(w - 8) * k} ${-7 * k}) scale(${k})` }, s('rect', { class: 'seen-tag', width: 8 + 7 * String(b.seen).length, height: 13, rx: 3 }), s('text', { class: 'seen-n', x: 4 + 3.5 * String(b.seen).length, y: 10, 'font-size': 10.5, 'text-anchor': 'middle' }, `${b.seen}`))));
    });
    const w = (cols === 1 ? wide : 2 * wide + 3) * k;
    return { x: x - w / 2, y, w, h: Math.ceil(blocks.length / cols) * (HIGH + 3) * k };
  }

  _renderTrays(view) {
    for (const [rid, units] of view.unitsByRegion) {
      const c = this.geom.centers[rid];
      if (!c || !units.length) continue;
      const tray = s('g', { class: 'tray', 'data-tray': rid });
      this._stack(tray, this._blocks(units, view), c[0], c[1] - 1 * this.k);
      this.gTrays.appendChild(tray);
    }
  }

  /** Slide a ghost counter from origin to destination (playback only). */
  slideMove(it, view, ms) {
    const a = this.geom.centers[it.from], b = this.geom.centers[it.to];
    if (!a || !b || typeof SVGElement.prototype.animate !== 'function') return;
    const k = this.k;
    const info = view.unitIndex.get(it.units[0]), it0 = { signs: [signOf(this.model, info ? info.type : 'infantry')], text: String(it.units.length), color: safeColor(this.model.nationColor(it.nation)) };
    const inner = s('g', { transform: `translate(${b[0] - markerWidth(it0) / 2 * k} ${b[1] - 1 * k})` }, marker(it0, k));
    const g = s('g', { class: 'ghost' }, inner);
    this.gMarks.appendChild(g);
    const from = `translate(${a[0] - b[0]}px, ${a[1] - b[1]}px)`;
    const anim = g.animate([
      { transform: from, opacity: 1 },
      { transform: 'translate(0px, 0px)', opacity: 1, offset: 0.8 },
      { transform: 'translate(0px, 0px)', opacity: 0 },
    ], { duration: ms, easing: 'ease-in-out' });
    anim.onfinish = () => g.remove();
  }

  _renderAction(view) {
    const k = this.k, model = this.model;
    const C = (rid) => this.geom.centers[rid];
    const nIndex = (nid) => Math.max(0, model.nationIds.indexOf(nid));
    const battlesAt = new Map();

    for (const it of view.items) {
      if (!['move', 'retreat', 'blocked'].includes(it.kind) || it.viaLanding) continue;
      const a = C(it.from), b = C(it.to);
      if (!a || !b) continue;
      const col = safeColor(model.nationColor(it.nation));
      const side = nIndex(it.nation) % 2 === 0 ? 1 : -1;
      const len = Math.hypot(b[0] - a[0], b[1] - a[1]);
      const bend = side * (len * (it.kind === 'retreat' ? 0.2 : 0.11) + 4 * k);
      const g = arrowGeometry(a, b, bend, 18 * k, 30 * k);
      const cnt = Math.max(1, it.units.length);
      const w = (2.4 + Math.min(cnt, 8) * 0.45) * k;
      const grp = s('g', { style: { '--nc': col }, class: `arrow ${it.kind}`, 'data-seq': it.seq });
      const d = `M${g.p0[0]} ${g.p0[1]}Q${g.c[0]} ${g.c[1]} ${g.p2[0]} ${g.p2[1]}`;
      const hs = (it.kind === 'move' ? 9 + Math.min(cnt, 6) : 8) * k;
      let mid = g.mid;
      if (it.kind === 'move') {
        grp.appendChild(s('path', { class: 'shaft-case', d, 'stroke-width': w + 2.2 * k }));
        grp.appendChild(s('path', { class: 'shaft draw', d, pathLength: 1, stroke: col, 'stroke-width': w }));
        grp.appendChild(s('path', { class: 'head', d: headPath(g.p2, g.ang, hs, 0.62), fill: col, 'stroke-width': 1 * k }));
      } else if (it.kind === 'retreat') {
        grp.appendChild(s('path', { class: 'shaft retreat-line', d, stroke: col, 'stroke-width': Math.max(1.8 * k, w * 0.6), 'stroke-dasharray': `${5 * k} ${4 * k}` }));
        grp.appendChild(s('path', { class: 'chevron', d: chevronPath(g.p2, g.ang, hs), stroke: col, 'stroke-width': 2 * k }));
      } else {
        const stub = arrowGeometry(a, b, bend * 0.5, 18 * k, Math.max(len * 0.45, 30 * k));
        const sd = `M${stub.p0[0]} ${stub.p0[1]}Q${stub.c[0]} ${stub.c[1]} ${stub.p2[0]} ${stub.p2[1]}`;
        grp.appendChild(s('path', { class: 'shaft blocked-line', d: sd, stroke: col, 'stroke-width': Math.max(1.8 * k, w * 0.6), 'stroke-dasharray': `${3 * k} ${3 * k}` }));
        const nx = -Math.sin(stub.ang), ny = Math.cos(stub.ang);
        const [ex, ey] = stub.p2;
        grp.appendChild(s('path', { class: 'blockbar', d: `M${ex - nx * 6 * k} ${ey - ny * 6 * k}L${ex + nx * 6 * k} ${ey + ny * 6 * k}`, 'stroke-width': 2.6 * k }));
        mid = stub.mid;
      }
      if (cnt > 1 && it.kind !== 'blocked') {
        grp.appendChild(s('circle', { class: 'cnt', cx: mid[0], cy: mid[1], r: 6 * k, stroke: col, 'stroke-width': 1.3 * k }));
        grp.appendChild(s('text', { class: 'cnt-n', x: mid[0], y: mid[1] + 3.3 * k, 'font-size': 9 * k, 'text-anchor': 'middle' }, String(cnt)));
      }
      grp.appendChild(s('title', null, `${model.nationName(it.nation)}: ${it.kind} ${model.regionName(it.from)} to ${model.regionName(it.to)} (${cnt})`));
      this.gArrows.appendChild(grp);
    }

    // Rail moves (economy runs): a railway line from origin to target.
    for (const it of view.items) {
      if (it.kind !== 'rail_move') continue;
      const ev = it.ev, a = C(ev.from), b = C(ev.to);
      if (!a || !b) continue;
      const col = safeColor(model.nationColor(ev.nation));
      const g = arrowGeometry(a, b, 0, 20 * k, 26 * k);
      const d = `M${g.p0[0]} ${g.p0[1]}L${g.p2[0]} ${g.p2[1]}`;
      const cnt = Math.max(1, (ev.units || []).length);
      const grp = s('g', { style: { '--nc': col }, class: 'arrow rail', 'data-seq': it.seq });
      grp.appendChild(s('path', { class: 'rail-case', d, 'stroke-width': 6.4 * k }));
      grp.appendChild(s('path', { class: 'rail-core', d, stroke: col, 'stroke-width': 3.4 * k }));
      grp.appendChild(s('path', { class: 'rail-ties', d, 'stroke-width': 6.4 * k, 'stroke-dasharray': `${1.8 * k} ${6.2 * k}` }));
      grp.appendChild(s('path', { class: 'head', d: headPath(g.p2, g.ang, 10 * k, 0.62), fill: col, 'stroke-width': 1 * k }));
      grp.appendChild(s('circle', { class: 'cnt', cx: g.mid[0], cy: g.mid[1], r: 6.4 * k, stroke: col, 'stroke-width': 1.3 * k }));
      grp.appendChild(s('text', { class: 'cnt-n', x: g.mid[0], y: g.mid[1] + 3.3 * k, 'font-size': 9 * k, 'text-anchor': 'middle' }, String(cnt)));
      grp.appendChild(s('title', null, `${model.nationName(ev.nation)}: by rail ${model.regionName(ev.from)} to ${model.regionName(ev.to)} (${cnt})`));
      this.gArrows.appendChild(grp);
    }

    const destroyedAt = new Map();
    for (const it of view.items) {
      if (it.kind === 'destroyed') {
        const r = it.ev.region;
        const e = destroyedAt.get(r) || { seq: it.seq, list: [] };
        e.list.push(it.ev);
        destroyedAt.set(r, e);
      }
    }

    for (const it of view.items) {
      if (it.kind !== 'capture') continue;
      const rid = it.ev.region, c = C(rid);
      if (!c) continue;
      const col = safeColor(model.nationColor(it.ev.to_owner));
      const grp = s('g', { style: { '--nc': col }, class: 'capture', 'data-seq': it.seq });
      const o = this._outline(rid, 'capture-hl');
      if (o) { o.setAttribute('stroke', col); o.setAttribute('stroke-width', 4.2 * k); grp.appendChild(o); }
      const fx = c[0] - 58 * k, fy = c[1] - 46 * k;
      grp.appendChild(s('path', { class: 'pole', d: `M${fx} ${fy + 20 * k}V${fy - 2 * k}`, 'stroke-width': 1.8 * k }));
      grp.appendChild(s('path', { class: 'flag', d: `M${fx} ${fy - 2 * k}H${fx + 17 * k}L${fx + 12 * k} ${fy + 4.5 * k}L${fx + 17 * k} ${fy + 11 * k}H${fx}Z`, fill: col, 'stroke-width': 1 * k }));
      grp.appendChild(s('title', null, `${model.regionName(rid)} captured by ${model.nationName(it.ev.to_owner)}`));
      this.gMarks.appendChild(grp);
    }

    for (const it of view.items) {
      if (it.kind !== 'battle') continue;
      const ev = it.ev;
      let pos = C(ev.region);
      const isClash = ev.kind === 'clash';
      if (isClash && Array.isArray(ev.origins) && ev.origins.length >= 2 && C(ev.origins[0]) && C(ev.origins[1])) {
        const p = C(ev.origins[0]), q = C(ev.origins[1]);
        pos = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
      } else if (pos) {
        const idx = battlesAt.get(ev.region) || 0;
        battlesAt.set(ev.region, idx + 1);
        pos = [pos[0] + (46 + idx * 24) * k, pos[1] - 33 * k];
      }
      if (!pos) continue;
      const grp = s('g', { class: 'battle', 'data-seq': it.seq, 'data-battle': it.seq, transform: `translate(${pos[0]} ${pos[1]})` });
      const aCol = safeColor(model.nationColor(ev.attacker)), dCol = safeColor(model.nationColor(ev.defender));
      if (isClash) {
        const wcol = ev.winner ? safeColor(model.nationColor(ev.winner)) : 'var(--soft)';
        grp.appendChild(s('circle', { class: 'clash-ring', r: 11.5 * k, stroke: wcol, 'stroke-width': 3.6 * k }));
        grp.appendChild(s('path', { class: 'clash-x', d: `M${-6 * k} ${-6 * k}L${6 * k} ${6 * k}M${6 * k} ${-6 * k}L${-6 * k} ${6 * k}`, 'stroke-width': 2.4 * k }));
      } else if (ev.result === 'attacker_won') {
        grp.appendChild(s('path', { class: 'burst', d: burstPath(0, 0, 14 * k, 7.5 * k, 8), fill: aCol, 'stroke-width': 1.2 * k }));
        grp.appendChild(s('path', { class: 'burst-mark', d: `M${-4 * k} ${-4 * k}L${4 * k} ${4 * k}M${4 * k} ${-4 * k}L${-4 * k} ${4 * k}`, 'stroke-width': 2 * k }));
      } else {
        const sh = `M${-9 * k} ${-10 * k}H${9 * k}V${2 * k}Q${9 * k} ${9 * k} 0 ${13 * k}Q${-9 * k} ${9 * k} ${-9 * k} ${2 * k}Z`;
        grp.appendChild(s('path', { class: 'shield', d: sh, fill: dCol, 'stroke-width': 1.3 * k }));
        grp.appendChild(s('path', { class: 'shield-bar', d: `M${-5 * k} ${-1 * k}H${5 * k}M0 ${-5 * k}V${6 * k}`, 'stroke-width': 1.8 * k }));
      }
      if (ev.river === true) {
        const wx = 15 * k, wy = -13 * k;
        grp.appendChild(s('path', { class: 'wave', d: `M${wx - 8 * k} ${wy}q${2 * k} ${-4 * k} ${4 * k} 0t${4 * k} 0t${4 * k} 0t${4 * k} 0M${wx - 8 * k} ${wy + 4.5 * k}q${2 * k} ${-4 * k} ${4 * k} 0t${4 * k} 0t${4 * k} 0t${4 * k} 0`, 'stroke-width': 1.9 * k }));
      }
      grp.appendChild(s('title', null, battleTitle(model, ev)));
      grp.addEventListener('click', (e) => { e.stopPropagation(); if (this.handlers.onBattle) this.handlers.onBattle(it.seq); });
      this.gMarks.appendChild(grp);
    }

    for (const [rid, e] of destroyedAt) {
      const c = C(rid);
      if (!c) continue;
      const grp = s('g', { class: 'destroyed', 'data-seq': e.seq, transform: `translate(${c[0] - 52 * k} ${c[1] + 10 * k})` });
      grp.appendChild(s('path', { class: 'grave', d: `M0 ${-10 * k}V${10 * k}M${-5.5 * k} ${-4.5 * k}H${5.5 * k}`, 'stroke-width': 2.6 * k }));
      if (e.list.length > 1) {
        grp.appendChild(s('text', { class: 'grave-n', x: 8 * k, y: 10 * k, 'font-size': 10 * k }, String(e.list.length)));
      }
      grp.appendChild(s('title', null, e.list.map((ev) => `${model.nationName(ev.nation)} ${model.typeLabel(ev.unit_type) || 'unit'} ${ev.unit} destroyed`).join('\n')));
      this.gMarks.appendChild(grp);
    }
  }
}

/** A building glyph about 9 by 8 units, drawn at (x, y). */
function buildingGlyph(kind, x, y, k) {
  const t = `translate(${x} ${y}) scale(${k})`;
  if (kind === 'fort') return s('path', { class: 'bld-glyph', transform: t, d: 'M0 8V2.5H2V4H3.5V2.5H5.5V4H7V2.5H9V8Z' });
  if (kind === 'factory') return s('path', { class: 'bld-glyph', transform: t, d: 'M0 8V3.6L3 5.6V3.6L6 5.6V0.4H8V8Z' });
  if (kind === 'port') {   // an anchor
    return s('g', { class: 'bld-line', transform: t, 'stroke-width': 1.1 },
      s('path', { d: 'M4.5 1.4V7.4M2.6 3.6H6.4M0.8 5.6Q1.4 8 4.5 8Q7.6 8 8.2 5.6' }), s('circle', { cx: 4.5, cy: 1, r: 0.9 }));
  }
  if (kind === 'rail') {
    return s('path', { class: 'bld-line', transform: t, 'stroke-width': 1.1, d: 'M0 1.8H9M0 6.4H9M2 0.2V8M5 0.2V8M8 0.2V8' });
  }
  return s('text', { class: 'bld-n', transform: t, x: 0, y: 8, 'font-size': 9 }, String(kind).charAt(0).toUpperCase());
}

const DEPOSITS = ['oil', 'steel'];

/** A deposit glyph about 9 by 9 units: an oil drop or a steel ingot, drawn at (x, y). */
function depositGlyph(kind, x, y, k) {
  const t = `translate(${x} ${y}) scale(${k})`;
  if (kind === 'oil') return s('path', { class: 'dep-oil', transform: t, 'stroke-width': 0.8, d: 'M4.5 0.2C6 2.6 8.2 4.6 8.2 6.6A3.7 3.7 0 0 1 0.8 6.6C0.8 4.6 3 2.6 4.5 0.2Z' });
  return s('path', { class: 'dep-steel', transform: t, 'stroke-width': 0.8, d: 'M2.4 1.6H8.2L6.8 7.8H0.8Z' });
}

function battleTitle(model, ev) {
  const where = ev.kind === 'clash' ? `Clash near ${model.regionName(ev.region)}` : `Battle at ${model.regionName(ev.region)}`;
  return `${where}: ${model.nationName(ev.attacker)} vs ${model.nationName(ev.defender)} - ${ev.result}${ev.river === true ? ' (river crossing)' : ''}`;
}

function starPath(cx, cy, ro, ri) {
  const pts = [];
  for (let i = 0; i < 10; i++) {
    const a = -Math.PI / 2 + (i * Math.PI) / 5;
    const r = i % 2 === 0 ? ro : ri;
    pts.push(`${(cx + Math.cos(a) * r).toFixed(1)} ${(cy + Math.sin(a) * r).toFixed(1)}`);
  }
  return `M${pts.join('L')}Z`;
}

function burstPath(cx, cy, ro, ri, n) {
  const pts = [];
  for (let i = 0; i < n * 2; i++) {
    const a = -Math.PI / 2 + (i * Math.PI) / n;
    const r = i % 2 === 0 ? ro : ri;
    pts.push(`${(cx + Math.cos(a) * r).toFixed(1)} ${(cy + Math.sin(a) * r).toFixed(1)}`);
  }
  return `M${pts.join('L')}Z`;
}

function headPath(tip, ang, size, widthRatio) {
  const bx = tip[0] - Math.cos(ang) * size, by = tip[1] - Math.sin(ang) * size;
  const nx = -Math.sin(ang) * size * widthRatio, ny = Math.cos(ang) * size * widthRatio;
  return `M${tip[0]} ${tip[1]}L${bx + nx} ${by + ny}L${bx - nx} ${by - ny}Z`;
}

function chevronPath(tip, ang, size) {
  const bx = tip[0] - Math.cos(ang) * size, by = tip[1] - Math.sin(ang) * size;
  const nx = -Math.sin(ang) * size * 0.6, ny = Math.cos(ang) * size * 0.6;
  return `M${bx + nx} ${by + ny}L${tip[0]} ${tip[1]}L${bx - nx} ${by - ny}`;
}

/** Fill `el` with a small key to the signs on the map. */
export function buildLegend(el, model, h) {
  const row = (label, drawn, w = 30) => h('div', { class: 'lg-row' }, s('svg', { width: w, height: 18, viewBox: `0 0 ${w} 18` }, drawn), h('span', null, label));
  const land = (...on) => s('g', null, s('rect', { x: 1, y: 1, width: 28, height: 16, class: 'lg-land' }), on), col = (cls, title, ...rows) => h('div', { class: `lg-col ${cls}` }, h('div', { class: 'lg-h' }, title), rows);
  const over = (fill) => s('rect', { x: 1, y: 1, width: 28, height: 16, fill }), sample = safeColor(model.nationColor(model.nationIds[0]));
  const signs = (types, ship) => {                 // one row for each sign, with the names of all that wear it
    const by = new Map();
    for (const t of types) { const k = signOf(model, t, ship); by.set(k, [...(by.get(k) || []), model.unitName(t)]); }
    return [...by].map(([kind, names]) => row(names.join(', '), s('g', { class: 'lg-sign', transform: 'translate(2 1)' }, signPaths(kind))));
  };
  const mp = model.map || {}, cat = model.catalog || {}, types = Object.keys(cat.units || {}), ships = Object.keys(cat.ships || {}), kinds = new Set((Array.isArray(mp.features) ? mp.features : []).map((f) => f && f.kind));
  const line = (cls, d, w, dash = null) => s('path', { class: cls, d, fill: 'none', 'stroke-width': w, 'stroke-dasharray': dash }), mine = (d, w, dash = null) => s('path', { d, fill: 'none', stroke: sample, 'stroke-width': w, 'stroke-dasharray': dash, 'stroke-linecap': 'round' });
  const tip = (d) => s('path', { d, fill: sample });
  const plate = (glyph, level) => s('g', null, s('rect', { x: 1, y: 1, width: 27, height: 16, rx: 3, class: 'bld-plate' }), glyph, level ? s('text', { x: 24, y: 13.4, 'font-size': 11, 'text-anchor': 'end', class: 'bld-n' }, '1') : null);
  const names = cat.buildings || {}, deposits = DEPOSITS.filter((d) => (mp.regions || []).some((r) => r && r.resources && Number(r.resources[d]) > 0));
  el.append(...[
    h('div', { class: 'lg-defs' }, s('svg', { width: 0, height: 0 }, terrainDefs('lg', 0.8))),
    col('', 'Land', ['plains', 'forest', 'hills', 'mountains', 'urban'].map((t) => row(t, land(over(`url(#lg-${t})`)))),
      Array.isArray(mp.rivers) && mp.rivers.length ? row('River', line('river-core', 'M1 12Q9 4 15 9T29 6', 3)) : null,
      kinds.has('peaks') ? row('Peaks, no way over', over('url(#lg-peaks)')) : null, kinds.has('lake') ? row('Lake', s('rect', { x: 1, y: 1, width: 28, height: 16, rx: 6, class: 'lake' })) : null),
    col('', 'Units', signs(types.length ? types : ['infantry', 'cavalry', 'artillery', 'tank'], false), h('div', { class: 'lg-note' }, 'The number is their strength. Point at a region to see every unit.')),
    col('', 'Marks',
      row('Capital', s('path', { d: starPath(15, 9, 8, 3.3), class: 'star' })), row('City', s('g', null, s('circle', { cx: 15, cy: 9, r: 4.6, class: 'city' }), s('circle', { cx: 15, cy: 9, r: 1.7, class: 'city-dot' }))),
      row('Front', s('g', null, line('front-case', 'M2 9H28', 8), line('front-core', 'M3 9H27', 4))), row('Clash', s('g', { transform: 'translate(15 9) scale(0.7)' }, s('circle', { r: 11, class: 'clash-ring' }), line('clash-x', 'M-5 -5L5 5M5 -5L-5 5', 3))),
      row('Attack won', s('path', { d: burstPath(15, 9, 8.5, 4.6, 8), fill: sample })), row('Defended', s('path', { d: 'M8 1H22V9Q22 15 15 17.4Q8 15 8 9Z', fill: sample })),
      row('Retreat', s('g', null, mine('M2 9H24', 1.8, '4 3'), mine('M20 4L27 9L20 14', 1.8)))),
    h('div', { class: 'lg-col lg-eco', hidden: true }, h('div', { class: 'lg-h' }, 'Buildings'), ['fort', 'factory', 'rail'].map((b) => row((names[b] && names[b].name) || b, plate(buildingGlyph(b, 5, 5, 1), true))),
      row('Moved by rail', s('g', null, mine('M2 9H22', 3.4), line('rail-ties', 'M2 9H22', 7, '1.8 6.2'), tip('M20 4L28 9L20 14Z'))), h('div', { class: 'lg-note' }, 'The number is the level.')),
    deposits.length ? h('div', { class: 'lg-col lg-dep' }, h('div', { class: 'lg-h' }, 'Deposits'), deposits.map((d) => row(d, plate(depositGlyph(d, 10, 4.5, 1))))) : null,
    ships.length && model.zones.size ? h('div', { class: 'lg-col lg-sea', hidden: true }, h('div', { class: 'lg-h' }, 'The sea'), signs(ships, true), row('Port', plate(buildingGlyph('port', 10, 5, 1))),
      row('Sea held by that side', s('rect', { x: 1, y: 2, width: 28, height: 14, fill: sample, 'fill-opacity': 0.35, stroke: sample, 'stroke-width': 2, 'stroke-dasharray': '5 3' })),
      row('Fleet sailed', s('g', null, mine('M2 9H22', 2.2, '2 4.5'), tip('M20 5L28 9L20 13Z'))), row('Landing', s('g', null, mine('M2 9H20', 3, '7 4'), tip('M20 4L28 9L20 14Z'))),
      row('Landing called off', s('g', null, mine('M2 9H18', 2.2, '3 3'), line('blockbar', 'M21 3V15', 3))),
      model.portsEarn ? row('Port blockaded', s('g', null, plate(buildingGlyph('port', 10, 5, 1)), line('bld-strike', 'M4 15L25 3', 2.4))) : null,
      model.shipsBombard ? row('Shelled from the sea', s('g', null, mine('M2 9H14', 2.4, '1.2 4'), tip(burstPath(22, 9, 7, 3.6, 8)))) : null) : null,
    h('div', { class: 'lg-col lg-fog', hidden: true }, h('div', { class: 'lg-h' }, 'What one side knew'), row('Out of sight', land(over('url(#lg-fog)'))),
      row('Seen last on that turn', s('g', null, s('rect', { x: 1, y: 5, width: 20, height: 12, rx: 3, fill: sample, opacity: 0.55 }), s('rect', { x: 14, y: 1, width: 15, height: 12, rx: 3, class: 'seen-tag' }), s('text', { x: 21.5, y: 10.4, 'font-size': 10, 'text-anchor': 'middle', class: 'seen-n' }, '7'))),
      row('Scouted', s('g', { class: 'recon-mark' }, s('path', { d: 'M15 2L22 9L15 16L8 9Z' }), s('circle', { cx: 15, cy: 9, r: 1.8 })))),
  ].filter(Boolean));
}
