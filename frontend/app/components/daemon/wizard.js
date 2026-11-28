// The INSTALL WIZARD of the daemon's screen (INI-056 §4.1, I-05…I-12): what the screen is while no computer is
// connected. Four steps — what it is · how to install it · install it · connect it — and then «Connected», which
// hands over to the settings tabs. The tabs never show before that: a «Folders» tab with no computer behind it is a
// promise the screen cannot keep.
//
//   1 WHAT IT IS ends on «See options», never «Install»: nothing is downloaded until step 3, and the button says so.
//     A self-hoster's engine (loopback) skips the rest: the daemon came with the repository, so step 1 is «Connect».
//   2 HOW: Mac, Windows, terminal/source — the visitor's own system preselected (the engine reads it from the
//     user-agent), every card's sentence following the release's own `signed` flag, and the guarantees, each one a
//     fact of the code (read-only folders + denylist, no cookie import, tunnel off until consent, loopback server).
//   3 INSTALL: the download (or the command) and three short steps; «Show connection code» moves on.
//   4 CONNECT: the one-time code is asked for on arrival, shown big with its countdown and Copy; the installed app
//     asks for it in its own dialog, or from its icon («Connect to my agent…»). An expired code offers a new one.
// The wizard ends by itself: when the computer answers, `DaemonSetup` switches it for «Connected».
import { h } from "../../core/dom.js?v=2";
import { createEffect, createMemo, createSignal, untrack } from "../../core/reactive.js?v=2";
import * as store from "../../core/store.js?v=2";
import * as api from "../../services/api.js?v=2";
import * as daemon from "../../services/daemon.js?v=3";
import { t } from "../../core/i18n.js?v=1";
import { clock } from "./pairing.js?v=2";

const OSES = ["macos", "windows", "source"];
const SOURCE_URL = "https://github.com/asimovia/zaelar/tree/main/daemon";
const REMOVE_URL = "https://zaelar.com/download#remove";

// Module signals: the step and the choice survive a close and reopen (he may close it to download).
const [step, setStep] = createSignal(1);
const [os, setOs] = createSignal("");

