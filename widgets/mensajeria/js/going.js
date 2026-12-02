// js/going.js — The place his hand asked for is on screen before the answer (V2-955 M6).
// ONE queue for the acts that move him (a conversation, back to the list, a tab of the group, the contacts face): one on its road at a time, in his
// order, so the server sees them in that order too; an act he superseded before it was sent is never sent. While the
// queue has anything, the card paints HIS place from what the page was last given (`widget.js` `_panes` reads
// `S.going`). When it empties, the last answer — the server's own view — is what is painted, and its reason is shown
// when it refused or never came. Nothing is kept past the answer: the server owns where he is.
import { S, tt } from "./state.js";
import { notice } from "./groupinfo.js";

export const LOADING_AFTER_MS = 120;    // a loading body is shown only when the answer is slower than this
// An answer that has not come by then is said, and he is back on the last view the server gave. Nothing is asked
// again by itself — and the act may still land on the server later: that is right, the server owns the place and the
// next read puts him there. A retry here would send the same act twice.
export const ANSWER_WAIT_MS = 10000;
const Q = [];
let busy = false, turn = 0;

const answered = p => new Promise(done => {
  const t = setTimeout(() => done({lost: true}), ANSWER_WAIT_MS);
  Promise.resolve(p).then(r => r, () => null).then(r => { clearTimeout(t); done(r || {lost: true}); });
});

// His place is painted now, and once more when the answer turns out slow (the loading line's moment).
function shown(mine){
  S.soft && S.soft();
  setTimeout(() => { if(S.going && turn === mine && S.soft) S.soft(); }, LOADING_AFTER_MS + 1);
}

export function nav(ctx, place, name, payload){
  S.going = {...place, at: performance.now()};
  Q.length = 0; Q.push(() => ctx.action(name, payload));
  ctx.top && ctx.top();                       // a new screen starts at its top, never at the old one's scroll
  shown(++turn);
  if(!busy) pump();
}

// A tab of the open group, a face of the list: the same door, the place named.
export const toTab = (ctx, tab) => nav(ctx, {place: "tab", tab}, "open", {tab});
export const toNew = (ctx, kind) => nav(ctx, {place: "new", kind}, "show_view", {new: kind});

// A search says it is searching only when its rows are slower than the same delay.
export function searching(box, answer){
  const t = setTimeout(() => { if(box && box.isConnected){ box.classList.add("busy"); box.setAttribute("aria-busy", "true"); } }, LOADING_AFTER_MS);
  return Promise.resolve(answer).finally(() => { clearTimeout(t); if(box){ box.classList.remove("busy"); box.removeAttribute("aria-busy"); } });
}

async function pump(){
  busy = true;
  let res = {};
  while(Q.length) res = await answered(Q.shift()());
  busy = false; S.going = null;
  // Never backwards: the host paints this card too (what it reads after a notice), so the page may already hold a
  // view LATER than this answer — a message that came in while the act was on its road. Then the answer only ends
  // the wait and the held view stays (it was built after the act, so it is already in his place).
  const held = (((S.root || {})._last || {}).data || {})._rev, got = res._rev;
  const older = !!(held && got && held.epoch === got.epoch && got.rev < held.rev);
  if("inbox" in res && !older && S.paintWith) S.paintWith(res); else if(S.soft) S.soft();
  const why = res.lost ? tt("no_answer", null, "No hay conexión con tu agente. Vuelve a intentarlo.")
            : (res.ok === false || res.error) ? String(res.message || res.error) : "";
  if(why && S.root && S.root.isConnected) notice(S.root, why);
}
