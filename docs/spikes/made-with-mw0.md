# Made with, stage MW0 (2026-11-30)

[ADR-0111](../decisions/0111-made-with-on-every-creation.md), [plan](../made-with-plan.md). The record and where it is
made. Nothing is saved on an item or shown yet; that is MW1.

## What was built

- `MadeWith` and `Helper` in `packages/platform-sdk/.../made_with.py`, exported from the SDK: `model`, `title`, `where`
  (`local` or `cloud`), `provider`, `provider_title`, `cost` (US dollars), `cost_from` (`charged` or `list`),
  `seconds`, `helpers`. `to_json` stores only what is known; `from_json` reads an old item (none, or a record it
  cannot read) as None. `with_model` adds the model a graph chose on this computer, and never replaces one the worker
  named; `with_helper` adds a text model's part ("words").
- `JobResult.made_with`, filled by the media worker for every finished job (`made_with_of` in `processor.py`):
  - on this computer: `where` and `seconds`;
  - on a cloud offer (`OfferRunner`): the catalogue's model and title, the offer's provider and its price, `charged`
    when the provider said what it charged (Runware's `includeCost`; `OfferRunner.charged`), else `list`;
  - on a cloud runner with no offers (an older admin binding): the backend's name, no price.
- A failed job has no record. A result from a worker older than this parses with none.

## Found, and the plan changed

- **The worker does not know which local model it ran.** The graph names it with `model=`, and the capability takes it
  off to choose the binding (`MediaCapabilities._run`, `capabilities.py`); the job carries only the workflow. So the
  record from the worker has no model for a local run, and the graph adds it with `with_model` (MW1). The plan said
  the worker would read it from the workflow; it does not, because one workflow can serve two models.
- The record travels in the job result through the queue and the job state as a plain pydantic field, so no other
  copy of the shape needed changing.

## Checked

- Tests: `packages/platform-sdk/tests/test_made_with.py` (the stored form, an old item, the graph's additions, an older
  worker's result) and three in `services/media-worker/tests/test_backends.py` (a cloud job with the charged price, a
  local job, a cloud runner with no offers). SDK 521 passed, worker 146 passed, the image and video products 159 and
  434 passed.
- Not checked: a real job. MW0 has no screen and changes no request; the real local and cloud runs are in MW1, where
  the record is saved and shown.