export function Wizard(ctx) {
  const [now, setNow] = createSignal(Date.now());
  const [asking, setAsking] = createSignal(false);
  const go = (n) => { setStep(n); api.uiEvent("daemon:wizard", { step: n }); };
  // ⚠️ WINDOWS IS «COMING SOON» UNTIL ITS INSTALLER IS PUBLISHER-SIGNED (INI-056, trust over speed): a consumer is
  // never told to click «Run anyway». Until the release says `signed: true`, a Windows visitor starts on the terminal
  // card, which checks the signature and raises no dialog. The flip is the release's own flag, nothing to edit here.
  const offered = (name) => name !== "windows" || (daemon.platforms().windows || {}).signed === true;
  const mine = () => { const p = (daemon.status() || {}).platform === "windows" ? "windows" : "macos";
    return offered(p) ? p : "source"; };
  const chosen = () => os() || mine();
  const entry = () => daemon.platforms()[chosen()] || {};
  // MEMOS: the status object changes on every poll, and a step rebuilt every 2 s would undo a «Copied».
  const pairable = createMemo(() => !!daemon.relay());
  const remote = createMemo(() => daemon.isRemote());

  // ── 4 · the code ───────────────────────────────────────────────────────────────────────────────────────
  const getCode = async () => {
    if (asking()) return;
    setAsking(true); ctx.setProblem("");
    const r = await daemon.pair();
    setAsking(false);
    api.uiEvent("daemon:pair", { ok: !!r.ok, wizard: true });
    if (r.ok) store.setDaemonPair({ code: r.code, expiresAt: r.expiresAt });
    else ctx.setProblem(ctx.said(r.error) || t("daemon.pair.failed"));
  };
  const code = () => { const p = store.daemonPair(); return p && p.code && p.expiresAt ? p : null; };
  const left = () => { const p = code(); return p ? p.expiresAt - now() : null; };
  const expired = createMemo(() => { const l = left(); return l != null && l <= 0; });
  createEffect(() => {
    if (step() !== 4 || !store.daemonSetupOpen()) return;
    const p = untrack(code);
    if (!p || p.expiresAt <= Date.now()) untrack(getCode);
  });
  let tick = null;
  createEffect(() => {
    const live = step() === 4 && store.daemonSetupOpen() && !!code();
    if (tick) { clearInterval(tick); tick = null; }
    if (live) { setNow(Date.now()); tick = setInterval(() => setNow(Date.now()), 1000); }
  });

  // ── pieces ─────────────────────────────────────────────────────────────────────────────────────────────
  const btn = (cls, key, onClick, disabled) => h("button", { class: cls, type: "button", onClick, disabled },
    typeof key === "function" ? key : () => t(key));
  const foot = (...kids) => h("div", { class: "dwz-foot" }, ...kids);
  const back = (n) => btn("dsx-dl-btn dwz-back", "daemon.wiz.back", () => go(n));
  const head = (n) => h("div", { class: "dwz-steps" },
    h("div", { class: "dwz-bar" }, ...[1, 2, 3, 4].map((i) => h("span", { class: i <= n ? "on" : "" }))),
    h("p", { class: "dwz-stepname" }, () => `${t("daemon.wiz.step", { n })} · ${t("daemon.wiz.name." + n)}`));

  const feature = (id) => h("div", { class: "dwz-feat" },
    h("b", {}, () => t(`daemon.wiz.f.${id}.title`)), h("p", {}, () => t(`daemon.wiz.f.${id}.body`)));

  const s1 = () => h("div", { class: "dwz-step", "data-step": "1" }, head(1),
    h("h3", { class: "dwz-h" }, () => t("daemon.wiz.s1.title")),
    h("p", { class: "dsx-lead" }, () => t("daemon.wiz.s1.lead")),
    feature("folders"), feature("signin"), feature("connection"),
    remote()
      ? foot(pairable() ? btn("dsx-link dwz-have", "daemon.wiz.s1.have", () => go(4)) : null,
             h("span", { class: "dwz-sp" }),
             h("span", { class: "dsx-note dwz-nodl" }, () => t("daemon.wiz.s1.nodl")),
             btn("dsx-primary dwz-next", "daemon.wiz.s1.next", () => go(2)))
      : h("div", { class: "dwz-local" },
          h("p", { class: "dsx-note" }, () => t("daemon.wiz.s1.local")),
          ctx.localConnect()));

  const card = (name) => {
    const e = daemon.platforms()[name] || {};
    const soon = !offered(name);
    const body = name === "source" ? "daemon.wiz.opt.source" : soon ? `daemon.wiz.opt.${name}.soon`
      : `daemon.wiz.opt.${name}.${e.signed === true ? "signed" : "unsigned"}`;
    return h("button", { class: () => "dwz-opt" + (chosen() === name ? " on" : "") + (soon ? " is-soon" : ""),
                         type: "button", "data-os": name, disabled: soon,
                         onClick: () => { setOs(name); api.uiEvent("daemon:platform", { platform: name }); } },
      soon ? h("span", { class: "dsx-tag dsx-soon" }, () => t("daemon.wiz.soon"))
        : name === mine() ? h("span", { class: "dsx-tag dsx-default" }, () => t("daemon.wiz.here")) : null,
      h("b", {}, () => t("daemon.wiz.os." + name)),
      h("p", {}, () => t(body)));
  };
  const s2 = () => h("div", { class: "dwz-step", "data-step": "2" }, head(2),
    h("h3", { class: "dwz-h" }, () => t("daemon.wiz.s2.title")),
    pairable() ? null : h("p", { class: "dsx-warn" }, () => t("daemon.remote.limit")),
    h("p", { class: "dsx-lead" }, () => t("daemon.wiz.s2.lead")),
    h("div", { class: "dwz-opts" }, ...OSES.map(card)),
    h("ul", { class: "dwz-guar" }, ...["folders", "files", "connection", "local", "icon"].map((g) =>
      h("li", { "data-g": g }, () => t("daemon.wiz.g." + g)))),
    h("p", { class: "dsx-note" }, h("a", { class: "dsx-link", href: REMOVE_URL, target: "_blank", rel: "noopener" },
      () => t("daemon.wiz.remove"))),
    foot(back(1), h("span", { class: "dwz-sp" }),
      btn("dsx-primary dwz-next", () => t("daemon.wiz.s2.next", { os: t("daemon.wiz.os." + chosen()) }), () => go(3))));

  const howto = (name) => h("ol", { class: "dwz-howto" }, ...[1, 2, 3].map((i) =>
    h("li", {}, h("b", {}, () => t(`daemon.wiz.${name}.${i}.title`)), h("p", {}, () => t(`daemon.wiz.${name}.${i}.body`)))));
  const s3 = () => {
    const name = chosen();
    const e = entry();
    const file = name === "macos" ? (e.package || e.artifact) : e.artifact;
    const how = name === "macos" && !e.package ? "mac_zip" : name === "macos" ? "mac" : name === "windows" ? "win" : "";
    return h("div", { class: "dwz-step", "data-step": "3" }, head(3),
      h("h3", { class: "dwz-h" }, () => t("daemon.wiz.s3.title." + name)),
      name === "source"
        ? h("div", { class: "dwz-source" },
            h("p", { class: "dsx-note" }, () => t("daemon.wiz.source.lead")),
            ...["macos", "windows"].filter((p) => (daemon.platforms()[p] || {}).command).map((p) =>
              h("div", { class: "dsx-cmd-row" },
                h("code", { class: "dsx-cmd" }, daemon.platforms()[p].command),
                h("button", { class: "dsx-copy", onClick: () => ctx.copy(daemon.platforms()[p].command) },
                  () => ctx.copied() ? t("daemon.cmd.copied") : t("daemon.cmd.copy")))),
            h("p", { class: "dsx-note" }, () => t("daemon.wiz.source.code"), " ",
              h("a", { class: "dsx-link", href: SOURCE_URL, target: "_blank", rel: "noopener" }, "GitHub")))
        : h("div", {},
            file ? h("a", { class: "dsx-primary dwz-download", href: file, download: "",
                            onClick: () => api.uiEvent("daemon:download", { platform: name }) },
                     () => t("daemon.wiz.download." + name))
                 : h("p", { class: "dsx-note" }, () => t("daemon.download.unavailable")),
            name === "macos" && e.package && e.package_intel
              ? h("p", { class: "dsx-note dwz-intel" }, () => t("daemon.wiz.s3.intel"), " ",
                  h("a", { class: "dsx-link", href: e.package_intel, download: "" }, () => t("daemon.wiz.s3.intel_link")))
              : null,
            e.checksums ? h("p", { class: "dsx-note dwz-sums" }, () => t("daemon.wiz.s3.sums"), " ",
              h("a", { class: "dsx-link", href: e.checksums, target: "_blank", rel: "noopener" },
                () => t("daemon.note.checksums_link"))) : null,
            howto(how)),
      foot(back(2), h("span", { class: "dwz-sp" }),
        pairable() ? btn("dsx-primary dwz-next", "daemon.wiz.s3.next", () => go(4)) : null));
  };

  const s4 = () => h("div", { class: "dwz-step", "data-step": "4" }, head(4),
    h("h3", { class: "dwz-h" }, () => t("daemon.wiz.s4.title")),
    h("p", { class: "dsx-lead" }, () => t("daemon.wiz.s4.lead")),
    h("div", { class: "dwz-pair" },
      h("div", { class: "dwz-code-col" },
        h("div", { class: () => "dsx-pair-code dwz-code" + (expired() ? " is-expired" : ""),
                   "aria-label": () => t("daemon.pair.code_label") }, () => (code() || {}).code || "····-····"),
        h("p", { class: "dsx-note dsx-pair-left" }, () => {
          const l = left();
          return l == null ? (asking() ? t("daemon.pair.asking") : "") : l <= 0 ? t("daemon.wiz.s4.expired")
            : t("daemon.pair.expires_in", { left: clock(l) });
        }),
        () => expired()
          ? btn("dsx-primary dwz-again", "daemon.pair.again", getCode, asking)
          : h("div", { class: "dwz-code-row" },
              btn("dsx-mini dwz-copy", () => ctx.copied() ? t("daemon.cmd.copied") : t("daemon.cmd.copy"),
                () => code() && ctx.copy(code().code)),
              h("span", { class: "dwz-wait" }, h("span", { class: "dwz-spin" }), () => t("daemon.wiz.s4.waiting")))),
      h("p", { class: "dsx-note dwz-where" }, () => t("daemon.wiz.s4.where"))),
    foot(back(3)));

  const steps = { 1: s1, 2: s2, 3: s3, 4: s4 };
  return h("section", { class: "dwz", "data-card": "wizard" },
    () => { const n = step(); remote(); pairable(); return untrack(steps[n] || s1); });
}

// «Connected»: shown once, when the computer answers while the wizard was the screen. «Choose folders» opens that
// tab; «Not now» the status. Either way the wizard starts from step 1 next time it is needed.
export function Connected(done) {
  const leave = (tab) => { setStep(1); setOs(""); done(tab); };
  return h("section", { class: "dwz dwz-ok", "data-card": "connected" },
    h("div", { class: "dwz-okdot" }, "✓"),
    h("h3", { class: "dwz-h" }, () => t("daemon.wiz.ok.title")),
    h("p", { class: "dsx-lead" }, () => t("daemon.wiz.ok.lead")),
    h("p", { class: "dsx-note" }, () => t("daemon.wiz.ok.note")),
    h("div", { class: "dwz-foot" },
      h("button", { class: "dsx-dl-btn dwz-later", type: "button", onClick: () => leave("status") }, () => t("daemon.wiz.ok.later")),
      h("button", { class: "dsx-primary dwz-folders", type: "button", onClick: () => leave("folders") },
        () => t("daemon.wiz.ok.folders"))));
}
