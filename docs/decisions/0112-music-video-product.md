# ADR-0112: Music Video: a product of its own where the song drives every scene (HappyLatent's ideas, nothing copied); Creative Studio keeps stories, short films, marketing and product demos

- **Status:** Accepted (2026-12-09, the owner: "Accept all": the decision and the recommended answer to each of the five
  questions, recorded in "Owner's answers" below). Nothing is built; MU0 (the spike) is next.
- **Date:** 2026-12-09
- **Plan:** `docs/music-video-plan.md` (stages MU0 to MU7).
- **Asked by:** the owner, 2026-12-09, after reading `~/Projects/happylatent` side by side with Creative Studio: "We will
  create a new product named Music Video. We will implement all the features available in HappyLatent. Creative Studio
  should be used and enhanced later to generate short film, marketing, product demo etc."
- **Changes:** ADR-0090 (Creative Studio). Its *Music video* skill (`skill = "song"`) moves to this product; its *Story*
  skill stays and grows. ADR-0090's text is not edited (Accepted ADRs are not); its index row says which part moved here.
- **Keeps:** ADR-0097 (several video models, LTX-2.5 among them), ADR-0066 (speech, music and lip sync), ADR-0068 (every
  feature an action), ADR-0041 (every creation searchable), ADR-0086 (one model button), ADR-0100 (the web on the
  cheapest cloud media provider), ADR-0109 (one setup card per menu group), ADR-0111 ("Made with" on every creation),
  ADR-0088 (one job per person).
- **Evidence:** HappyLatent's source, read on 2026-12-09 (version 0.0.7; it was not run); this repo's
  `products/wasifyai-creative/` and `products/wasifyai-video/workflows/`; the LTX-2.5 times measured in ADR-0097's stage MV4
  (`docs/image-video-models-plan.md`). No model was run for this ADR.

## Context

**What HappyLatent is.** A ComfyUI custom node with a timeline editor, and an MCP server for coding agents (downloaded by
its install script, not in the repository). Its models: LTX-2.5 (video with sound), FLUX.2 klein 4B (pictures), Kokoro
82M (speech) and ACE-Step 1.5 XL Turbo (music). Its parts, in its own files:

| Part | What it does | File |
|---|---|---|
| Project | A versioned JSON project: scenes on a timeline (up to 100, up to 20 s each), audio segments, sampling presets (distilled 8 steps, full 50) | `project.py` |
| Compiler | Turns the project into one ComfyUI graph, scene by scene | `compiler.py` |
| **Song-driven scenes** | Each scene's slice of supplied audio is encoded with LTX-2.5's audio VAE and **held fixed** while the video is made, so motion and mouths follow the real song or speech; an optional extra guidance pass strengthens the audio-to-video link | `compiler.py`, `audio_plan.py`, `audio_guidance.py` |
| Per-scene audio | A scene's sound is the song, an uploaded file, generated sound, or silence | `audio_plan.py`, `audio_nodes.py` |
| First and last frame | A scene can be guided by a start picture, an end picture, or both | `compiler.py` (`LTXVAddGuide`) |
| Takes | Each scene keeps immutable takes; regenerate chosen scenes, keep favourites, export the chosen ones | `clips.py` |
| Music analysis | CPU-only onsets, beats, sections and energy; scored placements (high energy, low energy, build), beat-aligned | `music_analysis.py` |
| Music mix | The song under the joined video with fades that do not restart when one scene is remade | `music_nodes.py` |
| Finish | LTX-2.5's x2 spatial and x2 temporal latent upscalers, and a light refine pass, in bounded windows | `compiler.py`, `temporal.py` |
| Framing | Crop and frame a reference picture for a scene | `crop.py`, `klein.py` |
| Agent surface | An MCP server: make pictures, speech, music and multi-scene videos; download approval in a browser; RunPod sessions | install script, `cloud.py` |

