// voice-train.js — the phone's «only my voice» press and what its training says (voz a tope R3). The switch is a row
// of the ☰ page's quick access (MenuSheet.js, INI-090 S6.5; it was a dock button before the dock took the padlock);
// the line over the dock (DockBar.js `.zm-micnote`) keeps saying each sentence to read and the outcome, since the dock
// stays in sight under every page. The switch itself is `services/voice-lock.js`, the one both shells read.
import * as store from "../../../app/core/store.js?v=2";
import * as session from "../../../app/services/session.js?v=3";
import { t } from "../../../app/core/i18n.js?v=1";
import { createSignal } from "../../../app/core/reactive.js?v=2";
import { voiceEnrolled, voiceTraining, pressVoiceLock } from "../../../app/services/voice-lock.js?v=1";
import * as consent from "./ai-consent.js?v=1";

// «one moment» until the listener is ready, then the sentence to read with its step; after it, the outcome for a few
// seconds.
const [_lockDone, _setLockDone] = createSignal("");
let _lockDoneT = 0;
export function lockNote() {
  const tr = voiceTraining();
  if (!tr) return _lockDone();
  if (!tr.need) return t("config.voiceid.wait");
  const i = Math.min((tr.count || 0) + 1, tr.need);
  return `${t("config.voiceid.say_now")} (${i}/${tr.need}): «${t("config.voiceid.phrase_" + (((i - 1) % 4) + 1))}»`;
}
function sayLockResult(r) {
  const key = r === "learned" ? "config.voiceid.done" : r === "train_no_session" || r === "train_timeout"
    ? "config.voiceid.train_fail_" + r.slice(6) : String(r).startsWith("train_") && r !== "train_stopped" ? "config.voiceid.train_fail_other" : "";
  _setLockDone(key ? t(key) : "");
  clearTimeout(_lockDoneT); _lockDoneT = setTimeout(() => _setLockDone(""), 5000);
}

/** The tap: on with no voice learned TEACHES it (the mic opens if closed), a tap during training stops it, otherwise it
 *  toggles — `pressVoiceLock`'s rule, asked behind the AI-services consent like every voice control. */
export const pressLock = (by) => consent.gate(() => {
  if (!voiceEnrolled() && !voiceTraining() && store.micMuted() && session.openMicHere) session.openMicHere("voice-train");
  return pressVoiceLock(by).then(sayLockResult);
});
