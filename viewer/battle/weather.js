// What use does to a machine: mud and dust low down, paint worn off its edges and
// chipped where it was hit, soot at the muzzle, soot and rust once it has burned.
// A new one shows none of it. How much there is comes in as plain numbers from 0
// to 1 (Replay.use counts them); its own number only says where it sits. All is
// worked out for each point of the surface from where that point is, with noise in
// the machine's own axes, so it lies still on the plate and needs no picture.
// Kit.geometry(GROUP...) gives a shape what this needs to know; one without it, as
// a man of the crew, stays clean and only darkens with the fire.

import * as THREE from '../vendor/three.module.min.js';

export const HULL = 0, TURRET = 1, GUN = 2, WHEEL = 3;      // the axes a shape is in
export const OPENINGS = 5, SCARS = 8;        // where fire comes out; hits round which the paint is chipped
const color = (c) => new THREE.Color(c);
const MUD = color('#6a5638'), DUST = color('#8d7c58'), METAL = color('#8b897f'), SOOT = color('#211e1b'), RUST = color('#63402a'), ASH = color('#857e75');

/** The values the shader reads, for one machine. `update` in Machine3D sets them. */
export function grime() {
  return {
    uMud: { value: 0 }, uWear: { value: 0 }, uPowder: { value: 0 }, uMuzzle: { value: 0 }, uSeed: { value: 0 }, uBurn: { value: 0 }, uDull: { value: 0 },
    uFloor: { value: 0 }, uLong: { value: 3 }, uTurret: { value: new THREE.Vector3() }, uGun: { value: new THREE.Vector3() },
    // Where fire comes out: (x, y, z, size) on the hull, and one on the turret. Size 0 is shut.
    uOpen: { value: Array.from({ length: OPENINGS }, () => new THREE.Vector4()) }, uLid: { value: new THREE.Vector4() },
    // Where it was hit: (x, y, z, size), the size below 0 on the turret and 0 for none.
    uScar: { value: Array.from({ length: SCARS }, () => new THREE.Vector4()) },
    uMudColor: { value: MUD }, uDust: { value: DUST }, uMetal: { value: METAL }, uSoot: { value: SOOT }, uRust: { value: RUST }, uAsh: { value: ASH },
  };
}

