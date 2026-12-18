// The library and manuscript follow the agent's selection. Keep the actual player
// mounted and unsaved form controls intact through unrelated status updates.
function add(parent, tag, text, cls) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  parent.appendChild(node);
  return node;
}

function mount(root) {
  const style = add(root, "style");
  style.textContent = `
    .hb-stories{width:100%;box-sizing:border-box;container-type:inline-size;color:var(--hb-ink,#F2F4F7);
      font:var(--fs-body,1rem)/var(--hb-lh,1.55) var(--sans,sans-serif);overflow-wrap:anywhere}
    .hb-stories *{min-width:0;box-sizing:border-box}
    .hb-stories :is(section,article,form,aside,.hb-st-stack){display:grid;align-content:start;gap:var(--sp-3,12px)}
    .hb-stories label{display:grid;gap:var(--sp-1,4px);font-size:var(--fs-caption,.92rem)}
    .hb-stories :is(input,textarea,select){width:100%;font:inherit;color:inherit;background:var(--hb-bg-soft,#272D35);
      padding:var(--sp-2,8px);border:1px solid var(--hb-line,#444);border-radius:var(--hb-r-s,8px)}
    .hb-stories textarea{resize:vertical;min-height:6em}
    .hb-stories :focus-visible{outline:2px solid var(--hb-accent,#A47CFF)}
    .hb-stories summary{cursor:pointer;font-weight:600;padding-block:var(--sp-2,8px)}
    .hb-stories details{border-top:1px solid var(--hb-line,#444)}
    .hb-stories :is(h2,h3,p){margin:0;white-space:pre-wrap}
    .hb-stories h2{font-size:var(--fs-display,1.45rem)}
    .hb-stories h3{font-size:var(--fs-title,1.12rem)}
    .hb-stories small{color:var(--hb-muted,#A7B2C2);font-size:var(--fs-caption,.92rem)}
    .hb-stories progress{width:100%;accent-color:var(--hb-accent,#A47CFF)}
    .hb-st-grid{display:grid;gap:var(--sp-2,8px);grid-template-columns:repeat(auto-fit,minmax(min(100%,10rem),1fr))}
    .hb-stories .hb-btn{max-width:100%;white-space:normal;height:auto;min-height:var(--hb-ctl-h,36px)}
    .hb-st-question{padding:var(--sp-3,12px);border-inline-start:3px solid var(--hb-accent,#A47CFF);
      background:var(--hb-bg-soft,#272D35);border-radius:var(--hb-r-s,8px)}
    .hb-stories article p{line-height:1.75;user-select:text}
    @container (width >= 44rem){.hb-stories section{grid-template-columns:minmax(14rem,1fr) 2fr;gap:var(--sp-6,32px)}}
  `;
  const panel = add(root, "div", null, "hb-stories");
  const error = add(panel, "div");
  error.setAttribute("role", "alert");
  const page = add(panel, "section");
  const audio = add(root, "audio");
  return {page, audio, error};
}

function button(parent, text, click, primary = false) {
  const b = add(parent, "button", text, "hb-btn hb-btn--" + (primary ? "primary" : "secondary"));
  b.type = "button";
  b.onclick = click;
  return b;
}

function field(parent, label, value = "", tag = "input") {
  const input = add(add(parent, "label", label), tag);
  input.value = value;
  return input;
}

function choose(parent, label, entries, value, change) {
  const select = field(parent, label, "", "select");
  for (const [id, name] of entries) add(select, "option", name).value = id;
  select.value = value;
  select.onchange = () => change?.(select.value);
  return select;
}

function submit(form, label, fn) {
  const b = button(form, label, null, true);
  b.type = "submit";
  form.onsubmit = async event => {
    event.preventDefault();
    b.disabled = true;
    try { await fn(); } finally { b.disabled = false; }
  };
}

function folded(parent, key, name, open = false) {
  const details = add(parent, "details");
  details.dataset.form = key;
  add(details, "summary", name);
  details.open = open;
  return add(details, "form");
}

function creator(parent, {book, profiles}, {tt, send, lang}) {
  const form = folded(parent, "create", tt("new"), !book);
  const title = field(form, tt("title"));
  title.required = true;
  const profile = choose(form, tt("profile"), Object.keys(profiles).map(id => [id, tt(id)]),
    "child", id => { minutes.value = profiles[id].minutes; });
  const minutes = field(form, tt("minutes"), profiles.child?.minutes || "");
  minutes.type = "number";
  minutes.step = "any";
  const brief = field(form, tt("brief"), "", "textarea");
  submit(form, tt("create"), () => send("create", {
    title: title.value, profile: profile.value, brief: brief.value, lang,
    ...(minutes.value ? {minutes: Number(minutes.value)} : {})
  }, true));
}

