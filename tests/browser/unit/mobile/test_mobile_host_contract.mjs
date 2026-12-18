// ============================================================================
// test_mobile_host_contract.mjs — THE CONTRACT THAT MAKES THE MOBILE SPLIT SAFE TO KEEP (V2-124).
//
// What this protects, and why it is the RIGHT thing to test:
//
// The mobile shell (frontend/mobile/) is a second host for two contracts that services/sse.js and every widget
// already speak. It works today. The question this file answers is whether it will still work in three months,
// when someone adds a method to sse.js's host protocol, or renames one, or deletes a Deck method that looked
// unused — with the DESKTOP staying green the whole time, because the desktop has its own host.
//
// So the assertions are DERIVED FROM THE SOURCE OF TRUTH, never a hand-copied list:
//   1. every `desktop.<method>` that sse.js actually calls must exist on Deck  → a method added there fails here
//   2. plus setRunning (main.js) and _reportOpen (session-lk.js), the two the bridges call directly
//   3. no `/api/...` or `/widgets/...` endpoint invented by the Deck that the desktop host does not also use
//      — the mobile shell adds NO backend surface, and a typo'd URL is a feature that fails silently at runtime
//   4. the palette/veil stylesheets are SHARED, not forked (a second copy of the --hb-* tokens would not fail
//      loudly: it would make a widget paint wrong colors in one shell only)
//   5. the desktop layout stylesheet is NOT loaded by the mobile shell, which is the entire point of the split
//
// A test that hard-coded the 13 method names would pass forever while the phone silently ignored the brain.
// Run: node tests/browser/unit/mobile/test_mobile_host_contract.mjs
// ============================================================================

import { readFileSync, readdirSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));
const ENGINE = join(HERE, "..", "..", "..", "..");
const read = (...p) => readFileSync(join(ENGINE, ...p), "utf8");

const SSE = read("frontend", "app", "services", "sse.js");
const SESSION_LK = read("frontend", "app", "services", "session-lk.js");
const DESKTOP = read("frontend", "app", "widgets", "desktop.js");
const DECK = read("frontend", "mobile", "app", "shell", "Deck.js");
const MOBILE_MAIN = read("frontend", "mobile", "app", "main.js");
const MOBILE_HTML = read("frontend", "mobile", "index.html");
const DESKTOP_HTML = read("frontend", "index.html");
const MOBILE_CSS = read("frontend", "mobile", "app", "styles.css") + read("frontend", "app", "core", "dock.css");   // the one dock's sheet
const PALETTE = read("frontend", "app", "core", "palette.css");
const SW = read("frontend", "mobile", "sw.js");
const INGRESS = read("server", "ingress.py");
const DOCKBAR = read("frontend", "mobile", "app", "shell", "DockBar.js") + read("frontend", "app", "components", "Dock.js");   // the phone lends, the one dock draws
const DECK_CSS = null; // (Deck.js is already read above as DECK)
const ORB_JS = read("frontend", "app", "components", "Orb.js");

let failures = 0;
function check(name, ok, detail = "") {
  if (ok) { console.log(`  ok   ${name}`); return; }
  failures++;
  console.log(`  FAIL ${name}${detail ? "\n       " + detail : ""}`);
}