**What we have today.** Creative Studio (ADR-0090) makes a music video as a *plan* (a 9B model writes beats and one
sentence per shot), *stills* (klein, reference mode), a *preview* (stills cut on the beats over the song with ffmpeg
camera moves), then *motion*: "Animate" shots are the Video product's Animate on the still, **silent**; "Sing" shots
are **MuseTalk**, where only the mouth moves. Our LTX-2.5 workflows (`ltx-2.5-i2v.json`, `ltx-2.5-t2v.json`) **make
their own sound from an empty audio latent**; none takes a song in. Every model HappyLatent needs is already on this
Mac (LTX-2.5 22B distilled int8, its audio and video VAEs, the spatial upscaler, klein 4B and 9B, ACE-Step 1.5).

**What the song-driven idea costs on this Mac.** ADR-0097's stage MV4 measured LTX-2.5 22B distilled at **676 to 735 s for one 5 s clip**
(39.7 GB of weights; Animate ran out of memory three times on a 64 GB Mac until frames were decoded in smaller
tiles). A 3-minute song in 5 s scenes is 36 scenes, so **about 7 hours** before any retakes. A song-driven scene adds an
audio encode and may add an extra guidance evaluation per step. That is the main risk of this ADR.

**Why a product of its own.** In a music video the song is the clock: every scene's start, length, motion and mouth come
from the audio. A short film, a marketing piece or a product demo is led by a script: narration, titles and product
shots over pictures. Keeping both in one project model is why Creative Studio's music video stops at silent stills and
MuseTalk. The owner withdrew a narrower music-video proposal on 2026-10-24 in favour of one Creative Studio with skills;
HappyLatent shows what a music-video-first design gives, and this ADR reverses that part of the choice.

## Options considered

| # | Option | Verdict |
|---|---|---|
| A | Keep music video inside Creative Studio and add song-driven LTX-2.5 shots there | No. It keeps one project model for two different clocks; Creative Studio cannot grow towards film, marketing and demos without carrying the song timeline everywhere |
| B | **A Music Video product with HappyLatent's features rebuilt on our parts; Creative Studio's song skill moves to it; shared parts become shared packages** (recommended) | Yes |
| C | Install HappyLatent as a ComfyUI custom node and wrap it | No. Another program's code inside the app, its own project format and screens beside ours, no web, no actions, no search |
| D | Build Music Video but keep the song skill in Creative Studio too | No. Two products that make the same thing in two ways |

## Decision

1. **Music Video is a new product,** `products/wasifyai-musicvideo`, with its own menu item in the Create group, on the
   desktop first and the web after (decision 9). It is built from HappyLatent's *ideas*, read in its source; **no
   HappyLatent code is copied**, as with Maestro (ADR-0090) and KinoFold (ADR-0096).

2. **A project is a song and a timeline of scenes.** One versioned document per project (SQLite on the desktop, Postgres
   on the web), immutable revisions as in ADR-0090. It holds: the song (from Your music or an upload), the shape
   (landscape, vertical, square), the cast (reference pictures per person), the **scenes** (start and length on the song,
   prompt, first picture, optional last picture, audio choice, sampling preset, takes and the chosen take), the
   **soundtrack** (the song plus optional extra segments) and the **exports**. Scene starts are in song frames, so a
   remade scene can never drift against the music.

3. **A scene is made from its slice of the song.** The core feature: a new video workflow pair,
   `ltx-2.5-a2v` (picture plus audio to video) and `ltx-2.5-a2v-t2v` (words plus audio), where the scene's audio is
   encoded with LTX-2.5's audio VAE and kept fixed while the picture moves, so performance and lip sync follow the real
   song. Bound like every model (rule 4): the product asks for a capability (`caps.video.generate` with an `audio`
   input), the workflow map holds the nodes. A scene's audio is one of: **the song** (the default), **an uploaded
   file**, **speech** from the Voice product, **generated** by the video model, or **silence**. An "audio strength"
   control (1 to 5, default 1) exposes the extra audio guidance only if the spike shows it helps.

4. **First and last pictures.** A scene can be guided by a first picture, a last picture or both. Pictures come from
   the Images product (Create, Reference, Edit), so characters stay the same person: the cast's reference pictures feed
   klein Reference mode, as Creative Studio does today. A crop and framing tool sets how a picture sits in the scene's
   shape.

