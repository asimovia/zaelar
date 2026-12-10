// youtube widget — stylesheet, second half: subscriptions, channel page, flags, shelf, account, view switching,
// cinema. Joined after style.js's half into the one sheet injectStyles() adds (refactor2710-12 T-03).
export const CSS_PANELS = `\
  /* CANALES (V2-952 final design): his subscriptions as ROWS — face 40, name over «N subscribers · N videos», the
     «Following» pill at the end; a channel's page — crumb, face 56, the pill, the section chips, a grid of videos. */
  .hb-yt-subs,.hb-yt-mylists{flex-direction:column;gap:var(--sp-2,8px);min-width:0}
  .hb-yt-sechead{display:flex;align-items:center;gap:var(--sp-2,8px);min-width:0}
  .hb-yt-sect{flex:1 1 auto;font-size:var(--fs-ui,14px);font-weight:700;color:var(--hb-ink,#F2F4F7)}
  .hb-yt-chrefresh,.hb-yt-sbtn,.hb-yt-ldel{width:40px;height:40px;border:0;background:none;border-radius:50%;cursor:pointer;
    color:var(--hb-muted,#A9B1BD);display:flex;align-items:center;justify-content:center;flex:0 0 auto;padding:0}
  .hb-yt-chrefresh svg,.hb-yt-sbtn svg,.hb-yt-ldel svg{width:20px;height:20px}
  .hb-yt-chrefresh:hover,.hb-yt-sbtn:hover,.hb-yt-ldel:hover{background:var(--hb-hover,rgba(255,255,255,.06));color:var(--hb-ink,#F2F4F7)}
  .hb-yt-ldel[data-armed]{color:var(--hb-risk,#FF8A92)}
  .hb-yt-chrows{display:flex;flex-direction:column;min-width:0}
  .hb-yt-crow{display:flex;align-items:center;gap:var(--sp-3,12px);padding:8px 0;cursor:pointer;min-width:0;border-radius:var(--hb-r-m,10px)}
  .hb-yt-crow:hover{background:var(--hb-hover,rgba(255,255,255,.06))}
  .hb-yt-crow:focus-visible{outline:none;box-shadow:var(--hb-focus-ring,0 0 0 2px #AE90FF)}
  .hb-yt-av{width:56px;height:56px;border-radius:50%;flex:0 0 auto;object-fit:cover;background:var(--hb-bubble,#313740);
            display:flex;align-items:center;justify-content:center;font-weight:700;font-size:20px;color:var(--hb-muted,#A9B1BD)}
  .hb-yt-av.lg{width:72px;height:72px;font-size:26px}
  .hb-yt-crow .hb-yt-av{width:40px;height:40px;font-size:16px}
  .hb-yt-chinfo{display:flex;flex-direction:column;gap:2px;min-width:0;flex:1 1 auto}
  .hb-yt-chname{font-size:var(--fs-ui,14px);font-weight:600;color:var(--hb-ink,#F2F4F7);white-space:nowrap;
                overflow:hidden;text-overflow:ellipsis}
  .hb-yt-chhandle,.hb-yt-chstats{font-size:var(--fs-micro,12.75px);color:var(--hb-muted,#A9B1BD);white-space:nowrap;
    overflow:hidden;text-overflow:ellipsis;font-variant-numeric:tabular-nums}
  .hb-yt-undo{display:flex;align-items:center;gap:var(--sp-2,8px);font-size:var(--fs-caption,13.8px);color:var(--hb-muted,#A9B1BD);
    padding:8px 12px;border-radius:var(--hb-r-m,10px);background:var(--hb-bg-soft,#272D35)}
  .hb-yt-undo span{flex:1 1 auto;min-width:0}
  .hb-yt-undob{border:0;background:none;cursor:pointer;font:inherit;font-weight:700;color:var(--hb-accent,#AE90FF);padding:4px 6px}
  .hb-yt-chpage,.hb-yt-lpage{display:flex;flex-direction:column;gap:var(--sp-3,12px);min-width:0}
  .hb-yt-crumb{align-self:flex-start;display:flex;align-items:center;gap:4px;border:0;background:none;padding:2px 0;cursor:pointer;
               font:inherit;font-size:var(--fs-ui,14px);font-weight:600;color:var(--hb-accent,#AE90FF)}
  .hb-yt-crumb svg{width:18px;height:18px}
  .hb-yt-crumb:focus-visible{outline:none;box-shadow:var(--hb-focus-ring,0 0 0 2px #AE90FF)}
  .hb-yt-chhead{display:flex;align-items:center;gap:var(--sp-3,12px);min-width:0}
  .hb-yt-chhead .hb-yt-chname{font-size:var(--fs-title,17px);font-weight:700}
  .hb-yt-chstatus{display:flex;align-items:center;gap:var(--sp-2,8px);min-height:24px;
                  font-size:var(--fs-micro,12.75px);color:var(--hb-muted,#A9B1BD)}
  .hb-yt-chstatus .hb-yt-spin{width:14px;height:14px;border-width:2px}
  .hb-yt-chstatus .hb-yt-sbtn{width:32px;height:32px}
  .hb-yt-gmeta{display:flex;align-items:flex-start;gap:4px;min-width:0}
  .hb-yt-gtx{flex:1 1 auto;min-width:0;display:flex;flex-direction:column;gap:2px}
  .hb-yt .hb-yt-gsave{width:36px;height:36px;min-width:36px;margin:-6px -8px 0 0;border:0;background:none;border-radius:50%;
    cursor:pointer;color:var(--hb-muted,#A9B1BD);display:flex;align-items:center;justify-content:center;padding:0;flex:0 0 auto}
  .hb-yt .hb-yt-gsave svg{width:20px;height:20px}
  /* LISTAS: «＋ New list» dashed, rows with a 112px mosaic and its count, a list's page with its head and buttons. */
  .hb-yt-lnew{display:flex;align-items:center;gap:10px;width:100%;min-height:48px;border:1px dashed var(--hb-line,rgba(255,255,255,.14));
    border-radius:var(--hb-r-m,10px);background:none;color:var(--hb-ink,#F2F4F7);font:inherit;font-weight:600;padding:0 12px;cursor:pointer}
  .hb-yt-lnew svg{width:20px;height:20px}
  .hb-yt-lname{width:100%;box-sizing:border-box;min-height:44px;padding:0 12px;border-radius:var(--hb-r-m,10px);font:inherit;
    border:1px solid var(--hb-accent,#AE90FF);background:var(--hb-bg-soft,#272D35);color:var(--hb-ink,#F2F4F7)}
  .hb-yt-lname.title{font-size:var(--fs-title,17px);font-weight:700}
  .hb-yt-mos{position:relative;width:112px;aspect-ratio:16/9;border-radius:8px;overflow:hidden;flex:0 0 auto;background:var(--hb-bubble,#313740)}
  .hb-yt-mos img{width:100%;height:100%;object-fit:cover;display:block}
  .hb-yt-moscount{position:absolute;right:0;top:0;bottom:0;width:38%;display:flex;align-items:center;justify-content:center;
    background:rgba(0,0,0,.66);color:#fff;font-size:12px;font-weight:700}
  .hb-yt-lhead{display:flex;flex-direction:column;gap:2px;min-width:0}
  .hb-yt-ltitle{display:flex;align-items:center;gap:6px;border:0;background:none;padding:0;text-align:left;font:inherit;
    font-size:20px;font-weight:700;color:var(--hb-ink,#F2F4F7);min-width:0;overflow-wrap:anywhere}
  button.hb-yt-ltitle{cursor:pointer}
  .hb-yt-ltitle svg{width:16px;height:16px;flex:0 0 auto;color:var(--hb-muted,#A9B1BD)}
  .hb-yt-lsub{font-size:var(--fs-caption,13.8px);color:var(--hb-muted,#A9B1BD)}
  .hb-yt-lbtns{display:flex;align-items:center;gap:var(--sp-2,8px)}
  .hb-yt-lbtns .hb-yt-ldel{margin-left:auto}
  .hb-yt-lpill{display:flex;align-items:center;gap:6px;height:40px;padding:0 16px;border-radius:20px;font:inherit;font-weight:600;
    font-size:var(--fs-caption,13.8px);cursor:pointer;border:0;background:var(--hb-ink,#F2F4F7);color:var(--canvas,#16191E)}
  .hb-yt-lpill.ghost{background:none;color:var(--hb-ink,#F2F4F7);box-shadow:inset 0 0 0 1px var(--hb-line,rgba(255,255,255,.14))}
  .hb-yt-lpill svg{width:18px;height:18px}
  .hb-yt-lrows{display:flex;flex-direction:column;gap:4px;min-width:0}
  .hb-yt-subtabs{display:flex;gap:4px;flex-wrap:wrap;border-bottom:1px solid var(--hb-line-subtle,rgba(255,255,255,.09));
                 padding-bottom:var(--sp-2,8px)}
  .hb-yt-subtab{border:1px solid transparent;background:none;border-radius:999px;padding:4px 12px;cursor:pointer;
                font:inherit;font-size:var(--fs-caption,13.8px);font-weight:600;color:var(--hb-muted,#A9B1BD)}
  .hb-yt-subtab:hover{color:var(--hb-ink,#F2F4F7);background:var(--hb-hover,rgba(255,255,255,.06))}
  .hb-yt-subtab.on{color:var(--hb-ink,#F2F4F7);border-color:color-mix(in srgb,var(--hb-accent,#AE90FF) 55%,transparent);
                   background:color-mix(in srgb,var(--hb-accent,#AE90FF) 18%,transparent)}
  .hb-yt-subtab:focus-visible{outline:none;box-shadow:var(--hb-focus-ring,0 0 0 2px #AE90FF)}
  .hb-yt-vgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:12px 10px}
  .hb-yt-vgrid.shorts{grid-template-columns:repeat(auto-fill,minmax(120px,1fr))}
  .hb-yt-vgrid .hb-yt-tilet{font-size:13px}
  .hb-yt-vgrid.shorts .hb-yt-tile img{aspect-ratio:9/16}
  .hb-yt-dur{position:absolute;right:6px;bottom:6px;background:rgba(0,0,0,.72);color:#fff;
             font-size:var(--fs-micro,12.75px);font-weight:600;border-radius:4px;padding:1px 5px;
             font-variant-numeric:tabular-nums}
  .hb-yt-thumb{position:relative;display:block}
  .hb-yt-thumb img{display:block}
  /* FRESHNESS flags: last 24 h and last 72 h, each with its OWN colour and its own WORD — a state is never
     said by colour alone. Filled tints carry the dark ink (V2-691). */
  .hb-yt-flag{position:absolute;left:6px;top:6px;border-radius:4px;padding:1px 6px;font-size:var(--fs-micro,12.75px);
              font-weight:700;color:var(--canvas,#16191E);line-height:1.35}
  .hb-yt-flag.d1{background:var(--hb-ok,#6FE0B0)}
  .hb-yt-flag.d3{background:var(--hb-warn,#F2CE6B)}
  .hb-yt-flag.live{background:var(--hb-risk,#FF8A92)}
  .hb-yt-tilem{font-size:var(--fs-micro,12.75px);color:var(--hb-muted,#A9B1BD);white-space:nowrap;overflow:hidden;
               text-overflow:ellipsis;font-variant-numeric:tabular-nums}
  .hb-yt-more{align-self:center;margin-top:var(--sp-2,8px)}
  .hb-yt-chmsg{color:var(--hb-muted,#A9B1BD);font-size:var(--fs-caption,13.8px);padding:var(--sp-5,24px) 0;
               text-align:center;display:flex;align-items:center;justify-content:center;gap:var(--sp-2,8px)}
  .hb-yt-chmsg .hb-yt-spin{width:16px;height:16px;border-width:2px}
  /* Connector SHELF (V2-632): the messaging igrid visual language, local copy (V2-557 isolation). */
  .hb-yt-igrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(104px,1fr));gap:12px}
  .hb-yt-ibox{display:flex;flex-direction:column;align-items:center;gap:7px;padding:16px 10px;cursor:pointer;
              border:1px solid var(--hb-line,#eef1f6);border-radius:12px;background:var(--hb-bg-soft,#fbfdff)}
  .hb-yt-ibox:hover{border-color:var(--hb-accent,#3D6FE0)}
  .hb-yt-ibox.conn{border-color:var(--hb-accent2,#16B8A6)}
  .hb-yt-ibox.off{opacity:.5;cursor:default}
  .hb-yt-ibox.off:hover{border-color:var(--hb-line,#eef1f6)}
  .hb-yt-iicon{width:44px;height:44px;border-radius:50%;display:flex;align-items:center;justify-content:center;
               background:var(--hb-bg,#fff);border:1px solid var(--hb-line,#eef1f6);font-weight:700;
               font-size:17px;color:var(--hb-muted,#5b6b82)}
  .hb-yt-iicon svg{width:24px;height:24px}
  .hb-yt-ilabel{font-size:13px;font-weight:600;color:var(--hb-ink,#0d1622)}
  .hb-yt-isub{font-size:11px;color:var(--hb-muted-2,#9aa7b8);text-align:center}
  .hb-yt-shnote{font-size:12px;color:var(--hb-muted,#5b6b82);line-height:1.45;border:1px solid
                var(--hb-line,#eef1f6);border-radius:10px;padding:10px 12px;background:var(--hb-bg-soft,#fbfdff)}
  .hb-yt-home{display:flex;flex-direction:column;gap:var(--sp-5,24px);min-width:0}
  .hb-yt-tile{position:relative;display:flex;flex-direction:column;gap:5px;cursor:pointer;border-radius:10px;padding:4px;min-width:0}
  .hb-yt-tile:hover{background:var(--hb-bg-soft,#fbfdff)}
  .hb-yt-tile img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:8px;background:var(--hb-bg-soft,#0d1622)}
  .hb-yt-tilet{font-size:12.5px;font-weight:600;color:var(--hb-ink,#0d1622);line-height:1.25;
               display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
  .hb-yt-tilec{font-size:11px;color:var(--hb-muted,#5b6b82);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .hb-yt-blocked{font-size:11px;color:var(--hb-muted-2,#9aa7b8);padding:2px 2px}
  /* ACCOUNT layer (V2-597): platform icons in the nav row — bright = connected (click: its status screen),
     dimmed = not connected (click: its step wizard). The messaging .dots pattern: every channel always
     visible, never hidden and never disabled. */
  .hb-yt-dots{display:flex;align-items:center;gap:4px}
  .hb-yt-picon{width:var(--hb-icon-h,28px);height:var(--hb-icon-h,28px);border:0;background:none;padding:0;
               border-radius:var(--hb-r-s,8px);cursor:pointer;opacity:.72;flex:0 0 auto;
               display:flex;align-items:center;justify-content:center}
  .hb-yt-picon:hover{opacity:1;background:var(--hb-hover,rgba(255,255,255,.06))}
  .hb-yt-picon.on{opacity:1}
  .hb-yt-picon svg{width:18px;height:18px;display:block}
  /* Connect screens (V2-597): the step wizard / status card replaces the card faces while open. */
  .hb-yt-conn{display:flex;flex-direction:column;gap:10px}
  .hb-ytw-crumb{font-size:12px;color:var(--hb-accent,#3D6FE0);cursor:pointer;font-weight:600;
                align-self:flex-start}
  /* V2-603 — secondary actions under the primary button: the manual check (now a fallback, not the way the
     flow completes) and the escape hatch to one's own OAuth app. Links, not buttons: a second button next to
     «Conectar» reads as an equal choice, and neither of these is one. */
  .hb-yt-libp{font-size:11px;color:var(--hb-muted-2,#9aa7b8);padding:0 0 8px}
  /* View switching is CLASS-driven, never inline display (an inline style would beat the cinema rules
     below). V2-632: one class per TAB — every face hidden by default, each tab shows its own with the
     right display value. Cinema and connmode are declared AFTER and win by order at equal specificity. */
  .hb-yt .hb-yt-blockmsg,
  .hb-yt .hb-yt-frame,.hb-yt .hb-yt-tline,.hb-yt .hb-yt-ctrls,.hb-yt .hb-yt-hint,
  .hb-yt .hb-yt-list,.hb-yt .hb-yt-addrow,.hb-yt .hb-yt-home,.hb-yt .hb-yt-blocked,.hb-yt .hb-yt-subs,
  .hb-yt .hb-yt-mylists{display:none}
  .hb-yt.hb-yt-t-inicio .hb-yt-home,.hb-yt.hb-yt-t-parati .hb-yt-home,.hb-yt.hb-yt-t-historial .hb-yt-home{display:flex}
  .hb-yt.hb-yt-t-inicio .hb-yt-blocked{display:block}
  .hb-yt.hb-yt-t-player .hb-yt-frame{display:block}
  .hb-yt.hb-yt-t-player .hb-yt-blockmsg{display:block}
  .hb-yt.hb-yt-t-player .hb-yt-tline{display:flex}
  /* The voice hint only teaches over an EMPTY player: beside a filled bar it is noise below the fold. */
  .hb-yt.hb-yt-t-player:not(.hb-yt-hasvid) .hb-yt-hint{display:block}
  .hb-yt.hb-yt-t-player .hb-yt-ctrls{display:flex}
  .hb-yt.hb-yt-t-cola .hb-yt-list,.hb-yt.hb-yt-t-cola .hb-yt-addrow{display:flex}
  .hb-yt.hb-yt-t-subs .hb-yt-subs{display:flex}
  .hb-yt.hb-yt-t-listas .hb-yt-mylists{display:flex}
  /* Connect mode (the 🔌 screen) hides every tab face — declared AFTER the tab rules on purpose: equal
     specificity, so ORDER is what lets the shelf win over the active tab (measured: the queue rendered
     underneath the shelf when this block sat first). */
  .hb-yt.hb-yt-connmode .hb-yt-frame,.hb-yt.hb-yt-connmode .hb-yt-tline,
  .hb-yt.hb-yt-connmode .hb-yt-ctrls,.hb-yt.hb-yt-connmode .hb-yt-hint,.hb-yt.hb-yt-connmode .hb-yt-list,
  .hb-yt.hb-yt-connmode .hb-yt-addrow,.hb-yt.hb-yt-connmode .hb-yt-home,.hb-yt.hb-yt-connmode .hb-yt-subs,
  .hb-yt.hb-yt-connmode .hb-yt-mylists,.hb-yt.hb-yt-connmode .hb-yt-blocked,
  .hb-yt.hb-yt-connmode .hb-yt-blockmsg,.hb-yt.hb-yt-connmode .hb-yt-recent{display:none}
  .hb-yt:not(.hb-yt-connmode) .hb-yt-conn{display:none}
  /* CINEMA (V2-596): inside a maximized/fullscreen card the video IS the screen — the frame fills the card and
     the card-shaped furniture (title, controls, hint, playlist, add row) disappears. Without this, a voice
     "maximize the video" grew the CARD while the player kept its 56% card ratio inside a black void. The host
     sets .hb-cinema on the card (desktop.js) and its floating exit button restores everything; the unmute pill
     stays, it is the one control the browser's autoplay policy makes necessary. */
  .hb-win.hb-cinema .hb-yt,.hb-win:fullscreen .hb-yt{width:100%;height:100%;max-width:none;background:#000}
  .hb-win.hb-cinema .hb-yt .hb-yt-body,.hb-win:fullscreen .hb-yt .hb-yt-body{padding:0;gap:0;overflow:hidden}
  .hb-win.hb-cinema .hb-yt .hb-yt-stage,.hb-win:fullscreen .hb-yt .hb-yt-stage{display:flex;flex-direction:column;
    flex:1 1 auto;max-height:none;min-height:0}
  .hb-win.hb-cinema .hb-yt .hb-yt-stage > .hb-yt-frame,.hb-win:fullscreen .hb-yt .hb-yt-stage > .hb-yt-frame{display:block;
    aspect-ratio:auto;flex:1 1 auto;height:auto;min-height:0;border-radius:0}
  .hb-win.hb-cinema .hb-yt-wchips,
  .hb-win:fullscreen .hb-yt-wchips,.hb-win.hb-cinema .hb-yt-upnext,.hb-win:fullscreen .hb-yt-upnext,
  .hb-win.hb-cinema .hb-yt-recent,.hb-win:fullscreen .hb-yt-recent,.hb-win.hb-cinema .hb-yt-sheet,
  .hb-win:fullscreen .hb-yt-sheet,.hb-win.hb-cinema .hb-yt-scrim,.hb-win:fullscreen .hb-yt-scrim{display:none}
  .hb-win.hb-cinema .hb-yt-tline,
  .hb-win.hb-cinema .hb-yt-hint,.hb-win.hb-cinema .hb-yt-list,.hb-win.hb-cinema .hb-yt-addrow,
  .hb-win.hb-cinema .hb-yt-nav,.hb-win.hb-cinema .hb-yt-home,.hb-win.hb-cinema .hb-yt-blocked,
  .hb-win.hb-cinema .hb-yt-blockmsg,.hb-win:fullscreen .hb-yt-blockmsg,
  .hb-win.hb-cinema .hb-yt-conn,.hb-win.hb-cinema .hb-yt-subs,.hb-win.hb-cinema .hb-yt-mylists,
  .hb-win:fullscreen .hb-yt-tline,
  .hb-win:fullscreen .hb-yt-hint,.hb-win:fullscreen .hb-yt-list,.hb-win:fullscreen .hb-yt-addrow,
  .hb-win:fullscreen .hb-yt-nav,.hb-win:fullscreen .hb-yt-home,.hb-win:fullscreen .hb-yt-blocked,
  .hb-win:fullscreen .hb-yt-conn,.hb-win:fullscreen .hb-yt-subs,.hb-win:fullscreen .hb-yt-mylists{display:none}
  /* ONE set of controls (2026-12-02): the embed carries none of its own (controls=0), so the seek bar and the buttons
     stay under the video in every full screen — the maximized card, the window's, and the stage's own (our corner
     button) — light on the black the video sits on. Where the player keeps its controls (.hb-yt-theirs: a page that
     cannot put an element in full screen) the card's seek bar goes instead. */
  .hb-yt .hb-yt-stage:fullscreen{display:flex!important;flex-direction:column;width:100%;height:100%;max-height:none;background:#000}
  .hb-yt .hb-yt-stage:fullscreen > .hb-yt-frame{flex:1 1 auto!important;height:auto!important;min-height:0;aspect-ratio:auto;border-radius:0}
  .hb-yt .hb-yt-stage:fullscreen > .hb-yt-blockmsg{display:none}
  .hb-yt .hb-yt-stage:fullscreen .hb-yt-cbtn,.hb-yt .hb-yt-stage:fullscreen .hb-yt-vol,.hb-yt .hb-yt-stage:fullscreen .hb-yt-stime,
  .hb-win.hb-cinema .hb-yt-cbtn,.hb-win.hb-cinema .hb-yt-vol,.hb-win.hb-cinema .hb-yt-stime,
  .hb-win:fullscreen .hb-yt-cbtn,.hb-win:fullscreen .hb-yt-vol,.hb-win:fullscreen .hb-yt-stime{color:#fff}
  .hb-yt .hb-yt-stage.hb-yt-theirs > .hb-yt-seek{display:none!important}
  /* Cinema: the video is the screen — the frame must show whatever tab was active. */
  .hb-win.hb-cinema .hb-yt-frame,.hb-win:fullscreen .hb-yt-frame{display:block}
  /* THE PHONE (V2-876 P-24), inside the shell's scroller: 16:9, 44 px controls (the bar and the rest: style_phone.js) */
  .zm-scroll .hb-yt-cbtn:not(.main),.zm-scroll .hb-yt-sbtn{min-width:44px;min-height:44px;align-items:center;justify-content:center}
  `;
