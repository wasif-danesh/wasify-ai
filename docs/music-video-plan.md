# Music Video: the plan (ADR-0112)

ADR-0112 (Accepted 2026-12-09) makes Music Video a product of its own: a song and a timeline of scenes, each scene
made from its own slice of the song with LTX-2.5, so movement and lip sync follow the real music. HappyLatent's
ideas are rebuilt on our parts; nothing is copied. Creative Studio's song path moves here; its Story skill stays.

**Status (2026-12-09):** MU0 measured (`docs/spikes/musicvideo-mu0.md`): a song-driven 5 s scene works on this Mac with core ComfyUI nodes, 12.5 to 14 min and 51 to 53 GB per scene; first and last pictures work; the temporal upscaler is on disk. The owner said go. MU1 built: the shared package `packages/film` (`wasifyai_film`). MU2, MU3, MU4 and MU6 built 2026-12-09 and tested on fakes with real ffmpeg; a real 30 s run on this Mac met MU2's and MU4's checks on 2026-12-10 (`docs/desktop/musicvideo.md`); MU3's on 2026-12-10 too; MU6's assistant check met 2026-12-10 with qwen4 35B (five cards, a 30 s video in about 31 min; the plan now reads the idea's people and light, and keeps the light in every scene). MU7 built 2026-12-10: cloud scenes run for real (one paid scene per provider) and Music Video on the web; a whole web music video is not yet made (see its row). Creative Studio's song skill removed 2026-12-10 (owner).

## The owner's answers (2026-12-09, "Accept all")

1. "Music Video", in the Create group beside Creative Studio.
2. Creative Studio's song skill and its song projects move; there is no period with both.
3. MU0 (the spike) runs first; the owner watches its clips and says go or no.
4. The temporal upscaler is downloaded in MU0, asking first with its size.
5. The web stops at plan, stills and preview until a cloud provider takes audio input.

**Amendment (2026-12-09, owner): MU5 is not needed.** Creative Studio's song projects are not converted to Music
Video; nothing is moved and no old project has to open there. This changes ADR-0112 decision 12's last sentence and the
owner's answer 2 ("its song projects move"). "Plan it for me" (decision 7) still comes to Music Video, in MU6.

## Stages

| Stage | What | Done when | Status |
|---|---|---|---|
| **MU0** | Spike on this Mac: one 5 s LTX-2.5 scene from a still plus a song slice (first frame only, then first and last); time, memory peak, lip sync judged by eye on a sung line, audio strength 1 vs 2; the temporal upscaler's size and cost | numbers and clips in `docs/spikes/musicvideo-mu0.md`; the owner says go or no | measured 2026-12-09; the owner said go |
| MU1 | Shared packages out of Creative Studio: song analysis and cut layout, characters, takes, the ffmpeg cut and export, the preview | Creative Studio's tests still pass; no behaviour change | built 2026-12-09: `packages/film` (`wasifyai_film`) holds `layout`, `cut`, `stills` (characters), `motion` (takes) and `preview` (with the one ffmpeg runner); Creative keeps its store, routes, jobs, `cutting.py` (the cut at run time) and the planner; 98 Creative tests and 2716 product and package tests pass, pyright clean; the screens were already shared in `packages/ui` |
| MU2 | `products/wasifyai-musicvideo`: the document, the timeline screen, song-driven scenes (`ltx-2.5-a2v` workflows), takes | a 30 s song made end to end on the desktop | built 2026-12-09: `products/wasifyai-musicvideo` (document, store, `scenes.py`, `runtime.py` runs, `routes.py`, `actions.py`), the screen `packages/ui/src/musicvideo/`, the desktop page `/music-video`; the scene is the video product's `video.animate_audio`; 20 product tests on fakes and real ffmpeg; **met 2026-12-10**: a 30 s song end to end on this Mac, plan 26 s, pictures 7 min, drafts 21 min (`docs/desktop/musicvideo.md`) |
| MU3 | First and last pictures, per-scene audio (song, upload, speech, generated, silence), crop and framing, placement scores | each choice used once in a real project | built 2026-12-09: the first picture (made or from the Library), the last picture (the next scene's, the Library's, none), the sound (the song, another track made on Music, an upload, a speech, silence, with how far the song goes under), fit or fill with an anchor (`wasifyai_film.cut.frame_filter`), placement scores on the timeline; **met 2026-12-10**: each choice used once in the real project, levels measured in the export (`docs/desktop/musicvideo.md`); fit and anchor show no difference with clips of the frame's shape |
| MU4 | Finish: x2 spatial, x2 temporal, refine; the soundtrack mix; export | a finished 30 s video, upscaled, with the song | built 2026-12-09: Finish remakes each scene with its chosen take's seed (final, or smooth at 48 fps), `soundtrack.py` mixes the song with the scenes' own sounds, export at 1920x1080 kept through `video.keep`; **met 2026-12-10**: Finish of 7 scenes in 69 min with the same seeds, exported at 1920x1080 with the song (identical to the file), kept with its Made with |
| ~~MU5~~ | ~~"Plan it for me"; song projects move over~~ | | dropped 2026-12-09 (owner): no conversion of Creative Studio's song projects; "Plan it for me" moves to MU6 |
| MU6 | "Plan it for me" (the song planner, moved from Creative Studio), `musicvideo.*` actions with help pages, search (ADR-0041), "Made with" (ADR-0111), the setup card (ADR-0109) | the assistant makes a 30 s video from one sentence, asking first | built 2026-12-09: the writer moved to `wasifyai_film.writer` (Creative's Story skill uses it from there; 98 Creative tests pass), `plan.py` and the run kind "plan", eleven `musicvideo.*` actions with help pages, the kind `musicvideo_project` in search with a corpus row, "Made with" of an export is its clips' together (`video.keep` `made_from`), the setup group `musicvideo` (images, song analysis, ComfyUI and LTX-2.5); the assistant's check met 2026-12-10 (`docs/desktop/musicvideo.md`) |
| MU7 | The web, once Runware, WaveSpeed or fal.ai offers audio-driven video | one cloud-made scene on the web | the cloud scenes built 2026-12-10 on fakes (owner's yes, "Add the cloud LTX-2.5"): LTX-2.5 Fast on fal.ai (`lightricks/ltx-2.5/audio-to-video/fast`, $0.13 a second of sound at 1080p, 2 to 20 s) and a new line LTX-2.5 Pro on Runware (`lightricks:ltx@2.5-pro`, $0.17 a second of sound at 1080p, 2 to 10 s, the picture as its one reference; $0.12 a second at 720p for its plain clips); a desktop Music Video runs its scenes there when Video's chosen model is one of them, and needs no LTX-2.5 here; no offer ends on a second picture or takes a seed, and draft and final cost the same. A real paid scene on each provider met 2026-12-10 (fal.ai 48 s, $0.585; Runware 64 s, $0.772; Runware needed the sound as MP3, fixed; `docs/desktop/musicvideo.md`). The web built 2026-12-10: `_web_musicvideo` in `assemble.py` (the store on Postgres, schema `musicvideo`; the song analysis shared with Creative Studio), the page `/musicvideo` (`apps/web/components/musicvideo/MusicVideoScreen.tsx`) and its menu item, the API image with the package and the media worker image with ffmpeg; the estimate gives the cloud price and time, and the screen says when the Video model chosen cannot make scenes; tested on the store on real Postgres and the page against the API run from source. Walked on the home lab 2026-12-12 (owner's yes, up to $2; LTX-2.5 Fast chosen for Video in Admin › Media): a project from a web song, cut on its beats, planned into 51 scenes by Sonnet 5.5, two scenes made (pictures on GPT Image 2.5 via WaveSpeed, $0.09 each, 57 s; clips on fal.ai, 40 to 42 s, $1.09 for both; the planned Singer took two portraits first) and the preview made (180 s, 17 s); about $1.55. Not done on the web: Finish (the sharp version) and Export, and every scene of a song. Found: adding a 51-scene project to search timed out on the CPU embedder (1646 tokens, about 7 s), so the project was not added to My creations search (not looked into further). Earlier note: Checked 2026-12-09: fal.ai has `lightricks/ltx-2.5/audio-to-video` (fast and pro, 2 to 20 s of sound, a first picture) and LTX-2 and 2.3 audio-to-video; Runware has LTX-2.5 Pro audio-driven; WaveSpeed has LTX-2 19B lip sync only. Adding the offers is adding a model: the owner's yes first |

## What MU0 must answer

- Can LTX-2.5 22B distilled (int8) take a song slice through its audio VAE on this Mac, and does the result move and
  sing in time with it?
- How long one 5 s scene takes, and the memory peak (ADR-0097's MV4: 676 to 735 s for a 5 s clip without audio input;
  at the edge of a 64 GB Mac).
- Whether extra audio guidance (strength 2) helps enough to be worth an extra model evaluation per step.
- First and last picture together: does the scene reach the last picture cleanly?
- The temporal upscaler: its download size, its time per scene, and whether the higher frame rate is worth it.
- The estimate for a 3-minute song, so the screens can say it honestly.

## Rules that apply to every stage

- Graphs ask for capabilities, never models (CLAUDE.md rule 4); the new workflows are bound in map files.
- Every creation searchable (ADR-0041), every feature an action (ADR-0068), "Made with" on every item (ADR-0111).
- Multilingual: lyrics, prompts and narration in any language the models take.
- Ask before adding a model or a download.
