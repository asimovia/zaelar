// Cycling — the home's stylesheet and its sheets (./home.js, ./sheet.js). Same aliases and atoms as styles.js.
// Three figure sizes only; every control at least 48 px tall, Start 64; a sheet slides up inside the CARD. The heights
// are `height`, not `min-height`: the phone shell floors every control's min-height (44 px) with a stronger selector.

export const HOME_CSS = `
  .hb-cycling .cy-start{height:64px;font-size:1.125rem}
  .hb-cycling .cy-empty{text-align:center;color:var(--cy-muted)}
  .hb-cycling .cy-hchips{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--cy-2)}
  .hb-cycling .cy-chip{height:56px;min-width:0;display:flex;flex-direction:column;align-items:flex-start;justify-content:center;gap:2px;
    padding:var(--cy-2) var(--cy-3);border-radius:var(--cy-rm);background:var(--cy-card);border:1px solid var(--cy-line2);color:var(--cy-ink);
    cursor:pointer;text-align:left;font:inherit}
  .hb-cycling .cy-chip:hover{background:var(--cy-hover)}
  .hb-cycling .cy-chip-k{font-size:.75rem;font-weight:700;text-transform:uppercase;letter-spacing:.5px;color:var(--cy-muted)}
  .hb-cycling .cy-chip-v{max-width:100%;font-size:var(--fs-caption,.8125rem);font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-cycling .cy-chip.is-on{border-color:color-mix(in srgb,var(--cy-ok) 45%,transparent)}
  .hb-cycling .cy-chip.is-on .cy-chip-k::after{content:" ●";color:var(--cy-ok)}
  .hb-cycling .cy-chip.is-off .cy-chip-v{color:var(--cy-muted)}
  .hb-cycling .cy-zline{height:52px;display:flex;align-items:center;gap:var(--cy-3);width:100%;padding:var(--cy-2) var(--cy-4);
    border-radius:var(--cy-r);background:var(--cy-card);border:1px solid var(--cy-line2);color:var(--cy-ink);cursor:pointer;text-align:left;font:inherit}
  .hb-cycling .cy-zline:hover{background:var(--cy-hover)}
  .hb-cycling .cy-zline-v{flex:1;min-width:0;font-weight:800;font-variant-numeric:tabular-nums;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-cycling .cy-hsec{display:flex;flex-direction:column;gap:var(--cy-2);min-width:0}
  .hb-cycling .cy-hsec[hidden],.hb-cycling .cy-hrow[hidden],.hb-cycling .cy-note[hidden],.hb-cycling .cy-toast[hidden],
    .hb-cycling .cy-card[hidden],.hb-cycling .cy-lt[hidden],.hb-cycling .cy-pillbar[hidden],.hb-cycling .cy-hchips[hidden],
    .hb-cycling .cy-zline[hidden],.hb-cycling .cy-muted[hidden]{display:none}
  .hb-cycling .cy-hsec-head{display:flex;align-items:center;justify-content:space-between;gap:var(--cy-2);min-width:0}
  .hb-cycling .cy-lights{display:grid;grid-template-columns:repeat(auto-fit,minmax(96px,1fr));gap:var(--cy-2)}
  .hb-cycling .cy-lt{display:flex;align-items:center;gap:var(--cy-2);padding:var(--cy-2) var(--cy-3);border-radius:var(--cy-rm);background:var(--cy-card);
    border:1px solid var(--cy-line2);min-width:0}
  .hb-cycling .cy-lt-t{display:flex;flex-direction:column;min-width:0}
  .hb-cycling .cy-lt-v{font-size:var(--fs-caption,.8125rem);font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-cycling .cy-week{background:var(--cy-card);border:1px solid var(--cy-line2);border-radius:var(--cy-r);padding:var(--cy-3) var(--cy-4)}
  .hb-cycling .cy-wfigs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:var(--cy-2)}
  .hb-cycling .cy-wfig{display:flex;flex-direction:column;min-width:0}
  .hb-cycling .cy-wfig-n{font-size:1.375rem;font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-.5px;white-space:nowrap}
  .hb-cycling .cy-bars{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:var(--cy-1);height:64px;align-items:end}
  .hb-cycling .cy-bar{height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:2px}
  .hb-cycling .cy-bar-f{display:block;width:100%;max-width:24px;border-radius:4px 4px 2px 2px;background:var(--cy-accent);min-height:2px;
    transition:height 180ms ease}
  .hb-cycling .cy-bar-d{font-size:.75rem;color:var(--cy-muted)}
  .hb-cycling .cy-rowbtn.cy-card{background:var(--cy-card);border:1px solid var(--cy-line2);padding:var(--cy-3) var(--cy-4);min-height:48px;margin:0}
  .hb-cycling .cy-hseg{display:flex;align-items:baseline;gap:var(--cy-3)}
  .hb-cycling .cy-hseg-n{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-cycling .cy-hseg-pr{font-variant-numeric:tabular-nums;color:var(--cy-muted);font-size:var(--fs-caption,.8125rem)}
  .hb-cycling .cy-hseg-d{font-variant-numeric:tabular-nums;font-weight:700;color:var(--cy-risk);font-size:var(--fs-caption,.8125rem)}
  .hb-cycling .cy-hseg-d.is-pr{color:var(--cy-gold)}
  .hb-cycling .cy-pillbar{flex:none;display:block}
  .hb-cycling .cy-recpill{width:100%;height:48px;display:flex;align-items:center;justify-content:center;gap:var(--cy-2);border-radius:999px;cursor:pointer;
    background:color-mix(in srgb,var(--cy-risk) 16%,transparent);border:1px solid color-mix(in srgb,var(--cy-risk) 50%,transparent);
    color:var(--cy-ink);font:inherit;font-weight:700}
  .hb-cycling .cy-recdot{width:10px;height:10px;border-radius:50%;background:var(--cy-risk);animation:cy-rec 1.4s ease-in-out infinite}
  @keyframes cy-rec{50%{opacity:.35}}
  .hb-cycling .cy-scrim{position:absolute;inset:0;z-index:5;display:flex;align-items:flex-end;background:color-mix(in srgb,var(--cy-dark) 55%,transparent);
    border-radius:var(--cy-r);overflow:hidden;outline:none}
  .hb-cycling .cy-sheet{width:100%;max-height:85%;overflow:auto;overscroll-behavior:contain;background:var(--cy-bg);border-top:1px solid var(--cy-line);
    border-radius:var(--cy-r) var(--cy-r) 0 0;padding:var(--cy-3) var(--cy-4) var(--cy-4);display:flex;flex-direction:column;gap:var(--cy-3);
    animation:cy-up 180ms ease-out}
  .hb-cycling .cy-sheet-head{display:flex;align-items:center;justify-content:space-between;gap:var(--cy-2)}
  .hb-cycling .cy-sheet-body{display:flex;flex-direction:column;gap:var(--cy-3);min-width:0}
  @keyframes cy-up{from{transform:translateY(24px);opacity:0}}
  @media (prefers-reduced-motion: reduce){.hb-cycling .cy-sheet,.hb-cycling .cy-recdot,.hb-cycling .cy-bar-f{animation:none;transition:none}}
  .hb-cycling .cy-zone-vals{display:flex;gap:var(--cy-2)}
  .hb-cycling .cy-zone-val{display:flex;flex-direction:column;gap:var(--cy-1)}
  .hb-cycling .cy-zone-val input{width:64px;padding:var(--cy-1) var(--cy-2);text-align:center;font-weight:800;font-variant-numeric:tabular-nums;
    border-radius:var(--cy-rs);border:1px solid var(--cy-line);background:var(--cy-card2);color:var(--cy-ink);font-size:1rem}
  .hb-cycling .cy-presets{display:flex;gap:var(--cy-2);margin-top:var(--cy-3);flex-wrap:wrap}
  .hb-cycling .cy-pill{width:auto;background:var(--cy-card2);color:var(--cy-muted);border:1px solid var(--cy-line);font-size:var(--fs-caption,.8125rem);
    font-weight:500;padding:var(--cy-2) var(--cy-3);border-radius:999px;letter-spacing:.2px;cursor:pointer}
  .hb-cycling .cy-pill:hover{background:var(--cy-hover)}
  .hb-cycling .cy-pill.is-on{background:color-mix(in srgb,var(--cy-accent) 18%,transparent);border-color:color-mix(in srgb,var(--cy-accent) 55%,transparent);
    color:var(--cy-ink);font-weight:700}
  @container hbcyc (width >= 720px){
    .hb-cycling .cy-sheet{max-width:560px;margin:0 auto;border-radius:var(--cy-r)}
    .hb-cycling .cy-scrim{align-items:center}
  }
`;
