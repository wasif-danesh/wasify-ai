# Made with, stage MW1: pictures and video (2026-11-30)

[ADR-0111](../decisions/0111-made-with-on-every-creation.md), [plan](../made-with-plan.md). Each new picture and clip
keeps what made it, and the details, the Images result and the Video result show it.

## What was built

- **Stores.** A `made_with` column (JSON text) on `images` and `videos`: Postgres migration `0028_made_with.py`; on
  the desktop's SQLite file, migration 2 of each store (`SQLITE_MIGRATIONS` in `images.py` and `videos.py`). An
  older row reads as None. A clip gets its record when it is done (`VideoStore.finish(..., made_with=)`), since its
  row is written when it starts.
- **Graphs.** `await_job` keeps the job's record; for a run on this computer it adds the model the graph chose, or
  the product's first model when the request named none, with its name from the product's `models.yaml`
  (`MediaCapabilities.chosen`, titles read by `build_capabilities` through `model_titles`). A cloud run keeps the
  model, provider and price the worker named; the graph never replaces them (`MadeWith.with_model`).
- **Who sees the price.** `shown_to` in `made_with.py`. The routes (`sees_prices` in the image and video routes)
  send it on the desktop, where the person pays, and on the web to an admin only (ADR-0111 question 1). The run's
  result sends it only to an admin; the window shows the item as the route sends it, so the desktop still shows it.
  The desktop's person signs in without an email and is not an admin, which is why the desktop is told apart by its
  data folder (`deps.state.desktop_dir`), not by the role.
- **Window.** `MadeWith` in `packages/client/src/made-with.ts`, `made_with` on `ImageSummary` and `VideoSummary`,
  `madeWith` on the run results. `madeWithRows` and `madeWithLine` in `packages/ui/src/creations/made-with.ts`; the
  words in `MADE_WITH_WORDS` (`packages/ui/src/words.ts`). `CreationDetail` adds Model, Ran on and Took after the
  other rows; the Images and Video results show the same as one line under the prompt (`data-slot="made-with"`).
  `ImageRecipe.model` is in the client type (it was sent and not typed).

## Changed from the plan

- **The desktop does not send the cloud model's id.** The plan said `Create.tsx` would send it. It cannot:
  `MediaCapabilities._run` refuses a model that is not in `product.yaml`, and the cloud catalogue's ids are not. The
  cloud model's id and name come from the worker's record instead, which is what ADR-0111 decision 2 asks for. "Make
  it again" for a cloud picture still uses the model in the picker; carrying the cloud model in the recipe is left
  for MW4, with the old items.

## Checked

- Tests: `products/wasifyai-image/tests/test_image_made_with.py` (9: the first model and a chosen one named with
  their titles, a cloud record kept, the price hidden from a person and shown to an admin, an older worker, both
  stores, an older SQLite file gaining the column), `products/wasifyai-video/tests/test_video_made_with.py` (5), a
  route test for the price (a web person, a web admin, the desktop), `packages/ui/src/creations/made-with.test.ts` (6),
  and the image and video flow tests now carry a record. The image and video products 610 passed, SDK and worker
  green, the related API tests 212 passed, client 178, the window, client, desktop and web type checks clean.
  `alembic upgrade 0027:0028 --sql` gives the two `ADD COLUMN` lines; the migration was not run on a real Postgres.
- **The window, a shape check only.** `ui-audit.sh light made-with` on a throwaway data folder (ports 8766 and 1431),
  with three pictures and one clip put in by a script: plain placeholder files and records copied from the paid
  checks of 2026-11-29 (Nano Banana Pro on Runware, Kling 3.0 on WaveSpeed). The real engine read them through its
  migrations and routes, and the Library's details read:
  - local picture: Model FLUX.2 klein 4B · Ran on This computer · Took 47 s;
  - cloud picture: Model Nano Banana Pro · Ran on Runware · $0.14 · Took 21 s;
  - cloud clip: Model Kling 3.0 · Ran on WaveSpeed · $0.42 (list price) · Took 1 min 31 s;
  - a picture from before: no rows.
- **The real walk, 2026-11-30** (the owner: "Yes, run it"): `ui-audit.sh light made-with-real` on a throwaway data
  folder that links the app's installed image engine, reads the models drive as a read-only extra folder
  (`DESKTOP_EXTRA_MODEL_DIRS`) and the keys from the keychain (`DESKTOP_SECRET_STORE=keychain`, the three media key
  names only). Made in the window, then read back from the Library's details:

  | Made | Result line and details | Stored |
  |---|---|---|
  | a picture on this computer, FLUX.3 Image Klein (72.6 s) | FLUX.3 Image Klein · This computer · 1 min 12 s | `local`, 72.3 s |
  | a cloud picture, FLUX.3 (35.5 s) | FLUX.3 · Runware · $0.05 · 35 s | Runware, $0.048 charged |
  | a cloud clip, Kling 3.0, 5 s (401.8 s) | Kling 3.0 · Runware · $0.42 · 6 min 41 s | Runware, $0.42 charged |

  Pictures: `docs/ui-audit/desktop/made-with-local-picture.png`, `made-with-cloud-picture-details.png`,
  `made-with-cloud-clip.png`. Spent about $0.47.
- **Found on the way:**
  - **Nano Banana Pro on Runware fails today:** "Runware could not make it: Google returned not found. 404 Route Not
    Found." It made pictures on 2026-11-29. A 4xx is not handed to the next offer (ADR-0100 decision 5), so the person
    sees the error although WaveSpeed also offers the model. Not fixed here; the cloud picture was made with FLUX.3.
    **Tried again 2026-12-01:** the same offer (`google:4@2`, still Nano Banana Pro in Runware's model search) made a
    1024x1024 picture in 17 s for $0.138. The 404 was on Google's or Runware's side that day; nothing in the app to
    change. Whether a 404 should go to the next offer is still open.
  - FLUX.2 klein 4B is not on the models drive (HiDream-O1, FLUX.3 Image Klein and FLUX.2 klein 9B are), so the local
    picture used FLUX.3 Image Klein.
  - A throwaway engine reads keys from the keychain only with `DESKTOP_SECRET_STORE=keychain`; the walk script does
    not set it.
- **Not checked:** the web (MW5), and the Postgres migration on a real Postgres.
