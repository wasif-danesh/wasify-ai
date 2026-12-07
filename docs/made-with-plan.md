# Plan: "Made with" on every creation (2026-11-30)

Decision: [ADR-0111](decisions/0111-made-with-on-every-creation.md), **Accepted 2026-11-30** ("Yes, accept all"):
the price on the web for admins only; helper models recorded ("words by"); older pictures and clips get their provider
and price once from the usage events; a Library filter by model later.

Owner's words: "Can we add the model used to generate the item across the app? What else can we add? local or
cloud?" and "Write the plan first".

Status: **MW0 built 2026-11-30** (`docs/spikes/made-with-mw0.md`); **MW1 built 2026-11-30**
(`docs/spikes/made-with-mw1.md`; walked for real: a local picture, a cloud picture and a cloud clip); **MW2 to MW5 built
2026-12-01** (`docs/spikes/made-with-mw2.md` to `made-with-mw5.md`; tests on SQLite and on a real Postgres, the web's
Library checked on its mock service; no real-window walk of the voice, 3D or meeting screens yet). Desktop and web
(the web shows the same rows; the price to admins only). The plan is complete except the walks; what changed from it
is under "Changed while building" below.

## What the details will say

```
Model    Nano Banana Pro                       Model    FLUX.2 klein 4B
Ran on   Runware · $0.14                       Ran on   This computer
Took     21 s                                  Took     47 s

Model    MiniMax Music 3 · words by Claude Sonnet 5.5
Ran on   fal.ai · $0.40 (list price)
Took     1 min 12 s
```

"(list price)" when the provider did not say what it charged (fal.ai, WaveSpeed).

## What is there today (read from the code, 2026-11-30)

| Piece | Where | Kept, changed or added |
|---|---|---|
| The details rows | `facts` in `packages/ui/src/creations/CreationDetail.tsx` | three rows added (MW1) |
| A job's result | `JobResult` in `packages/platform-sdk/.../jobs.py` | gains `made_with` (MW0) |
| A cloud picture or clip's offer and price | `OfferRunner.cost` (`Priced`) in `services/media-worker/.../backends.py`; written as `cloud.cost` by `_record_usage` in `processor.py` | also returned in `made_with` (MW0) |
| A local picture or clip's model | the workflow (`flux2-klein-4b-edit`); the title in `products/wasifyai-image/models.yaml` | named in `made_with` (MW0) |
| A cloud voice, music, lip sync or 3D job | `on_cheapest` in `services/api/.../own_keys_engines.py` returns the `Priced` it used | its callers save it (MW2, MW3) |
| Picture rows | `images` (`recipe` JSON; `run_id`) | new `made_with` column (MW1) |
| Video rows | `videos` (no model) | new `made_with` column (MW1) |
| Voice rows | `speeches`, `tracks`, `transcripts`, `clips` (`model_id`, `elapsed_s`) | new `made_with` column (MW2) |
| 3D rows | `models` (`recipe.engine` fixed to `pixal3d-cpp-sv`) | `made_with`, engine fixed (MW3) |
| The window's types | `ImageRecipe` (no `model`), `VideoSummary`, `voice-cards.ts` converters (drop `model_id`) | gain `madeWith` (MW1 to MW3) |
| Search text | `creation_index` (ADR-0041) per product | the model's title added (MW4) |

## Rules for every stage

- Real models and real keys where a stage touches a job: a local picture and a cloud picture are made in the window,
  not faked (a fake checks the shape only). Paid runs only with the owner's yes, as before.
- Every word on screen is in `packages/ui/src/words.ts`, ready to translate; numbers and times use the app's
  formatters.
- SQLite and Postgres migrations together; an old row with no record reads as before.
- Each stage ends with its tests green, a walk of the real window where there is a screen, and a note in
  `docs/spikes/made-with-mw<n>.md`.
- Commits are the owner's.

## Stages

