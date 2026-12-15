// VoiceSheet.js — the phone's Voice page, opened from the ☰ page's voice row (back returns there): the shared
// picker (app/components/VoicePicker.js), the desktop's ⚙ › Voice too, built afresh each time the page opens.
import { h } from "../../../app/core/dom.js?v=2";
import { createSignal, createEffect, untrack } from "../../../app/core/reactive.js?v=2";
import * as store from "../../../app/core/store.js?v=2";
import { t } from "../../../app/core/i18n.js?v=1";
import { VoicePicker } from "../../../app/components/VoicePicker.js?v=1";
import { Page } from "./Page.js?v=1";

export const [voiceOpen, setVoiceOpen] = createSignal(false);

export function VoiceSheet() {
  const host = h("div", { class: "zm-vp" });
  createEffect(() => { if (voiceOpen()) untrack(() => host.replaceChildren(VoicePicker())); else host.replaceChildren(); });
  const close = () => setVoiceOpen(false);
  return Page({ id: "voice", open: voiceOpen, title: () => t("config.voice.title"), close,
    back: () => { close(); store.setMobileMenuOpen(true); } }, host);
}
