// js/look.js — The look of the one inbox and the conversation (V2-955 M3): the house view band, the rows, the bubbles,
// the composer pill and the menus. Colours are the shell's tokens (palette.css); the platforms wear their own brand.
export const LOOK = `
.hb-msg.mx{display:flex;flex-direction:column;height:100%;min-height:0;--out:var(--hb-accent,#6D4AE8);--in:var(--hb-bg-soft,#F7F8FA);
  --chip:color-mix(in srgb,var(--hb-accent,#6D4AE8) 14%,transparent);--ring:color-mix(in srgb,var(--hb-accent,#6D4AE8) 55%,transparent)}
:root:not([data-theme="light"]) .hb-msg.mx{--out:color-mix(in srgb,var(--hb-accent,#AE90FF) 62%,#1a1030)}
.hb-msg.mx .mxbody{flex:1;min-height:0;display:flex}
.hb-msg.mx:not(.two).open > .mxband,.hb-msg.mx:not(.two).open > .mxtop{display:none}
.hb-msg.mx .mxlist{flex:1;min-width:0;display:flex;flex-direction:column;min-height:0;position:relative}
.hb-msg.mx.two .mxlist{flex:0 0 340px;border-right:1px solid var(--hb-line-subtle)}
.hb-msg.mx .mxthread{flex:1;min-width:0;display:flex;flex-direction:column;min-height:0;position:relative}
.hb-msg.mx:not(.two) .mxthread:empty,.hb-msg.mx:not(.two).open .mxlist,.hb-msg.mx:not(.two):not(.open) .mxthread{display:none}
.hb-msg.mx .mxempty{flex:1;display:flex;align-items:center;justify-content:center;color:var(--hb-muted-2);font-size:14px}
/* the band: views that scroll under a fade, the brand marks and the plug pinned on the right */
.hb-msg .mxband{display:flex;align-items:center;gap:6px;min-height:50px;padding:0 6px 0 10px;border-bottom:1px solid var(--hb-line-subtle);flex:none}
.hb-msg .mxtabs{display:flex;gap:6px;overflow-x:auto;flex:1;min-width:0;scrollbar-width:none;padding:2px 14px 2px 0;
  mask-image:linear-gradient(90deg,#000 calc(100% - 22px),transparent);-webkit-mask-image:linear-gradient(90deg,#000 calc(100% - 22px),transparent)}
.hb-msg .mxtabs::-webkit-scrollbar{display:none}
.hb-msg .mxtab{height:36px;padding:0 13px;border-radius:18px;display:inline-flex;align-items:center;gap:6px;font:500 14px var(--sans);color:var(--hb-muted);
  white-space:nowrap;border:1px solid var(--hb-line-subtle);background:none;flex:none;cursor:pointer}
.hb-msg .mxtab.on{background:var(--chip);color:var(--hb-ink);border-color:transparent;box-shadow:inset 0 0 0 1px var(--ring)}
.hb-msg .mxtab.ic{width:36px;padding:0;justify-content:center}
.hb-msg .mxtab .n{font:600 11px/17px var(--sans);background:var(--hb-accent);color:#fff;border-radius:9px;padding:0 6px}
.hb-msg .mxright{display:flex;align-items:center;gap:2px;flex:none}
.hb-msg .mxtop{flex:none}.hb-msg .mxband.stacked{border-bottom:0;min-height:46px}.hb-msg .mxlead{flex:1;min-width:0;display:flex}
.hb-msg .mxtabs.row{padding:0 12px 8px;border-bottom:1px solid var(--hb-line-subtle)}
.hb-msg .mxmark{width:38px;height:38px;border-radius:19px;display:grid;place-items:center;color:var(--hb-muted);background:none;border:0;position:relative;cursor:pointer}
.hb-msg .mxmark.sel{background:var(--hb-accent);color:#fff}
.hb-msg .mxmark.sel svg.mxbr path{fill:#fff!important}
.hb-msg .mxmark.off{opacity:.75}
.hb-msg .mxmark .dot{position:absolute;top:5px;right:5px;width:9px;height:9px;border-radius:5px;background:var(--hb-accent);border:2px solid var(--hb-bg)}
.hb-msg .mxmark .mxcount{position:absolute;top:1px;right:0;min-width:17px;height:17px;border-radius:9px;background:var(--hb-risk);color:#fff;font:600 10.5px/17px var(--sans);padding:0 4px;border:2px solid var(--hb-bg)}
.hb-msg .mxmark.sel .dot{background:#fff;border-color:var(--hb-accent)}
.hb-msg svg.mxi{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;flex:none}
.hb-msg svg.mxbr{width:20px;height:20px;flex:none}
.hb-msg .mxsearch{margin:8px 12px 2px;height:40px;border-radius:20px;background:var(--in);border:1px solid var(--hb-line-subtle);display:flex;align-items:center;padding:0 12px;gap:8px;color:var(--hb-muted-2)}
.hb-msg .mxsearch input{flex:1;border:0;background:none;font:15px var(--sans);color:var(--hb-ink);outline:none;min-width:0}
/* rows */
.hb-msg .mxrows{flex:1;overflow-y:auto;min-height:0;padding-bottom:84px}
.hb-msg.two .mxrows{padding-bottom:8px}
.hb-msg .mxrow{display:flex;gap:12px;padding:8px 14px;align-items:center;cursor:pointer;border:0;background:none;width:100%;text-align:left;font:inherit;color:inherit}
.hb-msg .mxrow:hover{background:var(--hb-bg-soft)}.hb-msg .mxrow.sel{background:var(--chip)}
.hb-msg .mxav{width:48px;height:48px;border-radius:50%;flex:none;display:grid;place-items:center;font:600 16px var(--sans);color:#fff;overflow:hidden;background:#7c4dff}
.hb-msg .mxav img{width:100%;height:100%;object-fit:cover}
.hb-msg .mxav svg.mxi{width:22px;height:22px}
.hb-msg .mxrb{flex:1;min-width:0;border-bottom:1px solid var(--hb-line-subtle);padding-bottom:8px}
.hb-msg .mxr1{display:flex;align-items:baseline;gap:8px}.hb-msg .mxr1 b{flex:1;font-size:16px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hb-msg .mxr1 time{font-size:12px;color:var(--hb-muted-2);flex:none}.hb-msg .mxr1 time.u{color:var(--hb-accent);font-weight:600}
.hb-msg .mxr2{display:flex;gap:6px;align-items:center;margin-top:3px;color:var(--hb-muted)}
.hb-msg .mxr2 p{flex:1;margin:0;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hb-msg .mxr2 svg.mxbr{width:14px;height:14px}.hb-msg .mxr2 svg.mxi{width:15px;height:15px}
.hb-msg .mxbd{min-width:20px;height:20px;border-radius:10px;background:var(--hb-accent);color:#fff;font:600 12px/20px var(--sans);text-align:center;padding:0 6px;flex:none}
.hb-msg .mxdraft,.hb-msg .mxfail{color:var(--hb-risk);font-weight:600}
.hb-msg .mxfab{position:absolute;right:16px;bottom:16px;width:56px;height:56px;border-radius:18px;background:var(--hb-accent);color:#fff;display:grid;place-items:center;
  box-shadow:0 6px 18px #0003;border:0;cursor:pointer}.hb-msg .mxfab svg.mxi{width:24px;height:24px}
.hb-msg.two .mxfab{display:none}
.hb-msg .mxnone{padding:40px 24px;text-align:center;color:var(--hb-muted-2);font-size:14px}
/* the conversation */
.hb-msg .mxhd{display:flex;align-items:center;gap:8px;padding:6px 6px 6px 4px;border-bottom:1px solid var(--hb-line-subtle);min-height:58px;flex:none}
.hb-msg .mxhd .mxav{width:40px;height:40px;font-size:14px}.hb-msg .mxhd .t{flex:1;min-width:0}
.hb-msg .mxhd b{display:block;font-size:16px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hb-msg .mxhd small{color:var(--hb-muted-2);font-size:12.5px;display:flex;align-items:center;gap:4px;white-space:nowrap;overflow:hidden}
.hb-msg .mxhd small svg.mxbr{width:13px;height:13px}
.hb-msg .mxib{width:44px;height:44px;border-radius:22px;display:grid;place-items:center;color:var(--hb-muted);background:none;border:0;cursor:pointer;flex:none}
.hb-msg.two .mxback{display:none}
.hb-msg .mxmsgs{flex:1;overflow-y:auto;min-height:0;padding:8px 10px;display:flex;flex-direction:column;gap:3px}
.hb-msg .mxday{align-self:center;font:500 12px var(--sans);color:var(--hb-muted);background:var(--hb-bg-soft);border:1px solid var(--hb-line-subtle);border-radius:10px;padding:2px 10px;margin:8px 0}
.hb-msg .mxunr{align-self:stretch;text-align:center;font:600 12px var(--sans);color:var(--hb-accent);background:var(--chip);border-radius:8px;margin:8px 0 4px;padding:3px}
.hb-msg .mxolder{align-self:center;display:flex;align-items:center;gap:6px;font-size:13px;color:var(--hb-accent);border:1px solid var(--hb-line);border-radius:14px;padding:5px 12px;margin:4px 0;background:none;cursor:pointer}
.hb-msg .mxb{max-width:80%;padding:7px 10px 5px;border-radius:18px;font-size:15px;line-height:1.35;position:relative;word-wrap:break-word;white-space:pre-wrap}
.hb-msg .mxb.in{align-self:flex-start;background:var(--in);color:var(--hb-ink);border-bottom-left-radius:6px}
.hb-msg .mxb.out{align-self:flex-end;background:var(--out);color:#fff;border-bottom-right-radius:6px}
.hb-msg .mxb.out a{color:#fff}
.hb-msg .mxb .m{display:flex;justify-content:flex-end;align-items:center;gap:4px;font-size:11px;color:var(--hb-muted-2);margin-top:2px;white-space:nowrap}
.hb-msg .mxb.out .m{color:#ffffffcc}.hb-msg .mxb .m svg.mxbr{width:12px;height:12px}.hb-msg .mxb .m svg.mxi{width:14px;height:14px}
.hb-msg .mxb .who{font:600 13px var(--sans);margin-bottom:1px}
.hb-msg .mxb img,.hb-msg .mxb video{max-width:240px;max-height:260px;border-radius:12px;display:block}
.hb-msg .mxfailnote{align-self:flex-end;display:flex;align-items:center;gap:6px;font-size:12.5px;color:var(--hb-risk);margin:-1px 4px 4px}
.hb-msg .mxfailnote button{color:var(--hb-accent);font-weight:600;background:none;border:0;cursor:pointer;font-size:12.5px}
.hb-msg .mxjump{position:absolute;right:12px;bottom:88px;width:42px;height:42px;border-radius:21px;background:var(--hb-bg);box-shadow:0 2px 10px #0003;display:grid;place-items:center;color:var(--hb-muted);border:0;cursor:pointer}
.hb-msg .mxjump .n{position:absolute;top:-6px;right:-4px;font:600 11px/18px var(--sans);background:var(--hb-accent);color:#fff;border-radius:9px;padding:0 6px}
.hb-msg .mxro{padding:12px 16px 14px;border-top:1px solid var(--hb-line-subtle);display:flex;align-items:center;gap:10px;color:var(--hb-muted);font-size:14px;flex:none}
/* the composer pill */
.hb-msg .mxcmp{padding:6px 8px 10px;border-top:1px solid var(--hb-line-subtle);background:var(--hb-bg);flex:none}
.hb-msg .mxbar{display:flex;align-items:flex-end;gap:6px}
.hb-msg .mxpill{flex:1;min-width:0;min-height:44px;border-radius:22px;background:var(--in);border:1px solid var(--hb-line-subtle);display:flex;align-items:flex-end;padding:2px 4px;gap:2px}
.hb-msg .mxpill textarea{flex:1;min-width:0;width:100%;border:0;background:none;resize:none;font:16px/22px var(--sans);color:var(--hb-ink);padding:8px 6px;height:38px;max-height:132px;outline:none;box-sizing:border-box;align-self:center}
.hb-msg .mxvia{display:flex;align-items:center;gap:2px;height:34px;margin:2px 0;padding:0 6px 0 7px;border-radius:17px;background:var(--hb-bg);border:1px solid var(--hb-line-subtle);color:var(--hb-muted);cursor:pointer;flex:none}
.hb-msg .mxvia svg.mxi{width:14px;height:14px}
.hb-msg .mxgo{width:44px;height:44px;border-radius:22px;display:grid;place-items:center;flex:none;background:var(--hb-accent);color:#fff;border:0;cursor:pointer}
.hb-msg .mxgo:disabled{opacity:.45;cursor:default}
.hb-msg .mxquote{display:flex;align-items:center;gap:8px;margin:0 2px 6px;padding:6px 8px 6px 10px;border-left:3px solid var(--hb-accent);background:var(--hb-bg-soft);border-radius:8px;font-size:13px;color:var(--hb-muted)}
.hb-msg .mxquote div{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hb-msg .mxerr{font-size:12.5px;color:var(--hb-risk);margin:0 6px 6px}
/* menus and sheets */
.hb-msg .mxdim{position:absolute;inset:0;background:#0006;z-index:5}
.hb-msg .mxpop{position:absolute;z-index:6;background:var(--hb-bg);border-radius:14px;box-shadow:0 10px 34px #0004;min-width:220px;padding:4px 8px}
.hb-msg .mxmi{display:flex;align-items:center;gap:12px;padding:11px 6px;font-size:15px;border:0;background:none;width:100%;text-align:left;color:var(--hb-ink);cursor:pointer;border-bottom:1px solid var(--hb-line-subtle)}
.hb-msg .mxmi:last-child{border-bottom:0}.hb-msg .mxmi svg.mxi{color:var(--hb-muted)}
.hb-msg .mxmi.red,.hb-msg .mxmi.red svg.mxi{color:var(--hb-risk)}.hb-msg .mxmi .ck{margin-left:auto;color:var(--hb-accent)}
.hb-msg .mxsheet{position:absolute;left:0;right:0;bottom:0;z-index:6;background:var(--hb-bg);border-radius:20px 20px 0 0;box-shadow:0 -8px 30px #0003;padding:10px 16px 18px}
.hb-msg .mxsheet .grab{width:36px;height:4px;border-radius:2px;background:var(--hb-line);margin:0 auto 12px}
.hb-msg .mxopts{display:flex;justify-content:space-around;gap:4px}
.hb-msg .mxopt{display:flex;flex-direction:column;align-items:center;gap:6px;font-size:13px;color:var(--hb-muted);background:none;border:0;cursor:pointer;min-width:56px}
.hb-msg .mxopt i{width:54px;height:54px;border-radius:27px;display:grid;place-items:center;color:#fff}.hb-msg .mxopt i svg.mxi{width:24px;height:24px}
.hb-msg .mxsht{display:block;font-size:17px}.hb-msg .mxshs{color:var(--hb-muted);font-size:14px;margin:4px 0 10px}
.hb-msg .mxchips{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px}
.hb-msg .mxwhen{width:100%;height:40px;border-radius:10px;border:1px solid var(--hb-line);background:var(--hb-bg-soft);color:var(--hb-ink);padding:0 10px;font:15px var(--sans);margin-bottom:12px;box-sizing:border-box}
.hb-msg .mxwide{width:100%;height:46px;border-radius:23px;background:var(--hb-accent);color:#fff;border:0;font:600 15px var(--sans);display:flex;align-items:center;justify-content:center;gap:6px;cursor:pointer}
.hb-msg .mxlater{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:0 2px 6px;padding:7px 10px;border-radius:10px;background:var(--hb-warn-bg);border:1px solid var(--hb-warn-border);color:var(--hb-warn-ink);font-size:13px}
.hb-msg .mxlater>span{flex:1}.hb-msg .mxlater button{background:none;border:0;color:var(--hb-accent);font-weight:600;cursor:pointer}
.hb-msg .mxlaterrow{flex-basis:100%;display:flex;gap:8px;align-items:center;color:var(--hb-ink)}.hb-msg .mxlaterrow span{flex:1}
.hb-msg.two .mxsheet{left:12px;right:auto;bottom:64px;width:360px;max-width:calc(100% - 24px);border-radius:16px;box-shadow:0 8px 30px #0003}
.hb-msg.two .mxsheet .grab{display:none}
.hb-msg .mxb.pend.queued{opacity:.75}
.hb-msg .mxb.pend.failed,.hb-msg .mxb.pend.unconfirmed{background:var(--hb-bg-soft);color:var(--hb-ink);border:1px solid var(--hb-risk)}
.hb-msg .mxb.pend.unconfirmed{border-color:var(--hb-warn-border)}
.hb-msg .mxb.pend .m{gap:4px}
.hb-msg .mxb.pend.failed .m,.hb-msg .mxb.pend.unconfirmed .m{color:var(--hb-risk);opacity:1;white-space:normal;text-align:left;justify-content:flex-start}
.hb-msg .mxb.pend.unconfirmed .m{color:var(--hb-warn-ink)}
.hb-msg .mxpact{display:flex;gap:14px;justify-content:flex-end;margin-top:6px}
.hb-msg .mxpact button{background:none;border:0;color:var(--hb-accent);font:600 14px var(--sans);cursor:pointer;padding:2px 0}
.hb-msg .mxthread.drop{outline:2px dashed var(--hb-accent);outline-offset:-6px}
.hb-msg .mxrec{display:flex;align-items:center;gap:8px;flex:1;min-width:0;height:38px;padding:0 10px;font-size:15px;color:var(--hb-ink)}
.hb-msg .mxrec .dot{width:10px;height:10px;border-radius:5px;background:var(--hb-risk);flex:none;animation:mxblink 1s infinite}
.hb-msg .mxrec .lbl{color:var(--hb-muted);font-size:13px}
.hb-msg .mxrec .tm{font-variant-numeric:tabular-nums;font-size:16px}
.hb-msg .mxrec .wave{flex:1;min-width:40px;height:24px;color:var(--hb-accent)}
.hb-msg .mxrec .lk{display:flex;align-items:center;gap:3px;font-size:12px;color:var(--hb-muted);flex:none}
.hb-msg .mxrec .lk.on{color:var(--hb-accent)}.hb-msg .mxrec .lk svg.mxi{width:14px;height:14px}
@keyframes mxblink{50%{opacity:.3}}
.hb-msg .attchip.up{position:relative;overflow:hidden}.hb-msg .attchip.up .attbar{position:absolute;left:0;bottom:0;height:3px;width:0;background:var(--hb-accent);transition:width .2s}
@media (max-width:420px){.hb-msg .mxrec .lk span{display:none}}
.hb-msg .mxlater.needs{background:var(--hb-risk-bg,var(--hb-warn-bg));border-color:var(--hb-risk)}.hb-msg .mxlaterrow.needs small{flex-basis:100%;color:var(--hb-risk)}
`;