const HEAD_V = `
attribute vec4 edges; attribute vec4 grime;
uniform vec3 uTurret, uGun;
varying vec4 vEdge; varying vec4 vGrime; varying vec3 vPlace; varying vec3 vFace;
`;
const BODY_V = `
vEdge = edges * 8.0; vGrime = grime; vFace = normal;
float ofTurret = step(0.2, grime.y) * step(grime.y, 0.8), ofGun = step(0.5, grime.y) * step(grime.y, 0.8);
vPlace = position + uTurret * ofTurret + uGun * ofGun;
#ifdef USE_INSTANCING
  vPlace += instanceMatrix[3].xyz * 7.0;
#endif
`;
const HEAD_F = `
uniform float uMud, uWear, uPowder, uMuzzle, uSeed, uBurn, uDull, uFloor, uLong;
uniform vec4 uOpen[${OPENINGS}]; uniform vec4 uLid; uniform vec4 uScar[${SCARS}];
uniform vec3 uTurret, uMudColor, uDust, uMetal, uSoot, uRust, uAsh;
varying vec4 vEdge; varying vec4 vGrime; varying vec3 vPlace; varying vec3 vFace;
float gRand(vec3 p) { p = fract(p * vec3(0.1031, 0.1030, 0.0973)); p += dot(p, p.yxz + 33.33); return fract((p.x + p.y) * p.z); }
float gNoise(vec3 p) {
  p += 200.0 + uSeed;
  vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(gRand(i), gRand(i + vec3(1, 0, 0)), f.x), mix(gRand(i + vec3(0, 1, 0)), gRand(i + vec3(1, 1, 0)), f.x), f.y),
    mix(mix(gRand(i + vec3(0, 0, 1)), gRand(i + vec3(1, 0, 1)), f.x), mix(gRand(i + vec3(0, 1, 1)), gRand(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
/** 1 in an opening, 0 well away from it. Soot runs up from one further than down. */
float gNear(vec4 o, vec3 p) {
  if (o.w <= 0.0) return 0.0;
  vec3 d = p - o.xyz; d.z *= d.z > 0.0 ? 0.55 : 1.3;
  return 1.0 - smoothstep(o.w * 0.6, o.w * 1.9, length(d));
}
`;
const BODY_F = `
float grit = 0.0;
if (vGrime.w > 0.6) diffuseColor.rgb = mix(diffuseColor.rgb, uSoot, (vGrime.w > 0.9 ? 0.75 : 0.45) * uBurn);        // a man, or cloth
else {
  float paint = vGrime.x, turret = step(0.2, vGrime.y) * step(vGrime.y, 0.8), wheel = step(0.9, vGrime.y);
  float px = length(fwidth(vPlace)), near = 1.0 - smoothstep(0.015, 0.06, px);            // fine work fades out before it can flicker
  float broad = gNoise(vPlace * 1.7), middle = gNoise(vPlace * 6.0), fine = mix(0.5, gNoise(vPlace * 31.0), near);
  // Dirt greys the paint: a little more colour in it keeps the side as clear as before.
  vec3 c = max(mix(vec3(dot(diffuseColor.rgb, vec3(0.3, 0.59, 0.11))), diffuseColor.rgb, 1.0 + 0.3 * paint * max(uMud, uWear)), 0.0);
  // Faded in patches.
  float fade = 0.24 * uWear;
  c = mix(c, c * (1.0 + fade * 2.2 * (broad - 0.5)) + fade * 0.05 * smoothstep(0.55, 0.8, broad), paint);
  // Bare metal along the edges, and a little inside them where boots and hands go.
  float e = min(min(vEdge.x, vEdge.y), min(vEdge.z, vEdge.w)), reach = 0.01 + 0.07 * uWear * (0.3 + middle), some = smoothstep(0.0, 0.15, uWear);
  float worn = (1.0 - smoothstep(reach * 0.5, reach, e + 0.03 * (fine - 0.35))) * smoothstep(0.3, 0.55, middle - 0.25 + 0.6 * uWear);
  worn = max(worn, vGrime.w * 2.0 * smoothstep(0.62, 0.74, middle * 0.55 + fine * 0.45 - 0.1 + 0.22 * uWear));
  // Scuffs from bullets and splinters, all over.
  worn = max(worn, smoothstep(0.7, 0.76, gNoise(vPlace * 27.0) * 0.6 + middle * 0.4 - 0.1 + 0.13 * uWear)) * some;
  // Chipped to the metal round a hit, and scorched a little further out.
  float scorch = 0.0, ofTurret = step(0.5, turret);
  for (int i = 0; i < ${SCARS}; i++) {
    vec4 o = uScar[i]; float size = abs(o.w);
    if (size <= 0.0 || wheel > 0.5 || (o.w < 0.0 ? 1.0 : 0.0) != ofTurret) continue;
    float far = length(vPlace - o.xyz) / size + (middle - 0.5) * 0.5 + (fine - 0.5) * 0.7;
    worn = max(worn, 1.0 - smoothstep(0.75, 0.95, far)); scorch = max(scorch, 1.0 - smoothstep(0.7, 2.0, far));
  }
  c *= 1.0 - 0.4 * scorch * (1.0 - wheel);
  c = mix(c, mix(c * 1.7, uMetal, smoothstep(0.35, 0.8, fine)), worn * paint * near * 0.9 * (1.0 - 0.6 * uBurn));
  // Powder at the muzzle.
  if (vGrime.y > 0.5 && vGrime.y < 0.8) c = mix(c, uSoot, uPowder * smoothstep(uMuzzle - 0.6, uMuzzle - 0.05, vPlace.x) * (0.6 + 0.4 * middle));
  // Mud from the ground up, first on the running gear, higher at the tail, and dust on what faces up.
  float up = vPlace.z - uFloor, back = smoothstep(0.35, -1.0, vPlace.x / uLong) * (1.0 - wheel);
  float line = 0.12 + 0.98 * uMud + 0.45 * back * uMud;
  float mud = mix(1.0 - smoothstep(line * 0.55, line * 1.25, up + (broad - 0.5) * 0.5 + (middle - 0.5) * 0.35), 0.35 + 0.5 * smoothstep(0.3, 0.6, middle), wheel);
  mud *= (1.0 - turret) * mix(smoothstep(0.1, 0.45, uMud), smoothstep(0.0, 0.25, uMud), wheel) * (0.55 + 0.4 * uMud) * vGrime.z;
  mud = max(mud, (1.0 - turret) * vGrime.z * uMud * smoothstep(0.72, 0.8, fine * 0.5 + middle * 0.5 + 0.12 * back) * (1.0 - smoothstep(0.9, 1.9, up)) * 0.7);      // splashes
  float dust = uMud * vGrime.z * (0.09 + 0.28 * max(vFace.z, 0.0) * (1.0 - wheel)) * (0.5 + 0.5 * paint) * (0.45 + 0.75 * broad) * mix(0.75 + 0.5 * back, 0.4, turret);
  c = mix(c, uDust, clamp(dust, 0.0, 0.5));
  c = mix(c, uMudColor * (0.75 + 0.5 * fine), clamp(mud, 0.0, 0.88));
  grit = max(mud, dust);
  // A machine nobody is in any more: dull.
  c = mix(c, mix(vec3(dot(c, vec3(0.3, 0.59, 0.11))), c, 0.7) * 0.56, uDull);
  // Smoke has stained the plate round the hatches of one that was knocked out.
  float stained = smoothstep(0.5, 1.0, uDull) * (1.0 - wheel);
  if (max(uBurn, stained) > 0.0) {
    float hot = 0.0;
    if (turret > 0.5) hot = gNear(uLid, vPlace);
    else if (wheel < 0.5) for (int i = 0; i < ${OPENINGS}; i++) hot = max(hot, gNear(uOpen[i], vPlace));
    float torn = (middle - 0.5) * 0.3 + (fine - 0.5) * 0.22 + (gNoise(vPlace * 14.0) - 0.5) * 0.2;       // no smooth edges: it peels
    float ragged = (broad - 0.5) * 0.7 + torn * 1.4;
    // It begins at the openings and spreads; here and there the paint outlives it.
    float burnt = smoothstep(0.35, 0.75, uBurn * 1.25 - 0.55 * (1.0 - hot) + ragged * 0.6) * smoothstep(0.0, 0.15, uBurn);
    float left = (1.0 - hot) * smoothstep(0.56, 0.6, gNoise(vPlace * 1.1 + 40.0) + torn) * paint * 0.85;
    vec3 plate = mix(uRust * (0.6 + 0.8 * fine), uAsh * (0.55 + 0.5 * middle), smoothstep(0.4, 0.62, gNoise(vPlace * 2.6 + 80.0) + torn));
    plate = mix(plate, uSoot, clamp(0.26 + 0.6 * ragged + hot * 0.7, 0.0, 0.95));
    c = mix(c, mix(plate, mix(c, uSoot, 0.22), left), burnt);
    c = mix(c, uSoot, hot * max(smoothstep(0.1, 0.6, uBurn), 0.65 * stained) * (0.62 + 0.4 * middle));
    grit = max(grit, burnt);
  }
  diffuseColor.rgb = c;
}
`;

