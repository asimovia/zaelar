# Bridge vendorizado — procedencia

Este directorio es una **copia** (vendoring) del bridge WhatsApp/Baileys de Hermes. zaelar lo **posee** para
poder parchearlo y para blindarlo ante `hermes update` (que hace `git pull` + auto-stash sobre
`~/.hermes/hermes-agent` y reescribiría cualquier edición in-place).

## License

Upstream is MIT (Copyright (c) 2025 Nous Research). This directory stays under that MIT license —
see the `LICENSE` file here — and is NOT covered by the repository's Sustainable Use License
(`LICENSE.md` at the repo root).

## Origen

- **Repo upstream**: `~/.hermes/hermes-agent` (git)
- **Commit vendorizado**: `190e1ffac976ee5fc41c9f1845ba8fd886a827b1` (v0.17.0, 2026.6.19)
- **Ruta upstream**: `scripts/whatsapp-bridge/`
- **Pin de Baileys** (de `package.json`): `WhiskeySockets/Baileys#01047debd81beb20da7b7779b08edcb06aa03770`
- **Fecha de vendoring**: 2026-07-06

## Archivos

Copiados tal cual: `bridge.js`, `allowlist.js`, `allowlist.test.mjs`, `package.json`, `package-lock.json`.
NO se copia `node_modules/` — se regenera con `npm install` en esta carpeta (deps propias, desacopladas de Hermes).

## Parches de zaelar

Todos los cambios sobre el upstream van marcados con el comentario `// ZAELAR-PATCH:` para localizarlos por grep
y reaplicarlos tras un re-vendor. Parches actuales (INI-014):

1. **`POST /mark-read`** — marca conversaciones como leídas (`sock.readMessages`). Upstream no lo tiene.
2. **Modo `observe`** (`--mode observe` / `WHATSAPP_MODE=observe`) — reenvía TODO lo entrante (no-`fromMe`) a
   `/messages` sin responder ni depender de allowlist, para triaje. Upstream solo tiene `self-chat`/`bot`.
3. **QR como data-URI** — `connection.update` genera el QR también como PNG data-URI (dep nueva `qrcode`), lo
   guarda en `currentQR` y lo expone en `GET /health` (`qr`), para pintarlo en el widget del canvas (el operador
   escanea ahí, no en un terminal). Se limpia al conectar. Upstream solo lo imprime en la terminal.
4. **`POST /group/leave`** (leave group) — leaves a group (`sock.groupLeave`) and, best effort, deletes its chat
   (`sock.chatModify({ delete: true, lastMessages })`, anchored on the chat book's last message, which now keeps its
   `participant`). Answers `{left, deleted}`; the chat leaves the bridge's book either way, and `leftChats` keeps
   the «you left» notice from adding it back. Upstream has no way to leave a group.
5. **`POST /group`, members by phone** — each participant goes to `sock.groupCreate` as the PHONE jid the session
   mapping knows (`phoneJid`: itself, or `lidToPhone` / `lidMapping.getPNForLID` for a `@lid`), since a `@lid`
   participant is answered `bad-request`; one with no known phone is answered `422 {error: no_phone, unknown}`,
   never guessed.
6. **`POST /group/participants`** (group members) — adds people to a group of his, or removes them
   (`sock.groupParticipantsUpdate`, as its administrator), each by `phoneJid`; one with no known phone, or one
   WhatsApp did not take (its per-participant status), is answered `422 {error, unknown}`, never guessed.
7. **`GET /chat/:id` says who may write** (V2-955 M5a) — `canWrite` from `groupMetadata`: `true` unless the group
   is «only admins can send» (`announce`), then his own participant's admin mark, found by his phone or LID
   (`mayWrite`); `null` when his row cannot be found, never a guess.

8. **A group's admin acts** (V2-955 M5c), one act per call — `POST /group/update` (`{chatId, subject}` OR
   `{chatId, description}`: `sock.groupUpdateSubject` / `groupUpdateDescription`), `POST /group/invite/revoke`
   (`sock.groupRevokeInvite`; the new code is NOT returned), and `promote` | `demote` on `POST /group/participants`.
   WhatsApp's «only admins» refusal is answered `403 {error: not_admin}` (`refusedStatus`). `GET /chat/:id` marks his
   own row among `members` (`me`, by his phone or LID: `isMine`, shared with `mayWrite`). Deliberately NOT added:
   joining by link or code, reading another group's link, anything in bulk, community endpoints.
9. **A group's invite link, read** (V2-955 M5c) — `GET /group/invite/:id` (`sock.groupInviteCode`), asked only when
   he asks to see the link of ONE group of his. No lookup by code, no join.
10. **`GET /events`, the bridge pushes** (T-pulse-one-waker) — a server-sent stream: `open` on connect, then one line
   per burst naming what grew (`messages`, `reads`, `sync`) or changed (`status`: connection or QR; `contacts`: a
   contact's identity, the change `GET /contacts?since=` walks), via `announce`;
   a comment every 20 s keeps it alive. The engine awaits it and drains the queues it names; the queues stay the
   source of truth, so a dropped stream loses a notice, never a message.

## Re-vendoring (adoptar mejoras de upstream)

1. `make wa-bridge-check` — diff contra `~/.hermes/hermes-agent/scripts/whatsapp-bridge/bridge.js`.
2. Si upstream ya aporta lo que parcheamos → retirar el `// ZAELAR-PATCH:` y re-vendorizar limpio.
3. Si no → re-vendorizar base nueva y reaplicar los `// ZAELAR-PATCH:`.
4. Actualizar este archivo con el nuevo commit.

Candidato a PR upstream: `mark-read` + modo `observe` son features limpias y genéricas.
