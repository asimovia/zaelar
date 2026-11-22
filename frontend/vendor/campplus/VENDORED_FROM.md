# CAM++ speaker embedding (vendored)

- Upstream model: `iic/speech_campplus_sv_en_voxceleb_16k` (3D-Speaker, CAM++ trained on VoxCeleb1+2, 512-dim
  embedding, 16 kHz, 80-bin Kaldi fbank input), **Apache License 2.0** — the licence field of its own model card on
  ModelScope (checked 2026-11-22 through `modelscope.cn/api/v1/models/iic/speech_campplus_sv_en_voxceleb_16k`); the
  3D-Speaker repository is Apache-2.0 too (`LICENSE` in this folder, verbatim from `modelscope/3D-Speaker`). The
  Apache licence covers this model only; the rest of the engine is under its own licence.
- ONNX export: `3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx` from the `speaker-recongition-models` release of
  `k2-fsa/sherpa-onnx` (Apache-2.0), SHA-256 98daf9bcf1c8abf3db374fec4c27a5eda7c58705bb3f180d057b085a72a88bb5
  (matches the release's `checksum.txt`), 29.6 MB float32.
- **Local changes** (both mechanical, reproducible):
  1. dynamic int8 quantisation of the weights — `onnxruntime.quantization.quantize_dynamic(src, dst,
     weight_type=QuantType.QInt8)`, onnxruntime 1.32.0 → `campplus_sv_en_voxceleb_int8.onnx`, 8,928,543 bytes,
     SHA-256 01efc11a057856e2cc5e745de632b615508268a9c8885c1640c96998c2157e3f. Measured on the release's own test
     clips: cosine of the int8 embedding to the float32 one 0.947–0.968; same-speaker pairs 0.66–0.76, different
     speakers ≤ 0.35 (float32: 0.64–0.74 and ≤ 0.33) — the separation is kept.
  2. `gzip -9 -n` → `campplus_sv_en_voxceleb_int8.onnx.gz` (4,957,320 bytes), because the raw file is over the public
     repository's 5 MB file limit. The loader (`frontend/app/lib/speaker-id.js`, `loadEmbedder`) inflates it with
     `DecompressionStream` and checks the SHA-256 of the INFLATED bytes against the one above before it runs.
- Runtime: onnxruntime-web, the copy the page already loads for the VAD (`frontend/vad/`); nothing else is vendored.
- Used by `frontend/app/lib/speaker-id.js` («Stick to my voice», V2-651 / INI-078 item 4).
