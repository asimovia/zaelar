// Cycling — the card's stylesheet, injected once. The layout, hierarchy and sizes are the source app's (a phone-first
// screen: enormous figures while riding, cards and lists elsewhere); every colour is a theme token read through the
// `--cy-*` aliases below (each with its dark fallback), and the widths are container queries on the card itself —
// the phone is the base, a wider card gets the source's two-column faces. `cy-` prefixes everything of its own.
// This file: the aliases, the shared atoms, the menu and the history. The ride is in styles_ride.js, the pages
// (a ride, segments, the editor, the ranking, bikes, maps) in styles_pages.js.

import { RIDE_CSS } from "./styles_ride.js";
import { PAGES_CSS } from "./styles_pages.js";

const BASE_CSS = `
  .hb-cycling{--cy-ink:var(--hb-ink,#F2F4F7);--cy-muted:var(--hb-muted,#A7B0BE);--cy-bg:var(--hb-bg,#1F242B);--cy-card:var(--hb-bg-soft,#272D35);
    --cy-card2:var(--hb-bubble,#313740);--cy-hover:var(--hb-hover,#3C434F);--cy-line:var(--hb-line,rgba(255,255,255,.14));
    --cy-line2:var(--hb-line-subtle,rgba(255,255,255,.09));--cy-line3:var(--hb-line-strong,rgba(255,255,255,.24));--cy-accent:var(--hb-accent,#AE90FF);
    --cy-ok:var(--hb-ok,#3DDC97);--cy-warn:var(--hb-warn,#FFC53D);--cy-risk:var(--hb-risk,#FF7384);--cy-info:var(--hb-accent2,#2EC4FF);
    --cy-red:var(--hb-c-red,#FF6259);--cy-gold:var(--hb-c-amber,#FFC53D);--cy-violet:var(--hb-c-violet,#A47CFF);--cy-dark:var(--canvas,#16191E);
    --cy-neutral:var(--hb-neutral,#8B98AC);--cy-r:var(--hb-r-l,12px);--cy-rm:var(--hb-r-m,10px);--cy-rs:var(--hb-r-s,8px);
    --cy-1:var(--sp-1,4px);--cy-2:var(--sp-2,8px);--cy-3:var(--sp-3,12px);--cy-4:var(--sp-4,16px);--cy-5:var(--sp-5,24px);--cy-6:var(--sp-6,32px);
    --cy-ring:var(--hb-focus-ring,0 0 0 2px #AE90FF);--cy-t:var(--hb-t-fast,120ms);
    container:hbcyc/inline-size;font-family:var(--sans,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif);color:var(--cy-ink);
    width:100%;height:100%;min-height:0;box-sizing:border-box;display:flex;flex-direction:column;position:relative;font-size:1rem;
    line-height:var(--hb-lh-tight,1.35)}
  .hb-cycling .cy-frame{flex:1 1 auto;min-height:0;display:flex;flex-direction:column;gap:var(--cy-3);min-width:0}
  .hb-cycling .cy-body{flex:1 1 auto;min-height:0;min-width:0;overflow:auto;overflow-x:hidden;overscroll-behavior:contain;display:block}
  .hb-cycling .cy-screen{min-height:100%;display:flex;flex-direction:column;gap:var(--cy-3);min-width:0}
  .hb-cycling .cy-nav{display:flex;gap:var(--cy-1);flex:none;min-width:0;padding:var(--cy-1);border-radius:var(--cy-r);
    background:var(--cy-card);border:1px solid var(--cy-line2)}
  .hb-cycling .cy-nav[hidden]{display:none}
  .hb-cycling .cy-tab{flex:1 1 0;min-width:0;min-height:48px;margin:0;display:flex;flex-direction:column;align-items:center;justify-content:center;
    gap:2px;padding:var(--cy-1) var(--cy-2);background:transparent;border:0;border-radius:var(--cy-rm);color:var(--cy-muted);cursor:pointer;
    font-size:var(--fs-caption,.8125rem);font-weight:600;transition:background var(--cy-t),color var(--cy-t)}
  .hb-cycling .cy-tab:hover{background:var(--cy-hover)}
  .hb-cycling .cy-tab.is-on{background:color-mix(in srgb,var(--cy-accent) 18%,transparent);color:var(--cy-ink)}
  .hb-cycling .cy-tab-lbl{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hb-cycling .cy-tab-ico:empty{display:none}
  .hb-cycling .cy-tab-gear{flex:0 0 auto;min-width:48px} .hb-cycling .cy-tab-gear .cy-tab-lbl{display:none}
  .hb-cycling .cy-tab-gear .cy-tab-ico{font-size:1.25rem}
  .hb-cycling *{box-sizing:border-box}
  .hb-cycling button{font-family:inherit}
  .hb-cycling button:focus-visible,.hb-cycling input:focus-visible,.hb-cycling select:focus-visible{outline:none;box-shadow:var(--cy-ring)}
  .hb-cycling .cy-muted{font-size:var(--fs-caption,.8125rem);color:var(--cy-muted)}
  .hb-cycling .cy-note{font-size:var(--fs-caption,.8125rem);color:var(--cy-muted);text-align:center}
  .hb-cycling .cy-left{text-align:left} .hb-cycling .cy-warn{color:var(--cy-warn)}
  .hb-cycling .cy-h3{margin:var(--cy-3) 0 var(--cy-2);font-size:.875rem;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--cy-muted)}
  .hb-cycling .cy-h3.cy-flush{margin-top:0}
  .hb-cycling .cy-card{background:var(--cy-card);border:1px solid var(--cy-line2);border-radius:var(--cy-r);padding:var(--cy-4);min-width:0}
  .hb-cycling .cy-link{width:auto;background:transparent;border:0;border-radius:var(--cy-rs);color:var(--cy-ink);font-size:1.375rem;line-height:1;
    padding:var(--cy-2) var(--cy-3);cursor:pointer;flex:none}
  .hb-cycling .cy-link:hover{background:var(--cy-hover)} .hb-cycling .cy-link:disabled{opacity:.4;cursor:default}
  .hb-cycling .cy-link.cy-danger{color:var(--cy-risk)} .hb-cycling .cy-link.is-armed{font-size:var(--fs-caption,.8125rem);font-weight:700}
  .hb-cycling .cy-link.cy-sm{font-size:var(--fs-caption,.8125rem);font-weight:700;padding:var(--cy-1) var(--cy-2)}
  .hb-cycling .cy-link.cy-acc{color:var(--cy-accent)}
  .hb-cycling .cy-topbar{display:flex;align-items:center;gap:var(--cy-2);min-width:0}
  .hb-cycling .cy-h2{margin:0;flex:1;min-width:0;font-size:1.375rem;font-weight:600;letter-spacing:-.3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hb-cycling .cy-title-wrap{display:flex;align-items:center;gap:var(--cy-1);flex:1;min-width:0}
  .hb-cycling .cy-title{margin:0;font-size:1.0625rem;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
  .hb-cycling .cy-title-input{flex:1;min-width:0;padding:var(--cy-1) var(--cy-2);border-radius:var(--cy-rs);background:var(--cy-card2);
    border:1px solid var(--cy-line);color:var(--cy-ink);font-weight:700;font-size:1rem}
  .hb-cycling .cy-subtitle{font-size:var(--fs-caption,.8125rem);color:var(--cy-muted);margin:calc(-1*var(--cy-1)) var(--cy-1) 0}
  .hb-cycling .cy-subtitle::first-letter{text-transform:uppercase}
  .hb-cycling .cy-list{display:flex;flex-direction:column;gap:var(--cy-2)}
  .hb-cycling .cy-chips{display:flex;flex-wrap:wrap;gap:var(--cy-2);align-items:center}
  .hb-cycling .cy-row2{display:grid;grid-template-columns:1fr 1fr;gap:var(--cy-2)}
  .hb-cycling .cy-btn2{width:100%;min-height:48px;padding:var(--cy-3) var(--cy-4);border-radius:var(--cy-r);background:var(--cy-card2);color:var(--cy-ink);
    border:1px solid var(--cy-line);font-size:.9375rem;font-weight:600;cursor:pointer;transition:background var(--cy-t)}
  .hb-cycling .cy-btn2:hover{background:var(--cy-hover)} .hb-cycling .cy-btn2:disabled{opacity:.4;cursor:default}
  .hb-cycling .cy-cta{width:100%;min-height:48px;padding:var(--cy-3) var(--cy-4);border-radius:var(--cy-r);border:1px solid var(--cy-accent);background:var(--cy-accent);
    color:var(--cy-dark);font-size:1.0625rem;font-weight:700;letter-spacing:.5px;cursor:pointer;transition:filter var(--cy-t),transform var(--cy-t)}
  .hb-cycling .cy-cta:hover{filter:brightness(1.08)} .hb-cycling .cy-cta:active{transform:scale(.98)} .hb-cycling .cy-cta:disabled{opacity:.4;cursor:default}
  .hb-cycling .cy-toast{background:color-mix(in srgb,var(--cy-accent) 18%,transparent);border:1px solid color-mix(in srgb,var(--cy-accent) 55%,transparent);
    border-radius:var(--cy-rm);padding:var(--cy-2) var(--cy-3);font-weight:600;text-align:center}
  .hb-cycling .cy-pr-badge{font-size:.75rem;font-weight:700;color:var(--cy-gold);white-space:nowrap}
  .hb-cycling .cy-fig{font-variant-numeric:tabular-nums}

  .hb-cycling .cy-zone{padding:var(--cy-3) var(--cy-4)}
  .hb-cycling .cy-zone-head{display:flex;align-items:center;justify-content:space-between;gap:var(--cy-3);flex-wrap:wrap}
  .hb-cycling .cy-zone-head .cy-h3{margin:0}
  .hb-cycling .cy-zone-vals{display:flex;gap:var(--cy-2)}
  .hb-cycling .cy-zone-val{display:flex;flex-direction:column;gap:var(--cy-1)}
  .hb-cycling .cy-lbl{font-size:.75rem;color:var(--cy-muted);text-transform:uppercase;letter-spacing:1.2px;font-weight:700}
  .hb-cycling .cy-zone-val input{width:64px;padding:var(--cy-1) var(--cy-2);text-align:center;font-weight:800;font-variant-numeric:tabular-nums;
    border-radius:var(--cy-rs);border:1px solid var(--cy-line);background:var(--cy-card2);color:var(--cy-ink);font-size:1rem}
  .hb-cycling .cy-presets{display:flex;gap:var(--cy-2);margin-top:var(--cy-3);flex-wrap:wrap}
  .hb-cycling .cy-pill{width:auto;background:var(--cy-card2);color:var(--cy-muted);border:1px solid var(--cy-line);font-size:var(--fs-caption,.8125rem);
    font-weight:500;padding:var(--cy-2) var(--cy-3);border-radius:999px;letter-spacing:.2px;cursor:pointer}
  .hb-cycling .cy-pill:hover{background:var(--cy-hover)}
  .hb-cycling .cy-pill.is-on{background:color-mix(in srgb,var(--cy-accent) 18%,transparent);border-color:color-mix(in srgb,var(--cy-accent) 55%,transparent);
    color:var(--cy-ink);font-weight:700}
  .hb-cycling .cy-bikerow{display:flex;align-items:center;gap:var(--cy-2);flex-wrap:nowrap}
  .hb-cycling .cy-bikesel{flex:1 1 0;min-width:0;margin:0}
  .hb-cycling .cy-card > .cy-bikerow,.hb-cycling .cy-card > .cy-note,.hb-cycling .cy-card > .cy-lbl{margin-top:var(--cy-3)}
  .hb-cycling .cy-ready{padding:var(--cy-3) var(--cy-4)}
  .hb-cycling .cy-ready-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:var(--cy-2)}
  .hb-cycling .cy-ready-head strong{font-size:.875rem;letter-spacing:.2px}
  .hb-cycling .cy-ready-head .cy-link{font-size:.875rem;padding:var(--cy-1) var(--cy-2)}
  .hb-cycling .cy-ready-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--cy-2)}
  .hb-cycling .cy-rd{display:flex;align-items:center;gap:var(--cy-2);padding:var(--cy-2);border-radius:var(--cy-rm);background:var(--cy-card2);
    border:1px solid var(--cy-line);min-width:0}
  .hb-cycling .cy-rd-green{border-color:color-mix(in srgb,var(--cy-ok) 40%,transparent)}
  .hb-cycling .cy-rd-yellow{border-color:color-mix(in srgb,var(--cy-warn) 40%,transparent)}
  .hb-cycling .cy-rd-red{border-color:color-mix(in srgb,var(--cy-risk) 50%,transparent)}
  .hb-cycling .cy-rd-info{min-width:0;flex:1}
  .hb-cycling .cy-rd-title{font-size:.75rem;color:var(--cy-muted);text-transform:uppercase;letter-spacing:.4px}
  .hb-cycling .cy-rd-lbl{font-size:var(--fs-caption,.8125rem);font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-cycling .cy-light{font-size:.75rem;line-height:1;flex:none}
  .hb-cycling .cy-light-green{color:var(--cy-ok)} .hb-cycling .cy-light-yellow{color:var(--cy-warn)}
  .hb-cycling .cy-light-red{color:var(--cy-risk)} .hb-cycling .cy-light-gray{color:var(--cy-muted)}
  .hb-cycling .cy-cols{display:grid;grid-template-columns:minmax(0,1fr);gap:var(--cy-2) var(--cy-5)}
  .hb-cycling .cy-col{min-width:0}
  .hb-cycling .cy-col-head{display:flex;align-items:center;justify-content:space-between;gap:var(--cy-2)}
  .hb-cycling .cy-hrow{display:flex;align-items:center;gap:var(--cy-2);padding:var(--cy-3) var(--cy-4);margin-bottom:var(--cy-2)}
  .hb-cycling .cy-rowbtn{flex:1;min-width:0;text-align:left;background:transparent;border:0;color:inherit;font:inherit;cursor:pointer;padding:0;
    border-radius:var(--cy-rs);display:block}
  .hb-cycling .cy-row-top{display:flex;flex-wrap:wrap;align-items:baseline;gap:var(--cy-2)}
  .hb-cycling .cy-row-sub{font-size:var(--fs-caption,.8125rem);color:var(--cy-muted);margin-top:var(--cy-1)}
  .hb-cycling .cy-segcard{display:block;width:100%;text-align:left;background:var(--cy-card);border:1px solid var(--cy-line);border-radius:var(--cy-r);
    padding:var(--cy-3) var(--cy-4);margin-bottom:var(--cy-2);cursor:pointer;color:inherit;font:inherit;transition:border-color var(--cy-t),transform var(--cy-t)}
  .hb-cycling .cy-segcard:hover{border-color:var(--cy-line3)} .hb-cycling .cy-segcard:active{transform:scale(.99)}
  .hb-cycling .cy-segcard-t{font-weight:800;font-size:1.0625rem;letter-spacing:-.2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-bottom:var(--cy-2)}
  .hb-cycling .cy-segcard-v{display:flex;gap:var(--cy-4);flex-wrap:wrap}
  .hb-cycling .cy-scv{display:flex;align-items:baseline;gap:var(--cy-1)}
  .hb-cycling .cy-scv-n{font-size:1.5rem;font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-1px}
  .hb-cycling .cy-scv-u{font-size:.75rem;color:var(--cy-muted);text-transform:uppercase;letter-spacing:.5px;font-weight:700}
  .hb-cycling .cy-strap{display:flex;align-items:center;gap:var(--cy-3);width:100%;padding:var(--cy-3) var(--cy-4);border-radius:var(--cy-r);cursor:pointer;
    text-align:left;color:inherit;font:inherit;background:var(--cy-card);border:1px solid var(--cy-line)}
  .hb-cycling .cy-strap.is-on{background:color-mix(in srgb,var(--cy-ok) 12%,transparent);border-color:color-mix(in srgb,var(--cy-ok) 40%,transparent)}
  .hb-cycling .cy-strap:disabled{cursor:default}
  .hb-cycling .cy-strap-dot{width:12px;height:12px;border-radius:50%;background:var(--cy-muted);opacity:.6;flex:none}
  .hb-cycling .cy-strap.is-on .cy-strap-dot{background:var(--cy-ok);opacity:1;animation:cy-strap 1.4s ease-in-out infinite}
  .hb-cycling .cy-strap-txt{flex:1;min-width:0;display:flex;flex-direction:column}
  .hb-cycling .cy-strap:not(.is-on) strong{color:var(--cy-muted)}
  @keyframes cy-strap{50%{transform:scale(1.15)}}
  .hb-cycling .cy-hist{display:grid;grid-template-columns:50px minmax(0,1fr) auto auto;gap:var(--cy-2);align-items:center;background:var(--cy-card);
    border:1px solid var(--cy-line2);border-radius:var(--cy-r);padding:var(--cy-3) var(--cy-4)}
  .hb-cycling .cy-hist-time{font-variant-numeric:tabular-nums;color:var(--cy-muted);font-size:var(--fs-caption,.8125rem)}
  .hb-cycling .cy-hist-desc{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:.875rem}
  .hb-cycling .cy-hist-on{color:var(--cy-ok);font-weight:700;font-size:var(--fs-caption,.8125rem)}
  .hb-cycling .is-armed{color:var(--cy-risk)}
  @container hbcyc (width >= 720px){
    .hb-cycling .cy-cols{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
  }
  @container hbcyc (width >= 1024px){
    .hb-cycling .cy-frame{flex-direction:row;align-items:stretch}
    .hb-cycling .cy-nav{flex-direction:column;width:168px;align-self:flex-start}
    .hb-cycling .cy-tab{flex:none;flex-direction:row;justify-content:flex-start;padding:var(--cy-2) var(--cy-3);font-size:.9375rem}
    .hb-cycling .cy-tab-gear{min-width:0} .hb-cycling .cy-tab-gear .cy-tab-lbl{display:inline}
    .hb-cycling .cy-tab-gear .cy-tab-ico{font-size:1rem}
    .hb-cycling .cy-body{flex:1 1 0}
  }
`;

export function injectStyles() {
  if (document.getElementById("hb-cycling-css")) return;
  const s = document.createElement("style"); s.id = "hb-cycling-css"; s.textContent = BASE_CSS + RIDE_CSS + PAGES_CSS;
  document.head.appendChild(s);
}
