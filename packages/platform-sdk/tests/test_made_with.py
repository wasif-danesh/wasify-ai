"""The "made with" record (ADR-0111, MW0): its stored form, an old item without one, and the
graph's additions."""

from wasifyai_platform_sdk import JobResult, MadeWith
from wasifyai_platform_sdk.made_with import cloud, local
from wasifyai_platform_sdk.offers import Priced, offer


def test_a_cloud_record_keeps_the_offer_its_price_and_where_the_price_came_from():
    used = Priced(None, offer("fal", "alibaba/wan-3.0/text-to-video", 0.10, "second"), 0.504167)
    made = cloud(used, "wan-3.0", "Wan 3.0", 191.04)
    assert made.to_json() == {
        "model": "wan-3.0", "title": "Wan 3.0", "where": "cloud", "provider": "fal",
        "provider_title": "fal.ai", "cost": 0.504167, "cost_from": "list", "seconds": 191.0,
    }  # fmt: skip


def test_a_local_record_stores_only_what_is_known():
    assert local(47.26).to_json() == {"where": "local", "seconds": 47.3}
    made = local(47.26).with_model("flux2-klein-4b", "FLUX.2 klein 4B")
    assert MadeWith.from_json(made.to_json()) == made


def test_the_model_the_worker_named_is_not_replaced_by_the_graph():
    made = cloud(None, "nano-banana-pro", "Nano Banana Pro", provider="runware")
    assert made.with_model("flux2-klein-4b", "FLUX.2 klein 4B").model == "nano-banana-pro"


def test_a_helper_is_the_other_model_the_job_used():
    made = local(10).with_helper("words", "claude-sonnet-5-5", "Claude Sonnet 5.5")
    assert [h.title for h in made.helpers] == ["Claude Sonnet 5.5"]
    assert made.with_helper("words", None) == made


def test_an_item_made_before_the_record_reads_as_none():
    assert MadeWith.from_json(None) is None and MadeWith.from_json({}) is None
    assert MadeWith.from_json({"where": "somewhere"}) is None  # a record the app cannot read


def test_a_job_result_from_an_older_worker_still_parses():
    old = {"job_id": "j1", "status": "completed", "outputs": {}, "gpu_seconds": 1.0}
    assert JobResult.model_validate(old).made_with is None
    new = JobResult(job_id="j1", status="completed", made_with=local(2.0))
    assert JobResult.model_validate_json(new.model_dump_json()).made_with == local(2.0)
