// youtube widget — stylesheet, first half: the box, header line, frame, tabs, bar, home head, search, queue.
// `CSS` is both halves in their original order (refactor2710-12 T-03).
import { CSS_PANELS } from "./style_panels.js";
import { CSS_CARDS } from "./style_cards.js";
import { CSS_PHONE } from "./style_phone.js";
import { CSS_FEED } from "./style_feed.js";

const CSS_PLAYER = `
  /* ONE BOX (V2-717 applied here, 2026-09-29). The canvas window IS the frame: the root draws no border,
     radius, background or padding of its own, and it switches the host scroller's inset and scroll OFF so
     the bar sits flush under the window header and the content reaches the window's edges — operator:
     «un marco que tiene la ventana y dentro otro espacio como de premarco… lo único que conseguimos es
     perder espacio». The root fills the card (height:100%) and ONE inner region (.hb-yt-body) owns the
     scroll, so the bar never scrolls away. Width stays the card's (anchored, 2026-09-05). */
  .hb-scroll:has(> .hb-yt){overflow:hidden;padding:0}
  /* ONE INSET (V2-952 final design): the phone deck pads every card 12/12/40 (Deck.js, «.zm-scroll > *») and the body
     padded again inside it. The body owns the 16px side inset alone; only room above the deck's page pips stays. */
  .zm-scroll > .hb-yt{padding:0}
  .hb-yt{font-family:var(--sans,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif);
         color:var(--hb-ink,#F2F4F7);width:100%;height:100%;min-height:0;box-sizing:border-box;
         display:flex;flex-direction:column}
  .hb-yt button,.hb-yt input{font-family:inherit}
  .hb-yt-body{flex:1 1 auto;min-height:0;overflow-y:auto;overscroll-behavior-y:contain;display:flex;flex-direction:column;gap:var(--sp-3,12px);
              padding:0 var(--sp-4,16px) var(--sp-4,16px);box-sizing:border-box}
  .hb-yt:not(.hb-yt-t-player) .hb-yt-body,.hb-yt.hb-yt-connmode .hb-yt-body{padding-top:var(--sp-3,12px)}
  /* THE WATCH INFO (V2-952): the title on two lines, then ONE row — the channel's face, its name over «age · views»,
     and Seguir as a 32px pill (the watch page's own shapes are in style_phone.js). */
  .hb-yt-tline{display:flex;flex-direction:column;gap:var(--sp-2,8px);min-width:0}
  .hb-yt-title{font-size:var(--fs-title,17px);font-weight:700;color:var(--hb-ink,#F2F4F7);line-height:1.25;min-width:0;
               overflow-wrap:anywhere;}
  .hb-yt-by .hb-yt-meta{border:0;background:none;text-align:left;padding:0;color:inherit;cursor:pointer;min-height:44px;justify-content:center}
  .hb-yt-meta{display:flex;flex-direction:column;flex:1 1 0;min-width:0;line-height:1.3}
  .hb-yt-blockmsg{font-size:13px;line-height:1.4;color:var(--hb-ink,#F2F4F7);background:rgba(240,170,20,.10);
    border:1px solid rgba(240,170,20,.30);border-left:3px solid #F0AA14;border-radius:8px;padding:7px 10px;margin:2px 0 4px}
  .hb-yt-frame{position:relative;width:100%;aspect-ratio:16/9;border-radius:12px;overflow:hidden;
               background:#000;flex:0 0 auto}
  /* V2-638 - a library or torrent row plays in a plain <video>, filling the same frame the embed does so
     the player looks identical whatever the source. object-fit:contain letterboxes rather than crops: a
     film in the wrong aspect must not lose its edges. */
  .hb-yt-video{position:absolute;inset:0;width:100%;height:100%;background:#000;object-fit:contain}
  /* THE STAGE is its own surface (V2-952 final design): flush under the bar, bleeding over the body's inset to the
     card's edges, black, closed by a hairline — the video 16:9, the seek bar, the controls. It is at most the body's
     height and the VIDEO gives way when the card is short (YouTube letterboxes inside the iframe), so the controls
     stay in sight (V2-636: the operator grew the card and the buttons were clipped). Title, actions and «A
     continuación» follow and scroll. connmode is excluded: the connector shelf is a list and keeps its scroll. */
  .hb-yt-stage{display:none}
  .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-body{gap:0}
  .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-stage{display:flex;flex-direction:column;flex:0 0 auto;max-height:100%;
    min-height:0;margin:0 calc(-1 * var(--sp-4,16px));background:#000;border-bottom:1px solid var(--hb-line-subtle,rgba(255,255,255,.09))}
  .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-stage > *{flex:0 0 auto}
  .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-stage > .hb-yt-frame{flex:0 1 auto;height:56.25cqw;
    min-height:120px;aspect-ratio:auto;border-radius:0}
  .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-blockmsg{margin:var(--sp-2,8px) var(--sp-4,16px)}
  .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-hint{padding:var(--sp-3,12px) 0}
  /* A DESK card of 900px and more: two columns — the stage and the info left, «A continuación» a 360px rail right. */
  @container hbyt (width >= 900px){
    .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-body{display:grid;grid-template-columns:minmax(0,1fr) 360px;
      grid-template-rows:auto auto auto auto 1fr;column-gap:var(--sp-5,20px);align-content:start;padding:var(--sp-4,16px)}
    .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-body > *{grid-column:1}
    .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-stage{grid-row:1;margin:0;max-height:none;border:0;
      border-radius:var(--hb-r-l,12px);overflow:hidden}
    .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-stage > .hb-yt-frame{height:auto;aspect-ratio:16/9}
    .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-tline{grid-row:2}
    .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-wchips{grid-row:3}
    .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-hint{grid-row:4}
    .hb-yt.hb-yt-t-player:not(.hb-yt-connmode) .hb-yt-upnext{grid-column:2;grid-row:1 / -1;align-self:start;border-top:0;padding-top:0}
  }
  .hb-yt-frame iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
  .hb-yt-empty{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
               color:var(--hb-muted-2,#9aa7b8);font-size:13px;text-align:center;padding:0 20px}
  .hb-yt-loading{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;
                 justify-content:center;gap:10px;color:var(--hb-muted,#5b6b82);font-size:13px;text-align:center;
                 padding:0 20px}
  .hb-yt-spin{width:28px;height:28px;border-radius:50%;border:3px solid var(--hb-line,#eef1f6);
              border-top-color:var(--hb-accent,#3D6FE0);animation:hbytspin .8s linear infinite}
  @keyframes hbytspin{to{transform:rotate(360deg)}}
  /* The controls, on the stage's black (V2-952): prev · play (the one red circle) · next centred, the sound and full
     screen at the right. Light glyphs on the dark surface in both themes: it is the video's own ground. */
  .hb-yt-ctrls{display:flex;align-items:center;gap:6px;flex-wrap:nowrap;flex:0 0 auto;padding:var(--sp-2,8px) var(--sp-3,12px);
               background:#0b0d11;color:#e6e9ee}
  .hb-yt-ctrls::before{content:"";flex:1 1 0}
  .hb-yt-cbtn{border:0;background:none;color:#e6e9ee;cursor:pointer;width:40px;height:40px;padding:0;
              border-radius:var(--hb-r-m,10px);display:flex;align-items:center;justify-content:center;flex:0 0 auto}
  .hb-yt-cbtn svg{width:22px;height:22px;display:block}
  .hb-yt-cbtn:hover{background:rgba(255,255,255,.10);color:#fff}
  .hb-yt-cbtn:focus-visible{outline:none;box-shadow:var(--hb-focus-ring,0 0 0 2px #AE90FF)}
  .hb-yt-cbtn.main{width:48px;height:48px;border-radius:50%;background:#f03;color:#fff}
  .hb-yt-cbtn.main svg{width:20px;height:20px}
  .hb-yt-cbtn.main:hover{color:#fff;background:#f03;opacity:.88}
  .hb-yt-cbtn.main.wait{animation:hbytpulse .7s ease-in-out infinite alternate}   /* the player is loading it */
  .hb-yt-btn{border:1px solid var(--hb-line,#eef1f6);background:var(--hb-bg-soft,#fbfdff);
             color:var(--hb-ink,#0d1622);border-radius:9px;padding:7px 12px;font-size:13px;font-weight:600;
             cursor:pointer;line-height:1}
  .hb-yt-btn:hover{border-color:var(--hb-accent,#3D6FE0);color:var(--hb-accent,#3D6FE0)}
  .hb-yt-vol{flex:1 1 0;text-align:right;font-size:12px;color:#c5cad3;font-variant-numeric:tabular-nums}
  @container hbyt (max-width:599px){ .hb-yt-ctrls .hb-yt-vol{visibility:hidden} }   /* narrow: the device keys say it */
  .hb-yt-hint{font-size:11.5px;color:var(--hb-muted-2,#9aa7b8);line-height:1.35}
  .hb-yt-unmute{position:absolute;left:50%;bottom:10px;transform:translateX(-50%);display:none;
                align-items:center;gap:6px;background:rgba(0,0,0,.6);color:#fff;font-size:12.5px;
                font-weight:600;padding:6px 12px;border-radius:999px;cursor:pointer;
                animation:hbytin .2s ease 1s both}   /* a silence the page lifts within a second is never shown */
  @keyframes hbytin{from{opacity:0}to{opacity:1}}
  .hb-yt-start{bottom:50%;transform:translate(-50%,50%);animation:none;border:none;min-height:44px;z-index:2}
  .hb-yt-unmute:hover{background:rgba(0,0,0,.75)}
  /* No rule above the list: the bar's hairline already closes the band, and a second one drew a double line. */
  .hb-yt-list{display:flex;flex-direction:column;gap:var(--sp-1,4px)}
  .hb-yt-chip{font-size:11px;color:var(--hb-accent,#3D6FE0);border:1px solid var(--hb-line,#eef1f6);
              border-radius:999px;padding:1px 8px;display:inline-flex;align-items:center;gap:5px;cursor:pointer}
  .hb-yt-addrow{display:flex;gap:6px;margin-top:4px}
  .hb-yt-addinp{flex:1;min-width:0;box-sizing:border-box;border:1px solid var(--hb-line,#eef1f6);border-radius:8px;
                padding:6px 9px;font-size:12.5px;background:var(--hb-bg,#fff);color:var(--hb-ink,#0d1622)}
  .hb-yt-note{font-size:11.5px;color:var(--hb-muted-2,#9aa7b8);padding:1px 2px}
  /* HOME (V2-596): the catalog screen — a grid of the queue's videos with thumbnails, the closest thing to a
     YouTube home built from data WE hold (the connector-fed suggestions are the V2-596 initiative). It shows
     when nothing is loaded, and the nav button under the header switches home <-> player without unmounting
     the iframe (a video keeps playing while the operator browses; V2-092's stop still governs). Thumbnails are
     <img> ELEMENTS pointing at YouTube's public thumb host — the same class of resource as the player iframe,
     not a fetch from our JS. */
  /* TABS (V2-632): the operator's redesign — top tabs instead of the home<->player toggle. The bar is the
     ONE navigation surface; a tab click is a single state transition owned by selectTab (the V2-626 rule:
     it also clears the connectors screen, so no face can stay stuck underneath another). */
  /* THE ONE BAR (house standard, V2-715): the window header above already says «YouTube» with its mark,
     so the bar carries no brand of its own — view tabs on the left, then margin-left:auto and the source
     icons + the plug, pinned to the RIGHT edge (the red mark that used to lead the strip was that sentence
     said a second time). Flush under the window header, one hairline under it, never a box. */
  .hb-yt-nav{flex:0 0 auto;min-width:0;box-sizing:border-box;   /* the house bar's grid (V2-882) lays it out */
             padding:var(--sp-2,8px) var(--sp-3,12px);border-bottom:1px solid var(--hb-line-subtle,rgba(255,255,255,.09))}
  /* THE DESTINATIONS (V2-952 final design): four ICONS that fit at every width — never a row that scrolls sideways.
     The one on screen wears the selection shape: ink on the soft ground, an accent line under the icon. The name sits
     beside the icon only on a card of 600px and more; the house bar's step 1 drops it again where it would cut. */
  .hb-yt-tabs{display:flex;align-items:center;gap:2px;min-width:0;flex:0 1 auto}
  .hb-yt-tab{position:relative;display:inline-flex;align-items:center;justify-content:center;gap:var(--sp-2,8px);flex:0 0 auto;
             min-width:40px;height:40px;padding:0 8px;box-sizing:border-box;border:0;background:none;color:var(--hb-muted,#A9B1BD);
             border-radius:var(--hb-r-l,12px);font-size:var(--fs-caption,13.8px);font-weight:600;cursor:pointer;white-space:nowrap;
             transition:background var(--hb-t-fast,120ms),color var(--hb-t-fast,120ms)}
  .hb-yt-tab svg{width:22px;height:22px;display:block;flex:0 0 auto}
  .hb-yt-tab:hover{background:var(--hb-hover,rgba(255,255,255,.06));color:var(--hb-ink,#F2F4F7)}
  .hb-yt-tab:focus-visible,.hb-yt-plug:focus-visible,.hb-yt-picon:focus-visible{outline:none;
             box-shadow:var(--hb-focus-ring,0 0 0 2px #AE90FF)}
  .hb-yt-tab.on{color:var(--hb-ink,#F2F4F7);background:var(--hb-bg-soft,#272D35)}
  .hb-yt-tab.on::after{content:"";position:absolute;bottom:3px;left:14px;right:14px;height:2px;border-radius:2px;
             background:var(--hb-accent,#AE90FF)}
  .hb-yt-tlab{display:none}
  @container hbyt (width >= 600px){ .hb-yt-tlab{display:inline} .hb-yt-tab{padding:0 12px} }
  .hb-yt-badge{position:absolute;top:4px;right:2px;min-width:15px;box-sizing:border-box;padding:0 4px;border-radius:8px;
             font-size:10px;font-weight:700;line-height:15px;text-align:center;background:var(--hb-accent,#AE90FF);
             color:var(--canvas,#16191E)}
  .hb-yt-badge[hidden]{display:none}
  @container hbyt (width >= 600px){ .hb-yt-badge{position:static;margin-left:-2px} }
  /* The plug — the SAME control every connector widget wears (contactos' .ctplug): an icon, no word. */
  .hb-yt-plug{width:var(--hb-ctl-h-sm,32px);height:var(--hb-ctl-h-sm,32px);flex:0 0 auto;padding:0;
              border:1px solid var(--hb-line,rgba(255,255,255,.14));background:transparent;color:var(--hb-muted,#A9B1BD);
              border-radius:var(--hb-r-s,8px);cursor:pointer;display:flex;align-items:center;justify-content:center}
  .hb-yt-plug svg{width:15px;height:15px;display:block}
  .hb-yt-plug:hover,.hb-yt-plug.on{border-color:var(--hb-accent,#AE90FF);color:var(--hb-accent,#AE90FF)}
  .hb-yt-hometitle{font-size:var(--fs-ui,14px);font-weight:600;color:var(--hb-ink,#F2F4F7);white-space:nowrap;
                   display:flex;align-items:center;gap:var(--sp-2,8px)}
  .hb-yt-homecount{font-weight:400;color:var(--hb-muted,#A9B1BD);font-variant-numeric:tabular-nums}
  /* Placeholder (V2-632): with no video, the player tab still SHOWS where the video will live. */
  .hb-yt-empt-ico{font-size:34px;opacity:.5;line-height:1}
  /* Subscriptions and saved lists get their own tabs (V2-632). */
  .hb-yt-mylists{display:flex;flex-direction:column;gap:var(--sp-3,12px)}
`;

export const CSS = CSS_PLAYER + CSS_PANELS + CSS_CARDS + CSS_PHONE + CSS_FEED;