5. **Takes, never overwrites.** Each scene keeps every take with its prompt, seed, pictures, audio slice and model
   (ADR-0111's "Made with"). Remake one scene or a chosen set; keep favourites; the cut uses each scene's chosen take.

6. **The song is analysed once, by code.** The analysis Creative Studio already has (beat_this and librosa: beats,
   downbeats, sections, timed words) moves to a shared package and gains HappyLatent's **placement scores** (high
   energy, low energy, build, beat-aligned) so a scene can be placed on "the drop" or "a quiet bar" by name. Scene
   lengths are snapped to beats and to the video model's frame grid (LTX's `8n + 1` frames).

7. **Two ways to start a project.** (a) **Plan it for me:** Creative Studio's song planner (beats, then one sentence per
   shot, code-checked rows, checkpoints, the planning log) moves here and writes the scenes. (b) **Start empty:** an
   empty timeline over the song, scenes added by hand. A preview of stills over the song (Creative Studio's cheap
   preview) stays the first, cheap step before any scene is animated.

8. **Finish is a separate, optional step.** After the cut is chosen: LTX-2.5's **x2 spatial** upscale (on disk) and
   **x2 temporal** upscale (higher frame rate; a new download, asked first), and a **refine** pass, each applied scene by
   scene in bounded windows so a long song never makes one huge job. Then the soundtrack is mixed (the song under every
   scene, fades that do not restart when a scene is remade) and exported with the bundled ffmpeg.

9. **Desktop first, then the web.** The desktop runs LTX-2.5 locally. The web runs only cloud models (ADR-0099,
   ADR-0100): it gets Music Video when one of Runware, WaveSpeed or fal.ai offers LTX-2.5 (or a comparable model) with
   **audio input**; until then the web's Music Video stops at plan, stills and preview, and says so.

10. **Every feature is an action, and that is the agent surface.** HappyLatent's MCP server becomes actions in our
    catalogue (ADR-0068): `musicvideo.create`, `musicvideo.plan`, `musicvideo.add_scene`, `musicvideo.edit_scene`,
    `musicvideo.make_scenes` (all or chosen), `musicvideo.choose_take`, `musicvideo.finish`, `musicvideo.export`. The
    assistant and outside agents reach them as they reach every other action; anything that costs time or money asks
    first. **RunPod is not adopted:** our cloud path is ADR-0100's providers.

11. **Speech and music are ours.** Narration and spoken lines come from the Voice product (its voices, languages and
    saved voices), not Kokoro alone; a score or a stem comes from the Music screens (ACE-Step). Both land on the
    timeline as audio segments.

12. **Creative Studio keeps stories and grows.** Its `skill = "song"` path, the song planner, the music-driven layout
    (`layout.py`) and the song parts of `cutting.py` move to Music Video or to shared packages; Creative Studio keeps
    the Story skill and is enhanced later for short films, marketing and product demos (separate ADRs). Existing
    song projects open in Music Video (a one-time move of the document; nothing is remade).

13. **Shared packages, one owner each.** Moved out of `wasifyai-creative` so both products use them: song analysis and
    cut layout, characters (reference pictures, look, voice, style), takes, the ffmpeg cut and export, and the
    preview. The product folders keep only what is theirs.

