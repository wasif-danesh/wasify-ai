# Made with, stage MW2: voice and lip sync (2026-12-01)

[ADR-0111](../decisions/0111-made-with-on-every-creation.md), [plan](../made-with-plan.md). Every speech, transcript,
song, sound, edit, part, dub, audiobook chapter and talking video keeps what made it.

## What was built

- **The record on the result.** `SpeechResult`, `MusicResult`, `SeparateResult`, `LipSyncResult` and
  `TranscriptResult` (`voice_models.py`) gain `made_with`. A cloud run on the person's key fills it in one place,
  `KeyedSpeechEngine._made` (`own_keys_engines.py`): the catalogue's model and name, the provider of the offer
  `on_cheapest` chose and its list price. A runtime on this computer leaves it empty and the product names it.
- **The product.** `wasifyai_voice/made.py`: `made_of(result, model)` keeps a cloud record, or names the voice model
  and its time (a hosted run that named nothing is "cloud" with no provider or price); `Tally` adds up the price of a
  dub's lines and an audiobook's pieces (each chapter its own, the whole book all), through `add_up` in the SDK;
  `index_words` adds the model's name to the words search keeps.
- **Store.** Voice store version 7: a `made_with` column on `speeches`, `transcripts`, `tracks` and `clips`
  (SQLite: added when missing; Postgres: `ADD COLUMN IF NOT EXISTS` in the `voice` schema). `add_speech`,
  `add_transcript`, `add_track`, `add_clip` and `Kit.keep` take it.
- **Helpers.** A talking video made from words names the speech model ("voice by"); a dub names the text model that
  translated it ("words by"), through `TextCapabilities.named` (MW3). Lyrics are not claimed: they are written in their
  own step and the person may change them.
- **Routes.** `priced` in `routes.py` sends the price on the desktop and to admins on the web; transcripts go through
  it too. The run's result sends the record to an admin with the price, to others without.
- **Window.** `made_with` on `Speech`, `Track`, `Transcript`, `Clip` and the four card types; the converters keep it;
  `CreationDetail` shows the rows for songs, speeches, transcripts and talking videos.
- **Search.** The voice source lists each item's words with its model's name, as saving does.

## Checked

- `products/wasifyai-voice/tests/test_voice_made_with.py`: a local speech names its model and time; a cloud speech keeps
  its price and shows it to an admin only; a song keeps its model; a dub adds up its lines; a cloud run with no record;
  a version 6 file gains the column. `test_own_keys_voice.py`: every speaking model on every provider leaves a record
  with its provider and price. The voice product's tests on SQLite and on a real Postgres (pgvector 16, throwaway).
- `packages/client/src/voice-cards.test.ts`: the converters keep the record.
- **Not checked:** a speech or song made in the real window (no walk this stage).
