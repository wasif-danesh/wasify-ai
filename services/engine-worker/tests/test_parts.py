"""`WORKER_PARTS` (ADR-0113): the web's CPU worker runs only Motion graphics and song beats. It
lists no speech model, takes no speech job and offers no model fetch: no model serves on the web."""

from types import SimpleNamespace
from typing import Any

import pytest
from wasifyai_engine_worker.admin import AdminComponent
from wasifyai_engine_worker.handlers import Failed
from wasifyai_engine_worker.settings import PARTS, WorkerSettings
from wasifyai_engine_worker.worker import NoSpeech, Worker
from wasifyai_platform_sdk import EngineJob, admin_wire, analysis_wire, builder_wire, speech_wire


def settings() -> WorkerSettings:
    return WorkerSettings(_env_file=None)  # pyright: ignore[reportCallIssue]


def test_no_parts_is_every_part_and_a_list_is_that_list(monkeypatch):
    monkeypatch.delenv("WORKER_PARTS", raising=False)
    assert settings().parts == PARTS
    monkeypatch.setenv("WORKER_PARTS", "builder, analysis")
    assert settings().parts == {"builder", "analysis"}


def test_a_part_no_worker_runs_is_refused(monkeypatch):
    monkeypatch.setenv("WORKER_PARTS", "builder,speach")
    with pytest.raises(ValueError, match="speach"):
        _ = settings().parts


class Analysis:
    supported = True

    def ready(self) -> bool:
        return False

    def problem(self) -> None:
        return None

    def state(self) -> dict[str, Any]:
        return {}

    def plan(self) -> dict[str, Any]:
        return {"bytes": 10}


class Builder:
    def ready(self) -> bool:
        return False

    def problem(self) -> str:
        return "Motion graphics is not set up yet. Set it up first."

    def state(self) -> dict[str, Any]:
        return {"plan": {"supported": True, "bytes": 346}}


def worker() -> Worker:
    engines = {
        "speech": NoSpeech(),
        "analysis": Analysis(),
        "builder": Builder(),
        "admin": AdminComponent(NoSpeech()),
    }
    return Worker(SimpleNamespace(), engines, storage=None, name="cpu-1")  # type: ignore[arg-type]


def test_without_speech_it_lists_no_model_and_offers_only_setting_up():
    info = worker().info()
    assert info.models == []
    assert not set(speech_wire.KINDS) & set(info.kinds)
    assert admin_wire.FETCH_MODEL not in info.kinds
    assert admin_wire.FETCH_ENGINE in info.kinds and analysis_wire.ANALYSE in info.kinds
    # an admin sets Motion graphics up from Admin › Workers, its size shown first (ADR-0113)
    assert info.components[builder_wire.COMPONENT]["setup"] == {"supported": True, "bytes": 346}


async def test_a_speech_job_is_answered_in_words_not_run():
    job = EngineJob(
        id="j1", kind=speech_wire.KINDS[0], tenant_id="t", product_id="p", user_id="u",
        prefix="t/p/u/engine/j1", params={},
    )  # fmt: skip
    outcome = await worker()._run(job)  # noqa: SLF001
    assert not outcome.ok and outcome.error is not None
    assert outcome.error.message == "This worker does not run speech."


async def test_fetching_a_model_is_refused_in_words():
    async def report(_f: float, _l: str) -> None: ...

    with pytest.raises(Failed, match="no speech models"):
        await AdminComponent(NoSpeech()).fetch_model("dots-tts-edit", report)