14. **Searchable and multilingual.** A Music Video project, its scenes and its exports are indexed for My creations
    (ADR-0041: index, `/creations`, a corpus row) before the feature counts as done. Lyrics, prompts and narration may be
    in any language the models take; nothing in the product is English-only by design (timed words follow the speech
    model's languages, as in ADR-0090).

15. **Spike first (MU0), then stages.** Nothing else is built before MU0 answers its questions:

    | Stage | What | Done when |
    |---|---|---|
    | **MU0** | Spike on this Mac: one 5 s scene of LTX-2.5 from a still plus a song slice, first frame only, then first and last; time, memory peak, lip sync judged by eye on a sung line, audio strength 1 vs 2; the temporal upscaler's size and cost | numbers and clips in `docs/spikes/musicvideo-mu0.md`; the owner watches and says go or no |
    | MU1 | Shared packages out of Creative Studio (analysis, layout, takes, cut, preview); Creative Studio still passes its tests | no behaviour change |
    | MU2 | The product, the document, the timeline screen, song-driven scenes, takes | a 30 s song made end to end on the desktop |
    | MU3 | First and last pictures, per-scene audio choices, crop and framing, placement scores | each choice used once in a real project |
    | MU4 | Finish (spatial, temporal, refine), soundtrack mix, export | a finished 30 s video, upscaled, with the song |
    | MU5 | Plan it for me (the moved planner); song projects move over from Creative Studio | an old song project opens in Music Video |
    | MU6 | Actions, search, "Made with", the setup card | the assistant makes a 30 s video from one sentence, asking first |
    | MU7 | The web, when a cloud provider takes audio input | one cloud-made scene on the web |

## Consequences

- People get music videos where singers and dancers move to the song, not stills with a mouth moving. The cost is
  time: on this Mac a full 3-minute song is hours of work (about 7 at ADR-0097's MV4 numbers before retakes), so the screens must
  give honest estimates, draft and preview steps first, and stop and resume per scene.
- On a 64 GB Mac LTX-2.5 is at the edge of memory (ADR-0097's MV4). The setup card must check fit (ADR-0063) and the product
  must say when this computer cannot make song-driven scenes; the preview still works there.
- Creative Studio becomes simpler and story-led; its song path, planner and layout move once. Shared packages mean a
  fix to the analysis or the cut helps both products.
- MuseTalk stays for the Lip sync screen; Music Video does not use it once song-driven scenes work.
- A new temporal upscaler download and new workflows enter the app (CLAUDE.md "Ask before": adding a model).
- The web lags the desktop until a provider offers audio-driven video.

## Questions for the owner

1. **The name and the menu place:** "Music Video" in the Create group, beside Creative Studio? (Recommended.)
2. **Move or copy:** move Creative Studio's song skill and its projects to Music Video (recommended), or keep both
   for a while?
3. **MU0 first:** run the spike before any building (recommended), given about 11 to 12 minutes per 5 s scene?
4. **The temporal upscaler:** download it in MU0 to measure, asking first with its size?
5. **The web:** accept that the web stops at plan, stills and preview until a cloud provider takes audio input?

## Owner's answers (2026-12-09, "Accept all")

1. **Name and place:** "Music Video", in the Create group beside Creative Studio.
2. **Move, not copy:** Creative Studio's song skill and its song projects move to Music Video (MU1 and MU5); there is
   no period with both.
3. **Spike first:** MU0 runs before anything else is built, and the owner watches its clips and says go or no.
4. **The temporal upscaler** is downloaded in MU0 to measure it, asking first with its size (CLAUDE.md "Ask before").
5. **The web** stops at plan, stills and preview, and says so, until a cloud provider takes audio input (MU7).

## Docs to update

Done with the acceptance: `docs/decisions/README.md` (this row and ADR-0090's), `CLAUDE.md` (a Music Video row;
Creative Studio's row narrowed), `docs/music-video-plan.md`. The rest change with the stages that touch them:

- `docs/decisions/README.md`: ADR-0090's row notes the song skill moved to ADR-0112.
- `CLAUDE.md`: a "Working on Music Video" row in the where-to-look table; Creative Studio's row narrowed to stories.
- `docs/actions.md` and `docs/contracts/actions.json`: the `musicvideo.*` actions.
- `docs/image-video-models-plan.md`: the audio-to-video workflows and the temporal upscaler.
- `docs/help/`: help pages for the new screens and actions; Creative Studio's song help pages move.
- `services/api/evals/search/corpus.yaml`: rows for Music Video projects and exports.
- `apps/web/lib/products.ts` and the menu (`MENU_GROUPS`): the new product's entry.
- A new plan, `docs/music-video-plan.md`, with stages MU0 to MU7 (MU, as MV is taken by ADR-0097).
