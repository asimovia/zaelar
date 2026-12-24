// The map's shared actions, accessible from the same card with a keyboard or a tap.
const modes = {driving:"Car", walking:"Walk", bicycling:"Bike", transit:"Transit"};
const services = {photon:"Photon", nominatim:"Nominatim", openmeteo:"Open-Meteo", osrm:"OSRM"};
const providers = {
  google:["www.google.com", "Google Maps"],
  apple:["maps.apple.com", "Apple Maps"],
  osm:["www.openstreetmap.org", "OpenStreetMap"]
};

function node(tag, cls, text){
  const element = document.createElement(tag);
  element.className = cls;
  if(text) element.textContent = text;
  return element;
}

export function glyph(path){
  const ns = "http://www.w3.org/2000/svg";
  const icon = document.createElementNS(ns,"svg"), stroke = document.createElementNS(ns,"path");
  icon.setAttribute("viewBox","0 0 24 24");
  icon.setAttribute("aria-hidden","true");
  icon.setAttribute("class","mapglyph");
  stroke.setAttribute("d",path);
  icon.append(stroke);
  return icon;
}

function section(cls, title){
  const details = node("details",cls);
  details.append(node("summary","",title));
  return details;
}

function button(label, value, cls = ""){
  const b = node("button","hb-btn hb-btn--secondary " + cls,label);
  b.value = value;
  b.type = "submit";
  return b;
}

function field(name, label, value = ""){
  const input = node("input","hb-input");
  input.name = name;
  input.placeholder = label;
  input.setAttribute("aria-label",label);
  input.value = value;
  return input;
}

function submit(form, run, error){
  form.onsubmit = async event => {
    event.preventDefault();
    if(form.getAttribute("aria-busy") === "true") return;
    form.setAttribute("aria-busy","true");
    error.textContent = "";
    try{
      await run(event.submitter?.value, Object.fromEntries(new FormData(form)));
    }catch(e){
      error.textContent = e.message;
    }finally{
      form.removeAttribute("aria-busy");
    }
  };
  return form;
}

