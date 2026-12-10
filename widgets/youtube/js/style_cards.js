// youtube widget — stylesheet, third part (V2-885): the bar's own pieces, Inicio's catalogue, the mini-player,
// the one row (queue, played, up next), «Save to…» and the empty states. Joined LAST into the one sheet, so its rules win by order over the halves'.
export const CSS_CARDS = `
  /* The app measures ITSELF: a desk app dragged narrow and the phone read the same rules (container query). */
  .hb-yt{container:hbyt/inline-size}
  /* THE BAR is the house bar (V2-882): lib/toolbar.js measures its step; the search has an area of its own at every
     step — closing row 1 a --sp-6 right of the plug, closing the tools' row at step 2, before ⋯ at step 3. The
     secondary tabs live in the tray only as the ⋯ menu's rows; at that step Inicio and the face on screen stay. */
  .hb-yt .hb-yt-nav.hb-bar{grid-template-columns:minmax(0,1fr) auto auto auto auto;grid-template-areas:"lead views aux find more"}
  .hb-yt .hb-yt-nav.hb-bar[data-step="2"]{grid-template-columns:minmax(0,1fr) auto;grid-template-areas:"lead lead" "aux find"}
  .hb-yt .hb-yt-nav.hb-bar[data-step="3"]{grid-template-columns:minmax(0,1fr) auto auto;grid-template-areas:"lead find more"}
  .hb-yt-find{grid-area:find;width:var(--hb-ctl-h-sm,32px);height:var(--hb-ctl-h-sm,32px);padding:0;
    margin-left:var(--sp-6,32px);border:1px solid var(--hb-line,rgba(255,255,255,.14));background:transparent;
    color:var(--hb-ink,#F2F4F7);border-radius:var(--hb-r-s,8px);cursor:pointer;display:flex;align-items:center;justify-content:center}
  .hb-yt-find svg{width:16px;height:16px;display:block}
  .hb-yt-find:hover{border-color:var(--hb-accent,#AE90FF);color:var(--hb-accent,#AE90FF)}
  @container hbyt (width >= 520px){                         /* a narrow card wears the chip row (style_phone.js) */
    .hb-yt-nav[data-step="3"] .hb-yt-tab:not([data-tab=inicio]):not(.on){display:none}
    .hb-yt-nav[data-step="3"] .hb-yt-find{margin-left:var(--sp-2,8px)}
  }
  .hb-yt-find:focus-visible{outline:none;box-shadow:var(--hb-focus-ring,0 0 0 2px #AE90FF)}
  .zm-scroll .hb-yt-find{width:44px;height:44px} .zm-scroll .hb-yt-navright{display:none}   /* rule 5: not phone controls */
  /* INICIO — the results ALONE (a feed, style_phone.js) or the catalogue's rows. */
  .hb-yt-shelf{display:flex;flex-direction:column;gap:var(--sp-2,8px);min-width:0}
  .hb-yt-shelfh{display:flex;align-items:center;gap:var(--sp-2,8px);min-width:0}
  .hb-yt-shelft{margin:0 auto 0 0;font-size:var(--fs-ui,14px);font-weight:700;color:var(--hb-ink,#F2F4F7);min-width:0;
    white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-yt-sugsub{font-weight:400;margin-left:6px;color:var(--hb-muted,#A9B1BD)}
  .hb-yt-seeall{flex:0 0 auto;border:0;background:none;color:var(--hb-accent,#AE90FF);font:inherit;font-size:var(--fs-caption,13.8px);
    font-weight:600;cursor:pointer;padding:4px 8px;border-radius:var(--hb-r-s,8px)}
  .hb-yt-seeall:hover{background:var(--hb-hover,rgba(255,255,255,.06))}
  .hb-yt-shrow{display:grid;grid-auto-flow:column;grid-auto-columns:clamp(160px,30%,230px);gap:var(--sp-3,12px);
    overflow-x:auto;scroll-snap-type:x proximity;padding-bottom:6px;scrollbar-width:thin}
  .hb-yt-shrow > *{scroll-snap-align:start}
  .hb-yt-shrow:has(> .hb-yt-chtile){grid-auto-columns:112px}
  .hb-yt-chtile{display:flex;flex-direction:column;align-items:center;gap:6px;border:0;background:none;color:inherit;font:inherit;
    cursor:pointer;padding:var(--sp-2,8px) 4px;border-radius:var(--hb-r-m,10px);min-width:0}
  .hb-yt-chtile:hover{background:var(--hb-hover,rgba(255,255,255,.06))}
  .hb-yt-chtname{font-size:var(--fs-micro,12.75px);font-weight:600;color:var(--hb-ink,#F2F4F7);text-align:center;line-height:1.25;
    display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
  /* THE MINI-PLAYER — inside the card, at its foot, only while a video is current and its face is not shown: ONE slim
     row (≤ 64 px) with the progress on its top edge, the sound toggle only while it plays muted (2026-11-17). */
  .hb-yt-mini{display:none;position:relative;flex:0 0 auto;align-items:center;gap:var(--sp-3,12px);min-width:0;
    box-sizing:border-box;padding:6px var(--sp-2,8px) 6px 0;border-top:1px solid var(--hb-line-subtle,rgba(255,255,255,.09));
    background:var(--hb-bg-soft,#272D35);flex-wrap:nowrap}
  .hb-yt.hb-yt-hasvid:not(.hb-yt-t-player) .hb-yt-mini{display:flex}
  .hb-yt.hb-yt-hasvid.hb-yt-typing .hb-yt-mini,.hb-yt.hb-yt-hasvid:has(.hb-yt-search input:focus) .hb-yt-mini{display:none}
  .zm-scroll .hb-yt-mini{position:sticky;bottom:0;z-index:2}
  .hb-yt-mline{position:absolute;left:0;right:0;top:-1px;height:2px;background:var(--hb-line,rgba(255,255,255,.14))}
  .hb-yt-mprog{height:100%;width:0;background:#f03}
  .hb-yt-mthumb{height:48px;width:auto;aspect-ratio:16/9;object-fit:cover;background:#000;cursor:pointer;flex:0 0 auto}
  .hb-yt-minfo{flex:1 1 auto;min-width:0;display:flex;flex-direction:column;justify-content:center;gap:2px;border:0;
    background:none;padding:0;text-align:left;color:inherit;font:inherit;cursor:pointer}
  .hb-yt-mtitle{font-size:var(--fs-caption,13.8px);font-weight:600;color:var(--hb-ink,#F2F4F7);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-yt-mchan{font-size:var(--fs-micro,12.75px);color:var(--hb-muted,#A9B1BD);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-yt-mbtn{width:36px;height:36px;flex:0 0 auto;border:0;border-radius:50%;background:none;color:var(--hb-ink,#F2F4F7);
    padding:0;display:flex;align-items:center;justify-content:center;cursor:pointer}
  .hb-yt-mbtn svg{width:20px;height:20px;display:block}
  .hb-yt-mbtn:hover{background:var(--hb-hover,rgba(255,255,255,.06))}
  .hb-yt-mini .hb-yt-mbtn.snd{display:none;color:#f03}
  .hb-yt-mini.muted .hb-yt-mbtn.snd{display:flex}
  .zm-scroll .hb-yt-mbtn{width:44px;height:44px}
  /* THE ROW (row.js) — the queue, what he played, what comes next: [grip] · 112px picture · two lines · ONE action. A
     wide card shows the same row wider; there is no layout of its own. */
  .hb-yt.hb-yt-t-historial:not(.hb-yt-connmode) .hb-yt-list{display:flex}
  .hb-yt.hb-yt-t-historial .hb-yt-home,.hb-yt.hb-yt-t-historial .hb-yt-addrow{display:none}
  .hb-yt-qnext{display:flex;flex-direction:column;gap:var(--sp-1,4px);min-width:0}
  .hb-yt-mrow{position:relative;display:flex;align-items:center;gap:var(--sp-2,8px);min-width:0;padding:6px 0;
    border-radius:var(--hb-r-m,10px);cursor:pointer;touch-action:pan-y}
  .hb-yt-mrow:hover{background:var(--hb-hover,rgba(255,255,255,.06))}
  .hb-yt-mrow.now{background:color-mix(in srgb,var(--hb-accent,#AE90FF) 14%,transparent);padding:6px var(--sp-2,8px);cursor:default}
  .hb-yt-mrow.drag{position:relative;z-index:2;background:var(--hb-bubble,#313740);box-shadow:0 8px 24px rgba(0,0,0,.45)}
  .hb-yt-grip{width:28px;height:44px;flex:0 0 auto;display:flex;align-items:center;justify-content:center;
    color:var(--hb-muted,#A9B1BD);cursor:grab;touch-action:none}
  .hb-yt-grip svg{width:18px;height:18px;display:block}
  .hb-yt-mrpic{position:relative;width:112px;flex:0 0 auto;aspect-ratio:16/9;padding:0;border:0;border-radius:8px;overflow:hidden;
    background:var(--hb-bubble,#313740);cursor:pointer}
  .hb-yt-mrpic img{display:block;width:100%;height:100%;object-fit:cover}
  .hb-yt-mrtext{flex:1 1 auto;min-width:0;display:flex;flex-direction:column;gap:2px}
  .hb-yt-mrnow{font-size:11px;font-weight:700;color:var(--hb-accent,#AE90FF)}
  .hb-yt-mrtitle{font-size:var(--fs-ui,14px);font-weight:600;line-height:1.25;color:var(--hb-ink,#F2F4F7);overflow:hidden;
    display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow-wrap:anywhere}
  .hb-yt-mrmeta{font-size:var(--fs-micro,12.75px);color:var(--hb-muted,#A9B1BD);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-yt-mract{width:40px;height:40px;flex:0 0 auto;padding:0;border:0;border-radius:var(--hb-r-l,12px);background:none;
    color:var(--hb-muted,#A9B1BD);cursor:pointer;display:flex;align-items:center;justify-content:center}
  .hb-yt-mract svg{width:20px;height:20px;display:block}
  .hb-yt-mract:hover{background:var(--hb-hover,rgba(255,255,255,.06));color:var(--hb-ink,#F2F4F7)}
  .hb-yt-mract.risk:hover,.hb-yt-qclear[data-armed]{color:var(--hb-risk,#FF8A92)}
  .hb-yt-item > .hb-yt-isave{grid-area:act;align-self:start}
  .zm-scroll .hb-yt-mract{width:44px;height:44px}
  .hb-yt-mrow:focus-visible,.hb-yt-mrpic:focus-visible,.hb-yt-mract:focus-visible,.hb-yt-seg button:focus-visible,
  .hb-yt-sheeti:focus-visible{outline:none;box-shadow:var(--hb-focus-ring,0 0 0 2px #AE90FF)}
  /* The queue's head: «Up next · N | Played», then the autoplay switch and «empty the queue». */
  .hb-yt-seg{display:flex;gap:4px;padding:3px;margin:var(--sp-1,4px) 0;border-radius:var(--hb-r-l,12px);background:var(--hb-bg-soft,#272D35)}
  .hb-yt-seg button{flex:1 1 0;min-width:0;height:36px;border:0;border-radius:9px;background:none;color:var(--hb-muted,#A9B1BD);
    font:inherit;font-size:var(--fs-ui,14px);font-weight:600;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-yt-seg button.on{background:var(--hb-bubble,#313740);color:var(--hb-ink,#F2F4F7)}
  .hb-yt-qtools{display:flex;align-items:center;justify-content:space-between;gap:var(--sp-2,8px);min-width:0}
  .hb-yt-qtools .hb-yt-switch.on .hb-yt-swtrack{background:var(--hb-accent,#AE90FF)}
  .hb-yt-list .hb-yt-dayh{margin:var(--sp-3,12px) 0 2px}
  .hb-yt-hclear{align-self:center;display:flex;align-items:center;gap:8px;margin-top:var(--sp-3,12px)}
  .hb-yt-hclear svg{width:16px;height:16px}
  /* «GUARDAR EN…» (sheet.js) — at the card's foot, over a scrim inside the card, z-index ≤ 5. */
  .hb-yt-scrim{position:absolute;inset:0;z-index:4;background:rgba(0,0,0,.45)}
  .hb-yt-sheet{position:absolute;left:0;right:0;bottom:0;z-index:5;max-width:480px;max-height:75%;margin-inline:auto;
    overflow:auto;display:flex;flex-direction:column;box-sizing:border-box;padding:var(--sp-1,4px) var(--sp-4,16px) var(--sp-4,16px);
    background:var(--hb-bubble,#313740);border-radius:18px 18px 0 0;box-shadow:0 -8px 24px rgba(0,0,0,.28)}
  .hb-yt-sheeth{width:36px;height:4px;flex:0 0 auto;border-radius:2px;margin:4px auto 10px;background:var(--hb-line,rgba(255,255,255,.14))}
  .hb-yt-sheett{font-size:var(--fs-body,15px);font-weight:700;color:var(--hb-ink,#F2F4F7);margin-bottom:6px}
  .hb-yt-sheeti{display:flex;align-items:center;gap:12px;min-height:48px;width:100%;padding:0 4px;border:0;background:none;
    text-align:left;font:inherit;font-size:var(--fs-ui,14px);color:var(--hb-ink,#F2F4F7);cursor:pointer;border-radius:var(--hb-r-s,8px)}
  .hb-yt-sheeti:hover{background:var(--hb-hover,rgba(255,255,255,.06))}
  .hb-yt-sheeti svg{width:20px;height:20px;flex:0 0 auto;color:var(--hb-muted,#A9B1BD)}
  .hb-yt-sheetl{flex:1 1 auto;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-yt-sheetadd{color:var(--hb-accent,#AE90FF)} .hb-yt-sheetadd svg{color:inherit}
  .hb-yt-sheetadd[hidden],.hb-yt-sheetform[hidden]{display:none}
  .hb-yt-ck{width:18px;height:18px;flex:0 0 auto;border:2px solid var(--hb-muted,#A9B1BD);border-radius:6px;position:relative}
  .hb-yt-sheeti[aria-checked=true] .hb-yt-ck{background:var(--hb-accent,#AE90FF);border-color:var(--hb-accent,#AE90FF)}
  .hb-yt-sheeti[aria-checked=true] .hb-yt-ck::after{content:"";position:absolute;left:5px;top:1px;width:5px;height:10px;
    border:solid var(--hb-bg,#1F242B);border-width:0 2px 2px 0;transform:rotate(45deg)}
  .hb-yt-sheetform{display:flex;gap:6px;align-items:center;padding:6px 0}
  .hb-yt-sheetform .hb-yt-addinp{flex:1 1 auto;min-width:0}
  /* EMPTY faces: one sentence and the options as buttons (the kit's hb-empty-state). */
  .hb-yt-emptytxt{max-width:46ch}
  .hb-yt-emptyopts{display:flex;gap:var(--sp-2,8px);flex-wrap:wrap;justify-content:center;margin-top:var(--sp-2,8px)}
  .zm-scroll .hb-yt-emptyopts .hb-btn{min-height:44px}
  .hb-win.hb-cinema .hb-yt-mini,.hb-win:fullscreen .hb-yt-mini{display:none}
`;
