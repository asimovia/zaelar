// Cycling — the stylesheet of the live ride (./live.js): the strip of its three pages, the Data page (the speed huge,
// the figures, the heart rate on the five-zone bar), the Map page (follow-me, three zooms, the compact strip), the
// Ghost page (the gap huge, the segment bar with every earlier attempt on it), the two 64-px controls, and the two
// overlays (GPS countdown, save/discard) that cover the screen below its Back row. The bike-kind colours and the
// compare toggle are shared with the pages that list attempts. The giant figures are capped by the card's width.

export const RIDE_CSS = `
  .hb-cycling .cy-state{flex:none;font-size:.9375rem;font-weight:600;color:var(--cy-muted);text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-cycling .cy-state.is-warn{color:var(--cy-warn);font-weight:800}
  .hb-cycling .cy-segbar{flex:none;display:flex;flex-direction:column;gap:var(--cy-1);background:var(--cy-card2);border-radius:var(--cy-r);padding:var(--cy-1) var(--cy-2);cursor:pointer;min-width:0}
  .hb-cycling .cy-segbar[hidden]{display:none}
  .hb-cycling .cy-segrow{display:flex;align-items:center;gap:var(--cy-2);min-width:0}
  .hb-cycling .cy-segpills{display:flex;gap:var(--cy-1);flex:1 1 auto;min-width:0;overflow:hidden}
  .hb-cycling .cy-segpill{flex:none;max-width:100%;margin:0;padding:0 var(--cy-2);height:36px;border:0;border-radius:999px;background:transparent;
    color:var(--cy-muted);font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:pointer}
  .hb-cycling .cy-segpill.is-on{background:var(--cy-violet);color:var(--cy-dark)}
  .hb-cycling .cy-segmore{flex:none;align-self:center;color:var(--cy-muted);font-weight:700;white-space:nowrap}
  .hb-cycling .cy-seggap{flex:none;font-size:1.375rem;font-weight:900;font-variant-numeric:tabular-nums}
  .hb-cycling .cy-seggap.is-ahead{color:var(--cy-ok)} .hb-cycling .cy-seggap.is-behind{color:var(--cy-risk)}
  .hb-cycling .cy-segprog{height:3px;border-radius:2px;background:color-mix(in srgb,var(--cy-muted) 25%,transparent);overflow:hidden}
  .hb-cycling .cy-segprog > i{display:block;height:100%;background:var(--cy-violet)}
  .hb-cycling .is-dim{opacity:.4}
  .hb-cycling .cy-pages{display:flex;gap:var(--cy-1);flex:none;background:var(--cy-card2);border-radius:var(--cy-r);padding:var(--cy-1)}
  .hb-cycling .cy-page{flex:1;margin:0;padding:var(--cy-2);height:56px;background:transparent;color:var(--cy-muted);border:0;border-radius:var(--cy-rm);
    display:flex;align-items:center;justify-content:center;gap:var(--cy-2);cursor:pointer;font-weight:700}
  .hb-cycling .cy-page.cy-page-home{flex:none;width:44px;padding:0} .hb-cycling .cy-page-tabs{display:contents}
  .hb-cycling .cy-page-ico{display:flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:50%;transition:background var(--cy-t)}
  .hb-cycling .cy-page-ico svg{width:22px;height:22px}
  .hb-cycling .cy-page:hover .cy-page-ico{background:var(--cy-hover)}
  .hb-cycling .cy-page.is-on{color:var(--cy-ink)} .hb-cycling .cy-page.is-on .cy-page-ico{background:var(--cy-accent);color:var(--cy-dark)}
  .hb-cycling .cy-page.is-blink .cy-page-ico{animation:cy-tab-blink .7s ease-in-out infinite alternate}
  .hb-cycling .cy-page.is-approach .cy-page-ico{animation:cy-tab-approach .7s ease-in-out infinite alternate}
  @keyframes cy-tab-blink{to{box-shadow:0 0 0 4px color-mix(in srgb,var(--cy-violet) 45%,transparent)}}
  @keyframes cy-tab-approach{to{box-shadow:0 0 0 4px color-mix(in srgb,var(--cy-risk) 50%,transparent);background:color-mix(in srgb,var(--cy-risk) 18%,transparent)}}

  .hb-cycling .cy-live{display:flex;flex-direction:column;gap:var(--cy-2);min-height:0;height:100%}
  .hb-cycling .cy-live.is-over > :not(.cy-topbar):not(.cy-overlay){display:none !important}
  .hb-cycling .cy-lpage{display:flex;flex-direction:column;gap:var(--cy-2);flex:1 1 auto;min-height:0;overflow:hidden}
  /* The data page sizes its figures to the room it gets: the speed card takes what is left and its number is sized
     by that card's own box (container units), the other figures by the card's width. */
  .hb-cycling .cy-ldata{display:grid;grid-template-rows:minmax(0,1fr);grid-auto-rows:auto;align-content:stretch;container:hbld / size}
  @container hbld (height < 360px){
    .hb-cycling .cy-ldata .cy-rgrid{grid-template-columns:repeat(4,minmax(0,1fr))}
    .hb-cycling .cy-ldata .cy-rstat .cy-lbl{font-size:.6875rem;letter-spacing:.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .hb-cycling .cy-ldata .cy-rstat .cy-big,.hb-cycling .cy-ldata .cy-rstat .cy-big.is-long{font-size:min(1.375rem,5.4cqi)}
  }
  .hb-cycling .cy-ldata > [hidden]{display:none}

  .hb-cycling .cy-lspeed{background:var(--cy-card);border:1px solid var(--cy-line);border-radius:var(--cy-r);padding:var(--cy-2);text-align:center;
    container-type:size;min-height:0;display:flex;flex-direction:column;align-items:center;justify-content:center;overflow:hidden}
  .hb-cycling .cy-lspeed.is-paused{border-color:color-mix(in srgb,var(--cy-warn) 40%,transparent);background:color-mix(in srgb,var(--cy-warn) 6%,var(--cy-card))}
  .hb-cycling .cy-lspeed .cy-lbl{font-size:min(.9375rem,14cqh);letter-spacing:2px;margin-bottom:var(--cy-1)}
  .hb-cycling .cy-lspeed-num{font-weight:900;font-variant-numeric:tabular-nums;line-height:.9;display:inline-flex;align-items:baseline}
  .hb-cycling .cy-sp-int{font-size:min(8rem,34cqi,70cqh);letter-spacing:-.055em}
  .hb-cycling .cy-sp-dec{font-size:min(3.75rem,16cqi,33cqh);letter-spacing:-.04em;margin-left:2px;color:color-mix(in srgb,var(--cy-ink) 85%,transparent)}
  .hb-cycling .cy-big{font-size:min(2.875rem,12.5cqi);font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-.03em;line-height:1;margin-top:var(--cy-1);white-space:nowrap}
  .hb-cycling .cy-big.is-long{font-size:min(2rem,8.6cqi)}
  .hb-cycling .cy-unit{font-size:1.0625rem;color:var(--cy-muted);margin-left:3px;font-weight:600;letter-spacing:0}
  .hb-cycling .cy-rgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--cy-2)}
  .hb-cycling .cy-rstat{background:var(--cy-card);border:1px solid var(--cy-line2);border-radius:var(--cy-r);padding:var(--cy-1) var(--cy-2);text-align:center;min-width:0}
  .hb-cycling .cy-rstat .cy-lbl{font-size:.8125rem} .hb-cycling .cy-rstat .cy-big{font-size:min(2rem,8.4cqi);margin-top:0}
  .hb-cycling .cy-rstat .cy-big.is-long{font-size:min(1.625rem,6.8cqi)}
  .hb-cycling .cy-hrz{padding:var(--cy-2) var(--cy-3)}
  .hb-cycling .cy-hrz.cy-zone-in{border-color:color-mix(in srgb,var(--cy-info) 50%,transparent)}
  .hb-cycling .cy-hrz.cy-zone-below{border-color:color-mix(in srgb,var(--cy-warn) 50%,transparent)}
  .hb-cycling .cy-hrz.cy-zone-above{border-color:color-mix(in srgb,var(--cy-risk) 50%,transparent);animation:cy-zone-warn 1.5s ease-in-out infinite}
  @keyframes cy-zone-warn{50%{box-shadow:0 0 0 4px color-mix(in srgb,var(--cy-risk) 20%,transparent)}}
  .hb-cycling .cy-hrz-head{display:flex;align-items:center;justify-content:space-between;gap:var(--cy-2);margin-bottom:var(--cy-1);flex-wrap:nowrap;min-width:0}
  .hb-cycling .cy-hrz-word{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hb-cycling .cy-hr-mini{display:inline-flex;align-items:baseline;gap:var(--cy-1);font-weight:700}
  .hb-cycling .cy-hr-ico{font-size:1.5rem;color:var(--cy-red);line-height:1;animation:cy-beat 1.2s ease-in-out infinite}
  .hb-cycling .cy-hr-num{font-size:2rem;font-weight:900;font-variant-numeric:tabular-nums;letter-spacing:-2px;line-height:.85;color:var(--cy-red)}
  .hb-cycling .cy-zone-in .cy-hr-num{color:var(--cy-info)} .hb-cycling .cy-zone-below .cy-hr-num{color:var(--cy-warn)}
  .hb-cycling .cy-hr-unit{color:var(--cy-muted);font-size:.9375rem;font-weight:600}
  .hb-cycling .cy-hrz-word{font-size:.9375rem;font-weight:600;color:var(--cy-muted)}
  @keyframes cy-beat{20%{transform:scale(1.05)}40%{transform:scale(1)}}
  .hb-cycling .cy-zbar{position:relative;height:14px;border-radius:999px;overflow:hidden;background:color-mix(in srgb,var(--cy-ink) 7%,transparent)}
  .hb-cycling .cy-zseg{position:absolute;top:0;bottom:0;opacity:.55}
  .hb-cycling .cy-z1{background:var(--cy-neutral)} .hb-cycling .cy-z2{background:var(--cy-info)} .hb-cycling .cy-z3{background:var(--cy-ok)}
  .hb-cycling .cy-z4{background:var(--cy-warn)} .hb-cycling .cy-z5{background:var(--cy-risk)}
  .hb-cycling .cy-zband{position:absolute;top:0;bottom:0;border:2px solid var(--cy-ink);border-radius:999px;box-sizing:border-box}
  .hb-cycling .cy-zmark{position:absolute;top:0;bottom:0;width:4px;background:var(--cy-ink);transform:translateX(-50%);transition:left .5s ease}

  .hb-cycling .cy-livemap{position:relative;flex:1 1 auto;min-height:0;height:auto}
  .hb-cycling .cy-zooms{display:flex;gap:var(--cy-2);justify-content:center}
  .hb-cycling .cy-strip{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:var(--cy-2);flex:none}
  .hb-cycling .cy-strip > [hidden]{display:none}
  .hb-cycling .cy-strip .cy-gd{text-align:center}
  .hb-cycling .cy-gd{background:var(--cy-card);border:1px solid var(--cy-line);border-radius:var(--cy-r);padding:var(--cy-1);min-width:0;overflow:hidden}
  .hb-cycling .cy-gd-val{font-size:min(1.875rem,5.2cqi);font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-1px;line-height:1.05;margin-top:1px;white-space:nowrap}

  .hb-cycling .cy-ghead{display:flex;align-items:baseline;justify-content:space-between;gap:var(--cy-2)}
  .hb-cycling .cy-gname{font-size:1.375rem;font-weight:800;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hb-cycling .cy-ggap{text-align:center;font-size:min(5.5rem,24cqi);font-weight:900;font-variant-numeric:tabular-nums;letter-spacing:-.05em;line-height:1}
  .hb-cycling .cy-ggap.is-ahead{color:var(--cy-ok)} .hb-cycling .cy-ggap.is-behind{color:var(--cy-risk)}
  .hb-cycling .cy-gbar{position:relative;height:28px;border-radius:14px;background:color-mix(in srgb,var(--cy-ink) 7%,transparent)}
  .hb-cycling .cy-gbar-fill{position:absolute;left:0;top:0;bottom:0;border-radius:14px;background:linear-gradient(90deg,var(--cy-info) 0%,var(--cy-ok) 100%)}
  .hb-cycling .cy-gbar-me,.hb-cycling .cy-gdot{position:absolute;top:50%;transform:translate(-50%,-50%);border-radius:50%;transition:left .5s ease}
  .hb-cycling .cy-gbar-me{width:22px;height:22px;background:var(--cy-accent);border:3px solid var(--cy-ink);z-index:2}
  .hb-cycling .cy-gdot{width:14px;height:14px;border:2px solid var(--cy-ink);background:var(--cy-k,var(--cy-neutral))}
  .hb-cycling .cy-gdot.is-pr{box-shadow:0 0 0 3px var(--cy-violet)}
  .hb-cycling .cy-gres{text-align:center;font-weight:800;font-size:1.25rem}
  .hb-cycling .cy-k-pedal{--cy-k:var(--hb-c-teal,#2DD4BF)} .hb-cycling .cy-k-electric{--cy-k:var(--hb-c-amber,#FFC53D)} .hb-cycling .cy-k-none{--cy-k:var(--hb-c-grey,#8B98AC)}
  .hb-cycling .cy-kinds{display:flex;flex-direction:column;gap:var(--cy-1)}
  .hb-cycling .cy-kdot{display:inline-block;width:10px;height:10px;border-radius:50%;background:var(--cy-k,var(--cy-neutral));flex:none}
  .hb-cycling .cy-legend{display:flex;flex-wrap:wrap;gap:var(--cy-3);font-size:var(--fs-caption,.8125rem);color:var(--cy-muted)}
  .hb-cycling .cy-legend-it{display:inline-flex;align-items:center;gap:var(--cy-1)}
  .hb-cycling .cy-toggle{display:flex;align-items:center;gap:var(--cy-2);font-size:.875rem;color:var(--cy-ink)}
  .hb-cycling .cy-toggle input{width:18px;height:18px;accent-color:var(--cy-accent)}

  .hb-cycling .cy-actions{flex:none;display:grid;grid-template-columns:1fr 1fr;gap:var(--cy-2)}
  .hb-cycling .cy-actions[hidden]{display:none}
  .hb-cycling .cy-actions .cy-end{grid-column:1/-1}
  .hb-cycling .cy-actions .cy-xl{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  @container hbcyc (width >= 481px){ .hb-cycling .cy-actions{grid-template-columns:1fr .7fr 1fr} .hb-cycling .cy-actions .cy-end{grid-column:auto} }
  .hb-cycling .cy-xl{width:100%;padding:0 var(--cy-3);border-radius:var(--cy-r);font-weight:800;font-size:1.25rem;letter-spacing:.4px;border:1px solid transparent;
    text-align:center;height:56px;cursor:pointer;color:var(--cy-dark);transition:transform var(--cy-t),filter var(--cy-t)}
  .hb-cycling .cy-xl:hover{filter:brightness(1.08)} .hb-cycling .cy-xl:active{transform:scale(.98)}
  .hb-cycling .cy-pause{background:var(--cy-warn);border-color:var(--cy-warn)}
  .hb-cycling .cy-end{background:var(--cy-risk);border-color:var(--cy-risk);background-image:linear-gradient(90deg,color-mix(in srgb,var(--cy-ink) 35%,transparent),color-mix(in srgb,var(--cy-ink) 35%,transparent));
    background-size:0% 100%;background-repeat:no-repeat}
  .hb-cycling .cy-end{touch-action:none;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}
  .hb-cycling .cy-lap{background:var(--cy-card2);color:var(--cy-ink);border-color:var(--cy-line)}
  .hb-cycling .cy-lapline{font-weight:700;color:var(--cy-muted);text-align:center;margin-top:calc(-1 * var(--cy-2))}
  .hb-cycling .cy-end.is-holding{background-size:100% 100%;transition:background-size 1s linear}

  .hb-cycling .cy-overlay{flex:1 1 auto;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:var(--cy-5);text-align:center;
    padding:var(--cy-5) var(--cy-2);min-height:0;container:hbov / size}
  .hb-cycling .cy-cd-lbl{font-size:1.125rem;color:var(--cy-muted);letter-spacing:2px;text-transform:uppercase}
  .hb-cycling .cy-cd-num{font-size:min(13.75rem,60cqi);font-weight:900;line-height:1;font-variant-numeric:tabular-nums;animation:cy-cd-pop 1s ease-out infinite;
    text-shadow:0 0 40px color-mix(in srgb,var(--cy-accent) 50%,transparent)}
  .hb-cycling .cy-cd-hint{font-size:.875rem;color:var(--cy-muted)}
  @keyframes cy-cd-pop{0%{transform:scale(.85);opacity:.7}40%{transform:scale(1);opacity:1}}
  .hb-cycling .cy-end-inner{width:100%;max-width:520px;display:flex;flex-direction:column;gap:var(--cy-4)}
  .hb-cycling .cy-end-q{font-size:min(2.125rem,9cqi);font-weight:900;line-height:1.1;letter-spacing:-.5px}
  .hb-cycling .cy-end-sub{font-size:1.125rem;color:var(--cy-muted);line-height:1.3}
  .hb-cycling .cy-end-btn{width:100%;height:72px;padding:0 var(--cy-3);border-radius:var(--cy-r);border:0;font-size:min(2.125rem,9cqi);font-weight:900;letter-spacing:.5px;color:var(--cy-dark);
    cursor:pointer;transition:transform var(--cy-t),filter var(--cy-t)}
  .hb-cycling .cy-end-btn:hover{filter:brightness(1.08)} .hb-cycling .cy-end-btn:active{transform:scale(.98)}
  .hb-cycling .cy-end-save{background:var(--cy-ok)} .hb-cycling .cy-end-discard{background:var(--cy-risk)}
  .hb-cycling .cy-end-cancel{width:100%;height:60px;background:transparent;border:2px solid var(--cy-line3);color:var(--cy-ink);border-radius:var(--cy-r);padding:0 var(--cy-4);
    font-size:1.25rem;font-weight:700;cursor:pointer}
  .hb-cycling .cy-end-cancel:hover{background:var(--cy-hover)}
  @media (prefers-reduced-motion:reduce){ .hb-cycling *{animation:none !important;transition:none !important} }
`;
