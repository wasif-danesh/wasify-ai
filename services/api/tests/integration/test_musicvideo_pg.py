"""Music Video's projects on real Postgres (ADR-0112, MU7): the same store as the desktop's, the
same SQL, and the projects found by My creations search through the `musicvideo` schema."""

from uuid import uuid4

import pytest
from wasifyai_musicvideo import document as d
from wasifyai_musicvideo.index import MusicVideoIndexSource
from wasifyai_musicvideo.store import MusicVideoStore, NotFound


def _doc(style: str = "warm film") -> dict:
    doc = d.empty()
    doc["song"] = {"track_id": "t", "title": "Morning Drive", "seconds": 30.0}
    doc["style"] = style
    return doc


@pytest.fixture
def store(engine):
    from wasifyai_api.config import get_settings

    s = MusicVideoStore.on_postgres(
        get_settings().database_url, schema="musicvideo_t_" + uuid4().hex[:8]
    )
    yield s
    s.drop_schema()
    s.close()


async def test_projects_edits_takes_and_runs_work_per_person_on_postgres(store):
    a = store.add("t1", "u1", "One", _doc())
    store.add("t1", "u2", "Two", _doc())
    assert [p["title"] for p in store.list_projects("t1", "u1")] == ["One"]
    with pytest.raises(NotFound):
        store.get("t1", "u2", a["id"])
    store.set_facts(a["id"], {"seconds": 30.0, "beats": [0.5, 1.0], "lines": [{"text": "la"}]})
    assert store.save_doc(a["id"], _doc("cold blue"), "Changed the style") == 2
    assert store.step(a["id"], -1) and store.get("t1", "u1", a["id"])["doc"]["style"] == "warm film"
    assert store.step(a["id"], 1) and store.get("t1", "u1", a["id"])["doc"]["style"] == "cold blue"
    take = store.add_take(
        a["id"], "s1", "clip", "v1", "draft", 7, "x", "she sings", 48.0, choose=True
    )
    assert store.chosen_of(a["id"]) == {("s1", "clip"): take}
    assert store.take(a["id"], take)["seed"] == 7
    store.begin_run(a["id"], "scenes", "Making scene 1", 2)
    assert store.run_of(a["id"])["status"] == "running"
    store.end_run(a["id"], "done", None)
    store.add_export(a["id"], "v9", "m", "One")
    assert [e["video_id"] for e in store.exports_of(a["id"])] == ["v9"]
    assert store.delete("t1", "u1", a["id"])


async def test_a_run_a_gone_replica_left_going_is_interrupted_by_the_sweep(store):
    a = store.add("t1", "u1", "One", _doc())
    store.begin_run(a["id"], "scenes", "Making scenes", 4)
    assert store.fail_stale("0000-01-01") == 0  # newer than the cut: still working
    assert store.fail_stale("9999-01-01") == 1
    assert store.run_of(a["id"])["status"] == "interrupted"


async def test_projects_are_found_by_search_from_the_musicvideo_schema(engine):
    from wasifyai_api.config import get_settings

    store = MusicVideoStore.on_postgres(get_settings().database_url)  # the schema the web uses
    tenant = "it-" + uuid4().hex[:8]
    try:
        a = store.add(tenant, "u1", "Sunset on the coast road", _doc("golden hour film"))
        source = MusicVideoIndexSource(engine)
        found = [i for i in await source.page(None, 1000) if i.tenant_id == tenant]
        assert len(found) == 1 and "golden" in found[0].text.lower()
        assert await source.present([a["id"], "gone"]) == {a["id"]}
    finally:
        for p in store.list_projects(tenant, "u1"):
            store.delete(tenant, "u1", p["id"])
        store.close()
