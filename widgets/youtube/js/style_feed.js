// youtube widget — stylesheet, fifth part (V2-952): the calm feed. His channels' faces, the toolbar with the
// hide-watched switch, the day heads, the item with its channel face, the watched bar and badge, the related channels.
// Phone first: one column of full-width pictures; a card 600px and wider lays the days out as a grid of cards.
// Tokens only, so the light and the dark theme both read it.
export const CSS_FEED = `
  .hb-yt-chfocus{display:flex;align-items:center;justify-content:space-between;gap:var(--sp-2,8px);flex:0 0 auto}
  .hb-yt-chfname{font-size:var(--fs-h3,16px);font-weight:700;color:var(--hb-ink,#F2F4F7);min-width:0;overflow:hidden;
    text-overflow:ellipsis;white-space:nowrap}
  /* The toolbar: the hide-watched switch, when it was read, ↻. */
  .hb-yt-ftools{display:flex;align-items:center;gap:var(--sp-3,12px);min-height:44px;flex:0 0 auto}
  .hb-yt-switch{display:flex;align-items:center;gap:var(--sp-2,8px);border:0;background:none;padding:0;cursor:pointer;
    color:var(--hb-ink,#F2F4F7);font:inherit;font-size:var(--fs-ui,14px);min-height:44px;white-space:nowrap;flex:0 0 auto}
  .hb-yt-swtrack{position:relative;width:36px;height:20px;border-radius:999px;background:var(--hb-line,rgba(255,255,255,.22));
    flex:0 0 auto;transition:background var(--hb-t-fast,.15s)}
  .hb-yt-swtrack::after{content:"";position:absolute;top:2px;left:2px;width:16px;height:16px;border-radius:50%;
    background:#fff;transition:transform var(--hb-t-fast,.15s)}
  .hb-yt-switch.on .hb-yt-swtrack{background:#f03}
  .hb-yt-switch.on .hb-yt-swtrack::after{transform:translateX(16px)}
  .hb-yt-switch:focus-visible{outline:none;box-shadow:var(--hb-focus-ring,0 0 0 2px #AE90FF);border-radius:var(--hb-r-s,8px)}
  .hb-yt-fstatus{margin-left:auto;font-size:var(--fs-micro,12.75px);color:var(--hb-muted,#A9B1BD);white-space:nowrap;
    overflow:hidden;text-overflow:ellipsis;min-width:0}
  .hb-yt-fstatus.busy{animation:hbytpulse 1s ease-in-out infinite alternate}
  .hb-yt-frefresh{width:36px;height:36px;flex:0 0 auto;border:0;border-radius:50%;background:none;padding:0;cursor:pointer;
    color:var(--hb-muted,#A9B1BD);display:flex;align-items:center;justify-content:center}
  .hb-yt-frefresh svg{width:18px;height:18px}
  .hb-yt-frefresh:hover{background:var(--hb-hover,rgba(255,255,255,.06));color:var(--hb-ink,#F2F4F7)}
  .hb-yt-frefresh:disabled{opacity:.4;cursor:default}
  .hb-yt-ftools .hb-yt-switch + .hb-yt-frefresh{margin-left:auto}
  /* Section headings scroll with their videos. */
  .hb-yt-day{display:flex;flex-direction:column;gap:var(--sp-3,12px);min-width:0}
  .hb-yt-dayh{margin:0;padding:0;
    font-size:var(--fs-h3,16px);font-weight:700;color:var(--hb-ink,#F2F4F7)}
  .hb-yt-home > .hb-yt-day + .hb-yt-day{margin-top:var(--sp-2,8px)}
  /* The item with its channel's face — the app's own row: picture, then face · title / meta · ⋮. */
  .hb-yt-item.hb-yt-hasav{grid-template-columns:auto minmax(0,1fr) auto;grid-template-areas:"thumb thumb thumb" "av text act"}
  .hb-yt-item.hb-yt-hasav > .hb-yt-av{grid-area:av;width:36px;height:36px;font-size:14px;margin-right:4px}
  .hb-yt-item.hb-yt-hasav .hb-yt-imeta{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;
    line-height:1.35}
  /* What he watched: the red bar along the picture's foot, «Visto», the row quieter. */
  .hb-yt-wbar{position:absolute;left:0;right:0;bottom:0;height:4px;background:rgba(255,255,255,.35)}
  .hb-yt-wfill{height:100%;background:#f03}
  .hb-yt-wbadge{position:absolute;left:6px;top:6px;background:rgba(0,0,0,.78);color:#fff;font-size:11.5px;font-weight:600;
    padding:2px 6px;border-radius:4px;letter-spacing:.02em}
  .hb-yt-watched .hb-yt-ithumb img{opacity:.55}
  .hb-yt-watched .hb-yt-ititle{color:var(--hb-muted,#A9B1BD)}
  .hb-yt-fmore{min-height:40px}
  .hb-yt-suggestions summary{cursor:pointer;line-height:44px;color:var(--hb-muted,#A9B1BD)}
  .hb-yt-relstrip{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:12px}
  .hb-yt-relcard{display:grid;grid-template-columns:40px minmax(0,1fr) auto 44px;align-items:center;gap:4px 8px;min-width:0}
  .hb-yt-relcard .hb-yt-av.lg{width:40px;height:40px;grid-row:1/3;font-size:16px}
  .hb-yt-relcard .hb-yt-relfollow{grid-column:3;grid-row:1/3;min-height:44px;padding:0 10px}
  .hb-yt-relcard .hb-yt-reldis{position:static;grid-column:4;grid-row:1/3;width:44px;height:44px}
  .hb-yt-relname{font-size:var(--fs-ui,14px);font-weight:600;color:var(--hb-ink,#F2F4F7);max-width:100%;overflow:hidden;
    display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;line-height:1.25;min-height:0}
  .hb-yt-relwhy{font-size:11.5px;color:var(--hb-muted,#A9B1BD);line-height:1.25;min-height:0;overflow:hidden;
    display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
  .hb-yt-reldis{position:absolute;top:2px;right:2px;width:32px;height:32px;border:0;border-radius:50%;background:none;
    padding:0;color:var(--hb-muted,#A9B1BD);cursor:pointer;display:flex;align-items:center;justify-content:center}
  .hb-yt-reldis svg{width:16px;height:16px}
  .hb-yt-reldis:hover{background:var(--hb-hover,rgba(255,255,255,.06));color:var(--hb-ink,#F2F4F7)}
  /* The watch page's «Visto ✓» chip, lit. */
  .hb-yt-wchip[data-chip="watched"].on{background:var(--hb-ink,#F2F4F7);color:var(--hb-bg,#1F242B)}
  @container hbyt (width >= 600px){            /* a wide card: the days as a grid of cards, the app's desktop home */
    .hb-yt-dgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:var(--sp-5,24px) var(--sp-4,16px)}
    .hb-yt-dgrid .hb-yt-item,.hb-yt-dgrid .hb-yt-item.hb-yt-hasav{grid-template-columns:auto minmax(0,1fr) auto;
      grid-template-areas:"thumb thumb thumb" "av text act";align-items:start}
    .hb-yt-dayh{font-size:var(--fs-h2,18px)}
  }
  @container hbyt (max-width:519px){
    .hb-yt-frefresh{width:44px;height:44px}
    .hb-yt-reldis{width:44px;height:44px;top:-4px;right:-4px}
  }
`;
