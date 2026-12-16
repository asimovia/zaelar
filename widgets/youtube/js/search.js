// youtube widget — THE ONE SEARCH DOOR (2026-11-17, the YouTube app's own): the bar's 🔍 turns the bar itself into the
// field — ← · field · ✕ — and an empty field lists his recent searches (`recent_queries`, written by the `search`
// action). The results page keeps the query in that field; ← leaves the typing, and over the results it puts them
// away: the icon bar and the feed come back, the results stay where they are and the 🔍 brings them back. Enter is the same `search` the voice sends. A repaint paints only its
// value, its words and the mode, never what he is typing; a REBUILD of the card (another video, the queue moving on)
// makes a new bar, and widget.js carries his words and the focus over to it (`carrySearch`).
import { Y } from "./state.js";
import { ICON_SEARCH, ICON_CLEAR, ICON_BACK, ICON_CLOCK, el, iconBtn, svgEl, tt } from "./shared.js";
import { reportState } from "./report.js";
import { fit } from "/frontend/app/lib/toolbar.js";

const norm = (s) => String(s || "").trim().toLowerCase();

export function buildSearch(root, ctx, selectTab){
  const form = el("form", "hb-yt-search");
  form.setAttribute("role", "search");
  const inp = el("input", "");
  inp.type = "search"; inp.name = "q"; inp.autocomplete = "off"; inp.enterKeyHint = "search";
  const back = iconBtn("hb-yt-sbtn hb-yt-sback", ICON_BACK, "", () => {
    const d = root._hbYtData || {};
    const band = (d.search_results || []).length || d.adding;
    if(Y.searching && band) inp.value = String(d.adding || d.search_query || "");   // back to the results he typed over
    else {
      // off the results: the icon bar and the feed come back, the results stay in the store — 🔍 shows them again
      if(band){ Y.fieldOff = String(d.search_query || ""); if(Y.repaintHome) Y.repaintHome(); }
      inp.value = "";
    }
    Y.searching = false;
    inp.blur();
    paintSearchMode(root);
  });
  const clr = iconBtn("hb-yt-sbtn hb-yt-sclr", ICON_CLEAR, "", () => {
    inp.value = ""; Y.searching = true; inp.focus(); paintSearchMode(root);
  });
  const go = el("button", "hb-yt-sbtn go");
  go.type = "submit";
  go.appendChild(svgEl(ICON_SEARCH));
  form.append(back, inp, clr, go);
  const submit = (q) => {
    q = String(q || "").trim();
    if(!q || !ctx || !ctx.action) return;
    inp.value = q;
    if(Y.tab !== "inicio" || Y.screen) selectTab("inicio");
    Y.searching = false; Y.fieldOff = "";
    inp.blur();
    paintSearchMode(root);
    ctx.action("search", {query: q});                   // the same data-op the voice uses; nothing plays
  };
  form.addEventListener("submit", (e) => { e.preventDefault(); submit(inp.value); });
  inp.addEventListener("focus", () => { if(!Y.searching){ Y.searching = true; paintSearchMode(root); } });
  inp.addEventListener("input", () => paintSearchMode(root));
  // His recent searches: a panel at the top of the body, shown while he types into an empty (or matching) field.
  const recent = el("div", "hb-yt-recent");
  recent.setAttribute("role", "listbox");
  recent.setAttribute("aria-label", tt("recent_searches", null, "Búsquedas recientes"));
  root._hbYtSearch = {form, inp, clr, back, go, recent, submit};
  return {form, inp, clr, recent};
}

// The results he put away with ← (`Y.fieldOff` holds their query): a new search, his or the voice's, is not put away.
export function putAway(d){ return !!Y.fieldOff && !d.adding && Y.fieldOff === String(d.search_query || ""); }

// Per render and on every change of mode: which face the bar wears, the field's value, the recent rows.
export function paintSearchMode(root){
  const S = root._hbYtSearch;
  if(!S) return;
  const d = root._hbYtData || {};
  // Its words, from the bundle on every paint (V2-694).
  S.inp.placeholder = tt("search_ph", null, "Buscar en YouTube…");
  S.inp.setAttribute("aria-label", tt("search_label", null, "Buscar vídeos"));
  [[S.back, tt("search_back", null, "Volver")], [S.clr, tt("clear_text", null, "Borrar el texto")], [S.go, tt("search_go", null, "Buscar")]]
    .forEach(([b, label]) => { b.title = label; b.setAttribute("aria-label", label); });
  const band = !Y.screen && Y.tab === "inicio" && !putAway(d) && ((d.search_results || []).length > 0 || !!d.adding);
  const typing = !!Y.searching && !Y.screen;
  if(Y.tab === "inicio" && d.search_query) reportState({results_hidden: putAway(d)});
  if(document.activeElement !== S.inp && !typing) S.inp.value = String(d.adding || d.search_query || "");
  const q = norm(S.inp.value);
  const recents = (Array.isArray(d.recent_queries) ? d.recent_queries : []).filter((r) => !q || norm(r).includes(q));
  root.classList.toggle("hb-yt-smode", band || typing);
  root.classList.toggle("hb-yt-typing", typing);
  const onBand = !!d.search_query && norm(S.inp.value) === norm(d.search_query);   // the field still says the results' query
  root.classList.toggle("hb-yt-recents", typing && recents.length > 0 && !onBand);
  if(S.refocus && typing){
    S.inp.focus({preventScroll: true});
    try{ S.inp.setSelectionRange(S.refocus.start, S.refocus.end); }catch(_){}
  }
  S.refocus = null;
  S.clr.style.visibility = S.inp.value ? "" : "hidden";
  const sig = recents.join("\n");
  if(S.recent.dataset.sig !== sig){
    S.recent.dataset.sig = sig;
    S.recent.textContent = "";
    recents.forEach((r) => {
      const b = el("button", "hb-yt-rq");
      b.type = "button";
      b.setAttribute("role", "option");
      b.append(svgEl(ICON_CLOCK), el("span", "", r));
      b.addEventListener("click", () => S.submit(r));
      S.recent.appendChild(b);
    });
  }
  fit(root.querySelector(".hb-yt-nav"));
}

// A rebuild of the card makes a new bar: what he was typing, and the focus, move over to it (and he stays in the
// typing only if he was). `old` = the previous bar's search, read before the card was emptied.
export function carrySearch(root, old){
  const S = root._hbYtSearch;
  if(!S || !old || !Y.searching) return;
  S.inp.value = old.value;
  if(old.focus) S.refocus = old;                        // once the bar wears the field (paintSearchMode): hidden, it cannot
}
export function searchSnapshot(root){
  const S = root._hbYtSearch;
  if(!S) return null;
  return {value: S.inp.value, focus: document.activeElement === S.inp, start: S.inp.selectionStart, end: S.inp.selectionEnd};
}
