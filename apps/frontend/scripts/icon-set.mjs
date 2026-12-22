// The app's icon set (v3): solid shapes on a 24 grid, after a Braun product-icon sheet.
// Circles, rectangles, lines and dots in ink; cut-outs show what is behind the icon; one
// orange dot marks the live part of a few. The approved v3 canvas drew most of them
// (queue to people below); the rest are drawn the same way.
//
// DRAWINGS holds each drawing once. ICONS maps every icon file the app imports
// (components/ui/icons/<file>.tsx) to a drawing, so the file and export names the app
// already uses stay, and several files can share one drawing. `npm run icons` compiles
// them (scripts/generate-icons.mjs).
import {
  arcBand,
  circle,
  cross,
  cut,
  discSlice,
  frame,
  line,
  poly,
  polyline,
  rect,
  ring,
} from './icon-geometry.mjs';

/** @typedef {{ shapes: unknown[], accent?: unknown[] }} Drawing */

/** @type {Record<string, Drawing>} */
export const DRAWINGS = {
  // ------------------------------------------------------------- from the v3 canvas
  queue: {
    shapes: [rect(8.5, 4.5, 13, 3), rect(8.5, 10.5, 13, 3), rect(8.5, 16.5, 13, 3)],
    accent: [circle(4, 6, 2.4)],
  },
  tracker: {
    shapes: [frame(2.5, 3.5, 19, 17, 2), rect(6, 7, 3, 10), rect(10.5, 7, 3, 6), rect(15, 7, 3, 8)],
  },
  settings: {
    shapes: [circle(12, 12, 9.5), cut(line(12, 12, 17.6, 6.4, 2.4, { round: true }))],
  },
  page: {
    shapes: [
      rect(5, 2, 14, 20),
      cut(line(8, 7, 16, 7, 1.8), line(8, 11, 16, 11, 1.8), line(8, 15, 13, 15, 1.8)),
    ],
  },
  letter: {
    shapes: [
      rect(2, 5, 20, 14),
      cut(
        polyline(
          [
            [3, 6],
            [12, 13],
            [21, 6],
          ],
          2
        )
      ),
    ],
  },
  writing: {
    shapes: [
      poly([12, 2], [19, 13], [12, 22], [5, 13]),
      cut(line(12, 11.2, 12, 18, 1.8), circle(12, 9.5, 1.7)),
    ],
  },
  download: {
    shapes: [
      line(12, 3, 12, 13, 2.6),
      poly([6.5, 10.5], [12, 16], [17.5, 10.5]),
      rect(3, 18.5, 18, 3),
    ],
  },
  paste: {
    shapes: [
      rect(4, 4, 16, 18),
      // The clip: an ink outline whose inside is cut from the board under it too.
      frame(8.5, 2, 7, 4.5, 1.8),
      cut(rect(9.4, 4, 5.2, 1.6)),
      cut(line(7.5, 11, 16.5, 11, 1.8), line(7.5, 15, 13.5, 15, 1.8)),
    ],
  },
  model: {
    shapes: [rect(2, 6, 20, 13), cut(circle(8, 12.5, 3.6), circle(14.6, 12.5, 1.3))],
    accent: [circle(18.4, 12.5, 1.6)],
  },
  language: {
    // A globe: the disc cut by three parallels, drawn as the four bands between them.
    shapes: [
      discSlice(12, 12, 9.5, 2.5, 7.2),
      discSlice(12, 12, 9.5, 8.8, 11.2),
      discSlice(12, 12, 9.5, 12.8, 15.2),
      discSlice(12, 12, 9.5, 16.8, 21.5),
    ],
  },
  content: {
    shapes: [
      line(6, 3, 6, 21, 1.6),
      line(12, 3, 12, 21, 1.6),
      line(18, 3, 18, 21, 1.6),
      rect(3.5, 13.5, 5, 3.6),
      rect(15.5, 10, 5, 3.6),
    ],
    accent: [rect(9.5, 6, 5, 3.6)],
  },
  danger: {
    shapes: [
      poly([12, 2.5], [22, 20.5], [2, 20.5]),
      cut(rect(11, 8.5, 2, 6.5), circle(12, 17.4, 1.25)),
    ],
  },
  about: {
    shapes: [ring(12, 12, 9.5, 2), circle(12, 7.8, 1.6), rect(11, 10.5, 2, 7)],
  },
  refresh: {
    shapes: [arcBand(12, 12, 7, 0, 315, 2.6), poly([20.5, 3], [20.5, 10], [13.5, 10])],
  },
  back: {
    shapes: [line(21, 12, 9, 12, 2.6), poly([10.5, 5], [3, 12], [10.5, 19])],
  },
  plus: { shapes: [cross(12, 12, 16, 3)] },
  person: {
    shapes: [circle(9, 7.5, 4), 'M2 21c0-5 3-8 7-8s7 3 7 8z'],
    accent: [cross(19, 10.5, 7, 2)],
  },
  heart: {
    shapes: ['M12 21S3 15.5 3 9.2A4.7 4.7 0 0 1 12 6.6a4.7 4.7 0 0 1 9 2.6C21 15.5 12 21 12 21z'],
  },
  chat: {
    shapes: ['M3 4h18v13H10l-5 4v-4H3z', cut(circle(9, 10.5, 1.4), circle(15, 10.5, 1.4))],
  },
  undo: {
    shapes: [
      line(7, 10, 15.5, 10, 2.6),
      arcBand(15.5, 15, 5, -90, 90, 2.6),
      line(15.5, 20, 10, 20, 2.6),
      poly([9.5, 4], [3, 10], [9.5, 16]),
    ],
  },
  save: {
    // The shutter is a notch in the top edge, so it is part of the outline.
    shapes: [
      poly([3, 3], [7, 3], [7, 8], [15, 8], [15, 3], [17.5, 3], [21, 6.5], [21, 21], [3, 21]),
      cut(rect(6.5, 12.5, 11, 6)),
    ],
  },
  edit: {
    // A pencil whose ferrule is a gap: the cap and the body, split across x - y = 7.5.
    shapes: [
      poly([15.5, 3], [21, 8.5], [19.07, 10.43], [13.57, 4.93]),
      poly([12.43, 6.07], [17.93, 11.57], [9.5, 20], [4, 20], [4, 14.5]),
    ],
  },
  duplicate: {
    shapes: [
      rect(8.5, 8.5, 12.5, 12.5),
      polyline(
        [
          [5.5, 15.5],
          [3, 15.5],
          [3, 3],
          [15.5, 3],
          [15.5, 5.5],
        ],
        2
      ),
    ],
  },
  zoomIn: {
    shapes: [circle(10, 10, 7.5), line(15.5, 15.5, 21, 21, 3), cut(cross(10, 10, 7, 2))],
  },
  search: {
    shapes: [circle(10, 10, 7.5), line(15.5, 15.5, 21, 21, 3), cut(circle(10, 10, 4.6))],
  },
  zoomOut: {
    shapes: [circle(10, 10, 7.5), line(15.5, 15.5, 21, 21, 3), cut(line(6.5, 10, 13.5, 10, 2))],
  },
  eye: {
    shapes: [
      'M1.5 12S5.5 5 12 5s10.5 7 10.5 7-4 7-10.5 7S1.5 12 1.5 12z',
      cut(circle(12, 12, 4)),
      circle(12, 12, 1.8),
    ],
  },
  up: { shapes: [poly([12, 5.5], [20, 17], [4, 17])] },
  down: { shapes: [poly([12, 18.5], [4, 7], [20, 7])] },
  people: {
    shapes: [
      circle(8, 8, 3.4),
      'M2 20c0-4 2.6-6.6 6-6.6s6 2.6 6 6.6z',
      circle(16.5, 7.5, 2.8),
      'M15.2 13.2c.4-.1.9-.2 1.3-.2 3 0 5.5 2.4 5.5 6.2h-5.8c-.1-2.4-.4-4.4-1-6z',
    ],
  },

  // ------------------------------------------------------------- drawn to match
  left: { shapes: [poly([5.5, 12], [17, 4], [17, 20])] },
  upload: {
    shapes: [
      poly([6.5, 8.5], [12, 3], [17.5, 8.5]),
      line(12, 7, 12, 16, 2.6),
      rect(3, 18.5, 18, 3),
    ],
  },
  eyeClosed: {
    // A shut lid with three lashes.
    shapes: [
      'M2 10.5C6 15.5 18 15.5 22 10.5V12.9C18 17.9 6 17.9 2 12.9Z',
      line(12, 16, 12, 20.5, 2),
      line(6.5, 14.8, 4.8, 18.6, 2),
      line(17.5, 14.8, 19.2, 18.6, 2),
    ],
  },
  check: {
    shapes: [
      polyline(
        [
          [3.5, 12.5],
          [9, 18],
          [20.5, 6],
        ],
        3
      ),
    ],
  },
  checkCircle: {
    shapes: [
      circle(12, 12, 9.5),
      cut(
        polyline(
          [
            [7, 12.5],
            [10.5, 16],
            [17, 8.5],
          ],
          2.4
        )
      ),
    ],
  },
  close: { shapes: [line(5, 5, 19, 19, 3), line(19, 5, 5, 19, 3)] },
  alertCircle: {
    shapes: [circle(12, 12, 9.5), cut(rect(10.8, 6, 2.4, 8), circle(12, 17.3, 1.5))],
  },
  trash: {
    shapes: [
      rect(3, 4.5, 18, 2.6),
      rect(9.5, 2, 5, 3),
      poly([5.5, 8.5], [18.5, 8.5], [17.5, 22], [6.5, 22]),
      cut(rect(9, 11, 1.8, 8), rect(13.2, 11, 1.8, 8)),
    ],
  },
  link: {
    // Two chain links and the bar that joins them.
    shapes: [
      rect(1.5, 8, 11, 8, 4),
      cut(rect(3.5, 10, 7, 4, 2)),
      rect(11.5, 8, 11, 8, 4),
      cut(rect(13.5, 10, 7, 4, 2)),
      rect(8, 11, 8, 2),
    ],
  },
  key: {
    shapes: [
      circle(7.5, 12, 5),
      cut(circle(7.5, 12, 1.8)),
      rect(11.5, 10.75, 10.5, 2.5),
      rect(16.5, 13, 2, 3.5),
      rect(19.5, 13, 2.5, 2.5),
    ],
  },
  pulse: {
    shapes: [
      polyline(
        [
          [2, 12],
          [7, 12],
          [9.5, 6],
          [14.5, 18],
          [17, 12],
          [22, 12],
        ],
        2.2
      ),
    ],
  },
  signOut: {
    shapes: [
      polyline(
        [
          [11, 3.5],
          [3.5, 3.5],
          [3.5, 20.5],
          [11, 20.5],
        ],
        2.2
      ),
      line(8.5, 12, 16.5, 12, 2.6),
      poly([15.5, 6.5], [21.5, 12], [15.5, 17.5]),
    ],
  },
  external: {
    shapes: [
      polyline(
        [
          [10, 4],
          [4, 4],
          [4, 20],
          [20, 20],
          [20, 14],
        ],
        2.2
      ),
      line(10, 14, 17.5, 6.5, 2.6),
      poly([13, 3], [21, 3], [21, 11]),
    ],
  },
  more: { shapes: [circle(5, 12, 2.2), circle(12, 12, 2.2), circle(19, 12, 2.2)] },
  grip: {
    shapes: [9, 15].flatMap((x) => [5.5, 12, 18.5].map((y) => circle(x, y, 1.9))),
  },
  bullets: {
    shapes: [6, 12, 18].flatMap((y) => [circle(4.5, y, 2), rect(9, y - 1.25, 12.5, 2.5)]),
  },
  alignLeft: {
    shapes: [
      rect(3, 4, 18, 2.6),
      rect(3, 8.5, 12, 2.6),
      rect(3, 13, 18, 2.6),
      rect(3, 17.5, 12, 2.6),
    ],
  },
  bold: {
    // A B from two bowls, each a box with a half-round end.
    shapes: [
      'M5.5 3H12A4.4 4.4 0 0 1 12 11.8H5.5Z',
      'M5.5 11H13.5A5 5 0 0 1 13.5 21H5.5Z',
      cut(rect(8.5, 6, 4.5, 2.8), rect(8.5, 13.9, 6, 4.2)),
    ],
  },
  italic: {
    shapes: [
      rect(10, 3, 9, 2.6),
      rect(5, 18.4, 9, 2.6),
      poly([12.5, 4], [15.5, 4], [11.5, 20], [8.5, 20]),
    ],
  },
  underline: {
    shapes: [
      line(7, 3, 7, 11, 2.6),
      line(17, 3, 17, 11, 2.6),
      arcBand(12, 11, 5, 0, 180, 2.6),
      rect(4, 19.5, 16, 2.5),
    ],
  },
  spinner: { shapes: [arcBand(12, 12, 8.5, -60, 240, 3)] },
};

