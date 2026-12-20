# Stories

The worker owns authorship, interviews and editorial judgment. The native widget owns the manuscript, its measurable progress and the audio. The live voice reads the same lines as the file synthesizer. No audio is sent for synthesis when a book is opened.

## V1 implementation and acceptance plan

1. Start from a brief and choose a profile in `writing.PROFILES`. Pass the requested language, outline and any duration override to `create`. The time estimates use spoken words per minute. A short draft can be saved at any point. Duration and chapter counts are suggestions. Final validation checks for empty chapters, unanswered questions and missing memoir sources. Human review still covers narrative quality and factual fidelity.
2. Continue by book and chapter identity. The manuscript lives in the widget store. Only title and profile reach the agent record index. Markdown and audio exports omit source notes and interview prompts. An exported file is a snapshot, independent of later edits.
3. Read one chapter or the full book through the live voice. Pause, interrupt and resume at the interrupted passage. For a downloadable performance select a cast from the speech catalogue, a procedural score and optional line effects. Each finished chapter reaches the audio shelf separately as MP3 when ffmpeg is available or mono PCM WAV otherwise (2.88 MB/min at 24 kHz). Wait for the matching ready job before offering playback. Retrying a book reuses finished chapters.
4. Verify the browser and the agent door at test node 4.868. Check the single-screen policy with the widget harness. Accept manually with a real microphone and two devices before release.

A full disk stops the write with `out_of_space` and preserves the previous manuscript.
The file renderer uses the configured speech provider for casting, synthesis and metering. Each audio frame renews the phrase watchdog. The phrase stream and provider each get their own deadline to close. A stall or cancellation leaves a retryable job and keeps completed chapters. Incomplete files are discarded. Storage alerts belong outside the engine.

## Manual scenarios

- Request a bedtime story from two ideas with no length. Check the ending and reading time. Repeat with a two-hour target, changed protagonists and a different chapter count.
- Start a memoir midway through a career. Skip a sensitive topic, leave a chapter thin and close the session. Reopen by voice, check the recap and follow-up question, then correct a fact. Verify the exported prose against the source memories.
- Read chapter two, interrupt midway and resume. Render the whole book with two roles, rain and music. Check the downloaded file on another player, listen for role continuity and verify that the score leaves the words intelligible.
