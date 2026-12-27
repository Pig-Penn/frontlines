// Every plane that is drawn, in the game or not, for the tools and the tests: those of planes.js, which are in the game, the first faction's others
// (planes1.js) and the second faction's (planes2.js). A battle loads planes.js alone.

import { PLANES, enlist } from './planes.js';
import { BODIES1, PLANES1 } from './planes1.js';
import { BODIES2, LOADS2, PLANES2 } from './planes2.js';

enlist({ ...PLANES1, ...PLANES2 }, { ...BODIES1, ...BODIES2 }, LOADS2);

export const HANGAR = { ...PLANES, ...PLANES1, ...PLANES2 };
export { Plane3D, storeMesh } from './planes.js';
