"""What made a speech, song or dub (ADR-0111): kept with the item, searched, the price shown by
who is asking, and older voice files gaining the column."""

import dataclasses
import sqlite3

import pytest
from test_voice_graph import Rig
from voice_rig import FakeEngine
from wasifyai_platform_sdk import RunContext, reset_context, set_context
from wasifyai_platform_sdk.made_with import MadeWith
from wasifyai_voice.made import Tally, made_of
from wasifyai_voice.runtime import store_for
from wasifyai_voice.store import VoiceStore

pytestmark = pytest.mark.usefixtures("use_backends")

CLOUD = MadeWith(
    model="eleven-v3", title="Eleven v3", where="cloud", provider="fal", provider_title="fal.ai",
    cost=0.03, cost_from="list", seconds=2.0,
)  # fmt: skip


def as_who(role: str):
    return set_context(RunContext("t1", "wasifyai-voice", "u1", run_id="r1", role=role))


class CloudEngine(FakeEngine):
    async def speak(self, model, text, voice, options, *, beside=False):
        res = await super().speak(model, text, voice, options, beside=beside)
        return dataclasses.replace(res, made_with=CLOUD)


async def test_a_speech_on_this_computer_names_its_model_and_time(tmp_path):
    token = as_who("user")
    try:
        rig = Rig(tmp_path)
        final, _ = await rig.run(text="Hello there.")
    finally:
        reset_context(token)
    saved = store_for(rig.state).get_speech("t1", "u1", final["speech_id"])
    made = saved["made_with"]
    assert (made["model"], made["title"], made["where"]) == ("kokoro-82m", "Kokoro 82M", "local")
    assert made["seconds"] == pytest.approx(0.9) and made.get("cost") is None
    assert final["made_with"]["title"] == "Kokoro 82M"


@pytest.mark.parametrize(("role", "sees"), [("user", False), ("admin", True)])
async def test_a_cloud_speech_keeps_its_price_and_shows_it_to_an_admin_only(tmp_path, role, sees):
    token = as_who(role)
    try:
        rig = Rig(tmp_path, engine=CloudEngine())
        final, _ = await rig.run(text="Hello there.")
    finally:
        reset_context(token)
    saved = store_for(rig.state).get_speech("t1", "u1", final["speech_id"])
    assert saved["made_with"]["cost"] == 0.03 and saved["made_with"]["provider"] == "fal"
    assert final["made_with"]["title"] == "Eleven v3"
    assert ("cost" in final["made_with"]) is sees
    assert rig.indexed[-1][2] == "Hello there. Eleven v3"


async def test_a_song_keeps_its_model(tmp_path):
    token = as_who("user")
    try:
        rig = Rig(tmp_path)
        final, _ = await rig.run(task="music", text="Pop, summer", lyrics="la la la", duration=45)
    finally:
        reset_context(token)
    saved = store_for(rig.state).get_track("t1", "u1", final["track_id"])
    assert saved["made_with"]["model"] == "ace-step-1.5-turbo"
    assert saved["made_with"]["where"] == "local"


def test_a_dub_adds_up_the_price_of_its_lines():
    model = FakeEngine().resolve("speak", None)
    tally = Tally()
    for cost in (0.01, 0.02, 0.03):
        tally.add(type("R", (), {"made_with": CLOUD.model_copy(update={"cost": cost})})())
    made = tally.record(model, 12.34)
    assert made.cost == pytest.approx(0.06) and made.cost_from == "list"
    assert made.model == "eleven-v3" and made.seconds == 12.3
    local = Tally().record(model, 5.0)  # every line on this computer
    assert (local.where, local.model, local.cost) == ("local", model.id, None)


def test_a_run_whose_cloud_engine_named_nothing_says_cloud_without_a_price():
    model = dataclasses.replace(FakeEngine().resolve("speak", None), engine="remote")
    made = made_of(type("R", (), {"elapsed_s": 3.0})(), model)
    assert (made.where, made.cost, made.provider) == ("cloud", None, "")


def test_a_version_six_file_gains_the_record(tmp_path):
    root = tmp_path / "voice"
    s = VoiceStore.in_folder(root)
    with sqlite3.connect(s.root / "voice.db") as db:
        for t in ("speeches", "transcripts", "tracks", "clips"):
            db.execute(f"ALTER TABLE {t} DROP COLUMN made_with")
        db.execute("UPDATE meta SET value = '6' WHERE key = 'schema'")
    s = VoiceStore.in_folder(root)
    old = s.add_speech(
        "t", "u", text="hi", model_id="m", voice=None, options={}, seconds=1, sample_rate=1,
        audio_key="k", load_s=0, elapsed_s=0,
    )  # fmt: skip
    assert old["made_with"] is None
    new = s.add_speech(
        "t", "u", text="hi", model_id="m", voice=None, options={}, seconds=1, sample_rate=1,
        audio_key="k", load_s=0, elapsed_s=0, made_with=CLOUD,
    )  # fmt: skip
    assert new["made_with"]["title"] == "Eleven v3"
    with sqlite3.connect(s.root / "voice.db") as db:
        assert db.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()[0] == "7"
