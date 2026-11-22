---
title: Stack
updated: 2026-11-22
status: stable
---

# Stack — locked shape (do not change a layer without the operator's sign-off)

The MODELS are not listed here: `config/models.default.json` is their one public source (V2-500), with the reason
each provider was retired. This page is the SHAPE — which layer exists and why it is locked.

| Layer | Choice | Why locked |
|---|---|---|
| Voice engine | LiveKit Agents (Python) + Silero VAD | Turn-taking/VAD/barge-in governed; no custom watchdog on the critical path |
| STT / TTS | Hosted providers from the model table (today Deepgram Flux STT, Inworld TTS), each behind a relay with an OpenAI stand-in; every metric billed to the provider that produced it | Latency and quality measured; the table decides, never a global env; a provider down or hung never silences the agent |
| Brain | Own `nucleo/` («Colmena»): the conversation manager (`conversation/`) with one fast non-reasoning model per run + Brain Workers (Claude Code / Codex agents) off the voice path; a decision model (Jev, `nucleo/jev/`) answers closed questions for the doors that ask one | Sub-second voice turn; reasoning stays off the voice path; verdicts over text guards |
| Memory | One SQLite `zaelar.db` (sqlite-vec + FTS5 + RRF + graph), embeddings from the table (OpenAI direct; never a relay) | Single-file, local, queryable; no external DB |
| Search | `search/` service: one door (`find()`), providers declared once with a health probe | A fact is answered in the turn; a search never leaves the service |
| Rules | `rules/` one scoped table (global → domain → widget → item) | Preferences are data the engine reads, never constants |
| Server | FastAPI (`python -m server`): WebRTC audio + HTTP + SSE; the LiveKit voice in its own process over loopback (embedding it is refused) | Composition root: frontend, ICE, events, widgets API, wizard |
| Frontend | Vanilla ES modules, no build; design-system tokens (`frontend/app/core/palette.css`, `components.css`, the elevation ladder, V2-689) | Thin shell; one visual language for native, generated and user widgets |
| Runtime | Python 3.12, async-first; `http://localhost:43917`; LiveKit native binary, no Docker in the core | Matches LiveKit Agents; self-host in one command |
