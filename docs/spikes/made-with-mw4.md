# Made with, stage MW4: older items and search (2026-12-01)

[ADR-0111](../decisions/0111-made-with-on-every-creation.md), [plan](../made-with-plan.md).

## What was built

- **Older items, once at start.** `services/api/src/wasifyai_api/made_with_backfill.py`, started by `assemble.py`
  a few seconds after the engine starts. Only items with no record are looked at, so a second start finds nothing new.
  It writes only what is known:
  - a picture or clip whose run left a `cloud.cost` usage event (joined by `run_id`): the catalogue's model and name,
    the provider and the price recorded (not marked charged or list: the event does not say);
  - a picture whose recipe names a model of this computer (`models.yaml`): that model, no price or time;
  - a speech, transcript, song, talking video or meeting whose model is one of this computer's
    (`VoiceStore.fill_made_with`, `MeetingStore.fill_made_with`).
  Nothing else is guessed: an older 3D model (the recipe named the local engine even for a cloud run), a clip made on
  this computer and a picture with no model in its recipe keep no record.
- **Search.** The model's name is in each item's words (MW1 to MW3). `CreationIndex.reconcile` embeds an item again when
  its words changed, for the sources that list the words saving gave (`same_words`: pictures, clips, 3D models,
  speeches); an older item that gains a record is then found by its model's name as the indexer goes round. Other
  sources are only filled and cleaned, as before: their listings and saved words differ (a meeting's reports, a
  track's lyrics cut shorter), and embedding again on every difference would swap the richer words for the plainer.
- **"Make it again".** The form says which model made the picture when it is not the one in use ("Made with another
  model": a cloud model, or another model of this computer); the person chooses it with the model button. The model is
  never switched for them.

## Checked

- `services/api/tests/test_made_with_backfill.py`: pictures and clips from their cost events and recipes, nothing for
  an unknown one, a kept record left alone, a second run finds nothing; voice items and meetings of this computer named,
  a cloud one left alone. The same fill on a real Postgres with the migrated tables (two pictures and a clip filled, a
  second run none).
- `services/api/tests/test_creation_search.py`: an item whose words changed is embedded again only from a source that
  says its listing gives the saved words; "banana" then finds it. `tests/integration/test_creation_index_pg.py` on
  Postgres (the new `texts` query).
- `packages/ui/src/image/made-again.test.ts`: the note for a cloud model and another local model, none otherwise.
- **Not checked:** the fill on the owner's own data (it runs at the next start of the app).