function editor(parent, book, chapter, options, {tt, send}) {
  const form = folded(parent, chapter ? "edit" : "new", chapter ? tt("edit") : tt("add"));
  const title = field(form, tt("title"), chapter?.title);
  title.required = true;
  const memory = book.profile === "memoir" ? field(form, tt("memory"), "", "textarea") : null;
  const passages = add(form, "div", null, "hb-st-stack");
  const lines = [];
  function passage(line) {
    const row = add(passages, "div", null, "hb-st-grid");
    const role = field(row, tt("speaker"), line.speaker || "narrator");
    const sound = choose(row, tt("effect"), [["", tt("none")], ...options.effects.map(k => [k, tt(k)])], line.effect || "");
    const body = field(passages, tt("text"), line.text, "textarea");
    lines.push(() => ({speaker: role.value.trim() || "narrator", text: body.value,
      ...(sound.value ? {effect: sound.value} : {})}));
  }
  if (chapter?.lines?.length) chapter.lines.forEach(passage);
  else passage({});
  button(form, tt("line"), () => passage({}));
  submit(form, tt("save"), () => {
    const prose = lines.map(read => read()).filter(line => line.text.trim());
    const notes = memory?.value.trim();
    if (!prose.length && !notes) return;
    return send("write_chapter", {
      book_id: book.id, title: title.value,
      ...(notes ? {notes} : {}),
      ...(prose.length ? {lines: prose, replace: !!chapter} : {}),
      ...(chapter ? {chapter_id: chapter.id} : {})
    }, true);
  });
}

function studio(parent, {book, options, job, track, playing}, chapter, {send, tt}, ui) {
  const id = {book_id: book.id};
  if (options.error) add(parent, "small", tt(options.error));
  const form = folded(parent, "audio", tt("audio"));
  const music = choose(form, tt("music"), [["", tt("none")], ...options.music.map(k => [k, tt(k)])], book.music || "");
  const roles = new Set(book.chapters.flatMap(c => c.lines.map(l => l.speaker || "narrator")));
  const choices = [["", tt("automatic")], ...options.voices.map(v => [v, v])];
  const cast = [...roles].map(role => [role, choose(form, role, choices, book.cast?.[role] || "")]);
  submit(form, tt("apply"), () => send("configure_audio", {...id, music: music.value,
    cast: Object.fromEntries(cast.filter(([, input]) => input.value).map(([role, input]) => [role, input.value]))}));
  const controls = add(parent, "div", null, "hb-st-grid");
  if (job?.status === "rendering") add(controls, "small", tt("rendering")).setAttribute("role", "status");
  else if (!options.error) {
    if (chapter?.lines.length) button(controls, tt("render"), () => send("render_audio", {...id, chapter_id: chapter.id}));
    if (roles.size && book.chapters.every(c => c.lines.length)) button(controls, tt("all"), () => send("render_audio", id));
  }
  if (job?.error) add(parent, "small", job.code === "out_of_space" ? tt(job.code) : tt("failed"));
  if (!track?.src) return;
  const recorded = book.chapters.find(c => c.id === book.scope);
  add(parent, "small", recorded?.title || book.title);
  const row = add(parent, "div", null, "hb-st-grid");
  button(row, playing ? tt("pause") : ui.audio.currentTime ? tt("resume") : tt("play"),
    () => send(playing ? "pause" : ui.audio.currentTime ? "resume" : "play"));
  const link = add(row, "a", tt("download"), "hb-btn hb-btn--secondary");
  link.href = track.download || track.src;
  link.download = "";
}

