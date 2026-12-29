// The signs of the units, each drawn twice in a frame of 24 by 16: as a little silhouette, and as on a staff map (a cross for
// rifles, an oval for tracks, a chevron for guns against tanks, an arch for guns against planes). Both stand in the page and
// the theme shows one of them (--shape and --staff in themes.css). Their colour is the text's around them.

import { s } from './util.js';

const TRACK = 'M3 10.5H20.5L22 12L20 15H4.5L2 12.5Z';
const man = (x) => `M${x} 2.4A1.7 1.7 0 1 1 ${x} 5.8A1.7 1.7 0 1 1 ${x} 2.4ZM${x - 2} 6.6H${x + 2}L${x + 1.6} 10.4V15H${x - 1.6}V10.4Z`;
const wheel = (x, r = 2) => `M${x - r} 13A${r} ${r} 0 1 1 ${x + r} 13A${r} ${r} 0 1 1 ${x - r} 13Z`;

const SHAPES = {
  tank: `${TRACK}M2.5 7.5H18L20.5 9.9H2.5ZM7 3.6H13.5L15 7H6ZM14 4.6H23.5V5.7H14Z`,
  destroyer: `${TRACK}M2.5 8H18L20.5 9.9H2.5ZM5 4H11L14 7.5H4.5ZM12 5.2H24V6.4H12Z`,
  assault: `${TRACK}M3 5H14L20.5 9.9H2.5ZM14 6.4H21V8.2H14Z`,
  car: `M2 8L5 6.6H18L22 9V12H2ZM8 3.4H13.5L14.5 6.2H7ZM13.5 4.2H21V5.1H13.5Z${wheel(6.5)}${wheel(17.5)}`,
  gun: `M9 6H23V7.3H9ZM8.5 2.5H10.6V11H8.5ZM8 10L1.5 14.6L2.3 15.5L9.6 11Z${wheel(9.6, 2.6)}`,
  flak: 'M10.5 9L18.8 0.8L20 1.9L12.4 10ZM7 10H16L18.5 15H4.5Z',
  boat: 'M1.5 9.5H23L19.5 14.5H4.5ZM9 5H14V9H9ZM14 6H19V7H14ZM11 1.5H12V5H11Z',
  torpedo: 'M1.5 10H23.5L19 14.5H4ZM8 6.5H13V9.5H8ZM14 7.5H20V8.8H14Z',
  craft: 'M2 6.5H18.5L22.5 4L20.5 14H4Z',
  plane: 'M22.5 7.2V8.8L14.5 9.2L10.5 15H8.4L10 9.3L5 9.1L3.2 11.6H1.6L2.5 8L1.6 4.4H3.2L5 6.9L10 6.7L8.4 1H10.5L14.5 6.8Z',
  rifles: man(5.5) + man(12) + man(18.5),
  rockets: `${man(7)}M4 4.8L22 1.4L22.4 3L4.4 6.6Z${man(15)}`,
  at_rifle: `${man(6)}M6 8L23 6V7L6 9.6ZM15 7H16.2L14 14H12.8ZM17 7H18.2L20 14H18.8Z`,
  mg_team: 'M6 4.6H13V8.4H6ZM13 5.2H19.5V7.8H13ZM19.5 6H23.5V7H19.5ZM10 8.4L4.6 15H6.4L10.6 10L15 15H16.8L11.4 8.4Z',
  cavalry: 'M3 9C5 6 9 7 12 7L16 3L18 2L19 4L21 6L20 7.4L17.6 7L16.4 10L16.6 15H15L14 11H7.6L6 15H4.4L5 10L3.4 11.4Z',
  ship: 'M1.5 9.5H23L19.5 14.5H4.5ZM8 5H15V9H8ZM11 1.5H12.4V5H11Z',
};

const STAFF = {
  tank: 'M8 4H16A4 4 0 0 1 16 12H8A4 4 0 0 1 8 4Z',
  destroyer: 'M7 3H17A5 5 0 0 1 17 13H7A5 5 0 0 1 7 3ZM7 12.5L12 5L17 12.5',
  assault: 'M7 3H17A5 5 0 0 1 17 13H7A5 5 0 0 1 7 3ZM10.5 8H13.5',
  car: 'M3 11L21 3M7 13.5H7.1M17 13.5H17.1',
  gun: 'M4 14L12 3L20 14',
  flak: 'M4 14C4 1 20 1 20 14M12 14V7',
  boat: 'M2 8H22L18 13.5H6ZM12 8V3',
  torpedo: 'M2 8H22L18 13.5H6ZM7 4H17L14.5 2',
  craft: 'M3 5V13H18L21 5',
  plane: 'M12 1.5V14.5M2 8L12 5.5L22 8M9 14H15',
  rifles: 'M2 2L22 14M22 2L2 14',
  rockets: 'M5 14L12 3L19 14M12 3V14',
  at_rifle: 'M3 8H21M16 8L13 14M16 8L19 14',
  mg_team: 'M12 14V2M8.5 5.5L12 2L15.5 5.5M7 10.5H17',
  cavalry: 'M2 14L22 2',
  ship: 'M2 8H22L18 13.5H6ZM12 8V3',
};
// In a war guns are there against men first: a disc, as on its counters.
SHAPES.artillery = SHAPES.gun; STAFF.artillery = 'M12 4.8A3.2 3.2 0 1 1 12 11.2A3.2 3.2 0 1 1 12 4.8Z';

/** Both drawings of a kind, for an svg of one's own. */
export const signPaths = (kind) => [s('path', { class: 's-shape', d: SHAPES[kind] }), s('path', { class: 's-staff', d: STAFF[kind] })];

/** The sign as a small drawing. */
export function sign(kind, width = 24) {
  return s('svg', { class: 'sign', viewBox: '0 0 24 16', width, height: width * 2 / 3, 'aria-hidden': 'true' }, signPaths(kind));
}
