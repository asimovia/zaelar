// widget-tile.js — the letter tile of a widget that has no icon of its own (every user-made one), for every list that
// draws widgets: the phone's Widgets page, the side panel's Apps tab and the apps window. It is the same black tile the
// built-in icons carry (widgets/ICONS.md), with the widget's initial in one of the icon set's seven hues, picked from
// its id so the same widget wears the same tile everywhere. The tile is black in both themes, so these are the DARK
// theme's --hb-c-* values (frontend/app/core/palette.css); a test holds them to that range.
export const TILE_HUES = ["#FFC21A", "#FF8A2A", "#22E58A", "#19D9C4", "#4C9AFF", "#AD75FF", "#FF66C4"];

const hash = (s) => { let h = 0; for (const ch of String(s || "")) h = (h * 31 + ch.charCodeAt(0)) >>> 0; return h; };

// `used` (a Set, one per rendered list) keeps two widgets of one list from wearing the same tile: a clash moves the hue on.
export function letterTile(w, used = null) {
  const glyph = String((w && (w.name || w.id)) || "?").trim().charAt(0).toUpperCase() || "?";
  let i = hash(w && w.id) % TILE_HUES.length;
  for (let n = 0; used && n < TILE_HUES.length && used.has(glyph + i); n++) i = (i + 1) % TILE_HUES.length;
  if (used) used.add(glyph + i);
  return { glyph, color: TILE_HUES[i] };
}
