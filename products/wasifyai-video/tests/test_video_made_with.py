"""What made a clip (ADR-0111, stage MW1): kept when the clip is done, with the model chosen on this
computer named, on both stores; an old file gains the column."""

from typing import Any
from uuid import uuid4

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from video_rig import make_rig, mp4
from wasifyai_platform_sdk import JobOutput, JobResult, MadeWith, object_key
from wasifyai_platform_sdk.made_with import local
from wasifyai_platform_sdk.sqlite import create_sqlite_engine, migrate
from wasifyai_video.graphs.video import build_video_graph
from wasifyai_video.videos import (
    SQLITE_MIGRATIONS,
    InMemoryVideoStore,
    SqliteVideoStore,
    VideoRecord,
)

CONFIG: Any = {"configurable": {"thread_id": "th-1"}}
MODELS = [
    {"id": "ltx-video-2b", "settings": {"frames_per_second": 24},
     "capabilities": {"video.generate": {"provider": "fake"}}},
]  # fmt: skip
CLOUD = MadeWith(
    model="kling-3.0", title="Kling 3.0", where="cloud", provider="wavespeed",
    provider_title="WaveSpeed", cost=0.4235, cost_from="list", seconds=91.0,
)  # fmt: skip


async def make_one(tmp_path, made_with: MadeWith | None):
    d = tmp_path / "wasifyai-video"
    d.mkdir(parents=True, exist_ok=True)
    (d / "models.yaml").write_text("models:\n  - id: ltx-video-2b\n    title: LTX-Video 2B\n")
    rig = make_rig(tmp_path, models=MODELS)
    videos = InMemoryVideoStore()
    graph = build_video_graph(rig.caps, InMemorySaver(), videos, rig.uploads)
    await graph.ainvoke({"mode": "text", "prompt": "a fox", "seconds": 5}, CONFIG)
    job = rig.sink.submitted[-1]
    rel = f"jobs/{job.job_id}/video.mp4"
    await rig.raw.put(object_key("t1", "wasifyai-video", "u1", rel), mp4())
    result = JobResult(
        job_id=job.job_id, status="completed", made_with=made_with,
        outputs={"video": JobOutput(key=rel, content_type="video/mp4", size=4)},
    )  # fmt: skip
    final = await graph.ainvoke(Command(resume=result.model_dump()), CONFIG)
    (clip,) = videos.videos
    return clip, final


async def test_a_clip_made_here_names_its_model(tmp_path, ctx):
    clip, final = await make_one(tmp_path, local(150.0))
    assert clip.status == "done"
    assert clip.made_with == {
        "model": "ltx-video-2b", "title": "LTX-Video 2B", "where": "local", "seconds": 150.0,
    }  # fmt: skip
    assert final["made_with"] == clip.made_with


async def test_a_cloud_clip_keeps_the_price_and_the_result_hides_it_from_a_person(tmp_path, ctx):
    clip, final = await make_one(tmp_path, CLOUD)
    assert clip.made_with == CLOUD.to_json()
    assert "cost" not in final["made_with"] and final["made_with"]["title"] == "Kling 3.0"


def clip_record() -> VideoRecord:
    return VideoRecord(
        id=str(uuid4()), tenant_id="t1", product_id="wasifyai-video", user_id="u1", thread_id=None,
        run_id=None, mode="text", status="working", prompt="a fox", seconds=2, frames=49, fps=24,
    )  # fmt: skip


@pytest.mark.parametrize("sqlite", [False, True])
async def test_the_stores_keep_the_record_when_the_clip_is_done(tmp_path, sqlite):
    engine = create_sqlite_engine(tmp_path / "wasifyai.db") if sqlite else None
    store = SqliteVideoStore(engine) if engine else InMemoryVideoStore()
    try:
        made, plain = clip_record(), clip_record()
        for v in (made, plain):
            await store.add(v)
        assert (await store.get("t1", "u1", made.id)).made_with is None  # type: ignore[union-attr]
        await store.finish("t1", made.id, 64, 48, "k.mp4", "p.jpg", made_with=CLOUD.to_json())
        await store.finish("t1", plain.id, 64, 48, "k2.mp4", "p2.jpg")
        assert (await store.get("t1", "u1", made.id)).made_with == CLOUD.to_json()  # type: ignore[union-attr]
        assert (await store.get("t1", "u1", plain.id)).made_with is None  # type: ignore[union-attr]
    finally:
        if engine is not None:
            await engine.dispose()


async def test_a_file_from_before_gets_the_column(tmp_path):
    engine = create_sqlite_engine(tmp_path / "wasifyai.db")
    try:
        await migrate(engine, "videos", SQLITE_MIGRATIONS[:1])
        old = clip_record()
        async with engine.begin() as conn:
            await conn.exec_driver_sql(
                "INSERT INTO videos (id, tenant_id, product_id, user_id, mode, status, prompt, "
                "seconds, frames, fps, created_at) VALUES (?, 't1', 'wasifyai-video', 'u1', "
                "'text', 'done', 'old', 2, 49, 24, '2026-10-01T12:00:00.000000+00:00')",
                (old.id,),
            )
        fresh = create_sqlite_engine(tmp_path / "wasifyai.db")  # a new start of the app
        try:
            store = SqliteVideoStore(fresh)
            assert (await store.get("t1", "u1", old.id)).made_with is None  # type: ignore[union-attr]
        finally:
            await fresh.dispose()
    finally:
        await engine.dispose()
