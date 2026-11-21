// Contacts widget — the provider icons in the bar, the sources screen and its sync/import boxes
// (refactor2710-12 T-03).
import { ICO_PEOPLE, ICO_SYNC, IMPORT_SOURCES, LIVE_SOURCES, SRC_SVG, _LANG, el2, hooks, srcKey,
  svgEl, tt } from "./shared.js";

// ── THE PROVIDER ICONS — STATUS, never a control (V2-887 step 9) ───────────────────────────────────────
// The operator's rule, 2026-11-11: «los contactos siempre aparecen todos; se filtra por grupos, por favoritos…
// estos botones solo se quedan apagados si no están conectados, y cuando están conectados se iluminan, pero no
// aparece la manita». So the icon says ONE thing — lit = connected, dimmed = not — and is not clickable: the
// plug button beside them is the one door to the sources. (V2-715 had made it a per-platform filter; a filter
// with no visible scope read as a dead button.) A source filter pushed by voice (`show_view source`) still lands
// and still shows its chip in the rail, where it can be removed.
export function renderProviderIcons(providers, el, data, ctx){
  const wrap = el2("div","ctconnicons");
  (providers||[]).forEach(p=>{
    const live = !!LIVE_SOURCES[p.id];
    const on = p.status === "connected";
    const ico = el2("span","ctconnicon" + (on?" on":"") + (live?"":" off"));
    const spec = SRC_SVG[p.id];
    if(spec){ ico.style.color = spec.color; ico.appendChild(svgEl(spec.path, {fill:true})); }
    else { ico.appendChild(svgEl(ICO_PEOPLE)); }
    ico.title = (p.label || p.id) + " — " + (!live ? tt("src_soon", null, "aún no disponible")
                                                   : on ? tt("src_connected", null, "conectado")
                                                        : tt("src_off", null, "sin conectar"));
    ico.setAttribute("role", "img");
    ico.setAttribute("aria-label", ico.title);
    wrap.appendChild(ico);
  });
  return wrap;
}

// ── THE SOURCES SCREEN — which address books feed the directory, and the sync switch of each ─────────────
// Linking a source is NOT done here (2026-10-04): every account is connected in the ⚙ Conectores section, the
// one door the voice and the buttons share. What stays is this card's own business — whether a linked
// source keeps bringing contacts in — and, for one that is not linked, the way to that section.
export function renderConnectors(el, host, data, ctx){
  const wrap = el2("div","ctconnscreen");
  const redraw = nd=>hooks.render(el,(nd&&nd.contacts)?nd:data,ctx);

  const head = el2("div","ctconnhead");
  head.appendChild(el2("div","ctconntitle", tt("sources_title", null, "Fuentes y sincronización")));
  const back = el2("button","ctconnback", "‹ " + tt("title", null, "Contactos"));
  back.onclick = ()=>{ el._ctScreen = null; hooks.render(el,data,ctx); };
  head.appendChild(back);
  wrap.appendChild(head);

  const sync = data.sync || {};
  (data.providers||[]).forEach(p=>{
    const live = !!LIVE_SOURCES[p.id];
    const on = p.status === "connected";
    const box = el2("div","ctsrcbox" + (live?"":" dim") + (on?" on":""));
    const row = el2("div","ctsrc");
    const ic = el2("div","ctsrcic");
    const spec = SRC_SVG[p.id];
    if(spec){ ic.style.color = spec.color; ic.appendChild(svgEl(spec.path,{fill:true})); }
    else { ic.appendChild(svgEl(ICO_PEOPLE)); }
    row.appendChild(ic);
    const tx = el2("div","ctsrctx");
    tx.appendChild(el2("div","ctsrcnm", p.label || p.id));
    const st = el2("div","ctsrcst");
    st.appendChild(el2("span","ctdot" + (on?" ok":"")));
    st.appendChild(document.createTextNode(
      !live ? tt("src_soon", null, "aún no disponible")
            : on ? tt("src_connected", null, "conectado")
                 : tt("src_off", null, "sin conectar")));
    tx.appendChild(st);
    row.appendChild(tx);
    if(live){
      const b = el2("button","ctbtn" + (on ? "" : " primary"),
                    on ? tt("src_manage", null, "Gestionar") : tt("src_connect", null, "Conectar"));
      b.onclick = ()=>ctx.openConnector(p.id);
      row.appendChild(b);
    }
    box.appendChild(row);
    if(live && on) box.appendChild(IMPORT_SOURCES[p.id] ? renderImportBox(el, data, ctx, p, redraw)
                                                        : renderSyncBox(el, data, ctx, sync, redraw));
    wrap.appendChild(box);
  });
  host.appendChild(wrap);
}

