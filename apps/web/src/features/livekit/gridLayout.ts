/** How many cameras one page holds and how they are arranged, from the size of the space they get. */

const PHONE_WIDTH = 600;
const MIN_TILE_WIDTH = 150;
const MIN_TILE_HEIGHT = 120;
const MAX_ON_PHONE = 6;
const MAX_ON_DESKTOP = 16;
/* the picture each tile should come close to: wide on a wide pane, square on a tall one */
const WIDE_PICTURE = 4 / 3;
const TALL_PICTURE = 1;

export interface Size {
  width: number;
  height: number;
}

export function tilesPerPage({ width, height }: Size): number {
  const columns = Math.max(1, Math.floor(width / MIN_TILE_WIDTH));
  const rows = Math.max(1, Math.floor(height / MIN_TILE_HEIGHT));
  const limit = width < PHONE_WIDTH ? MAX_ON_PHONE : MAX_ON_DESKTOP;
  return Math.min(limit, Math.max(2, columns * rows));
}

/** The number of columns that leaves the largest picture in every tile. */
export function gridShape(count: number, { width, height }: Size): { columns: number; rows: number } {
  const picture = width >= height ? WIDE_PICTURE : TALL_PICTURE;
  let best = { columns: 1, rows: Math.max(1, count) };
  let bestWidth = 0;
  for (let columns = 1; columns <= count; columns += 1) {
    const rows = Math.ceil(count / columns);
    const pictureWidth = Math.min(width / columns, (height / rows) * picture);
    if (pictureWidth > bestWidth) {
      best = { columns, rows };
      bestWidth = pictureWidth;
    }
  }
  return best;
}

/* the small tiles beside a pinned one: their height in a column, their width in a row, as in the stylesheet */
const STRIP_TILE_HEIGHT = 104;
const STRIP_TILE_WIDTH = 120;
const STRIP_GAP = 6;
const MAX_IN_STRIP = 6;

/** How many small tiles the strip has room for. It is a row when it is wider than it is tall. */
export function stripCapacity({ width, height }: Size): number {
  const isRow = width > height;
  const length = isRow ? width : height;
  const tile = isRow ? STRIP_TILE_WIDTH : STRIP_TILE_HEIGHT;
  const fit = Math.floor((length + STRIP_GAP) / (tile + STRIP_GAP));
  return Math.min(MAX_IN_STRIP, Math.max(2, fit));
}
