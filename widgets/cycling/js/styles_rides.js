// Cycling — the list of rides (./history.js). Same aliases and atoms as styles.js. A row is 72 px (`height`: the phone
// shell floors min-height); the filters are a block and two grids, so the shell's touch floor never wraps them.

export const RIDES_CSS = `
  .hb-cycling .cy-rfilters{display:block}
  .hb-cycling .cy-rfilters>*+*{margin-top:var(--cy-2)}
  .hb-cycling .cy-rsearch{width:100%;box-sizing:border-box;height:48px;padding:0 var(--cy-3);border-radius:var(--cy-rm);
    background:var(--cy-card);border:1px solid var(--cy-line2);color:var(--cy-ink);font:inherit}
  .hb-cycling .cy-rchips{display:flex;flex-wrap:wrap;gap:var(--cy-2)}
  .hb-cycling .cy-rchips .cy-pill{flex:1 0 auto;height:44px}   /* as wide as its word: the label is one line, the height a constant */
  .hb-cycling .cy-rselects{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:var(--cy-2)}
  .hb-cycling .cy-rselects select{width:100%;height:44px}
  .hb-cycling .cy-rcount{font-size:var(--fs-caption,.8125rem)}
  .hb-cycling .cy-rmonth{display:flex;justify-content:space-between;align-items:baseline;gap:var(--cy-2);flex-wrap:wrap;
    padding:var(--cy-3) var(--cy-1) var(--cy-1)}
  .hb-cycling .cy-rmonth strong{display:inline-block}.hb-cycling .cy-rmonth strong::first-letter{text-transform:uppercase}
  .hb-cycling .cy-rmonth span{font-size:var(--fs-caption,.8125rem)}
  .hb-cycling .cy-rrow{display:grid;grid-template-columns:minmax(0,1fr) 48px;align-items:center;margin-top:var(--cy-2);
    background:var(--cy-card);border:1px solid var(--cy-line2);border-radius:var(--cy-r)}
  .hb-cycling .cy-ropen{display:grid;grid-template-columns:56px minmax(0,1fr) auto;align-items:center;gap:var(--cy-3);
    padding:var(--cy-2) 0 var(--cy-2) var(--cy-2)}   /* 72 px from the 56 px thumb; a name on two lines makes it taller */
  .hb-cycling .cy-rthumb{width:56px;height:56px;border-radius:var(--cy-rm);background:var(--cy-card2)}
  .hb-cycling .cy-rthumb path{fill:none;stroke:var(--cy-accent);stroke-width:4;stroke-linejoin:round;stroke-linecap:round}
  .hb-cycling .cy-rtext{min-width:0}
  .hb-cycling .cy-rtext>*{display:block}
  .hb-cycling .cy-rmarks{display:flex;flex-direction:column;align-items:flex-end;gap:var(--cy-1)}
  .hb-cycling .cy-rkind svg{width:16px;height:16px;color:var(--cy-muted)}
  .hb-cycling .cy-rmenu{height:72px;width:48px;font-size:1.25rem}
  .hb-cycling .cy-rename{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:var(--cy-2);margin-bottom:var(--cy-3)}
  .hb-cycling .cy-rename input{width:100%;box-sizing:border-box;height:48px}
  .hb-cycling .cy-rename .cy-btn2{width:auto;height:48px}
  .hb-cycling .cy-rmore{width:100%;height:48px;margin-top:var(--cy-3)}
`;
