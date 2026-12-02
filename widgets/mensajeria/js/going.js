// js/going.js — The place his hand asked for is on screen before the answer (V2-955 M6).
// ONE queue for the acts that move him (open a conversation, back to the list): one on its road at a time, in his
// order, so the server sees them in that order too; an act he superseded before it was sent is never sent. While the
// queue has anything, the card paints HIS place from what the page was last given (`widget.js` `_panes` reads
// `S.going`). When it empties, the last answer — the server's own view — is what is painted, and its reason is shown
// when it refused or never came. Nothing is kept past the answer: the server owns where he is.
import { S, tt } from "./state.js";
import { notice } from "./groupinfo.js";

export const LOADING_AFTER_MS = 120;    // a loading body is shown only when the answer is slower than this
export const ANSWER_WAIT_MS = 10000;    // an answer that has not come by then is said; nothing is asked again by itself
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

async function pump(){
  busy = true;
  let res = {};
  while(Q.length) res = await answered(Q.shift()());
  busy = false; S.going = null;
  if("inbox" in res && S.paintWith) S.paintWith(res); else if(S.soft) S.soft();
  const why = res.lost ? tt("no_answer", null, "No ha llegado respuesta. Vuelve a intentarlo.")
            : (res.ok === false || res.error) ? String(res.message || res.error) : "";
  if(why && S.root && S.root.isConnected) notice(S.root, why);
}