// ── WHAT A LINKED SOURCE BROUGHT (2026-11-21) — linking it is the ask: no switch, no import button ─────────
export function renderImportBox(el, data, ctx, p, redraw){
  const st = (p.sync || {});
  const box = el2("div","ctsync");
  const top = el2("div","ctsynctop");
  top.appendChild(svgEl(ICO_SYNC));
  top.appendChild(el2("b", null, tt("import_title", null, "Contactos y grupos")));
  box.appendChild(top);

  // WHAT IT BROUGHT, and — for the one platform that cannot be asked for everything — what that number
  // does NOT mean. A count presented as a total when it is not is a promise the card cannot keep.
  const bits = [];
  if(st.last){ bits.push(tt("import_added", {n: st.added || 0}, (st.added || 0) + " nuevos en la última pasada")); }
  if(p.id === "whatsapp"){ bits.push(tt("import_partial", null,
    "WhatsApp va entregando su libreta a medida que el móvil la sincroniza: esto es lo conocido hasta ahora")); }
  if(st.error){ bits.push(tt("sync_failed", null, "La última sincronización falló")); }
  if(bits.length){ const w=box.appendChild(el2("div","ctsyncwhen", bits.join(" · ")));
    if(st.error) w.title=String(st.error); }
  return box;
}

export function renderSyncBox(el, data, ctx, sync, redraw){
  const box = el2("div","ctsync");
  const top = el2("div","ctsynctop");
  top.appendChild(svgEl(ICO_SYNC));
  top.appendChild(el2("b",null, tt("sync_title", null, "Sincronización")));
  box.appendChild(top);

  // ONE state, said in one line — his own simplification: «quizás quieras simplificar esto de Google a
  // nosotros y nosotros a Google, quitando esas opciones y solo dejando la sincronización activa».
  const dir = el2("div","ctsyncdir");
  dir.appendChild(el2("span","ctsyncarrow", sync.twoWay ? "⇄" : "→"));
  dir.appendChild(el2("span",null, sync.twoWay
    ? tt("sync_two_way", null, "Google y zaelar se mantienen iguales. Lo que cambies aquí —un nombre, un "
        + "teléfono— también cambia en Google.")
    : tt("sync_one_way", null, "De Google hacia zaelar. Trae tus contactos; por ahora no puede devolver "
        + "los cambios que hagas aquí.")));
  box.appendChild(dir);

  // What would unblock two-way (an OAuth scope on the deployment's app) is the deployer's business, not the
  // person's: the direction line above already says what it does, and nothing on this card asks them to act.

  if(sync.blockedDeletes){
    // Said out loud rather than swallowed: the engine REFUSED to mirror a deletion it did not believe, and
    // a guard that protects silently is indistinguishable from one that is not there (V2-701).
    const w = el2("div","ctwarn", tt("sync_blocked_deletes", {n: sync.blockedDeletes},
      "Google decía que " + sync.blockedDeletes + " contactos se habían borrado. Eran demasiados de golpe, "
      + "así que no he borrado ninguno. Revísalo en Google y vuelve a sincronizar."));
    w.style.color = "var(--hb-danger,#D9534F)";
    w.style.borderLeftColor = "var(--hb-danger,#D9534F)";
    box.appendChild(w);
  }

  const foot = el2("div","ctsyncfoot");
  // The one control (2026-11-21): a SWITCH, off by default — on, what he changes here goes to Google too; what
  // Google holds comes in by itself either way. A pass under way survives a re-render (`sync.running`).
  const out = !!sync.out, busy = !!el._ctSyncing || !!sync.running;
  const sw = el2("button","ctswrow" + (out ? " on" : ""));
  sw.appendChild(el2("span","ctsw"));
  sw.appendChild(el2("span","ctswtx", tt("sync_to_google", null, "Enviar mis cambios a Google")));
  sw.appendChild(el2("span","ctswsub", busy ? tt("syncing", null, "Sincronizando…")
    : out ? tt("sync_out_on", null, "encendido") : tt("sync_out_off", null, "apagado")));
  sw.disabled = busy;
  sw.onclick = async()=>{
    el._ctSyncing = true; sw.disabled = true;
    try { const nd = await ctx.action("sync_contacts", {out: !out}); el._ctSyncing = false; redraw(nd); }
    catch(e){ el._ctSyncing = false; redraw(null); }
  };
  foot.appendChild(sw);
  const when = el2("div","ctsyncwhen");
  when.appendChild(el2("div",null, sync.last
    ? tt("sync_last", {when: new Date(sync.last*1000).toLocaleString(_LANG)},
         "Última vez: " + new Date(sync.last*1000).toLocaleString(_LANG))
    : tt("sync_never", null, "Todavía no se ha sincronizado")));
  const r = sync.lastResult || {};
  if(r.error){
    when.appendChild(el2("div",null, tt("sync_failed", null, "La última sincronización falló"))).title=String(r.error);
  } else if(sync.last){
    const bits = [];
    if(r.added) bits.push(tt("sync_added", {n:r.added}, r.added + " nuevos"));
    if(r.updated) bits.push(tt("sync_updated", {n:r.updated}, r.updated + " completados"));
    if(r.removed) bits.push(tt("sync_removed", {n:r.removed}, r.removed + " borrados"));
    if(r.pushed || r.created) bits.push(tt("sync_pushed", {n:(r.pushed||0)+(r.created||0)},
      ((r.pushed||0)+(r.created||0)) + " enviados a Google"));
    when.appendChild(el2("div",null, bits.length ? bits.join(" · ")
      : tt("sync_nothing", null, "sin cambios")));
  }
  foot.appendChild(when);
  box.appendChild(foot);
  return box;
}