function paint(page, data, chapter, tools, ui) {
  const {book, books, progress, options} = data;
  const {send, tt} = tools;
  page.replaceChildren();
  const aside = add(page, "aside");
  if (books.length) choose(aside, tt("library"), books.map(b => [b.id, b.title]), book?.id || "",
    book_id => send("open_book", {book_id}));
  creator(aside, data, tools);
  const article = add(page, "article");
  if (!book) {
    add(article, "h2", tt("name"));
    add(article, "p", tt("start"));
    return;
  }
  add(article, "h2", book.title);
  add(article, "small", [tt(book.profile), progress.words + " / " + progress.target_words + " " + tt("words"),
    progress.minutes + " / " + book.minutes + " min"].join(" · "));
  const bar = add(article, "progress");
  bar.max = progress.target_words;
  bar.value = progress.words;
  bar.setAttribute("aria-label", tt("words"));
  if (book.final) add(article, "strong", tt("complete"));
  if (chapter) choose(aside, tt("chapter"), book.chapters.map((c, i) => [c.id, (i + 1) + ". " + c.title]),
    chapter.id, chapter_id => send("open_book", {book_id: book.id, chapter_id}));
  const next = progress.chapters?.find(c => c.id === progress.next_chapter);
  const question = chapter?.question || next?.question;
  if (book.brief) add(article, "p", book.brief);
  if (question || !progress.words) add(article, "p", question || (book.profile === "memoir" ? tt("interview") : tt("start")), "hb-st-question");
  if (chapter) editor(aside, book, chapter, options, tools);
  editor(aside, book, null, options, tools);
  if (book.chapters.some(c => c.lines.length)) {
    const toolsRow = add(aside, "div", null, "hb-st-grid");
    if (chapter?.lines.length) button(toolsRow, tt("read"), () => send("read", {book_id: book.id, chapter_id: chapter.id}));
    if (book.chapters.length > 1 && book.chapters.every(c => c.lines.length)) button(toolsRow, tt("readAll"), () => send("read", {book_id: book.id}));
    if (data.reading?.ids) {
      const reading = data.reading.on;
      button(toolsRow, reading ? tt("pause") : tt("resume"), () => send(reading ? "pause" : "resume"));
    }
    button(toolsRow, tt("export"), () => send("export_text", {book_id: book.id}));
    if (data.saved_rel) add(aside, "small", data.saved_rel);
  }
  studio(aside, data, chapter, tools, ui);
  if (chapter) {
    add(article, "h3", chapter.title);
    for (const line of chapter.lines) {
      if (line.speaker && line.speaker !== "narrator") add(article, "strong", line.speaker);
      add(article, "p", line.text);
    }
  }
}

export function render(root, data, ctx) {
  const ui = root._stories || (root._stories = mount(root));
  const {page, audio, error} = ui;
  const tt = key => {
    const k = "widgets.stories." + key;
    const message = ctx.t?.(k);
    return message && message !== k ? message : key;
  };
  async function send(action, payload = {}, open = false) {   // saving never opens: his hand opens what it saved
    error.textContent = "";
    try {
      const result = await ctx.action(action, payload);
      if (!result || result.ok === false) error.textContent = result?.code ? tt(result.code) : result?.error || tt("failed");
      else if (open) await send("open_book", {book_id: result.book_id, chapter_id: result.chapter_id});
    } catch { error.textContent = tt("failed"); }
  }
  if (!data?.profiles) return;
  if (!data.book?.id) data = {...data, book: null};
  const book = data.book;
  const chapter = book?.chapters.find(c => c.id === data.chapter_id) || book?.chapters[0];
  const report = applied => ctx.state?.({book_id: book?.id || "", chapter_id: chapter?.id || "",
    playing: !!ui.audible}, {applied});
  const snapshot = JSON.stringify([ctx.lang, data.books, book, data.chapter_id, data.options, data.job, data.track, data.playing, data.saved_rel, data.reading?.on]);
  if (snapshot !== ui.snapshot) {
    // A render can finish while a passage is being typed. Preserve the active
    // forms only when they still refer to the very same manuscript revision.
    const edition = JSON.stringify([ctx.lang, book?.id, chapter?.id, chapter, book?.cast, book?.music]);
    const drafts = ui.edition === edition ? [...page.querySelectorAll("details[open]")] : [];
    paint(page, data, chapter, {send, tt, lang: ctx.lang || "en"}, ui);
    for (const draft of drafts) {
      const fresh = [...page.querySelectorAll("details")].find(d => d.dataset.form === draft.dataset.form);
      fresh?.replaceWith(draft);
    }
    ui.edition = edition;
    ui.snapshot = snapshot;
  }
  const src = data.track?.src;
  if (src !== ui.src || data.seq !== ui.seq) {
    audio.pause();
    audio.removeAttribute("src");
    if (src) audio.src = src;
    ui.src = src;
    ui.seq = data.seq;
    ui.audible = false;
  }
  audio.onplaying = () => { ui.audible = true; report(false); };
  audio.onpause = () => { ui.audible = false; report(false); };
  audio.onended = () => send("ended", {seq: data.seq});
  ui.wantPlay = src && data.playing && ctx.running !== false;
  if (!ui.wantPlay) {
    audio.pause();
    if (error.querySelector("button")) error.replaceChildren();
  }
  else if (audio.paused) {
    const play = () => audio.play().catch(() => {
      if (ui.src !== src || ui.seq !== data.seq || !audio.paused || !ui.wantPlay) return;
      error.replaceChildren();
      button(error, tt("blocked"), () => { error.replaceChildren(); if (ui.wantPlay) play(); });
    });
    play();
  }
  report(true);
}