// ── 1+2. THE HOST CONTRACT, read out of the bridges themselves ────────────────────────────────────────────────
const sseCalls = [...new Set([...SSE.matchAll(/\bdesktop\.([a-zA-Z_][a-zA-Z0-9_]*)\s*\(/g)].map((m) => m[1]))];
check("sse.js exposes a non-trivial host protocol", sseCalls.length >= 10,
  `found only ${sseCalls.length}: ${sseCalls.join(", ")} — if sse.js was refactored, this test is reading the wrong thing`);

const bridgeCalls = [...new Set([...SESSION_LK.matchAll(/__zaelarDesktop\.([a-zA-Z_][a-zA-Z0-9_]*)\s*\(/g)].map((m) => m[1]))];
const mainCalls = [...new Set([...MOBILE_MAIN.matchAll(/\bdeck\.([a-zA-Z_][a-zA-Z0-9_]*)\s*\(/g)].map((m) => m[1]))];
const required = [...new Set([...sseCalls, ...bridgeCalls, ...mainCalls, "setRunning"])];

// A method on a class body: `name(` or `async name(` at the start of an indented line.
const deckMethods = new Set([...DECK.matchAll(/^\s{2}(?:async\s+)?([a-zA-Z_][a-zA-Z0-9_]*)\s*\(/gm)].map((m) => m[1])
  .concat([...DECK.matchAll(/^\s{2}(?:get|set)\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(/gm)].map((m) => m[1])));

const missing = required.filter((m) => !deckMethods.has(m));
check("Deck implements every method the bridges call", missing.length === 0,
  `missing on Deck: ${missing.join(", ")}\n       required (derived from sse.js + session-lk.js + mobile main.js): ${required.join(", ")}`);

// The desktop host must satisfy the same protocol — if it stops, the protocol changed and BOTH hosts need looking at.
const desktopMethods = new Set([...DESKTOP.matchAll(/^\s{2}(?:async\s+)?([a-zA-Z_][a-zA-Z0-9_]*)\s*\(/gm)].map((m) => m[1]));
const desktopMissing = sseCalls.filter((m) => !desktopMethods.has(m));
check("the desktop host still satisfies the same protocol (sanity check on how this test reads code)",
  desktopMissing.length === 0, `missing on Desktop: ${desktopMissing.join(", ")}`);

// ── 3. EVERY ENDPOINT THE DECK FETCHES MUST REALLY EXIST ──────────────────────────────────────────────────────
// Checked against the ROUTE DECLARATIONS in Python, not against what the desktop host happens to use — the Deck
// legitimately calls one route the desktop does not (`/widgets/identify`, the server-side name resolver), and a
// test phrased as "whatever the desktop does" would have forced a worse Deck to stay green.
//
// This is the failure mode worth catching: a mistyped or invented URL 404s inside a best-effort fetch, the catch
// swallows it, and the feature silently does nothing. Nothing else in this repo would notice.
const urlsIn = (src) => [...src.matchAll(/["'`](\/(?:api|widgets)\/[a-zA-Z0-9_\-./{}$]*)/g)].map((m) => m[1]);
// A route pattern and a call site have different shapes: `/widgets/{wid}/data` vs `/widgets/${baseId}/data`.
// Both collapse to `/widgets/:p/data` so they can be compared at all.
const norm = (u) => u
  .replace(/\$\{[^}]*\}/g, ":p")       // JS template interpolation
  .replace(/\{[^}]*\}/g, ":p")          // FastAPI path parameter
  .replace(/\?.*$/, "")                 // query string is not part of the route
  .replace(/\/+$/, "");
const PY_SOURCES = ["widgets/server_api.py", "widgets/client_files.py",   // refactor2710-12: widget.js + js/ routes
                    "server/pages.py", "server/config_api.py", "server/voice_api.py",
                    "server/canvas_api.py",   // V2-778 F1: the canvas routes left voice_api.py
                    "server/run_api.py", "server/reset_api.py",   // refactor2710-13: voice_api sub-routers
                    "server/connectors_api.py",   // refactor2710-13: mounted by config_api
                    "nucleo/cli/worker_api.py", "nucleo/pulse/cron_api.py", "memory/server_api.py", "server/livekit_api.py",
                    "server/feedback_api.py", "server/i18n_api.py"];
const declared = new Set();
for (const f of PY_SOURCES) {
  let src = "";
  try { src = read(...f.split("/")); } catch { continue; }
  for (const m of src.matchAll(/@(?:router|app)\.(?:get|post|put|delete|patch)\(\s*["']([^"']+)["']/g)) declared.add(norm(m[1]));
}
// `/api/canvas/state`, `/api/client-log`, `/api/desktop/epoch` and friends are declared in server/__init__.py,
// which is 31 KB of app wiring — scanned too rather than special-cased, so this list needs no maintenance.
for (const m of read("server", "__init__.py").matchAll(/@app\.(?:get|post|put|delete|patch)\(\s*["']([^"']+)["']/g)) declared.add(norm(m[1]));

check("the route scan found the real API surface", declared.size >= 40,
  `only ${declared.size} routes found — the decorator scan is reading the wrong files, so the check below proves nothing`);

const deckUrls = [...new Set(urlsIn(DECK).map(norm))];
const unknown = deckUrls.filter((u) => !declared.has(u));
check("every endpoint the Deck fetches is a declared backend route", unknown.length === 0,
  `not declared anywhere: ${unknown.join(", ")}\n       (the Deck fetches: ${deckUrls.join(", ")})`);

// ── 4. SHARED PALETTE, NOT A FORK ─────────────────────────────────────────────────────────────────────────────
check("palette.css owns the --hb-* color contract", /--hb-bg\s*:/.test(PALETTE) && /--hb-accent\s*:/.test(PALETTE));
check("both shells link palette.css",
  /core\/palette\.css/.test(MOBILE_HTML) && /core\/palette\.css/.test(DESKTOP_HTML));
check("both shells link shared-surfaces.css (the veils/banner they both mount)",
  /core\/shared-surfaces\.css/.test(MOBILE_HTML) && /core\/shared-surfaces\.css/.test(DESKTOP_HTML));
// The forked-palette failure mode: mobile CSS defining tokens instead of consuming them.
const mobileDefinesTokens = /^\s*--hb-[a-z0-9-]+\s*:/m.test(MOBILE_CSS);
check("the mobile stylesheet CONSUMES the palette and does not redefine it", !mobileDefinesTokens,
  "mobile/app/styles.css defines an --hb-* token; it must come from app/core/palette.css or the two shells will drift");

// ── 5. THE SPLIT IS REAL ──────────────────────────────────────────────────────────────────────────────────────
// Match only real <link href=...> values: the surrounding prose in that file NAMES app/styles.css to explain why
// it is absent, and a substring test would fail on the explanation. Assertions must read markup, not comments.
const linkedCss = [...MOBILE_HTML.matchAll(/<link[^>]+href=["']([^"']+)["']/g)].map((m) => m[1]);
check("the mobile shell does NOT load the desktop layout stylesheet",
  // Anchored at /static/app/: the mobile shell's OWN stylesheet is /static/mobile/app/styles.css, which a looser
  // pattern matches too — the check would then fail on the very file it is meant to require.
  !linkedCss.some((h) => /^\/static\/app\/styles\.css/.test(h)),
  `mobile/index.html links the desktop stylesheet (${linkedCss.join(", ")}) — that ~90 KB of 3-column canvas is exactly what this shell exists to avoid`);
check("nothing in the desktop app imports from mobile/",
  !/mobile\//.test(DESKTOP) && !/mobile\//.test(SSE),
  "the dependency must point one way only: mobile may import shared app/ code, never the reverse");
check("the mobile shell shares the STORE (one truth about the agent, not two)",
  /app\/core\/store\.js/.test(MOBILE_MAIN),
  "a mobile-only store would be a second truth about power/energy/chat — the failure mode this codebase has paid for repeatedly");

// ── the service worker must stay almost empty ──────────────────────────────────────────────────────────────────
// A cached module is a stale agent. The engine serves `/` with no-store precisely to prevent that, so a SW that
// grew a cache would silently undo it — and the symptom would be a phone running an agent version that no longer
// exists. These two assertions are the ratchet on that.
check("the service worker only intercepts navigations",
  /\.mode\s*!==\s*["']navigate["']/.test(SW),
  "sw.js must bail out for anything that is not a navigation — /api/*, /events (SSE) and /widgets/* must never pass through it");
check("the service worker never stores a response",
  !/\.put\s*\(/.test(SW),
  "sw.js calls cache.put — the shell must never be stored, or a reload can serve stale JavaScript");

// ── the PWA's three root paths must be in the admission allowlist, or they 401 on a routing Machine ────────────
for (const path of ["/m", "/manifest.webmanifest", "/sw.js"]) {
  check(`ingress.py allowlists ${path}`, INGRESS.includes(`"${path}"`),
    `server/ingress.py's PUBLIC_EXACT does not list ${path}; a browser would get 401 before any session exists`);
}


// ── THE DOCK: the MIC is the CENTRE (V2-956 T7, 2026-12-03; the orb was, 2026-08-18 → 2026-12-03) ──────────────────
// Operator's design: the mic in the centre, three controls a side, no orb and no fixed ⏻ in the dock; the stop rises
// over the mic after his mute, and with the agent stopped the centre is the ⏻.
const zones = [...DOCKBAR.matchAll(/class:\s*"(zm-side|zm-centre)[" ]/g)].map((m) => m[1]);
check("the dock is side / centre / side, in that order",
  zones.join(",") === "zm-side,zm-centre,zm-side",
  `the dock's zones are [${zones}] — the orb must sit in a zm-centre BETWEEN two zm-side groups`);
// minmax(0, 1fr) and NOT a bare `1fr`: `1fr` means minmax(AUTO, 1fr), so the 3-button side grows its own track
// past its fair share and shoves the orb off centre — measured at 8px before this was pinned (2026-08-18).
check("the CSS centres the orb on the SCREEN, not between its neighbours",
  /grid-template-columns:\s*minmax\(\s*0\s*,\s*1fr\s*\)\s+auto\s+minmax\(\s*0\s*,\s*1fr\s*\)/.test(MOBILE_CSS),
  "the side tracks must have a 0 floor, or the wider side pushes the orb off centre");

// ONE power handler, shared by both faces of the centre slot. Two handlers is how the ⏻ and the orb start
// disagreeing about what stopped means — and since V2-092 the switch is the SERVER's state, so a mobile-only
// path that flipped a local signal would show "stopped" while the agent kept working.
// V2-792 §9 — and ONE door for BOTH shells: the phone's copy started the session before the server had the switch
// on (refused, 2026-10-25). Both faces call the centre rule; the rule and the switch live in `services/power.js`,
// the same door the desktop ⏻ and the desktop bar slot use.
// V2-870: inside the native app the call is wrapped in the AI-consent gate — still the ONE centre rule.
const onClicks = [...DOCKBAR.matchAll(/onClick:\s*\(\)\s*=>\s*(?:consent\.gate\(\(\)\s*=>\s*)?power\.centreTap\(/g)].length;
check("the stopped ⏻ goes through the ONE centre rule", onClicks === 1,
  `found ${onClicks} onClick → power.centreTap — the stopped-state ⏻ must call it, once`);
check("the stop over the mic goes through the power door",
  /power\.setPower\(true,\s*"dock"\)/.test(DOCKBAR), "the ⏻ that rises after his mute must stop through services/power.js");
check("the dock has no power path of its own", !/api\.runSt(op|art)\s*\(/.test(DOCKBAR),
  "DockBar.js calls the run switch directly; it must go through services/power.js");
const POWER = read("frontend", "app", "services", "power.js");
// Assert the CALL, not the substring: `includes("api.runStop")` also matches a renamed `api.runStopX`, so it
// would stay green through exactly the drift it exists to catch (found by breaking it on purpose).
for (const seam of [/api\.runStop\s*\(/, /api\.runStart\s*\(/, /store\.markPowerCommand\s*\(/, /store\.markPowerOnPending\s*\(/]) {
  check(`the power door goes through ${seam.source}`, seam.test(POWER),
    "that is the seam the ⏻ needs; a parallel path desynchronises the screen from the server");
}
check("the session starts only AFTER the server has the switch on",
  /api\.runStart\([^)]*\)\.then\(\(\)\s*=>\s*\{[\s\S]{0,200}session\.start\(\)/.test(POWER),   // V2-837: the call carries its cause
  "power.js must call session.start() inside runStart().then — the 2026-10-25 refusal");

// NO ORB in the dock (T7), and the centre's two faces are each built ONCE: a reactive child function that returns a
// button mints a new node on every change (V2-124's lesson: the detached canvas, 2026-08-18).
check("no orb in the dock", !/OrbMini/.test(DOCKBAR) && !existsSync(join(HERE, "../../../../frontend/mobile/app/shell/OrbMini.js")),
  "the dock has no orb since V2-956 T7: the agent's voice is the bar on its edge");
check("the centre's faces are built once each",
  [...DOCKBAR.matchAll(/"zm-ic zm-pwr /g)].length === 1 && [...DOCKBAR.matchAll(/" zm-mic pwr-"/g)].length === 1
  && !/=>\s*h\("button"/.test(DOCKBAR), "a centre face is built inside an arrow function, or twice");
// Both faces of the centre slot are therefore always mounted, and swapped by VISIBILITY.
check("the centre slot swaps its two faces by visibility, not by rebuilding",
  /zm-hide/.test(DOCKBAR) && /\.zm-hide\s*\{[^}]*display:\s*none/.test(MOBILE_CSS),
  "the hidden face must be display:none so it takes no space and catches no taps");

// ── the mobile glyphs ARE the desktop's, derived from Orb.js rather than eyeballed ──────────────────────────────
// The claim in DockBar.js's header is that an operator who knows one shell reads the other. That is only true
// while the shapes match, and a comment cannot enforce it: if the desktop redraws its mic, this goes red and
// somebody has to decide, instead of the two shells drifting apart unnoticed.
// WHICH glyphs the dock carries is the OPERATOR's decision and it changes (V2-573 retired the captions and the
// speaker buttons and added DESK and the ☰ MENU, which the desktop has no twin for). What must never change silently is
// that a glyph present in BOTH shells is the SAME drawing. So the pairing is derived from the dock itself: every
// Orb.js glyph whose name the dock also declares is compared shape by shape. A hardcoded list would have gone red
// for a deliberate removal — reporting a decision as a regression, which is how a guard gets deleted instead of
// read. The MICROPHONE has one owner since 2026-12-18 (#827): `lib/icons.js` draws it and both shells import it, so it
// is checked below by import, not by shape.
const GLYPH_PAIRS = [["SPK_ON", "SPK_ON"], ["SPK_OFF", "SPK_OFF"],
                     ["CAP_ICON", "CAP"], ["CHAT_ICON", "CHAT"], ["PWR_ICON", "PWR"],
                     ["BOT_ICON", "BOT"]];   // BOT: the wake word left the dock (V2-876 D-C); kept for the pairing rule
let sharedGlyphs = 0;
for (const [orbName, dockName] of GLYPH_PAIRS) {
  const m = ORB_JS.match(new RegExp(`const ${orbName}\\s*=\\s*\`([^\`]*)\``));
  check(`Orb.js still defines ${orbName} (this test reads it as the source of truth)`, !!m);
  if (!m) continue;
  if (!new RegExp(`const\\s+${dockName}\\s*=`).test(DOCKBAR)) continue;   // the dock does not carry this one
  sharedGlyphs++;
  const shapes = [...m[1].matchAll(/<(?:path\s+d|rect\s+x)="[^"]+"/g)].map((x) => x[0]);
  const absent = shapes.filter((sh) => !DOCKBAR.includes(sh));
  check(`the mobile dock draws the same ${orbName} as the desktop`, absent.length === 0,
    `these shapes from Orb.js's ${orbName} are not in DockBar.js: ${absent.join(" | ")}`);
}
// The mic: one drawing in lib/icons.js, imported by the eye's lid and the dock; a shell drawing its own is the drift
// #827 removed (the dock's copy had lost the slash's class).
const ICONS_JS = read("frontend", "app", "lib", "icons.js");
// The glyphs are READ from their exports (a template literal, on as many lines as it likes), and each drawn element is
// compared as a set of attributes — order, spacing and line breaks are not the drawing, so they never hide a copy.
const exported = (name) => (ICONS_JS.match(new RegExp(`export const ${name}\\s*=\\s*\`([^\`]*)\``)) || [])[1] || "";
const shapes = (svg) => [...svg.matchAll(/<(rect|path|circle|line|polyline|polygon)\b([^>]*?)\/?>/g)].map(([, tag, attrs]) => {
  const kv = [...attrs.matchAll(/([\w-]+)\s*=\s*"([^"]*)"/g)].map(([, k, v]) => [k, v.replace(/\s+/g, " ").trim()]);
  return { cls: (kv.find(([k]) => k === "class") || [])[1] || "",
           key: tag + JSON.stringify(kv.filter(([k]) => k !== "class").sort()) };
});
const MIC_OPEN = shapes(exported("MIC_OPEN_ICON")), MIC_OFF = shapes(exported("MIC_OFF_ICON"));
check("lib/icons.js owns the mic glyphs", MIC_OPEN.length >= 2 && MIC_OFF.some((sh) => sh.cls === "mic-slash"),
  "MIC_OPEN_ICON and MIC_OFF_ICON are exported, and the stopped one keeps the slash's class");
for (const [shell, src] of [["Orb.js", ORB_JS], ["Dock.js", read("frontend", "app", "components", "Dock.js")]]) {
  const own = new Set(shapes(src).map((sh) => sh.key));
  const copied = MIC_OPEN.every((sh) => own.has(sh.key));      // every element of the mic, drawn again in the shell
  check(`${shell} draws the mic from lib/icons.js`,
    /import\s*\{[^}]*\bMIC_OFF_ICON\b[^}]*\}\s*from\s*"\.\.\/lib\/icons\.js/.test(src)
    && /import\s*\{[^}]*\bMIC_OPEN_ICON\b[^}]*\}\s*from\s*"\.\.\/lib\/icons\.js/.test(src) && !copied,
    `${shell} must import MIC_OPEN_ICON and MIC_OFF_ICON and draw no mic of its own`);
}
// …and the pairing must actually be finding something. Renaming every dock constant would otherwise skip every
// comparison and leave this whole block green while asserting nothing — the failure mode of a derived check.
check("the dock still shares glyphs with the desktop orb", sharedGlyphs >= 3,
  `only ${sharedGlyphs} of Orb.js's glyphs were found in DockBar.js; the two shells have stopped sharing shapes`);

// ── the 2026-09-04 dock composition (V2-573) ────────────────────────────────────────────────────────────────
// The operator's brief, asserted where it can be read: chat + desk on the left, orb in the centre, mic + config
// on the right, and NO captions button anywhere. The captions half is the one that needs a guard: a subtitles
// toggle is exactly the kind of thing that comes back by accident with a merge.
check("the dock carries no captions control", !/toggleCaptions/.test(DOCKBAR),
  "DockBar calls store.toggleCaptions(); the operator removed subtitles from this shell (V2-573)");
check("the captions BAND is not mounted either",
  !/CaptionBand/.test(read("frontend", "mobile", "app", "shell", "mobile-surfaces.js")),
  "mobile-surfaces.js still mounts CaptionBand — the icon went but the band stayed");
// 2026-10-24 (operator): the dashboards button is retired — the pips and the swipe are the deck's navigation.
// V2-876 D-C (2026-11-11): dock = ≡ · chat · apps | orb | mic · speaker; the wake word moved to a row of Settings
// (the same attention_mode seam, shell/wake.js) and feedback to a row of the ☰ page, with its own page.
check("the dock carries no dashboards button", !/showDesk|const DESK\b/.test(DOCKBAR),
  "the deck is navigated by its pips and the swipe; a dashboards button came back");
const SETTINGS = read("frontend", "mobile", "app", "shell", "SettingsSheet.js");
const WAKE = read("frontend", "app", "services", "wake.js");
check("the dock carries the apps and the speaker; Settings carries the wake word",
  /setAppsOpen\(v\)/.test(DOCKBAR) && /session\.openSpeakerHere\(/.test(DOCKBAR)
  && /wake\.toggle/.test(SETTINGS) && /attention_mode:\s*next/.test(WAKE),
  "the apps button must open the apps page, the speaker must claim the voice, and the wake-word row must write attention_mode like the desktop orb");
const MENUSHEET = read("frontend", "mobile", "app", "shell", "MenuSheet.js");
const SURFACES = read("frontend", "mobile", "app", "shell", "mobile-surfaces.js");
check("feedback is a row of the ☰ page that opens its own page, and not a dock button",
  /go\(store\.setMobileFeedbackOpen\)/.test(MENUSHEET) && !/setMobileFeedbackOpen/.test(DOCKBAR)
  && /comp: FeedbackSheet/.test(SURFACES) && /FeedbackForm\(/.test(read("frontend", "mobile", "app", "shell", "FeedbackSheet.js")),
  "the ☰ page must carry a feedback row opening FeedbackSheet (mounted from mobile-surfaces.js)");
check("the menu does not embed the form", !/FeedbackForm/.test(MENUSHEET), "the form lives on its own page");
check("the menu button is ☰ and the menu leads with the Energy, then the account, and ends with feedback, log out and the build",
  /raw\(MENU(_ICON)?\)/.test(DOCKBAR) && !/const CFG\b/.test(DOCKBAR)
  && MENUSHEET.indexOf('"zm-energy"') > 0 && MENUSHEET.indexOf('"zm-energy"') < MENUSHEET.indexOf('t("mobile.account")')
  && MENUSHEET.indexOf('t("mobile.devices")') > 0
  && MENUSHEET.indexOf('t("mobile.devices")') < MENUSHEET.indexOf('t("feedback.title")')
  && MENUSHEET.indexOf('t("feedback.title")') < MENUSHEET.indexOf('t("mobile.logout")')
  && MENUSHEET.indexOf('t("mobile.logout")') < MENUSHEET.indexOf("VersionLabel({")
  && !/daemon\.mobile\.(row|hint|connected)/.test(MENUSHEET)
  && /openAccount\(topUpSection\(\)\)/.test(MENUSHEET),   // V2-870: no #buy inside the native app (core/account-door.js)
  "the ☰ sheet must open with Energy, then the account; Devices is one row whose page holds the computer; the foot is feedback, log out, then the build number (operator 2026-11-17)");
// Feedback 9c654886: «Log out» posted to the account service's origin, a front door that refuses cross-origin
// writes refused it, the error was swallowed and the reload signed the person straight back in. The sign-out is a
// same-origin POST now, and nothing in the menu may point it at another origin again.
const ACCOUNT_LINK = read("frontend", "app", "core", "account-link.js");
const DOOR = read("frontend", "app", "core", "account-door.js");   // the one log out both ☰ press
check("log out posts to the agent's own origin, never another",
  /export const LOGOUT_PATH = "\/[^"]+"/.test(ACCOUNT_LINK) && !/new URL\([^)]*\)\.origin/.test(ACCOUNT_LINK.split("export function logoutLink")[1] || "")
  && /logOut\(\)/.test(MENUSHEET) && /fetch\(u, \{ method: "POST", credentials: "same-origin"/.test(DOOR) && !/mode: "no-cors"/.test(MENUSHEET + DOOR),
  "logoutLink must return a same-origin path and the menu must POST it same-origin (a cross-origin write is refused)");
check("the Energy left is always on screen", /comp: EnergyLine,/.test(SURFACES),
  "the phone lost its Energy line along the top edge");

// The scroller's rule must be keyed STRUCTURALLY, not to .zm-body. A widget.js does el.className="..." on the
// root it is handed and WIPES our class — Deck.js's own comment says so — so a .zm-body rule silently stops
// applying for exactly the widgets that style themselves. Verified live: querySelector('.zm-body') found nothing
// once the clock had rendered, which meant the content padding had been dead all along (2026-08-18).
check("the scroller styles its child structurally, not via .zm-body",
  /\.zm-scroll\s*>\s*\*\s*\{/.test(DECK) && !/\n\s*\.zm-body\s*\{/.test(DECK),
  "Deck.js keys the mounted child's padding/centring to .zm-body, a class the widget overwrites");
// V2-573 REPLACED the centring with TOP alignment (operator: «show widgets on top of the screen, aligned, try to
// use fixed sizes to all»). `margin-block:auto` centred anything shorter than the screen, so a clock floated in
// the middle and a widget whose own tabs are its first row hid them mid-screen; paging between cards that each
// centre their own content also made the body jump under a header that stays put. Both halves are asserted,
// because top alignment WITHOUT the min-height is only half the request: short cards would still be short.
check("card content is TOP-aligned, not vertically centred",
  /\.zm-scroll\s*>\s*\*\s*\{[^}]*margin-block:\s*0/.test(DECK),
  "the scroller's child still centres itself (margin-block:auto); widgets must start under the header");
check("every card presents the SAME box, whatever the widget's size",
  /\.zm-scroll\s*>\s*\*\s*\{[^}]*min-height:\s*100%/.test(DECK),
  "without min-height:100% a short widget's box ends where its content does and the deck shows cards of "
  + "visibly different heights while paging");

// ── every t() key the mobile shell uses must EXIST in both bundles ──────────────────────────────────────────────
// This is the ratchet on the bug that shipped once already: core/i18n.js's t() returns the KEY when a string is
// missing, and a key is TRUTHY — so `t("x") || "fallback"` is dead code that READS like a working fallback, and
// the phone renders a literal `mobile.empty_title` on screen. Checking the base bundle also covers GENERATED
// languages, since i18n init diffs against English.
const EN = JSON.parse(read("i18n", "genesis", "en", "ui.json"));
const ES = JSON.parse(read("i18n", "genesis", "es", "ui.json"));
const shellFiles = readdirSync(join(ENGINE, "frontend", "mobile", "app", "shell"))
  .filter((f) => f.endsWith(".js"))
  .map((f) => ["frontend", "mobile", "app", "shell", f]);
const usedKeys = new Set();
for (const parts of [...shellFiles, ["frontend", "mobile", "app", "main.js"]]) {
  // `t(` AND `tr(` — Deck.js imports `t as tr`, and a scan that only knew `t(` let every key that file asks
  // for escape the ratchet (found 2026-08-29 while adding the switcher's strings: the scan was green with
  // three keys missing from both bundles).
  for (const m of read(...parts).matchAll(/\btr?\(\s*["']([a-zA-Z0-9_.]+)["']\s*\)/g)) usedKeys.add(m[1]);
}
check("the key scan actually found the shell's strings", usedKeys.size >= 15,
  `only ${usedKeys.size} t() keys found — the regex probably stopped matching`);
const missingEn = [...usedKeys].filter((k) => !(k in EN));
const missingEs = [...usedKeys].filter((k) => !(k in ES));
check("every string the mobile shell asks for exists in en.json", missingEn.length === 0,
  `missing from en.json (would render as the literal key): ${missingEn.join(", ")}`);
check("every string the mobile shell asks for exists in es.json", missingEs.length === 0,
  `missing from es.json: ${missingEs.join(", ")}`);
check("no fake `t(...) || fallback` dead code in the mobile shell",
  ![...shellFiles, ["frontend", "mobile", "app", "main.js"]]
    .some((parts) => /\bt\([^)]*\)\s*\|\|/.test(read(...parts))),
  "t() returns the key on a miss, which is truthy — an `|| fallback` after it can never run");

// ── THE DECK'S NAVIGATION IS VISIBLE AND TAPPABLE (2026-08-29 iteration) ──────────────────────────────────────
// The pips shipped at bottom:6px inside the stage — 100% under the fixed dock (z-index 60, 84px+safe tall).
// The only always-on "there are more cards" signal did not exist on screen, and every source-level test was
// green. These pin the geometry INTENT (above the dock) and the interactivity (buttons, not decoration).
check("the pips sit ABOVE the dock, not under it",
  /\.zm-pips\s*\{[^}]*bottom:\s*calc\(var\(--dock-h\)/.test(DECK),
  "zm-pips must offset by --dock-h (+ safe-area); a fixed small bottom puts them under the dock bar");
check("the pips are tappable controls, not decoration",
  /\.zm-pip\s*\{[^}]*pointer-events:\s*auto/.test(DECK),
  "each pip must take taps (the row stays pointer-events:none so it never eats the widget's touches)");

// ── V2-351 PARITY: both hosts restore from the server and sweep base-card fossils ─────────────────────────────
// The desktop learned these on 2026-08-26; the Deck silently did not, and each one bites harder on a phone
// (localStorage is per-browser, and a phone IS a new browser — a fresh PWA install opened on an empty deck
// while the account had live errands). Derived from the desktop's own code so the two hosts cannot re-diverge.
for (const [name, src] of [["desktop", DESKTOP], ["Deck", DECK]]) {
  check(`${name} restores from the server layout (/api/canvas/layout)`,
    src.includes("/api/canvas/layout"),
    "the per-browser localStorage cannot be the only copy of the open set");
  check(`${name} sweeps base-card fossils on restore`,
    /split\(\s*"::"\s*,\s*1\s*\)/.test(src),
    "a bare BASE card next to its own instance resurrects an empty sheet on top of the full one (V2-351)");
}

// ── the producing badge mirrors the SERVER's contract, never a widget name list ───────────────────────────────
// "Is something playing behind the front card" must be read from the V2-092 runtime declaration the global ⏻
// already uses. A hardcoded youtube/musica list is exactly the shape widgets/producers.py exists to kill.
check("the Deck reads active_when (the declared production contract), not widget names",
  /active_when/.test(DECK) && !/["'](?:youtube|musica)["']/.test(DECK),
  "the producing badge must evaluate runtime.active_when from the manifest; naming widgets re-creates the per-widget if");

// ── one module, one ?v= ────────────────────────────────────────────────────────────────────────────────────────
// V2-087, the hard way: a different query string is a DIFFERENT MODULE INSTANCE in the browser. Two copies of
// services/session.js meant one of them held room=null, so every UI call that touched the room was a silent
// no-op. It cost a whole session to find, and the second copy was invisible in review.
const versions = new Map();
for (const parts of [...shellFiles, ["frontend", "mobile", "app", "main.js"]]) {
  for (const m of read(...parts).matchAll(/from\s+["']([^"'?]+)(\?v=\d+)?["']/g)) {
    const spec = m[1].replace(/^.*\/app\//, "app/").replace(/^\.\//, "shell/");
    if (!versions.has(spec)) versions.set(spec, new Set());
    versions.get(spec).add(m[2] || "(none)");
  }
}
const split = [...versions].filter(([, v]) => v.size > 1);
check("the mobile shell imports each module at ONE version", split.length === 0,
  split.map(([k, v]) => `${k} imported as ${[...v].join(" and ")}`).join("; "));


// ── the widget ctx carries `t` on BOTH hosts (V2-613) ─────────────────────────────────────────────────────────
// A ctx member implemented on one host and forgotten on the other silently no-ops there — the exact class of bug
// the V2-591 comment above already names for `scroll`. `t` is the newest member, so it is the one most likely to
// drift the next time either host's ctx literal gets refactored.
check("the desktop host's ctx exposes t (translation lookup)", /\bt\s*:\s*tr\b/.test(DESKTOP));
check("the mobile host's ctx exposes t (translation lookup)", /\bt\s*:\s*tr\b/.test(DECK));
check("both hosts let a card request a fresh store view",
  [DESKTOP, DECK].every(src => /refresh:\s*\(\)\s*=>\s*this\.refreshData\(/.test(src)));
{
  const pending = [], painted = [];
  const method = DECK.match(/  async refreshData\(id\) \{[\s\S]*?\n  \}/)[0];
  const host = Function("fetch", "refreshed", "return ({" + method + "})")(
    () => new Promise(resolve => pending.push(data => resolve({ json: () => data }))), () => {});
  host.cards = new Map([["card", { base: "card", _mod: { render: (_, d) => painted.push(d.n) } }]]);
  host._applyTitle = host._paint = () => {};
  const old = host.refreshData("card"), fresh = host.refreshData("card");
  pending[1]({ n: 2 }); await fresh;
  pending[0]({ n: 1 }); await old;
  check("a late store read cannot undo a newer paint", painted.join() === "2");
}
check("both hosts source t from the shared i18n runtime, not a local reimplementation",
  /from\s+["'][^"']*core\/i18n\.js/.test(DESKTOP) && /from\s+["'][^"']*core\/i18n\.js/.test(DECK));

console.log(failures === 0 ? "\nALL OK" : `\n${failures} FAILURE(S)`);
process.exit(failures === 0 ? 0 : 1);
