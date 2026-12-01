"""What made a picture (ADR-0111, stage MW1): the graph keeps the job's record, names the model it
chose on this computer, and shows the price only to an admin; the stores keep it on both
databases."""

from dataclasses import replace
from typing import Any
from uuid import uuid4

import pytest
from image_rig import CTX, make_rig, png
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from wasifyai_image.graphs.image import build_image_graph
from wasifyai_image.images import ImageRecord, InMemoryImageStore, SqliteImageStore
from wasifyai_platform_sdk import (
    JobOutput,
    JobResult,
    MadeWith,
    object_key,
    reset_context,
    set_context,
)
from wasifyai_platform_sdk.made_with import local, shown_to
from wasifyai_platform_sdk.sqlite import create_sqlite_engine

CONFIG: Any = {"configurable": {"thread_id": "th-1"}}
MODELS = [
    {"id": "flux2-klein-4b", "capabilities": {"image.generate": {"provider": "fake"}}},
    {"id": "z-image-turbo", "capabilities": {"image.generate": {"provider": "fake"}}},
]
CLOUD = MadeWith(
    model="nano-banana-pro", title="Nano Banana Pro", where="cloud", provider="runware",
    provider_title="Runware", cost=0.138, cost_from="charged", seconds=21.0,
)  # fmt: skip


def image_record(made_with: dict | None = None) -> ImageRecord:
    iid = str(uuid4())
    return ImageRecord(
        id=iid, tenant_id="t1", product_id="wasifyai-image", user_id="u1", thread_id=None,
        run_id=None, mode="text", prompt="a fox", width=64, height=64,
        image_key=f"{iid}/image.png", thumb_key=f"{iid}/thumb.jpg", made_with=made_with,
    )  # fmt: skip


def rig_with_titles(tmp_path):
    d = tmp_path / "wasifyai-image"
    d.mkdir(parents=True, exist_ok=True)
    (d / "models.yaml").write_text(
        "models:\n"
        "  - id: flux2-klein-4b\n    title: FLUX.2 klein 4B\n"
        "  - id: z-image-turbo\n    title: Z-Image Turbo\n"
    )
    return make_rig(tmp_path, models=MODELS)


async def make_one(rig, request: dict, made_with: MadeWith | None):
    images = InMemoryImageStore()
    graph = build_image_graph(rig.caps, InMemorySaver(), images, rig.uploads)
    start: Any = {"mode": "text", "prompt": "a red fox", **request}
    await graph.ainvoke(start, CONFIG)
    job = rig.sink.submitted[-1]
    rel = f"jobs/{job.job_id}/image.png"
    await rig.raw.put(object_key("t1", "wasifyai-image", "u1", rel), png((64, 64)))
    result = JobResult(
        job_id=job.job_id, status="completed", made_with=made_with,
        outputs={"image": JobOutput(key=rel, content_type="image/png", size=4)},
    )  # fmt: skip
    final = await graph.ainvoke(Command(resume=result.model_dump()), CONFIG)
    (image,) = images.images
    return image, final


async def test_a_picture_made_here_names_the_first_model_and_its_title(tmp_path, ctx):
    image, final = await make_one(rig_with_titles(tmp_path), {}, local(47.24))
    assert image.made_with == {
        "model": "flux2-klein-4b", "title": "FLUX.2 klein 4B", "where": "local", "seconds": 47.2,
    }  # fmt: skip
    assert final["made_with"] == image.made_with


async def test_a_picture_made_here_names_the_model_the_person_chose(tmp_path, ctx):
    image, _ = await make_one(rig_with_titles(tmp_path), {"model": "z-image-turbo"}, local(9.0))
    assert (image.made_with or {})["title"] == "Z-Image Turbo"


async def test_a_cloud_picture_keeps_the_workers_model_and_price(tmp_path, ctx):
    image, final = await make_one(rig_with_titles(tmp_path), {}, CLOUD)
    assert image.made_with == CLOUD.to_json()  # the worker's model is not replaced by the first
    # the person on the web is not an admin: the result has no price
    assert "cost" not in final["made_with"] and final["made_with"]["provider"] == "runware"


async def test_an_admin_sees_the_price_in_the_result(tmp_path):
    token = set_context(replace(CTX, role="admin"))
    try:
        _, final = await make_one(rig_with_titles(tmp_path), {}, CLOUD)
    finally:
        reset_context(token)
    assert final["made_with"]["cost"] == 0.138 and final["made_with"]["cost_from"] == "charged"


async def test_a_worker_that_sends_no_record_leaves_none(tmp_path, ctx):
    image, final = await make_one(rig_with_titles(tmp_path), {}, None)
    assert image.made_with is None and final["made_with"] is None


def test_the_price_is_for_admins_only():
    record = CLOUD.to_json()
    assert shown_to(record, admin=True) == record
    assert shown_to(record, admin=False) == {
        k: v for k, v in record.items() if k not in ("cost", "cost_from")
    }
    assert shown_to(None, admin=False) is None


@pytest.mark.parametrize("sqlite", [False, True])
async def test_the_stores_keep_the_record(tmp_path, sqlite):
    engine = create_sqlite_engine(tmp_path / "wasifyai.db") if sqlite else None
    store = SqliteImageStore(engine) if engine else InMemoryImageStore()
    try:
        made, old = image_record(made_with=CLOUD.to_json()), image_record()
        await store.add(made)
        await store.add(old)
        assert (await store.get("t1", "u1", made.id)).made_with == CLOUD.to_json()  # type: ignore[union-attr]
        assert (await store.get("t1", "u1", old.id)).made_with is None  # type: ignore[union-attr]
    finally:
        if engine is not None:
            await engine.dispose()


async def test_a_file_from_before_gets_the_column(tmp_path):
    """A file brought up to migration 1 by the previous version gains `made_with`, keeping its
    rows."""
    engine = create_sqlite_engine(tmp_path / "wasifyai.db")
    try:
        from wasifyai_image.images import SQLITE_MIGRATIONS
        from wasifyai_platform_sdk.sqlite import migrate

        await migrate(engine, "images", SQLITE_MIGRATIONS[:1])
        before = image_record()
        async with engine.begin() as conn:
            await conn.exec_driver_sql(
                "INSERT INTO images (id, tenant_id, product_id, user_id, mode, prompt, width, "
                "height, image_key, thumb_key, created_at) VALUES (?, 't1', 'wasifyai-image', "
                "'u1', 'text', 'old', 64, 64, 'k', 't', '2026-10-01T12:00:00.000000+00:00')",
                (before.id,),
            )
        fresh = create_sqlite_engine(tmp_path / "wasifyai.db")  # a new start of the app
        try:
            store = SqliteImageStore(fresh)
            assert (await store.get("t1", "u1", before.id)).made_with is None  # type: ignore[union-attr]
            made = image_record(made_with=CLOUD.to_json())
            await store.add(made)
            assert (await store.get("t1", "u1", made.id)).made_with == CLOUD.to_json()  # type: ignore[union-attr]
        finally:
            await fresh.dispose()
    finally:
        await engine.dispose()