**MW0: the record and where it is made.**
- `MadeWith` in the platform SDK (model, title, where, provider, provider title, cost, cost_from, seconds, helpers),
  with `to_json` / `from_json`.
- `JobResult.made_with`: the media worker fills it from the runner. For `OfferRunner`: the model, its catalogue
  title, the offer's provider and the price (charged or list). For a local runner: where and the seconds only; the
  worker does not see which model the graph chose (the job names a workflow), so the graph adds it in MW1.
- Tests: a local and a cloud job each return the record; an old result without it still parses.

**MW1: pictures and video.**
- `made_with` column on `images` and `videos` (migrations on both stores); the graphs save the job's record.
- ~~The desktop sends the cloud model's id (`Create.tsx` sends `null` today), so a cloud picture's recipe keeps its model
  for "Make it again".~~ Changed in MW1: the engine refuses a model id that is not in `product.yaml`, so the cloud
  model's id and name come from the worker's record; carrying it in the recipe for "Make it again" moves to MW4.
- `ImageRecipe.model` and `madeWith` in the client types; the three rows in `CreationDetail` and on the Images and
  Video results.
- Walk: one local picture, one cloud picture, one cloud clip, in the window; the rows read right.

**MW2: voice and lip sync.**
- Speech, music, sounds, dub, parts, transcripts and lip sync save the record: local runtimes their model and seconds
  (`elapsed_s` is there), `on_cheapest` callers the `Priced` it returns.
- Helpers: the text model that wrote lyrics (and the dub's translation) is recorded as "words by".
- `voice-cards.ts` keeps `madeWith`; speech's "Voice" row shows only a voice.
- Walk: a local speech, a cloud song with written lyrics.

**MW3: 3D, meetings and the rest.**
- 3D: `recipe.engine` names what ran; `made_with` saved (a fal.ai model shows fal.ai).
- Meetings: the transcriber as Model, the speaker model as a helper; the report's text model per report.
- Notebook Studio outputs and Creative Studio takes show their item's record; a Creative project lists the models its
  takes used. Taught models and code sessions keep their own rows (already shown) and gain Took where kept.
- Images whose caption was written by a text model (Ideogram 4 on this computer) record it as a helper.

**MW4: old items and search.**
- A cloud picture's recipe keeps its cloud model, so "Make it again" picks it (moved here from MW1).
- Once, at start: items with a local model id get a record from it (no cost, no time); pictures and clips whose
  `cloud.cost` event joins by `run_id` get the provider and price. Nothing else is
  guessed.
- The model's title is added to each item's search text, and the index is rebuilt for changed items.
- Test: "nano banana" in My creations finds a Nano Banana picture.

**MW5: the web.**
- The web's graphs save the same record (the admin's offers through `CloudPlanSink`), and the rows show there, with
  the price shown to admins only.
- Walk of the web's Library details.

## Changed while building (2026-12-01)

- **"Make it again" does not switch the model.** The person's model is chosen with the model button and is theirs; the
  form now says which model made the picture when it is not the one in use ("Made with another model"), and the
  person chooses it. Switching it for them would change a setting behind their back.
- **Lyrics are not "words by".** They are written in a step of their own and the person may change them before the
  song is made, so the song does not claim them. The text model is recorded where it writes the item itself: an
  Ideogram caption, a dub's translation, a meeting's report ("Written by").
- **Notebook and Creative outputs show no rows of their own.** Their pictures, clips and voice items are items of the
  Library with their own record; an audio overview is a file, not an item.
- **Search embeds an item again when its words change only where the product lists the very words it saved**
  (`same_words` on its index source: pictures, clips, 3D models, speeches). Elsewhere the listing and the saved words
  differ (a meeting's reports, a track's lyrics cut shorter), and re-embedding on every difference would swap the
  richer words for the plainer ones.
- **3D's recipe engine is unchanged.** The record names what ran; `recipe.engine` stays the local default.

## Not in this plan

- A Library filter by model (ADR-0111 question 4: later).
- Showing a usage total per model (the admin's spend page already sums usage events).