/**
 * Every icon file the app imports, by file name, and the drawing it shows. `mirror`
 * flips the drawing left to right. `rtl` marks an icon that points along the line
 * (back, forward, a collapsed caret): it flips again in a right-to-left page.
 * @type {Record<string, string | { drawing: string, mirror?: true, rtl?: true }>}
 */
export const ICONS = {
  'arrow-clockwise': 'refresh',
  'arrow-counter-clockwise': 'undo',
  'arrow-left': { drawing: 'back', rtl: true },
  'arrow-right': { drawing: 'back', mirror: true, rtl: true },
  'arrow-square-out': 'external',
  'arrows-clockwise': 'refresh',
  'caret-down': 'down',
  'caret-left': { drawing: 'left', rtl: true },
  'caret-right': { drawing: 'left', mirror: true, rtl: true },
  'caret-up': 'up',
  chats: 'chat',
  check: 'check',
  'check-circle': 'checkCircle',
  'clipboard-text': 'paste',
  copy: 'duplicate',
  'dots-six-vertical': 'grip',
  'dots-three': 'more',
  'download-simple': 'download',
  envelope: 'letter',
  'envelope-simple': 'letter',
  eye: 'eye',
  'eye-slash': 'eyeClosed',
  'file-icon': 'page',
  'file-text': 'page',
  'floppy-disk': 'save',
  gear: 'settings',
  'gear-six': 'settings',
  globe: 'language',
  'hand-heart': 'heart',
  info: 'about',
  key: 'key',
  link: 'link',
  'list-bullets': 'bullets',
  'list-numbers': 'queue',
  'magnifying-glass': 'search',
  'magnifying-glass-minus': 'zoomOut',
  'magnifying-glass-plus': 'zoomIn',
  'note-pencil': 'edit',
  'pencil-simple': 'edit',
  'pencil-simple-line': 'writing',
  plus: 'plus',
  pulse: 'pulse',
  robot: 'model',
  'sign-out': 'signOut',
  'sliders-horizontal': 'content',
  'spinner-gap': 'spinner',
  'squares-four': 'tracker',
  'text-align-left': 'alignLeft',
  'text-b': 'bold',
  'text-italic': 'italic',
  'text-underline': 'underline',
  trash: 'trash',
  'upload-simple': 'upload',
  'user-plus': 'person',
  'users-three': 'people',
  warning: 'danger',
  'warning-circle': 'alertCircle',
  x: 'close',
};
