# Music Video (desktop)

ADR-0112, plan `docs/music-video-plan.md`. Menu: **Music Video** (after Creative Studio). Desktop only until MU7.

## What a person does

1. **New project**: choose a song from the Library (or make one on Music), its shape (16:9, 9:16, 1:1) and the part of the song.
2. The song is read for its beats, sections and words (`music.analyse`), then **Cut on the beats** lays out scenes.
3. Each scene says what it shows, who of the cast is in it, its camera, its first and last picture, its sound
   (the song, another track, an upload, a speech, silence) and its framing. **Plan it for me** writes every scene's
   words from one sentence with the chosen chat model; one Undo takes it back.
4. **Make pictures**, then **Make scenes** as drafts: the estimate is shown before anything starts and uses this
   computer's own times once it has some. Each run keeps takes; choose the one you like.
5. **Finish** remakes the chosen takes sharp (final) or sharp and smooth (48 fps) with the same seeds.
6. **Preview**, **Export** (1920x1080 or the shape's size, the song mixed under the scenes' own sounds) and **Keep**
   in Videos. A change to a scene makes its clip and the export out of date, and says so.

## Where the code is

- Product: `products/wasifyai-musicvideo/wasifyai_musicvideo/`: `document.py` (the project and `apply_edits`),
  `store.py`, `scenes.py` (takes, marks, estimates), `runtime.py` (one run per person: analyse, plan, pictures,
  scenes, finish, preview, export), `soundtrack.py`, `plan.py`, `routes.py` (`/products/wasifyai-musicvideo/musicvideo`),
  `actions.py` (`musicvideo.*`), `index.py` (search).
- Shared with Creative Studio: `packages/film` (`layout`, `cut` with `frame_filter`, `stills`, `motion`, `preview`, `writer`).
- The scene: `video.animate_audio` in `products/wasifyai-video`, on the `ltx-2.5-*` workflows.
- Screen: `packages/ui/src/musicvideo/`; page `apps/desktop/src/pages/MusicVideo.tsx`; client `packages/client/src/musicvideo.ts`.
- Setup: the group `musicvideo` in `services/api/src/wasifyai_api/setup_groups.py`.

## Tests

`uv run pytest products/wasifyai-musicvideo` (fakes for the other products, real ffmpeg for framing, the mix and the
export); `pnpm --filter @wasifyai/ui exec vitest run src/musicvideo`.

## The first real run (2026-12-09)

On the 64 GB Mac, a throwaway data folder with the app's own ComfyUI and the models on AI-1TB: `music-ace-song.wav`
(30 s) as "Morning Drive", landscape, one person in the cast.

| Step | Took | Notes |
|---|---|---|
| Reading the song | 7 s | 100 bpm, 46 beats, 3 sections, no words found |
| Cut on the beats | at once | 7 scenes, 1.75 to 4.8 s |
| Plan it for me (gemma4 e4b on Ollama) | 26 s | every scene filled, the person in 5 of 7, no plain fallbacks |
| Pictures (klein 9B) | 7 min | the portrait 1 min 50 s, then 20 to 55 s a scene; the person is the same in every one |
| Draft scenes (LTX-2.5, 512x288) | 21 min | 7 of 7, none failed; inside the 19 to 31 min estimate; the next estimate came from these times (19 to 25 min) |
| Preview, export | 0.7 s, 2.9 s | 1920x1080, 24 fps, 30.00 s; the sound is the song itself (correlation 1.0 with the file) |

The person's mouth moves with the song in the close and medium scenes.

| Finish (final, the same seeds) | 69 min | 7 of 7, none failed; inside the 70 to 85 min estimate; 5 to 11 min a scene (311 to 653 s); clips 1024x576 (the x2 spatial upscale), the export scales them to 1920x1080 |
| Export, Keep | 2.9 s | the draft export was marked out of date by the finals; the kept video's Made with: LTX-2.5 (22B), local, 4,145 s |

The finals are clearly sharper than the drafts. The same seed does not give the same motion: the final model takes
more steps, so a face may close its eyes where the draft's did not. Search finds the project by its title and by what
a scene shows.
- The window (Tauri) has not been looked at.
- The web (MU7).

## The assistant check (MU6, met 2026-12-10)

The assistant was asked, with qwen4 35B (A3B, nvfp4, through Ollama) as the chat model and approvals on: "Make a 30 second
music video of my song Morning Drive: a woman walks along the beach at sunset and waves at the sea." Every card was
answered yes, as a person would.

| Step | What it did | Time |
|---|---|---|
| Find the song | `search_creations` "Morning Drive song": the track, first result | under 1 s |
| Card 1 | `musicvideo.new` with the track: 7 scenes over 30 s | 3 s |
| Card 2 | `musicvideo.plan` with the sentence | 34 s |
| (it stopped and asked "make the pictures next?"; the answer was "yes, pictures, drafts, then export") | | |
| Card 3 | `musicvideo.make_pictures`: 7 made, 0 failed | 5 min 23 s |
| Card 4 | `musicvideo.make_scenes`: 7 drafts, 0 failed | 24 min 15 s |
| Card 5 | `musicvideo.export`: 30.0 s, 1920x1080, the song's sound (correlation 1.0) | 7 s |

It asked first every time (five cards) and made a 30 s video with the song in about 31 minutes. gemma4 e4b, tried
before, asked for the song's id instead of searching and made no tool call.

**Two faults found and fixed:**

- The project had no cast, and the writer puts only the cast in scenes, so the woman was in no scene: the plan told
  the story with a red scarf on a driftwood stick.
- The writer writes a part at a time, and "at sunset" was kept only in the first scene: the rest were in daylight.

