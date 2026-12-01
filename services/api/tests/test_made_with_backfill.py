"""Older items given a record once (ADR-0111, MW4): from a run's cloud cost, or a model of this
computer; nothing guessed; a second run finds nothing more."""

import json
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from wasifyai_api.made_with_backfill import fill_older
from wasifyai_meetings.store import MeetingStore
from wasifyai_voice.store import VoiceStore

PRODUCTS = Path(__file__).resolve().parents[3] / "products"


async def tables(tmp_path):
    db = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'wasifyai.db'}")
    async with db.begin() as c:
        for ddl in (
            "CREATE TABLE images(id TEXT, run_id TEXT, recipe TEXT, made_with TEXT)",
            "CREATE TABLE videos(id TEXT, run_id TEXT, made_with TEXT)",
            "CREATE TABLE usage_events(id INTEGER PRIMARY KEY, run_id TEXT, kind TEXT, "
            "quantity REAL, meta TEXT)",
        ):
            await c.execute(text(ddl))
        rows = [
            ("images", {"id": "cloud", "run_id": "r1", "recipe": "{}", "made_with": None}),
            ("images", {"id": "here", "run_id": "r2",
                        "recipe": json.dumps({"model": "flux2-klein-4b"}), "made_with": None}),
            ("images", {"id": "unknown", "run_id": None, "recipe": None, "made_with": None}),
            ("images", {"id": "kept", "run_id": "r1", "recipe": "{}", "made_with": '{"x": 1}'}),
            ("videos", {"id": "clip", "run_id": "r3", "made_with": None}),
        ]  # fmt: skip
        for table, row in rows:
            cols = ", ".join(row)
            await c.execute(
                text(f"INSERT INTO {table}({cols}) VALUES ({', '.join(':' + k for k in row)})"),
                row,
            )
        for run, model, provider, cost in (
            ("r1", "nano-banana-pro", "runware", 0.14),
            ("r3", "kling-3.0", "wavespeed", 0.42),
        ):
            meta = json.dumps({"provider": provider, "model": model, "endpoint": "e"})
            await c.execute(
                text("INSERT INTO usage_events(run_id, kind, quantity, meta) "
                     "VALUES (:r, 'cloud.cost', :q, :m)"),
                {"r": run, "q": cost, "m": meta},
            )  # fmt: skip
            await c.execute(  # another event of the same run is not a price
                text("INSERT INTO usage_events(run_id, kind, quantity, meta) "
                     "VALUES (:r, 'job.completed', 1, '{}')"),
                {"r": run},
            )  # fmt: skip
    return db


async def made(db, table):
    async with db.connect() as c:
        rows = (await c.execute(text(f"SELECT id, made_with FROM {table}"))).all()
    return {i: json.loads(m) if m else None for i, m in rows}


async def test_older_pictures_and_clips_get_what_is_known_and_nothing_else(tmp_path):
    db = await tables(tmp_path)
    state = SimpleNamespace(voice_store=None, meetings_store=None, desktop_dir=None)
    filled = await fill_older(db, PRODUCTS, state)
    assert filled["images"] == 2 and filled["videos"] == 1
    images = await made(db, "images")
    assert images["cloud"] == {
        "model": "nano-banana-pro", "title": "Nano Banana Pro", "where": "cloud",
        "provider": "runware", "provider_title": "Runware", "cost": 0.14,
    }  # fmt: skip
    assert images["here"] == {
        "model": "flux2-klein-4b",
        "title": "FLUX.2 klein 4B",
        "where": "local",
    }
    assert images["unknown"] is None and images["kept"] == {"x": 1}
    clip = (await made(db, "videos"))["clip"]
    assert clip is not None and clip["title"] == "Kling 3.0"
    again = await fill_older(db, PRODUCTS, state)
    assert again["images"] == 0 and again["videos"] == 0
    await db.dispose()


async def test_older_voice_items_and_meetings_of_this_computer_are_named(tmp_path):
    db = await tables(tmp_path)
    voice = VoiceStore.in_folder(tmp_path / "voice")
    here = voice.add_speech(
        "t", "u", text="hi", model_id="kokoro-82m", voice=None, options={}, seconds=1,
        sample_rate=1, audio_key="k", load_s=0, elapsed_s=0,
    )  # fmt: skip
    cloud = voice.add_speech(
        "t", "u", text="hi", model_id="key:voice", voice=None, options={}, seconds=1,
        sample_rate=1, audio_key="k", load_s=0, elapsed_s=0,
    )  # fmt: skip
    meetings = MeetingStore.in_folder(tmp_path / "meetings")
    row = meetings.add("t", "u", title="Stand-up", source_name="a.m4a")
    meetings.finish(
        row["id"], seconds=1, model_id="kokoro-82m", speakers=[], lines=[], text="x",
        timings={}, elapsed_s=1,
    )  # fmt: skip
    state = SimpleNamespace(voice_store=voice, meetings_store=meetings, desktop_dir=None)
    filled = await fill_older(db, PRODUCTS, state)
    assert filled["voice"] == 1 and filled["meetings"] == 1
    assert voice.get_speech("t", "u", here["id"])["made_with"] == {
        "model": "kokoro-82m",
        "title": "Kokoro 82M",
        "where": "local",
    }
    assert voice.get_speech("t", "u", cloud["id"])["made_with"] is None
    assert meetings.get("t", "u", row["id"])["made_with"]["title"] == "Kokoro 82M"
    await db.dispose()
