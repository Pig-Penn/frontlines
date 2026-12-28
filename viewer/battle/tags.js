// The labels over the field: every unit's sign and number, and the names of places. Where they would cover each other the
// less important ones shrink to their sign.

import * as THREE from '../vendor/three.module.min.js';
import { h, clear, clamp } from '../util.js';
import { crewWord, hitWord, put } from './panels.js';
import { kindOf, sign } from './icons.js';

const PLACES_FROM = 150;                    // metres of the camera from its target: names of places show from further off
const FAR = 90;                             // metres from the camera: a label is a small one from there on
const WIDE = 56, SMALL = 28, HIGH = 23;     // pixels a label takes, whole and shrunk
const SORT_MS = 120;

export class Tags {
  constructor(root, battle, pick) {
    this.battle = battle; this.root = root; this.sorted = 0;
    const { replay, colors, store, top } = battle;
    clear(root);
    this.units = [...replay.units.values(), ...replay.squads.values(), ...replay.planes.values()].map((u) => {
      const word = h('i'), up = u.squad ? h('u') : null;
      const node = h('button', { type: 'button', class: 'tag', tabindex: '-1', hidden: true, style: { '--nc': colors[u.side] }, onclick: () => pick(u.id) }, word, h('span', { class: 'pill' }, sign(kindOf(u), 21), h('b', null, u.id), up && h('span', { class: 'men' }, up)));
      root.appendChild(node);
      return { id: u.id, u, node, word, up, x: 0, y: 0, tight: false, off: true };
    });
    this.places = store.arena.places.map((p) => {
      const node = h('span', { class: `place ${p.kind === 'hill' ? 'hill' : ''}`, hidden: true }, p.name), over = p.kind === 'wood' ? 14 : p.kind === 'house' ? 11 : 5;
      root.prepend(node);
      return { node, at: new THREE.Vector3(p.x, p.y, top.height(p.x, p.y) + over) };
    });
    this.point = new THREE.Vector3(); this.flat = new THREE.Vector3();
  }

  /** Put a label at a point of the field; false if that is not in the picture. */
  _place(tag, at, w, high) {
    const p = this.flat.copy(at).project(this.battle.camera.view), seen = p.z < 1 && Math.abs(p.x) < 1.05 && Math.abs(p.y) < 1.1;
    if (tag.node.hidden === seen) tag.node.hidden = !seen;
    if (!seen) return false;
    tag.x = (p.x + 1) * w / 2; tag.y = (1 - p.y) * high / 2;
    tag.node.style.transform = `translate(${tag.x.toFixed(1)}px, ${tag.y.toFixed(1)}px) translate(-50%, -100%)`;
    return true;
  }

  update(w, high, now) {
    const { battle, point } = this, { replay, view, t, selected, hot, names, camera } = battle, eye = camera.view.position;
    for (const tag of this.units) {
      const { id, u, node, word } = tag, squad = !!u.squad;
      tag.off = true;
      if (!battle.isDrawn(id)) {        // not in sight: a lost enemy is a marker where it was last seen, any other is nothing
        const k = replay.sight(view, id, t);
        if (k.state !== 'lost' || !k.pos || !this._place(tag, point.set(k.pos[0], k.pos[1], k.pos[2] + 2.7), w, high)) { node.hidden = true; continue; }
        tag.off = false; tag.rank = 1;
        this._class(tag, `tag lost${id === selected ? ' on' : ''}${tag.tight ? ' tight' : ''}`);
        put(word, tag.tight ? '' : `${Math.round(t - k.since)} s ago`);
        continue;
      }
      const c = replay.condition(id, t), out = c.status !== 'fighting', hit = squad ? null : hitWord(u, t), { pos } = battle.poses.get(id);
      if (squad) battle.stand(id);
      point.set(pos[0], pos[1], pos[2] + (squad ? 3 : u.plane ? 3.6 : u.boat ? 5.5 : 2.7));
      const mine = id === selected || id === hot, far = eye.distanceTo(point) > FAR;
      if (!names && !hit && !mine && !(far && !out)) { node.hidden = true; continue; }
      if (!this._place(tag, point, w, high)) continue;
      tag.off = false; tag.rank = mine ? 4 : hit ? 3 : out ? 0 : 2;
      const small = (tag.tight || !names) && !mine;
      this._class(tag, `tag${out ? ' out' : ''}${c.fire !== null && !out ? ' fire' : ''}${c.pinned && !out ? ' pinned' : ''}${id === selected ? ' on' : ''}${id === hot ? ' hot' : ''}${far ? ' far' : ''}${small ? ' tight' : ''}`);
      // A team says what it is about: all of it when one looks at it, near by also when it changes or its gun is hot.
      const crew = u.weapon && !out && (mine || !far) ? replay.crewState(id, t) : null;
      const note = !crew ? '' : mine ? crewWord(replay, id, t) : crew.hot ? 'gun hot' : crew.phase === 'putting up' || crew.phase === 'packing' ? crew.phase : '';
      put(word, hit ? hit.text : note); if (word.className !== (hit ? hit.result : '')) word.className = hit ? hit.result : '';
      if (tag.up) { const m = replay.muster(id, t), share = `${m.n ? Math.round(clamp(m.up / m.n, 0, 1) * 100) : 0}%`; if (tag.up.style.width !== share) tag.up.style.width = share; }
    }
    if (now - this.sorted > SORT_MS) { this.sorted = now; this._sort(); }
    const wide = names && camera.distance > PLACES_FROM;
    for (const place of this.places) if (!wide || !this._place(place, place.at, w, high)) place.node.hidden = true;
  }

  _class(tag, cls) { if (tag.cls !== cls) { tag.cls = cls; tag.node.className = cls; tag.node.style.zIndex = String(tag.rank); } }

  /** Which labels have room: the most important first. One that had room keeps it until another is well over it. */
  _sort() {
    const shown = this.units.filter((tag) => !tag.off).sort((p, q) => q.rank - p.rank || p.tight - q.tight || (p.id < q.id ? -1 : 1)), taken = [];
    for (const tag of shown) {
      const give = tag.tight ? 0 : 5;
      tag.tight = taken.some((o) => Math.abs(o.x - tag.x) < (WIDE + (o.tight ? SMALL : WIDE)) / 2 - give && Math.abs(o.y - tag.y) < HIGH - give);
      taken.push(tag);
    }
  }
}
