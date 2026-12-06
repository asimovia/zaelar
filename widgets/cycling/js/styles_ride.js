// Cycling — the stylesheet of the ride being recorded: the three icon tabs, the control pane (speedometer, the
// figures, heart rate against the zone, the two big buttons), the map pane with its overlay, the ghost pane (the
// 60/40 grid: the rivals' staff and the live figures) and the two full-pane overlays (GPS countdown, save/discard).
// The pane takes the height the card gives it (the root is `min-height:100%`): nothing is pinned to the viewport.
// The giant figures are capped by the card's own width (`cqi`), so a narrow desk card shows the phone's layout.

export const RIDE_CSS = `
  .hb-cycling .cy-where{font-size:.75rem;color:var(--cy-muted);text-align:center}
  .hb-cycling .cy-ridetabs{display:flex;gap:var(--cy-2);background:var(--cy-card2);border-radius:var(--cy-r);padding:var(--cy-1)}
  .hb-cycling .cy-ridetab{flex:1;margin:0;padding:var(--cy-3) var(--cy-2);background:transparent;color:var(--cy-muted);border:0;border-radius:var(--cy-rm);
    display:flex;align-items:center;justify-content:center;cursor:pointer}
  .hb-cycling .cy-ridetab-ico{display:flex;align-items:center;justify-content:center;width:38px;height:38px;border-radius:50%;transition:background var(--cy-t)}
  .hb-cycling .cy-ridetab-ico svg{width:22px;height:22px}
  .hb-cycling .cy-ridetab:hover .cy-ridetab-ico{background:var(--cy-hover)}
  .hb-cycling .cy-ridetab.is-on{color:var(--cy-dark)} .hb-cycling .cy-ridetab.is-on .cy-ridetab-ico{background:var(--cy-accent)}
  .hb-cycling .cy-ridetab.is-blink .cy-ridetab-ico{animation:cy-tab-blink .7s ease-in-out infinite alternate}
  .hb-cycling .cy-ridetab.is-approach .cy-ridetab-ico{animation:cy-tab-approach .7s ease-in-out infinite alternate}
  @keyframes cy-tab-blink{to{box-shadow:0 0 0 4px color-mix(in srgb,var(--cy-violet) 45%,transparent)}}
  @keyframes cy-tab-approach{to{box-shadow:0 0 0 4px color-mix(in srgb,var(--cy-risk) 50%,transparent);background:color-mix(in srgb,var(--cy-risk) 18%,transparent)}}

  .hb-cycling .cy-control{display:flex;flex-direction:column;gap:var(--cy-2);flex:1 1 auto;min-height:0}
  .hb-cycling .cy-control > .cy-actions{margin-top:auto}
  .hb-cycling .cy-gh{border-radius:var(--cy-r);padding:var(--cy-2) var(--cy-4);border:1px solid color-mix(in srgb,var(--cy-violet) 40%,transparent);
    background:color-mix(in srgb,var(--cy-violet) 16%,transparent)}
  .hb-cycling .cy-gh.is-ahead{border-color:color-mix(in srgb,var(--cy-ok) 50%,transparent);background:color-mix(in srgb,var(--cy-ok) 16%,transparent)}
  .hb-cycling .cy-gh.is-behind{border-color:color-mix(in srgb,var(--cy-risk) 50%,transparent);background:color-mix(in srgb,var(--cy-risk) 16%,transparent)}
  .hb-cycling .cy-gh-row{display:flex;align-items:center;gap:var(--cy-2)}
  .hb-cycling .cy-gh-flag{font-size:1.5rem} .hb-cycling .cy-gh-name{font-weight:800;font-size:1.25rem;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hb-cycling .cy-gh-time{font-size:2rem;font-weight:800;font-variant-numeric:tabular-nums}
  .hb-cycling .cy-gh-pr{color:var(--cy-muted);font-size:.9375rem}
  .hb-cycling .cy-gh-delta{margin-left:auto;font-weight:800;font-size:1.625rem;font-variant-numeric:tabular-nums}
  .hb-cycling .cy-gh.is-ahead .cy-gh-delta{color:var(--cy-ok)} .hb-cycling .cy-gh.is-behind .cy-gh-delta{color:var(--cy-risk)}
  .hb-cycling .cy-top{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:var(--cy-2)}
  .hb-cycling .cy-speedo{background:var(--cy-card);border:1px solid var(--cy-line);border-radius:var(--cy-r);padding:var(--cy-5) var(--cy-4) var(--cy-4);text-align:center;
    display:flex;flex-direction:column;align-items:center;justify-content:center;min-width:0}
  .hb-cycling .cy-speedo.is-paused{border-color:color-mix(in srgb,var(--cy-warn) 40%,transparent);background:color-mix(in srgb,var(--cy-warn) 6%,var(--cy-card))}
  .hb-cycling .cy-speedo .cy-lbl{font-size:.9375rem;letter-spacing:2px;margin-bottom:var(--cy-1)}
  .hb-cycling .cy-speedo-num{font-weight:900;font-variant-numeric:tabular-nums;line-height:.9;display:inline-flex;align-items:baseline}
  .hb-cycling .cy-sp-int{font-size:min(6.875rem,30cqi);letter-spacing:-.055em}
  .hb-cycling .cy-sp-dec{font-size:min(3.4375rem,15cqi);letter-spacing:-.04em;margin-left:2px;color:color-mix(in srgb,var(--cy-ink) 85%,transparent)}
  .hb-cycling .cy-top-right{display:flex;flex-direction:column;gap:var(--cy-2);min-width:0}
  .hb-cycling .cy-avg{background:var(--cy-card);border:1px solid var(--cy-line);border-radius:var(--cy-r);padding:var(--cy-3);text-align:center;flex:1;
    display:flex;flex-direction:column;justify-content:center;min-width:0}
  .hb-cycling .cy-lbl-u{font-size:.75rem;font-weight:500;text-transform:none;letter-spacing:.5px}
  .hb-cycling .cy-big{font-size:min(2.875rem,12.5cqi);font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-.03em;line-height:1;margin-top:var(--cy-1);white-space:nowrap}
  .hb-cycling .cy-big.is-long{font-size:min(2rem,8.6cqi)}
  .hb-cycling .cy-unit{font-size:1.0625rem;color:var(--cy-muted);margin-left:3px;font-weight:600;letter-spacing:0}
  .hb-cycling .cy-rgrid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--cy-2)}
  .hb-cycling .cy-rstat{background:var(--cy-card);border:1px solid var(--cy-line2);border-radius:var(--cy-r);padding:var(--cy-3) var(--cy-2);text-align:center;min-width:0}
  .hb-cycling .cy-rstat .cy-lbl{font-size:.875rem} .hb-cycling .cy-rstat .cy-big{font-size:min(2.5rem,10.4cqi)}
  .hb-cycling .cy-rstat .cy-big.is-long{font-size:min(1.875rem,7.8cqi)} .hb-cycling .cy-rstat .cy-unit{font-size:.8125rem;margin-left:2px}
  .hb-cycling .cy-hrz{padding:var(--cy-3) var(--cy-4)}
  .hb-cycling .cy-hrz.cy-zone-in{border-color:color-mix(in srgb,var(--cy-info) 50%,transparent)}
  .hb-cycling .cy-hrz.cy-zone-below{border-color:color-mix(in srgb,var(--cy-warn) 50%,transparent)}
  .hb-cycling .cy-hrz.cy-zone-above{border-color:color-mix(in srgb,var(--cy-risk) 50%,transparent);animation:cy-zone-warn 1.5s ease-in-out infinite}
  @keyframes cy-zone-warn{50%{box-shadow:0 0 0 4px color-mix(in srgb,var(--cy-risk) 20%,transparent)}}
  .hb-cycling .cy-hrz-head{display:flex;align-items:center;justify-content:space-between;gap:var(--cy-2);margin-bottom:var(--cy-2);flex-wrap:wrap}
  .hb-cycling .cy-hr-mini{display:inline-flex;align-items:baseline;gap:var(--cy-1);font-weight:700}
  .hb-cycling .cy-hr-ico{font-size:1.875rem;color:var(--cy-red);line-height:1;animation:cy-beat 1.2s ease-in-out infinite}
  .hb-cycling .cy-hr-num{font-size:2.625rem;font-weight:900;font-variant-numeric:tabular-nums;letter-spacing:-2px;line-height:.85;color:var(--cy-red)}
  .hb-cycling .cy-hr-unit{color:var(--cy-muted);font-size:.9375rem;font-weight:600}
  .hb-cycling .cy-hrz-word{font-size:.9375rem;font-weight:600;color:var(--cy-muted)}
  @keyframes cy-beat{20%{transform:scale(1.05)}40%{transform:scale(1)}}
  .hb-cycling .cy-track{position:relative;height:18px;border-radius:999px;opacity:.55;background:linear-gradient(to right,var(--cy-risk) 0%,var(--cy-risk) 15%,
    var(--cy-warn) 30%,var(--cy-ok) 45%,var(--cy-ok) 55%,var(--cy-warn) 70%,var(--cy-risk) 85%,var(--cy-risk) 100%)}
  .hb-cycling .cy-zone-in .cy-track{opacity:.9}
  .hb-cycling .cy-needle{position:absolute;top:-4px;width:4px;height:26px;background:var(--cy-ink);border-radius:2px;box-shadow:0 0 8px rgba(0,0,0,.6);
    transform:translateX(-50%);transition:left .5s ease}
  .hb-cycling .cy-actions{position:sticky;bottom:0;display:grid;grid-template-columns:1fr 1fr;gap:var(--cy-2);margin-top:var(--cy-3);z-index:3}
  .hb-cycling .cy-xl{width:100%;padding:var(--cy-4);border-radius:var(--cy-r);font-weight:800;font-size:1.375rem;letter-spacing:.4px;border:1px solid transparent;
    text-align:center;min-height:68px;cursor:pointer;color:var(--cy-dark);transition:transform var(--cy-t),filter var(--cy-t)}
  .hb-cycling .cy-xl:hover{filter:brightness(1.08)} .hb-cycling .cy-xl:active{transform:scale(.98)} .hb-cycling .cy-xl:disabled{opacity:.4;cursor:default}
  .hb-cycling .cy-pause{background:var(--cy-warn);border-color:var(--cy-warn)}
  .hb-cycling .cy-end{background:var(--cy-risk);border-color:var(--cy-risk)}
  .hb-cycling .cy-end.cy-wide{position:sticky;bottom:0;z-index:3;font-size:1.3125rem;min-height:64px}

  .hb-cycling .cy-mappane{position:relative;display:flex;flex-direction:column;gap:var(--cy-3);flex:1 1 auto;min-height:0}
  .hb-cycling .cy-mapwrap{position:relative;flex:1 1 auto;min-height:380px;display:flex}
  .hb-cycling .cy-mapwrap .cy-mapbox{flex:1;height:auto;min-height:380px}
  .hb-cycling .cy-mapwrap .cy-mapctl{display:none}
  .hb-cycling .cy-zoomctl{position:absolute;top:var(--cy-2);right:var(--cy-2);display:flex;flex-direction:column;gap:var(--cy-2);z-index:3}
  .hb-cycling .cy-zoomctl button{width:56px;height:56px;margin:0;padding:0;background:color-mix(in srgb,var(--cy-bg) 85%,transparent);border:1px solid var(--cy-line);
    color:var(--cy-muted);border-radius:var(--cy-r);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;font-size:.75rem;
    font-weight:800;letter-spacing:.5px;cursor:pointer}
  .hb-cycling .cy-zoomctl button svg{width:24px;height:24px}
  .hb-cycling .cy-zoomctl button.is-on{background:var(--cy-accent);color:var(--cy-dark);border-color:var(--cy-accent)}
  .hb-cycling .cy-mapov{position:absolute;bottom:var(--cy-2);left:var(--cy-2);right:var(--cy-2);display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:var(--cy-1);
    background:color-mix(in srgb,var(--cy-bg) 88%,transparent);border:1px solid var(--cy-line);border-radius:var(--cy-r);padding:var(--cy-3) var(--cy-2);z-index:3;
    pointer-events:none;text-align:center}
  .hb-cycling .cy-mapov .cy-lbl{font-size:.8125rem}
  .hb-cycling .cy-ovbig{font-size:min(2.125rem,9cqi);font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-1px;line-height:1;margin-top:3px;white-space:nowrap}
  .hb-cycling .cy-ovbig.is-long{font-size:min(1.5rem,6.4cqi)}
  .hb-cycling .cy-heart .cy-ovbig{color:var(--cy-red)}

  .hb-cycling .cy-ghostpane{display:flex;flex-direction:column;gap:var(--cy-2);flex:1 1 auto;min-height:0}
  .hb-cycling .cy-approach{border-radius:var(--cy-r);padding:var(--cy-3) var(--cy-4);border:2px solid var(--cy-warn);font-weight:700;
    background:color-mix(in srgb,var(--cy-warn) 18%,transparent);animation:cy-approach .9s ease-in-out infinite alternate}
  @keyframes cy-approach{to{background:color-mix(in srgb,var(--cy-risk) 28%,transparent);border-color:var(--cy-risk)}}
  .hb-cycling .cy-approach-row{display:flex;align-items:center;gap:var(--cy-2)}
  .hb-cycling .cy-approach-ico{font-size:1.5rem}
  .hb-cycling .cy-approach-text{flex:1;min-width:0;display:flex;flex-direction:column}
  .hb-cycling .cy-approach-text strong{font-size:.875rem;text-transform:uppercase;letter-spacing:.5px}
  .hb-cycling .cy-approach-text span{font-size:var(--fs-caption,.8125rem)}
  .hb-cycling .cy-approach-d{font-weight:800;font-variant-numeric:tabular-nums}
  .hb-cycling .cy-gempty{text-align:center;padding:var(--cy-6) var(--cy-4)}
  .hb-cycling .cy-gempty-ico{font-size:2.625rem;margin-bottom:var(--cy-2)}
  .hb-cycling .cy-gempty p{margin:var(--cy-1) 0;font-size:var(--fs-caption,.8125rem);color:var(--cy-muted)}
  .hb-cycling .cy-gpanel{display:flex;flex-direction:column;gap:var(--cy-2);flex:1 1 auto;min-height:0}
  .hb-cycling .cy-ghdr{display:flex;gap:var(--cy-2);align-items:stretch}
  .hb-cycling .cy-gbtn{flex:0 0 56px;display:flex;align-items:center;justify-content:center;background:var(--cy-card);border:1px solid var(--cy-line);
    border-radius:var(--cy-r);color:var(--cy-ink);cursor:pointer;padding:0;font-size:1.25rem}
  .hb-cycling .cy-gbtn svg{width:28px;height:28px} .hb-cycling .cy-gbtn:hover{background:var(--cy-hover)}
  .hb-cycling .cy-gbtn.cy-gmap{flex-basis:48px} .hb-cycling .cy-gbtn.is-on{background:var(--cy-accent);border-color:var(--cy-accent);color:var(--cy-dark)}
  .hb-cycling .cy-gpick{position:relative;flex:1;min-width:0}
  .hb-cycling .cy-gcur{width:100%;display:flex;align-items:center;gap:var(--cy-2);padding:0 var(--cy-3);min-height:56px;background:var(--cy-card);
    border:1px solid var(--cy-line);border-radius:var(--cy-r);color:var(--cy-ink);cursor:pointer;text-align:left}
  .hb-cycling .cy-gcur:disabled{opacity:.55;cursor:default}
  .hb-cycling .cy-gpick.is-open .cy-gcur{border-color:var(--cy-accent);border-bottom-left-radius:0;border-bottom-right-radius:0}
  .hb-cycling .cy-gname{flex:1;min-width:0;font-size:1.375rem;font-weight:800;letter-spacing:-.3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-cycling .cy-gbadge{flex:none;min-width:26px;height:26px;padding:0 7px;background:var(--cy-dark);color:var(--cy-accent);border:1.5px solid var(--cy-accent);
    border-radius:13px;font-size:.875rem;font-weight:800;display:inline-flex;align-items:center;justify-content:center}
  .hb-cycling .cy-gchev{flex:none;color:var(--cy-muted);font-size:1.125rem}
  .hb-cycling .cy-glist{position:absolute;left:0;right:0;top:100%;z-index:5;background:var(--cy-card);border:1px solid var(--cy-accent);border-top:0;
    border-radius:0 0 var(--cy-r) var(--cy-r);overflow:hidden;box-shadow:0 16px 32px rgba(0,0,0,.5)}
  .hb-cycling .cy-gopt{display:block;width:100%;padding:var(--cy-4);min-height:60px;background:transparent;border:0;border-top:1px solid var(--cy-line);color:var(--cy-ink);
    font-size:1.375rem;font-weight:800;letter-spacing:-.3px;text-align:left;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-cycling .cy-gopt:first-child{border-top:0} .hb-cycling .cy-gopt:hover{background:color-mix(in srgb,var(--cy-accent) 12%,transparent)}
  .hb-cycling .cy-gopt.is-selected{color:var(--cy-accent)}
  .hb-cycling .cy-glen{height:14px;border-radius:7px;background:color-mix(in srgb,var(--cy-ink) 7%,transparent);overflow:hidden;flex:none}
  .hb-cycling .cy-glen-fill{display:block;height:100%;background:linear-gradient(90deg,var(--cy-info) 0%,var(--cy-ok) 100%);transition:width .4s ease}
  .hb-cycling .cy-glen.is-near{animation:cy-len-pulse .6s ease-in-out infinite}
  .hb-cycling .cy-glen.is-near .cy-glen-fill{background:linear-gradient(90deg,var(--cy-warn) 0%,var(--cy-accent) 100%)}
  @keyframes cy-len-pulse{50%{box-shadow:0 0 0 4px color-mix(in srgb,var(--cy-accent) 45%,transparent)}}
  .hb-cycling .cy-ggrid{flex:1 1 auto;min-height:0;display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:var(--cy-2)}
  .hb-cycling .cy-staff{position:relative;min-height:340px;height:100%;background:var(--cy-card);border:1px solid var(--cy-line);border-radius:var(--cy-r);overflow:hidden}
  .hb-cycling .cy-gs-line{position:absolute;top:6%;bottom:6%;width:1px;background:color-mix(in srgb,var(--cy-ink) 6%,transparent);transform:translateX(-50%)}
  .hb-cycling .cy-me-line{position:absolute;left:4%;right:4%;height:2px;background:color-mix(in srgb,var(--cy-accent) 35%,transparent);transform:translateY(-50%);
    transition:top .5s ease}
  .hb-cycling .cy-me-mark{position:absolute;left:50%;transform:translate(-50%,-50%);display:flex;flex-direction:column;align-items:center;transition:top .5s ease;z-index:3}
  .hb-cycling .cy-me-dot{width:20px;height:20px;border-radius:50%;background:var(--cy-accent);border:3px solid var(--cy-ink);
    box-shadow:0 0 0 1px rgba(0,0,0,.5),0 0 14px color-mix(in srgb,var(--cy-accent) 55%,transparent)}
  .hb-cycling .cy-me-lbl{margin-top:var(--cy-1);font-size:.8125rem;font-weight:800;color:var(--cy-ink);letter-spacing:.5px}
  .hb-cycling .cy-rival{position:absolute;transform:translate(-50%,-50%);display:flex;flex-direction:column;align-items:center;transition:top .5s ease,left .5s ease;z-index:2}
  .hb-cycling .cy-k-pedal{--cy-k:var(--hb-c-teal,#2DD4BF)} .hb-cycling .cy-k-electric{--cy-k:var(--hb-c-amber,#FFC53D)} .hb-cycling .cy-k-none{--cy-k:var(--hb-c-grey,#8B98AC)}
  .hb-cycling .cy-rival-dot{width:14px;height:14px;border-radius:50%;border:2px solid var(--cy-ink);box-shadow:0 0 0 1px rgba(0,0,0,.5);background:var(--cy-k,var(--cy-neutral))}
  .hb-cycling .cy-rival.is-pr .cy-rival-dot{box-shadow:0 0 0 3px var(--cy-violet)}
  .hb-cycling .cy-rival-lbl{margin-top:5px;font-size:1rem;font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-.3px;white-space:nowrap;line-height:1.15}
  .hb-cycling .cy-rival.is-ahead .cy-rival-lbl{color:var(--cy-warn)} .hb-cycling .cy-rival.is-behind .cy-rival-lbl{color:var(--cy-ok)}
  .hb-cycling .cy-of{position:absolute;left:50%;transform:translateX(-50%);z-index:4;display:flex;align-items:center;gap:5px;padding:3px 10px;border-radius:var(--cy-rs);
    background:color-mix(in srgb,var(--cy-dark) 70%,transparent);font-variant-numeric:tabular-nums}
  .hb-cycling .cy-of-top{top:6px;color:var(--cy-warn)} .hb-cycling .cy-of-bot{bottom:52px;color:var(--cy-ok)}
  .hb-cycling .cy-of-arrow{font-size:.875rem} .hb-cycling .cy-of-n{font-size:1.0625rem;font-weight:800}
  .hb-cycling .cy-posbar{position:absolute;left:var(--cy-2);right:var(--cy-2);bottom:var(--cy-2);z-index:5;display:grid;grid-template-columns:1fr auto 1fr;align-items:center;
    pointer-events:none;font-variant-numeric:tabular-nums}
  .hb-cycling .cy-pb-side{font-size:1.1875rem;font-weight:800}
  .hb-cycling .cy-pb-behind{text-align:left;color:var(--cy-ok)} .hb-cycling .cy-pb-ahead{text-align:right;color:var(--cy-warn)}
  .hb-cycling .cy-pb-rank{text-align:center;font-size:1.875rem;font-weight:900;letter-spacing:-1px;color:var(--cy-ink);padding:0 var(--cy-2)}
  .hb-cycling .cy-gdata{display:flex;flex-direction:column;gap:var(--cy-2);min-width:0}
  .hb-cycling .cy-gd{background:var(--cy-card);border:1px solid var(--cy-line);border-radius:var(--cy-r);padding:var(--cy-2) var(--cy-3);min-width:0}
  .hb-cycling .cy-gd-val{font-size:min(1.875rem,8.2cqi);font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-1px;line-height:1.05;margin-top:1px;white-space:nowrap}
  .hb-cycling .cy-gd-hr .cy-gd-val{color:var(--cy-red)}
  .hb-cycling .cy-gd-speed{display:inline-flex;align-items:baseline;font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-2px;line-height:1;margin-top:2px}
  .hb-cycling .cy-gd-int{font-size:min(3.25rem,14cqi)} .hb-cycling .cy-gd-dec{font-size:min(1.625rem,7cqi);color:var(--cy-muted);font-weight:700;letter-spacing:-1px}
  .hb-cycling .cy-strip{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:var(--cy-2)}
  .hb-cycling .cy-strip .cy-gd{text-align:center}
  .hb-cycling .cy-kinds{display:flex;flex-direction:column;gap:var(--cy-1)}
  .hb-cycling .cy-kdot{display:inline-block;width:10px;height:10px;border-radius:50%;background:var(--cy-k,var(--cy-neutral));flex:none}
  .hb-cycling .cy-legend{display:flex;flex-wrap:wrap;gap:var(--cy-3);font-size:var(--fs-caption,.8125rem);color:var(--cy-muted)}
  .hb-cycling .cy-legend-it{display:inline-flex;align-items:center;gap:var(--cy-1)}
  .hb-cycling .cy-toggle{display:flex;align-items:center;gap:var(--cy-2);font-size:.875rem;color:var(--cy-ink)}
  .hb-cycling .cy-toggle input{width:18px;height:18px;accent-color:var(--cy-accent)}

  .hb-cycling .cy-overlay{flex:1 1 auto;min-height:420px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:var(--cy-5);text-align:center;
    padding:var(--cy-5) var(--cy-2)}
  .hb-cycling .cy-cd-lbl{font-size:1.125rem;color:var(--cy-muted);letter-spacing:2px;text-transform:uppercase}
  .hb-cycling .cy-cd-num{font-size:min(13.75rem,60cqi);font-weight:900;line-height:1;font-variant-numeric:tabular-nums;animation:cy-cd-pop 1s ease-out infinite;
    text-shadow:0 0 40px color-mix(in srgb,var(--cy-accent) 50%,transparent)}
  .hb-cycling .cy-cd-hint{font-size:.875rem;color:var(--cy-muted)}
  @keyframes cy-cd-pop{0%{transform:scale(.85);opacity:.7}40%{transform:scale(1);opacity:1}}
  .hb-cycling .cy-end-inner{width:100%;max-width:520px;display:flex;flex-direction:column;gap:var(--cy-4)}
  .hb-cycling .cy-end-q{font-size:min(2.125rem,9cqi);font-weight:900;line-height:1.1;letter-spacing:-.5px}
  .hb-cycling .cy-end-sub{font-size:1.125rem;color:var(--cy-muted);line-height:1.3}
  .hb-cycling .cy-end-btn{width:100%;padding:var(--cy-5) var(--cy-3);border-radius:var(--cy-r);border:0;font-size:min(2.125rem,9cqi);font-weight:900;letter-spacing:.5px;color:var(--cy-dark);
    cursor:pointer;transition:transform var(--cy-t),filter var(--cy-t)}
  .hb-cycling .cy-end-btn:hover{filter:brightness(1.08)} .hb-cycling .cy-end-btn:active{transform:scale(.98)}
  .hb-cycling .cy-end-save{background:var(--cy-ok)} .hb-cycling .cy-end-discard{background:var(--cy-risk)}
  .hb-cycling .cy-end-cancel{width:100%;background:transparent;border:2px solid var(--cy-line3);color:var(--cy-ink);border-radius:var(--cy-r);padding:var(--cy-4);
    font-size:1.25rem;font-weight:700;cursor:pointer}
  .hb-cycling .cy-end-cancel:hover{background:var(--cy-hover)}
  @media (prefers-reduced-motion:reduce){ .hb-cycling *{animation:none !important;transition:none !important} }
`;
