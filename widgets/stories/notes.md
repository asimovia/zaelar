# Stories

The worker owns authorship, interviews and editorial judgment. The native widget owns the manuscript, its measurable progress and the audio. The live voice reads the same lines as the file synthesizer. No audio is sent for synthesis when a book is opened.

## V1 implementation and acceptance plan

1. Start from a brief and choose a profile in `writing.PROFILES`. Pass the requested language, outline and any duration override to `create`. The time estimates use spoken words per minute. A short draft can be saved at any point. Final validation checks total length, chapter coverage, unanswered questions and memoir sources. Human review still covers narrative quality and factual fidelity.
2. Continue by book and chapter identity. The widget store keeps the brief, chapter lines, summaries, source notes and next question. The agent record index gets the title and profile. Markdown and audio exports omit source notes and interview prompts. An exported file is a snapshot, independent of later edits.
3. Read one chapter or the full book through the live voice. Pause, interrupt and resume at the interrupted passage. For a downloadable performance select a cast from the speech catalogue, a procedural score and optional line effects. The background job publishes a single WAV on the audio shelf. Wait for the matching ready job before offering playback. An interrupted render needs a retry.
4. Verify the browser and the agent door at test node 4.868. Check the single-screen policy with the widget harness. Accept manually with a real microphone and two devices before release.

## Manual scenarios

- Request a bedtime story from two ideas with no length. Check the ending and reading time. Repeat with a two-hour target, changed protagonists and a different chapter count.
- Start a memoir midway through a career. Skip a sensitive topic, leave a chapter thin and close the session. Reopen by voice, check the recap and follow-up question, then correct a fact. Verify the exported prose against the source memories.
- Read chapter two, interrupt midway and resume. Render the whole book with two roles, rain and music. Check the downloaded file on another player, listen for role continuity and verify that the score leaves the words intelligible.
