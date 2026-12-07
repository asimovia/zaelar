// The host's account notice (HostNotice.js): the engine draws what its origin answers at /__account/notice, or
// nothing — a self-hosted engine (no JSON there), a failed request or a malformed answer draw nothing, and only an
// https action is followed.
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "../../../..");
globalThis.localStorage ??= { getItem: () => null, setItem: () => {}, removeItem: () => {} };
const m = await import(join(ROOT, "frontend/mobile/app/shell/HostNotice.js"));

assert.equal(m.parseNotice(null), null);
assert.equal(m.parseNotice({ notice: null }), null);
assert.equal(m.parseNotice({ notice: { text: "  " } }), null, "an empty line is no notice");
assert.deepEqual(m.parseNotice({ notice: { text: "Confirm your email", action: { label: "Change email", href: "https://example.com/x" } } }),
  { text: "Confirm your email", action: { label: "Change email", href: "https://example.com/x" } });
assert.deepEqual(m.parseNotice({ notice: { text: "Hi", action: { label: "Go", href: "javascript:alert(1)" } } }),
  { text: "Hi", action: null }, "only an https action is followed");

const answer = (status, type, body) => async (url) => {
  assert.match(url, /^\/__account\/notice\?lang=es$/);
  return { ok: status === 200, headers: { get: () => type }, json: async () => body };
};
assert.equal(await m.fetchNotice("es", answer(200, "text/html", "<html>")), null, "a self-hosted engine answers its page: nothing");
assert.equal(await m.fetchNotice("es", answer(404, "application/json", {})), null);
assert.equal(await m.fetchNotice("es", async () => { throw new Error("offline"); }), null, "a failed request draws nothing");
assert.equal((await m.fetchNotice("es", answer(200, "application/json", { notice: { text: "Confirma tu email" } }))).text, "Confirma tu email");
console.log("ok");
