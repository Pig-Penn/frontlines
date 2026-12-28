// A camera on a leash: it looks at a point of the ground from some way off.
// Left drag turns, right drag (or Shift) moves, the wheel zooms, two fingers do
// both, and W A S D and Q E work as well. It can follow a machine.

import * as THREE from '../vendor/three.module.min.js';

const NEAREST = 6, FURTHEST = 1500;

export class Camera {
  constructor(element, ground) {
    Object.assign(this, { element, ground });
    this.view = new THREE.PerspectiveCamera(42, 1, 0.5, 6000);
    this.view.up.set(0, 0, 1);
    this.target = new THREE.Vector3(ground.size / 2, ground.size / 2, ground.height(ground.size / 2, ground.size / 2));
    this.want = this.target.clone();        // where it is going; it glides there
    this.distance = this.wantDistance = 900;
    this.yaw = this.wantYaw = -Math.PI / 2;  // looking north
    this.pitch = this.wantPitch = 0.62;
    this.follow = null;
    this.onClick = () => {}; this.onLetGo = () => {}; this.onHand = () => {};       // `onHand`: somebody moves it
    this.keys = new Set();
    this._listen();
  }

  _listen() {
    const el = this.element, points = new Map();
    let moved = 0, spread = 0;
    el.addEventListener('contextmenu', (e) => e.preventDefault());
    el.addEventListener('pointerdown', (e) => {
      el.setPointerCapture(e.pointerId);
      points.set(e.pointerId, [e.clientX, e.clientY]);
      if (points.size === 1) moved = 0;
      spread = 0;
    });
    el.addEventListener('pointermove', (e) => {
      const p = points.get(e.pointerId);
      if (!p) return;
      const dx = e.clientX - p[0], dy = e.clientY - p[1];
      points.set(e.pointerId, [e.clientX, e.clientY]);
      moved += Math.abs(dx) + Math.abs(dy);
      if (points.size === 2) {
        const [a, b] = [...points.values()], now = Math.hypot(a[0] - b[0], a[1] - b[1]);
        if (spread) { this.onHand(); this.zoom(spread / now); }
        spread = now;
        this.pan(dx / 2, dy / 2);
      } else if (e.buttons & 6 || e.shiftKey) this.pan(dx, dy);
      else this.turn(dx, dy);
    });
    const up = (e) => {
      const click = points.size === 1 && moved < 5 && e.type === 'pointerup' && e.button === 0;
      points.delete(e.pointerId);
      if (click) this.onClick(e);
    };
    el.addEventListener('pointerup', up);
    el.addEventListener('pointercancel', up);
    el.addEventListener('wheel', (e) => { e.preventDefault(); this.onHand(); this.zoom(Math.exp(Math.max(-1, Math.min(1, e.deltaY * (e.deltaMode ? 0.05 : 0.0016))))); }, { passive: false });
    const typing = (e) => e.target && /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) && e.target.type !== 'range';
    window.addEventListener('keydown', (e) => { if (!typing(e) && !e.ctrlKey && !e.metaKey && !e.altKey && 'wasdqe'.includes(e.key.toLowerCase())) this.keys.add(e.key.toLowerCase()); });
    window.addEventListener('keyup', (e) => this.keys.delete(e.key.toLowerCase()));
    window.addEventListener('blur', () => this.keys.clear());
  }

  turn(dx, dy) {
    if (dx || dy) this.onHand();
    this.wantYaw -= dx * 0.005;
    this.wantPitch = Math.min(1.5, Math.max(0.04, this.wantPitch + dy * 0.004));
  }

  pan(dx, dy) {
    this.onHand();
    if (this.follow) { this.follow = null; this.onLetGo(); }
    const k = this.distance / this.element.clientHeight * 0.85, c = Math.cos(this.yaw), s = Math.sin(this.yaw);
    const along = dy * k / Math.max(0.35, Math.sin(this.pitch)), across = -dx * k;
    this._move(-c * along - s * across, -s * along + c * across);
  }

  _move(x, y) {
    const size = this.ground.size;
    this.want.x = Math.min(size + 50, Math.max(-50, this.want.x + x));
    this.want.y = Math.min(size + 50, Math.max(-50, this.want.y + y));
    this.want.z = this.ground.height(this.want.x, this.want.y);
  }

  zoom(k) { this.wantDistance = Math.min(FURTHEST, Math.max(NEAREST, this.wantDistance * k)); }

  /** Glide to a place. */
  go(x, y, distance = null) {
    this.want.set(x, y, this.ground.height(x, y));
    if (distance) this.wantDistance = distance;
  }

  /** Be there at once. */
  settle() {
    this.target.copy(this.want); this.distance = this.wantDistance; this.yaw = this.wantYaw; this.pitch = this.wantPitch;
  }

  /** `at` is where the followed machine is now, if one is followed; `jump` is how far it may go between two pictures. */
  update(dt, at, jump = 12) {
    if (this.follow && at) {
      const next = new THREE.Vector3(at[0], at[1], at[2] + 0.8);
      // Move with the machine, so that it does not slip out of the glide.
      if (this.last && this.last.distanceTo(next) < jump) { this.target.add(next).sub(this.last); }
      this.last = next.clone(); this.want.copy(next);
    } else this.last = null;
    const step = Math.min(0.1, dt) * Math.max(20, this.distance) * 0.9, k = this.keys;
    const along = (k.has('w') ? 1 : 0) - (k.has('s') ? 1 : 0), across = (k.has('d') ? 1 : 0) - (k.has('a') ? 1 : 0);
    if (along || across || k.has('q') || k.has('e')) this.onHand();
    if (along || across) {
      if (this.follow) { this.follow = null; this.onLetGo(); }
      const c = Math.cos(this.yaw), s = Math.sin(this.yaw);
      this._move((-c * along - s * across) * step, (-s * along + c * across) * step);
    }
    this.wantYaw += ((k.has('q') ? 1 : 0) - (k.has('e') ? 1 : 0)) * dt * 1.4;
    const ease = 1 - Math.exp(-dt * 7);
    this.target.lerp(this.want, ease);
    this.distance *= Math.pow(this.wantDistance / this.distance, ease);
    this.yaw += (this.wantYaw - this.yaw) * ease;
    this.pitch += (this.wantPitch - this.pitch) * ease;
    const flat = Math.cos(this.pitch) * this.distance, p = this.view.position;
    p.set(this.target.x + Math.cos(this.yaw) * flat, this.target.y + Math.sin(this.yaw) * flat, this.target.z + Math.sin(this.pitch) * this.distance);
    p.z = Math.max(p.z, this.ground.height(p.x, p.y) + 1.2);
    this.view.near = Math.min(4, Math.max(0.3, this.distance * 0.02));
    this.view.lookAt(this.target);
    this.view.updateProjectionMatrix();
  }

  resize(width, height) { this.view.aspect = width / Math.max(1, height); this.view.updateProjectionMatrix(); }
}
