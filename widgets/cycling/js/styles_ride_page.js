// Cycling — one ride's page (./ride_page.js). Same aliases and atoms as styles.js. The route's five colour bands go
// from the cool end to the hot end of the card's own palette (grey: no reading); the charts are lines over the card,
// one colour each; the strips (the figure picker, the page's parts) are tablists of plain buttons.

export const RIDE_PAGE_CSS = `
  .hb-cycling .cy-mchips,.hb-cycling .cy-ptabs{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:var(--cy-1);
    margin-top:var(--cy-2)}
  .hb-cycling .cy-mchip,.hb-cycling .cy-ptab{height:36px;min-width:0;padding:0 var(--cy-2);border-radius:var(--cy-rs);background:var(--cy-card2);
    color:var(--cy-muted);border:1px solid var(--cy-line2);font:inherit;font-size:var(--fs-caption,.8125rem);font-weight:700;
    overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hb-cycling .cy-mchip.is-on,.hb-cycling .cy-ptab.is-on{background:var(--cy-accent);color:var(--cy-dark);border-color:transparent}
  .hb-cycling .cy-ptabs{margin:var(--cy-3) 0}
  .hb-cycling .cy-band{stroke-width:5;fill:none;stroke-linecap:round;stroke-linejoin:round}
  .hb-cycling .cy-band-0{stroke:var(--cy-neutral)} .hb-cycling .cy-band-1{stroke:var(--cy-info)} .hb-cycling .cy-band-2{stroke:var(--cy-ok)}
  .hb-cycling .cy-band-3{stroke:var(--cy-gold)} .hb-cycling .cy-band-4{stroke:var(--cy-warn)} .hb-cycling .cy-band-5{stroke:var(--cy-risk)}
  .hb-cycling .cy-segline{stroke:var(--cy-violet);stroke-width:9;stroke-opacity:.45;fill:none;stroke-linecap:round}
  .hb-cycling .cy-cursor{fill:var(--cy-ink);stroke:var(--cy-dark);stroke-width:2}
  .hb-cycling .cy-stats-4{grid-template-columns:repeat(2,minmax(0,1fr))}
  .hb-cycling .cy-charts{display:block;touch-action:pan-y;user-select:none;-webkit-user-select:none}
  .hb-cycling .cy-chart+.cy-chart{margin-top:var(--cy-3)}
  .hb-cycling .cy-chart-head{display:flex;justify-content:space-between;gap:var(--cy-2);font-size:var(--fs-caption,.8125rem)}
  .hb-cycling .cy-chart-lbl{color:var(--cy-muted);font-weight:700} .hb-cycling .cy-chart-val{font-weight:800;font-variant-numeric:tabular-nums}
  .hb-cycling .cy-chart-km{color:var(--cy-muted);font-variant-numeric:tabular-nums;margin-bottom:var(--cy-2)}
  .hb-cycling .cy-chart-svg{display:block;width:100%;height:72px;background:var(--cy-card2);border-radius:var(--cy-rs);margin-top:var(--cy-1)}
  .hb-cycling .cy-chart-line{fill:none;stroke-width:2;vector-effect:non-scaling-stroke;stroke-linejoin:round}
  .hb-cycling .cy-ch-elev .cy-chart-line{stroke:var(--cy-ok)} .hb-cycling .cy-ch-speed .cy-chart-line{stroke:var(--cy-info)}
  .hb-cycling .cy-ch-hr .cy-chart-line{stroke:var(--cy-red)}
  .hb-cycling .cy-chart-rule{stroke:var(--cy-line3);stroke-width:1;vector-effect:non-scaling-stroke}
  .hb-cycling .cy-chart-dot{fill:var(--cy-ink)}
  .hb-cycling .cy-zbar.is-share{margin:var(--cy-2) 0} .hb-cycling .cy-zbar.is-share .cy-zseg{opacity:1}
  .hb-cycling .cy-zrow{display:grid;grid-template-columns:44px minmax(0,1fr) auto;gap:var(--cy-2);padding:var(--cy-1) 0;align-items:center}
  .hb-cycling .cy-zkey{border-radius:var(--cy-rs);text-align:center;font-weight:800;color:var(--cy-dark);font-size:.75rem;padding:2px 0}
  .hb-cycling .cy-sbars{display:flex;align-items:flex-end;gap:2px;height:64px;margin:var(--cy-2) 0}
  .hb-cycling .cy-sbar{flex:1 1 0;min-width:0;background:var(--cy-info);border-radius:2px 2px 0 0}
  .hb-cycling .cy-trim-line{font-weight:700;font-variant-numeric:tabular-nums;margin:var(--cy-2) 0}
  .hb-cycling .cy-trim-row{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--cy-2)}
  .hb-cycling .cy-trim-row>*{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  @container hbcyc (width >= 481px){ .hb-cycling .cy-stats-4{grid-template-columns:repeat(4,minmax(0,1fr))} }
`;
