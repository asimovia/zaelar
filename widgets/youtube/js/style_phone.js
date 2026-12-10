// youtube widget — stylesheet, fourth part (2026-11-17): the YouTube app's own shapes — the one search door in the bar,
// the feed item, the watch page (seek bar, title, chips, «A continuación») and, below 520px of card, the
// chip row. Joined LAST into the one sheet; tokens only, so the light and the dark theme both read it.
export const CSS_PHONE = `
  .hb-yt{position:relative}
  /* THE SEARCH DOOR — hidden until the 🔍 (or a band on Inicio) turns the bar into the field. */
  .hb-yt-search{grid-area:find;display:none;align-items:center;gap:2px;min-width:0;box-sizing:border-box;height:40px;
    width:clamp(220px,36cqw,400px);margin-left:var(--sp-4,16px);padding:0 4px;border-radius:999px;
    border:1px solid var(--hb-line,rgba(255,255,255,.14));background:var(--hb-bg-soft,#272D35)}
  .hb-yt-search:focus-within{border-color:var(--hb-accent,#AE90FF)}
  .hb-yt-search input{flex:1 1 auto;min-width:0;border:0;outline:none;background:none;padding:0 4px;
    color:var(--hb-ink,#F2F4F7);font-size:var(--fs-ui,14px)}
  .hb-yt-search input::placeholder{color:var(--hb-muted,#A9B1BD)}
  .hb-yt-search input::-webkit-search-cancel-button{display:none}
  .hb-yt-sbtn{width:30px;height:30px;flex:0 0 auto;border:0;border-radius:999px;background:none;padding:0;
    color:var(--hb-muted,#A9B1BD);cursor:pointer;display:flex;align-items:center;justify-content:center}
  .hb-yt-sbtn svg{width:16px;height:16px;display:block}
  .hb-yt-sbtn:hover{background:var(--hb-hover,rgba(255,255,255,.06));color:var(--hb-ink,#F2F4F7)}
  .hb-yt-sbtn:focus-visible,.hb-yt-down:focus-visible,.hb-yt-wchip:focus-visible,
  .hb-yt-item:focus-visible,.hb-yt-strack:focus-visible,.hb-yt-rq:focus-visible,
  .hb-yt .hb-yt-follow:focus-visible{outline:none;box-shadow:var(--hb-focus-ring,0 0 0 2px #AE90FF)}
  .hb-yt-sbtn.go,.hb-yt-sback{color:var(--hb-ink,#F2F4F7)}
  .hb-yt.hb-yt-smode .hb-yt-search{display:flex}
  .hb-yt.hb-yt-smode .hb-yt-find{display:none}
  .hb-yt-down{grid-area:down;display:none;width:var(--hb-ctl-h-sm,32px);height:var(--hb-ctl-h-sm,32px);padding:0;border:0;
    background:none;color:var(--hb-ink,#F2F4F7);border-radius:var(--hb-r-s,8px);cursor:pointer;align-items:center;justify-content:center}
  .hb-yt-down svg{width:22px;height:22px;display:block}
  /* His recent searches, under the field while he types into it. */
  .hb-yt-recent{display:none;flex-direction:column}
  .hb-yt.hb-yt-recents .hb-yt-recent{display:flex}
  .hb-yt.hb-yt-recents .hb-yt-home,.hb-yt.hb-yt-recents .hb-yt-blocked{display:none}
  .hb-yt-rq{display:flex;align-items:center;gap:var(--sp-4,16px);border:0;background:none;color:var(--hb-ink,#F2F4F7);font:inherit;
    font-size:var(--fs-ui,14px);text-align:left;padding:10px var(--sp-1,4px);cursor:pointer;border-radius:var(--hb-r-s,8px);min-width:0}
  .hb-yt-rq span{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-yt-rq svg{width:18px;height:18px;flex:0 0 auto;color:var(--hb-muted,#A9B1BD)}
  .hb-yt-rq:hover{background:var(--hb-hover,rgba(255,255,255,.06))}
  /* THE FEED ITEM — one column: the picture full width, then ordinal · title, «channel · age», «Save to…». */
  .hb-yt-feed{display:flex;flex-direction:column;gap:var(--sp-5,24px);min-width:0}
  .hb-yt-item{display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-areas:"thumb thumb" "text act";
    column-gap:var(--sp-2,8px);row-gap:var(--sp-2,8px);min-width:0;cursor:pointer;border-radius:var(--hb-r-m,10px);text-align:left}
  .hb-yt-ithumb{grid-area:thumb;position:relative;aspect-ratio:16/9;border-radius:var(--hb-r-m,10px);overflow:hidden;
    background:var(--hb-bubble,#313740)}
  .hb-yt-ithumb img{display:block;width:100%;height:100%;object-fit:cover}
  .hb-yt-itext{grid-area:text;display:flex;flex-direction:column;gap:4px;min-width:0}
  .hb-yt-ititle{font-size:var(--fs-ui,14px);font-weight:600;line-height:1.3;color:var(--hb-ink,#F2F4F7);overflow:hidden;
    display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
  .hb-yt-rnum{margin-right:6px;font-size:var(--fs-micro,12.75px);font-weight:600;color:var(--hb-muted,#A9B1BD);
    font-variant-numeric:tabular-nums}
  .hb-yt-imeta{font-size:var(--fs-micro,12.75px);color:var(--hb-muted,#A9B1BD);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-yt-skel{cursor:default}
  .hb-yt-skel .hb-yt-ithumb,.hb-yt-iline{animation:hbytpulse 1.2s ease-in-out infinite alternate}
  .hb-yt-iline{height:12px;width:92%;border-radius:4px;background:var(--hb-bubble,#313740)}
  .hb-yt-iline.short{width:55%}
  @keyframes hbytpulse{from{opacity:1}to{opacity:.55}}
  @container hbyt (width >= 600px){            /* a wide card: the YouTube desktop row, the picture left */
    .hb-yt-item{grid-template-columns:clamp(240px,36%,320px) minmax(0,1fr) auto;grid-template-areas:"thumb text act";
      column-gap:var(--sp-4,16px)}
    .hb-yt-feed{gap:var(--sp-4,16px)}
    .hb-yt-ititle{font-size:var(--fs-body,15px)}
  }
  /* HOME's two feeds as chips at its top (faces.js): the selected one inverted, as the channel page's sections. */
  .hb-yt-hchips{display:flex;gap:6px;flex:0 0 auto}
  .hb-yt-hchip{height:32px;padding:0 12px;border:0;border-radius:var(--hb-r-s,8px);background:var(--hb-bg-soft,#272D35);
    color:var(--hb-ink,#F2F4F7);font:inherit;font-size:13px;font-weight:600;cursor:pointer;flex:0 0 auto}
  .hb-yt-hchip:hover{background:var(--hb-hover,rgba(255,255,255,.06))}
  .hb-yt-hchip.on{background:var(--hb-ink,#F2F4F7);color:var(--hb-bg,#1F242B)}
  .hb-yt-hchip:focus-visible{outline:none;box-shadow:var(--hb-focus-ring,0 0 0 2px #AE90FF)}
  /* THE WATCH PAGE (V2-952 final design) — the seek bar under the video, the title and its channel row, ONE row of
     action icons that fits, «A continuación» with its autoplay switch. Red is the progress and the main play only; a
     state that is on wears the accent tint. */
  .hb-yt .hb-yt-seek,.hb-yt .hb-yt-wchips,.hb-yt .hb-yt-upnext{display:none}
  .hb-yt.hb-yt-t-player.hb-yt-hasvid:not(.hb-yt-connmode) .hb-yt-seek{display:flex}
  .hb-yt.hb-yt-t-player.hb-yt-hasvid:not(.hb-yt-connmode) .hb-yt-wchips{display:flex}
  .hb-yt.hb-yt-t-player.hb-yt-hasvid:not(.hb-yt-connmode) .hb-yt-upnext:not([hidden]){display:flex}
  .hb-yt-seek{align-items:center;gap:var(--sp-3,12px);padding:0 var(--sp-3,12px);background:#0b0d11}
  .hb-yt-strack{position:relative;flex:1 1 auto;height:20px;cursor:pointer;touch-action:none}
  .zm-scroll .hb-yt-strack{height:44px}            /* a thumb's target; the line drawn stays 3 px */
  .hb-yt-strack::before,.hb-yt-sfill{content:"";position:absolute;left:0;top:50%;height:3px;margin-top:-1.5px;border-radius:2px}
  .hb-yt-strack::before{right:0;background:rgba(255,255,255,.15)}
  .hb-yt-sfill{width:0;background:#f03}
  .hb-yt-sknob{position:absolute;left:0;top:50%;width:12px;height:12px;margin:-6px 0 0 -6px;border-radius:50%;background:#f03}
  .hb-yt-seek.off .hb-yt-sknob{display:none}
  .hb-yt-seek.off .hb-yt-strack{cursor:default}
  .hb-yt-stime{font-size:var(--fs-micro,12.75px);color:#c5cad3;font-variant-numeric:tabular-nums;white-space:nowrap}
  .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-tline{flex:0 0 auto;padding:var(--sp-3,12px) 0 0}
  .hb-yt-by{display:flex;align-items:center;gap:10px;min-width:0}
  .hb-yt-wface .hb-yt-av{width:32px;height:32px;font-size:14px}
  .hb-yt-wface[hidden]{display:none}
  .hb-yt-mchan{font-size:var(--fs-ui,14px);font-weight:600;color:var(--hb-ink,#F2F4F7);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-yt-msub{font-size:var(--fs-micro,12.75px);color:var(--hb-muted,#A9B1BD);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-yt-msub:empty{display:none}
  /* Seguir: a 32px pill drawn by ::before, so on the phone the 44px floor is the HIT area around it, never its size. */
  .hb-yt .hb-yt-follow{position:relative;isolation:isolate;flex:0 0 auto;height:32px;padding:0 14px;border:0;background:none;
    color:var(--hb-bg,#16191E);font:inherit;font-size:13px;font-weight:600;white-space:nowrap;cursor:pointer}
  .hb-yt .hb-yt-follow::before{content:"";position:absolute;z-index:-1;left:0;right:0;top:50%;height:32px;margin-top:-16px;
    border-radius:16px;background:var(--hb-ink,#F2F4F7)}
  .hb-yt .hb-yt-follow.on{color:var(--hb-ink,#F2F4F7)}
  .hb-yt .hb-yt-follow.on::before{background:none;box-shadow:inset 0 0 0 1px var(--hb-line,rgba(255,255,255,.14))}
  .hb-yt .hb-yt-follow:hover::before{opacity:.88}
  .hb-yt-follow[hidden]{display:none}
  .hb-yt-wchips,.hb-yt-upnext,.hb-yt-recent{flex:0 0 auto}       /* the body is a column: a row must not shrink */
  .hb-yt-wchips{justify-content:space-between;gap:2px;margin:var(--sp-2,8px) -6px var(--sp-1,4px)}
  .hb-yt-wchip{width:44px;height:44px;flex:0 0 auto;padding:0;border:0;border-radius:var(--hb-r-l,12px);background:none;
    color:var(--hb-muted,#A9B1BD);cursor:pointer;display:flex;align-items:center;justify-content:center}
  .hb-yt-wchip svg{width:22px;height:22px;display:block}
  .hb-yt-wchip:hover{background:var(--hb-hover,rgba(255,255,255,.06));color:var(--hb-ink,#F2F4F7)}
  .hb-yt-wchip.on{color:var(--hb-accent,#AE90FF);background:color-mix(in srgb,var(--hb-accent,#AE90FF) 18%,transparent)}
  .hb-yt-wchip:disabled{opacity:.4;cursor:default}
  .hb-yt-upnext{flex-direction:column;gap:var(--sp-1,4px);padding:var(--sp-2,8px) 0 var(--sp-4,16px)}
  .hb-yt-unhead{display:flex;align-items:center;gap:var(--sp-2,8px);font-size:var(--fs-body,15px);font-weight:700;
    color:var(--hb-ink,#F2F4F7);padding:var(--sp-1,4px) 0}
  .hb-yt-unhead .hb-yt-autoplay{margin-left:auto;font-size:var(--fs-micro,12.75px);font-weight:500;color:var(--hb-muted,#A9B1BD)}
  .hb-yt-unhead .hb-yt-switch.on .hb-yt-swtrack{background:var(--hb-accent,#AE90FF)}
  /* A NARROW card (≤ 519 px: the phone, a desk card dragged small) — the bar is the four icons spread across, the
     search at the right; on the player face ⌄ (back to where he was) and the search, nothing else. */
  @container hbyt (max-width:519px){
    /* a DESK card keeps its platform icons and plug in the row (on the phone they are not controls: style_cards.js
       hides .hb-yt-navright under .zm-scroll) */
    .hb-yt .hb-yt-nav.hb-bar.hb-bar{grid-template-columns:auto minmax(0,1fr) auto auto;grid-template-areas:"down lead aux find";
      column-gap:var(--sp-1,4px);padding:6px 8px}
    .hb-yt .hb-yt-nav.hb-bar .hb-bar-tray{display:contents}
    .hb-yt .hb-yt-nav.hb-bar .hb-bar-more{display:none}
    .hb-yt .hb-yt-nav.hb-bar .hb-bar-aux{margin-left:var(--sp-1,4px)}
    .hb-yt .hb-yt-nav .hb-yt-tabs{justify-content:space-around}
    .zm-scroll .hb-yt .hb-yt-nav .hb-yt-tab{min-width:44px;height:44px}
    .zm-scroll .hb-yt-down{width:44px;height:44px}
    .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-down{display:flex}
    .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-nav .hb-yt-tabs,
    .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-nav .hb-bar-aux{visibility:hidden}
    .hb-yt .hb-yt-find{margin-left:var(--sp-1,4px)}
    .hb-yt.hb-yt-smode .hb-yt-nav.hb-bar.hb-bar{grid-template-columns:minmax(0,1fr);grid-template-areas:"find"}
    .hb-yt.hb-yt-smode .hb-yt-nav.hb-bar > :not(.hb-yt-search){display:none}
    .hb-yt .hb-yt-search{width:auto;margin:0}
    .hb-yt .hb-yt-search .go{display:none}
    .hb-yt.hb-yt-t-player:not(.hb-yt-hasvid) .hb-yt-hint{display:none}
  }
`;
