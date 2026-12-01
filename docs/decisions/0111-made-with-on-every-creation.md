# ADR-0111: "Made with" on every creation: the model, where it ran, what it cost and how long it took

- **Status:** Accepted (2026-11-30, the owner: "Yes, accept all": the decision and the suggested answer to each of the
  four questions). Earlier, looking at a picture's details: "Can we add the model used to generate the item across the
  app? What else can we add? local or cloud?", then "Write the plan first".
- **Date:** 2026-11-30
- **Plan:** `docs/made-with-plan.md` (stages MW0 to MW5).
- **Keeps:** ADR-0041 (every creation searchable), ADR-0097 (an image recipe keeps the model chosen), ADR-0100 (the
  cheapest offer per job; `cloud.cost` usage events), ADR-0086 (one model button), ADR-0068 (every feature an action).
- **Changes:** nothing earlier is replaced. ADR-0097's recipe `model` stays; the new record sits beside it.

## Context

The details of a creation (`packages/ui/src/creations/CreationDetail.tsx`) show its kind, when it was made, and a few
settings (size, seed, styles, length, voice). They never say which model made it. What the app keeps today
(read from the code, 2026-11-30):

| Kind | Model kept on the item | Reaches the window |
|---|---|---|
| Picture | `recipe.model` for a model on this computer; **none for a cloud model** (the window sends `model: null` when a cloud model is chosen, `apps/desktop/src/pages/Create.tsx`) | no: the window's `ImageRecipe` type has no `model` |
| Video | **none** (the graph uses `state.model` but `VideoRecord` has no field for it) | — |
| Speech, music, sounds, dub, parts, transcript, lip sync | `model_id`: a model on this computer, or a stand-in for any cloud model (`key:voice`, `key:music`, ...) | no: the window's converters drop it (`voice-cards.ts`); speech's "Voice" row shows the model id when there is no voice |
| 3D model | `recipe.engine`, **always `pixal3d-cpp-sv`, even when the job ran on fal.ai** | as raw recipe only |
| Meeting | `model_id` (the transcriber; may be `key:transcribe`) | yes |
| Code session, schedule | `model` | yes |
| Taught model | the base model and the trainer engine | yes |
| Notebook, Creative Studio project, Motion graphics | none (a project's takes link to pictures and clips, which have their own) | — |

**What a cloud run cost, and where it ran, is never kept on the item.** It is only in the `cloud.cost` usage event
(`{provider, model, endpoint}` and the price). For pictures and video that event can be joined to the item by
`run_id`; for voice, music, lip sync and 3D it cannot (the event has no run or item). The app picks the cheapest
provider for each job (ADR-0100), so the person cannot tell afterwards where a given picture was made or what it cost.

Also kept but not shown: time taken for voice items (`elapsed_s`), 3D (`elapsed_s`, `peak_gb`), meetings and
renders; a video's frames and frame rate; a picture's steps and the picture it was made from.

## Decision

1. **Every new creation keeps one "made with" record** (`made_with`, JSON), written when its job finishes, in the
   same shape for every kind:
   - `model`: the app's id for the model (a local id such as `flux2-klein-4b`, or the cloud catalogue's id such as
     `nano-banana-pro`), and `title`, its name **at the time** ("Nano Banana Pro"), so a model that is later renamed or
     removed still reads right;
   - `where`: `local` or `cloud`; for cloud, `provider` (`runware`, `wavespeed`, `fal`) and its title;
   - `cost` in US dollars for a cloud run, with `cost_from`: `charged` (the provider said, as Runware's
     `includeCost`) or `list` (the catalogue's price); none for a local run;
   - `seconds`: the time the job took;
   - `helpers`: any other model the job used, with its role, such as the text model that wrote a song's lyrics or an
     Ideogram caption ("Words by Claude Sonnet 5.5").
2. **The record is made where the job runs**, not guessed afterwards: the media worker's runner (local or
   `OfferRunner`) for pictures and video, returned with the job's result; the engine's `on_cheapest` and the local
   voice, lip sync and 3D runtimes for the rest. The usage events stay as they are (rule 9); the record is the
   person's copy.
3. **The details show it as three rows** where there is something to say: **Model** (the title, and any helper),
   **Ran on** ("This computer", or the provider and the price, "Runware · $0.14"), **Took** ("21 s"). The same rows on
   every kind. Shown in the Library's details, on each product's own result and in the chat's creation cards.
4. **Items made before this keep what they have:** where the item names its local model (`recipe.model`, `model_id`)
   that is shown; where a picture or clip's `cloud.cost` event joins by `run_id`, its provider and price are copied in
   once (MW4). Nothing is guessed: a stand-in id (`key:music`) or a missing model shows no Model row.
5. **The record is searchable** (ADR-0041): the model's title is added to the item's search text, so "nano banana"
   finds what Nano Banana made.
6. **The 3D record is fixed** to name the model and provider that ran, not the fixed engine name.

## Questions, answered 2026-11-30 (the suggested answers, all accepted)

1. **Cost on the web.** On the web the service pays, not the person. Show the price to everyone, to admins only, or
   not on the web? **Answer: admins only;** others see Model and Took.
2. **Helpers.** Record the text model behind lyrics, captions and the chat's prompt writing? **Answer: yes,** as "words by".
3. **Old items.** Copy in the provider and price from usage events for pictures and video made before (decision 4)?
   **Answer: yes,** once, at start; no other guessing.
4. **A Library filter by model** ("everything made with Nano Banana Pro"): now, or later? **Answer: later;** search covers it first.

## Consequences

- One new JSON column on the picture, video, voice (speech, track, transcript, clip), 3D and meeting rows, on SQLite
  and Postgres (migrations on both).
- The job result gains a `made_with` field (`JobResult` in the platform SDK). Older workers that do not send it leave
  the record empty; nothing breaks.
- The window's types gain the record; the voice converters stop dropping the model.
- A model's title is stored on each item, so a renamed model shows its old name on old items. That is the point.
- The details grow by up to three rows.

## Alternatives considered

- **Read the usage events when the details open:** no copy on the item, but voice, music, lip sync and 3D events
  cannot be joined, and the web's usage store is the admin's, not the person's.
- **Show the model id only:** ids like `flux2-klein-4b` or `key:music` mean nothing to a person; the title is needed.
- **One shared table of records keyed by item:** one place to read, but a second write per job in another store, and
  the products already own their rows.

## References

- The survey behind the table above (2026-11-30): `packages/ui/src/creations/CreationDetail.tsx`,
  `packages/client/src/images.ts`, `packages/client/src/voice-cards.ts`, `products/wasifyai-image/.../graphs/image.py`,
  `products/wasifyai-video/.../graphs/video.py`, `products/wasifyai-model3d/.../runtime.py`,
  `services/media-worker/.../processor.py` (`_record_usage`), `services/api/.../own_keys_engines.py` (`on_cheapest`),
  `packages/platform-sdk/.../offers.py` (`cost_meta`).

## Built (2026-12-01)

All stages of `docs/made-with-plan.md` are built (MW0 to MW5; notes in `docs/spikes/made-with-mw0.md` to
`made-with-mw5.md`). Two choices made while building, within this decision: "Make it again" tells the person which
model made the picture instead of switching their model, and lyrics are not recorded as "words by" (they are written in
their own step and may be changed). The text model is told by `TextCapabilities.named`, which only a provider that knows
its model answers (the desktop's chosen model, a vendor on the person's key); on the web's gateway, which holds an alias,
there is no "words by".
