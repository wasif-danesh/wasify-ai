# Made with, stage MW3: 3D, meetings and the rest (2026-12-01)

[ADR-0111](../decisions/0111-made-with-on-every-creation.md), [plan](../made-with-plan.md).

## What was built

- **3D models.** `RunResult.made_with` (`desktop_model3d.py`); `KeyedModel3d.generate` keeps the offer `on_cheapest`
  chose and names the catalogue model, provider and price. The runtime names "Pixal3D" and its time for a run on this
  computer (`made_of` in `wasifyai_model3d/runtime.py`), saves it with `finish_model(..., made_with=)` (a column added
  by `open_tables` on SQLite and Postgres) and indexes the model's name. The route sends the price on the desktop and to
  admins on the web. `recipe.engine` is unchanged: the record says what ran.
- **Meetings.** A meeting keeps the speech model that wrote it down; on this computer Sortformer is a helper ("speakers
  by"); on the web the cloud model's calls are added up with their prices (`_made` and `_note` in `runtime.py`). The
  list, the meeting and search carry it. A report keeps the text model that wrote it (`written_by` on `reports`), shown
  as "Written by ..." under the report.
- **The text model.** `TextCapabilities.named(name)` asks the provider which model answers: the desktop's chosen model
  (`LocalTextProvider.named`) or the vendor's model on the person's key (`KeyedTextProvider.named`, named from the
  catalogue). The web's gateway holds an alias and says nothing, so there is no "words by" there. `text_model` in
  `made_with.py` asks safely (a fake or older provider has no `named`).
- **Ideogram captions.** The text model that wrote a picture's caption is a "words by" helper on the picture.
- **Words.** `MADE_WITH_WORDS.helper` gains "voice by" and "speakers by"; `writtenBy` for reports.
- **Notebook and Creative outputs:** no rows of their own; their pictures, clips and voice items carry their records in
  the Library.

## Checked

- `products/wasifyai-model3d/tests/test_model3d.py` (a model keeps "Pixal3D", search finds it, a renamed model's words),
  `services/api/tests/test_own_keys_model3d.py` (a cloud model's provider and price),
  `products/wasifyai-meetings/tests/test_meetings_store.py` (a meeting's record and a report's text model),
  `services/api/tests/test_own_keys_text.py` (the vendor's model is named on a key),
  `products/wasifyai-image/tests/test_image_graph.py` (the caption writer as a helper),
  `packages/ui/src/creations/made-with.test.ts` (the helper words). On SQLite and a real Postgres.
- **Not checked:** a 3D model or a meeting made in the real window.
