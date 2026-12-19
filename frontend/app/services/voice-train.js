// The quick controls share the consent gate. Only the settings wizard starts a training.
import { t } from "../core/i18n.js?v=1";
import { voiceTraining, pressVoiceLock } from "./voice-lock.js?v=1";
import * as consent from "./ai-consent.js?v=1";

export const pressLock = (by) => consent.gate(() => pressVoiceLock(by));

export function lockNote() {
  const tr = voiceTraining();
  if (!tr) return "";
  if (!tr.need) return t("config.voiceid.wait");
  const i = Math.min((tr.count || 0) + 1, tr.need);
  return `${t("config.voiceid.say_now")} (${i}/${tr.need}): «${t("config.voiceid.phrase_" + (((i - 1) % 4) + 1))}»`;
}