export function planner(el, data, ctx, t){
  const text = (key, fallback) => t(key,null,fallback);
  const old = el.querySelector(".maptools");
  const tools = node("div","maptools");
  const status = node("small","mapstatus");
  status.setAttribute("role","status");
  const message = status.cloneNode();
  const failure = text("failed","Could not complete the request. Try again.");
  async function act(action, payload = {}){
    // A trip belongs to the screen that asked for it: a tap here names this screen (INI-103-T7).
    if(action === "navigate" && typeof ctx.screen === "function")
      payload = {...payload, dev: await Promise.resolve(ctx.screen()).catch(() => "")};
    const result = await ctx.action(action,payload);
    if(!result?.ok){
      if(result?.error === "ambiguous_destination")
        throw new Error(text("ambiguous_destination","Which one?") + " " + (result.options || []).join(" · "));
      const reason = {unknown_place:"unknown_place", not_found:"unknown_place", ambiguous_place:"ambiguous_place",
        name_taken:"name_taken", bad_coords:"gps", missing_name:"missing_name"}[result?.error];
      throw new Error(reason ? text(reason,failure) : failure);
    }
    message.textContent = text("done","Done");
    return result;
  }
  async function location(){
    const dev = await ctx.device();
    const fix = await dev.location({precise:true});
    if(!Number.isFinite(fix?.lat) || !Number.isFinite(fix?.lon)) throw new Error(text("gps","Location unavailable"));
    return {lat:fix.lat,lon:fix.lon};
  }

  const mode = node("select","hb-input");
  mode.setAttribute("aria-label",text("mode","Travel mode"));
  for(const [key, fallback] of Object.entries(modes)){
    mode.add(new Option(text(key,fallback),key));
  }
  mode.value = data.guidance?.mode || data.mode || "driving";
  mode.onchange = async () => {
    mode.disabled = true;
    try{ await act("set_mode",{mode:mode.value}); }
    catch(e){ mode.value = data.mode || "driving"; status.textContent = e.message; }
    finally{ mode.disabled = false; }
  };
  const nav = submit(node("form","mapnav"), (_action, values) => act("navigate", {destination:values.destination.trim()}),status);
  const dest = field("destination",text("where","Where to?"));
  dest.required = true;
  const send = button("", "go");
  send.setAttribute("aria-label",text("go","Go"));
  send.append(glyph("M5 12h14m-6-6 6 6-6 6"));
  nav.append(glyph("M16 10a6 6 0 1 1-12 0 6 6 0 1 1 12 0M14.4 14.4 20 20"),dest,send);
  const places = section("mapplanner",text("places","Places"));
  const toggle = places.querySelector("summary");
  toggle.setAttribute("aria-label",toggle.textContent);
  toggle.title = toggle.textContent;
  toggle.replaceChildren(glyph("M6 4Q6 3 7 3H17Q18 3 18 4V21L12 17L6 21Z"));
  const drawer = node("div","mapdrawer");
  places.append(drawer);
  places.open = old?.querySelector(".mapplanner")?.open || false;
  if(!data.guidance) tools.append(nav);
  tools.append(mode);
  tools.append(places,status);

  const pin = data.places?.[data.selected-1];
  function editor(saved){
    const form = submit(node("form","mapfields"), async (source, values) => {
      const record = {name:values.name.trim(), aliases:values.aliases.split(",").map(x => x.trim()).filter(Boolean)};
      if(!record.name) throw new Error(text("missing_name","Enter a name"));
      if(saved) record.placeId = saved.placeId;
      else if(source === "gps") record.point = await location();
      else if(source === "pin") record.placeId = pin.id;
      else if(source === "target") record.point = {lat:data.guidance.lat, lon:data.guidance.lon};
      else {
        if(!values.address.trim()) throw new Error(text("address","Enter an address"));
        record.address = values.address.trim();
      }
      await act("learn", record);
      if(!saved) form.reset();
    },message);
    const name = field("name",text("name_label","Place name"),saved?.name || "");
    name.required = true;
    form.append(name,field("aliases",text("aliases","Aliases, separated by commas"),(saved?.aliases || []).join(", ")));
    if(saved){
      form.append(button(text("save","Save"),"save"));
    }else{
      form.append(field("address",text("address","Enter an address")),button(text("save_address","Save address"),"address"),
                  button(text("save_here","Save my position"),"gps"));
      if(data.guidance) form.append(button(text("save_target","Save destination"),"target"));
      else if(pin?.id) form.append(button(t("save_pin",{name:pin.name},"Save pin · {name}"),"pin"));
    }
    return form;
  }

  drawer.append(message);
  const learn = section("maplearn",text("add","Save a place"));
  learn.append(editor(null));
  drawer.append(learn);

  const origin = section("maporigin",text("from","From") + " · " + (data.origin?.name || text("current","Current location")));
  const from = submit(node("form","mapfields"),async (source, values) => {
    if(source === "gps") return act("set_origin",{point:await location(),name:text("gps_origin","Saved position")});
    if(source === "clear") return act("set_origin",{clear:true});
    if(!values.address.trim()) throw new Error(text("address","Enter an address"));
    return act("set_origin",{address:values.address.trim()});
  },message);
  from.append(field("address",text("address","Enter an address")),button(text("set_origin","Set origin"),"address"),
    button(text("use_gps","Use my position"),"gps"));
  if(data.origin) from.append(button(text("reset_origin","Clear origin"),"clear"));
  origin.append(from);
  drawer.append(origin);

  for(const saved of data.saved || []){
    const card = node("article","mapsaved");
    const go = submit(node("form","mapfields"),which => act(which,{placeId:saved.placeId}),message);
    const told = saved.tell === true;            // his notice on the way: a toggle, its state said and pressed
    const notice = button(told ? text("notice_on","Notice on the way: on") : text("notice_off","Notice on the way: off"),
      told ? "quiet_place" : "tell_place", "mapnotice");
    notice.setAttribute("aria-pressed", String(told));
    go.append(button(text("go","Go"),"navigate","mapvisit"),button(text("set_origin","Set origin"),"set_origin"),notice);
    const edit = section("mapedit",text("edit","Edit name and aliases"));
    edit.append(editor(saved));
    const remove = section("mapremove",text("remove","Remove"));
    const confirm = submit(node("form","mapfields"),() => act("forget",{placeId:saved.placeId}),message);
    confirm.append(button(t("confirm_remove",{name:saved.name},"Remove {name} from saved places"),"remove"));
    remove.append(confirm);
    const where = saved.address || ("way" in saved ? text("saved_here","Saved where you were") : "");   // a `here` save
    card.append(node("strong","",saved.name),node("small","",[...(saved.aliases || []),where].filter(Boolean).join(" · ")),
                go,edit,remove);
    drawer.append(card);
  }
  const health = section("mapservice",text("services","Map services"));
  health.open = old?.querySelector(".mapservice")?.open || false;
  if(data.providers_checked_at) health.append(node("small","",new Date(data.providers_checked_at*1000).toLocaleString(ctx.lang)));
  for(const entry of data.providers || []){
    const label = {ok:text("online","Available"),empty:text("empty_result","No result"),fail:text("offline","Unavailable")};
    const service = node("p","", [services[entry.provider] || entry.provider, label[entry.status] || label.fail,
      Number.isFinite(entry.ms) ? entry.ms + " ms" : ""].filter(Boolean).join(" · "));
    health.append(service);
  }
  const check = submit(node("form","mapfields"),() => act("check_providers"),message);
  check.append(button(text("check","Check services"),"check"));
  health.append(check);
  drawer.append(health);
  if(old) old.replaceWith(tools);
  else el.prepend(tools);
}

export function routeLinks(panel, target){
  const links = node("nav","maplinks");
  for(const [provider,[host, label]] of Object.entries(providers)){
    const href = target.links?.[provider];
    if(typeof href !== "string" || !href.startsWith("https://" + host + "/")) continue;
    const link = node("a","",label + " ↗");
    link.href = href;
    link.rel = "noopener noreferrer";
    link.target = "_blank";
    links.append(link);
  }
  if(links.childElementCount) panel.append(links);
}