Now "Plan it for me" first reads the idea once (`read_idea` in `plan.py`, "Reading the idea"): its people, used as the
cast when the project has none (the action and the route also take `cast` directly), and its light, which the code
adds to every scene's sentence unless the sentence already says it (`in_light`). The cast and the plan are one change,
so one Undo takes both back. Run again with qwen4 on a fresh project (27 s): cast "Woman (adult woman, loose hair,
light summer dress, barefoot on sand)", in six of seven scenes, every scene "in warm golden sunset light", the last one
waving at the sea. Tests: `test_plan_it_for_me_finds_who_is_in_the_idea_when_the_project_has_no_cast`,
`test_plan_it_for_me_can_bring_the_people_of_the_idea_...`, `test_an_answer_about_the_idea_that_cannot_be_read_gives_nothing`,
`test_every_scene_keeps_the_light_of_the_idea_once`.

## Scenes in the cloud (MU7, built and run for real 2026-12-10)

With a cloud LTX-2.5 chosen for Video (Settings › Your keys, then the model picker's Cloud tab), every scene is made
there instead of on this Mac: **LTX-2.5 Fast** with a fal.ai key, **LTX-2.5 Pro** with a Runware key (the cheaper offer
with a key is used). The scene's picture and its slice of the song are sent; the clip is as long as the sound.

| | fal.ai, LTX-2.5 Fast | Runware, LTX-2.5 Pro |
|---|---|---|
| Endpoint | `lightricks/ltx-2.5/audio-to-video/fast` | `lightricks:ltx@2.5-pro`, `inputs.audio` |
| Price (listed 2026-12-10) | $0.13 a second of sound at 1080p | $0.17 a second of sound at 1080p |
| A scene's length | 2 to 20 s | 2 to 10 s |
| The picture | the first frame | its one reference (Runware takes no first frame with a sound) |

- The cloud makes one quality: draft, final and smooth cost the same and look the same. A seed is not sent.
- A scene that ends on a second picture is refused before anything is sent ("not_with_key"): no offer takes one.
- A scene shorter than 2 s, or longer than the provider takes, is refused before anything is sent.
- Setup for Music Video then needs only the song analysis here, not LTX-2.5 (`scenes_in_cloud` in `setup_groups.py`).
- The code: the offers in `own_keys_catalogue.py` (`animate_audio`), `ltx_fal` and `ltx_pro_runware` in
  `services/media-worker/.../cloud_recipes.py`, `needs_of` and `job_settings` in `backends.py`. Tests:
  `services/api/tests/test_own_keys_video.py` (`test_a_music_video_scene_is_made_in_the_cloud_...`, the refusals) and
  `test_setup_groups.py`.
- **Runware takes no WAV.** The scene's sound goes up as MP3 (`_as_mp3`, with the ffmpeg of `imageio-ffmpeg`); the
  sound comes back about 25 ms late, from the MP3 encoding.

**The paid run (2026-12-10).** One 4.5 s scene on each provider, through the app's own `OfferRunner` with the owner's
saved keys: a picture of the sunset beach scene (1344x768) and 4.5 s of "Morning Drive" from 8 s.

| | fal.ai, LTX-2.5 Fast | Runware, LTX-2.5 Pro |
|---|---|---|
| Made in | 48 s (fal.ai's own time) | 64 s, upload to download |
| Clip | 1920x1080, 24 fps, 4.50 s, with the sound | 1920x1080, 24 fps, 4.54 s, with the sound |
| Cost | $0.585 as priced (fal.ai's balance not read) | $0.772, Runware's own answer |
| Sound against the slice | the same (correlation 0.997) | the same, 25 ms late (0.98) |
| Picture | starts on the picture, same woman, sunset kept, she sings and waves; soap bubbles drift in at the end | starts on the picture as well, same woman and light, she sings and waves; no stray things |

Faults found: Runware refused the first try ("Invalid value type for 'inputs.audio' ... audio/wav"), before running:
fixed with the MP3 above. The run's script read the clip wrongly once; fal.ai's clip was fetched back from its request
list, not made again.

Not done: a whole music video in the cloud from the window.

**The estimate.** With a cloud model chosen for Video, **Make scenes** says the price (each scene on the cheapest
offer, its sound at 1080p) and a time of 40 to 90 s a scene, from the paid run; there is no disk check. When the
chosen cloud model cannot make scenes (Seedance, say), it says so and names LTX-2.5 Fast and Pro.

## On the web (MU7, built 2026-12-10)

The same screen at `/musicvideo`, in the menu as on the desktop. Projects are in Postgres (schema `musicvideo`, the
same store and SQL); pictures go through the image product; each scene goes to the cloud LTX-2.5 the admin chose for
Video in Admin › Media (the job carries its offers, `CloudPlanSink`; the worker keeps those that can make a scene);
the song's beats and words come from a worker with the analysis tool (`RemoteMusicAnalysis`, shared with Creative
Studio); the preview and the finished video are made with FFmpeg in the API. The API image now installs
`wasifyai-musicvideo`, and the media worker image has ffmpeg for Runware's MP3.

Checked: the store and search on real Postgres (`services/api/tests/integration/test_musicvideo_pg.py`); the page in a
browser on a mocked API (`apps/web/e2e/musicvideo.spec.ts`, desktop and phone); the API run from source on the web
profile against the stack's Postgres, Redis and storage, with the page on `next dev`: the list, the new project form
(no songs in that Library), and the status naming the stack's Video model, Gemini Omni Flash 1.2, as unable to make
scenes. Not done: a whole web music video (a song in the web Library, an analysis worker, LTX-2.5 for Video), and the
images rebuilt.
