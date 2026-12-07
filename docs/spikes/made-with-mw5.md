# Made with, stage MW5: the web (2026-12-01)

[ADR-0111](../decisions/0111-made-with-on-every-creation.md), [plan](../made-with-plan.md).

## What is there

- The web runs the same products, so it saves the same records: pictures and clips from the media worker's record
  (MW1), voice items, 3D models and meetings from the cloud engines on the admin's offers (MW2, MW3). A hosted voice run
  that names nothing is "cloud" with no provider or price.
- The routes send the price to admins only (`sees_prices` in the image and video routes, `priced` in the voice routes,
  the 3D and meetings routes); a run's result does the same. The Library's details on the web are the same
  `CreationDetail`.
- Postgres: `0028_made_with` (pictures, clips) and the product schemas' own columns (voice store version 7 with `ADD
  COLUMN IF NOT EXISTS`; 3D models and meetings through `open_tables`).

## Checked

- **A real Postgres** (pgvector 16 in a throwaway container on port 55432, no volume; stopped afterwards):
  `alembic upgrade head` adds `made_with` to `images` and `videos`; the voice, meetings, 3D, image and video products'
  tests on it (1106 passed); the index store contract; the MW4 fill on the migrated tables.
- **The web's Library on its mock service:** `apps/web/e2e/shared-screens.spec.ts` ("Your images is the Library ...")
  opens a picture whose record says Nano Banana Pro on Runware and finds Model and Ran on, and no price, as a person
  who is not an admin sees it (built with `next build`, `desktop-light`).
- **Not checked:** the web against the real stack with an admin's keys (a paid run), and an admin seeing the price in
  the web window.