function weathered(shader) {
  shader.vertexShader = shader.vertexShader.replace('#include <common>', `#include <common>\n${HEAD_V}`).replace('#include <begin_vertex>', `#include <begin_vertex>\n${BODY_V}`);
  shader.fragmentShader = shader.fragmentShader.replace('#include <common>', `#include <common>\n${HEAD_F}`).replace('#include <color_fragment>', `#include <color_fragment>\n${BODY_F}`)
    .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, 1.0, grit);')
    .replace('#include <metalnessmap_fragment>', '#include <metalnessmap_fragment>\nmetalnessFactor *= 1.0 - grit;');
}

/** Paint that shows the values of `uniforms`. Every such material shares one program. */
export function weatheredMaterial(uniforms) {
  const m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.78, metalness: 0.18 });
  m.onBeforeCompile = (shader) => { Object.assign(shader.uniforms, uniforms); weathered(shader); };
  m.customProgramCacheKey = () => 'weathered';
  return m;
}

/** A track's links: a picture of their own, so only their colour changes. */
export function trackColor(out, mud, burn) {
  return out.setRGB(1, 1, 1).lerp(MUDDY, 0.75 * mud).lerp(RUSTY, 0.85 * burn);
}
const MUDDY = new THREE.Color(1.5, 1.12, 0.68), RUSTY = new THREE.Color(0.75, 0.4, 0.24);
/** A painted number darkens with the plate under it, but can still be read. */
export const numberColor = (out, mud, burn) => out.setRGB(1, 1, 1).lerp(DUST, 0.18 * mud).lerp(SOOT, 0.62 * burn);
