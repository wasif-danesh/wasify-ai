"""Song analysis on each platform (ADR-0090; Linux for the web's engine worker, ADR-0113): where it
is offered, the lock each computer installs from, and the CPU build of PyTorch on Linux."""

from pathlib import Path

import pytest
from wasifyai_api import music_analysis_setup as ma

LOCKS = Path(__file__).resolve().parents[3] / "products" / "wasifyai-voice" / "analysis"


@pytest.mark.parametrize(
    ("plat", "arm", "offered", "args"),
    [
        ("darwin", True, True, []),
        ("darwin", False, False, []),
        ("linux", False, True, ["--torch-backend", "cpu"]),
        ("linux", True, True, ["--torch-backend", "cpu"]),
        ("win32", False, False, []),
    ],
)
def test_it_is_offered_on_apple_silicon_and_linux_and_linux_installs_the_cpu_build(
    tmp_path, monkeypatch, plat, arm, offered, args
):
    monkeypatch.setattr(ma.sys, "platform", plat)
    monkeypatch.setattr(ma, "apple_silicon", lambda: arm and plat == "darwin")
    setup = ma.MusicAnalysis(tmp_path)
    assert setup.supported is offered
    assert setup.install_args() == args
    if not offered:
        assert "Apple silicon and on Linux" in (setup.problem() or "")
        assert setup.plan()["bytes"] == 0


def test_every_offered_platform_has_its_lock_and_the_linux_locks_carry_no_cuda():
    for target in ("aarch64-apple-darwin", "x86_64-unknown-linux-gnu", "aarch64-unknown-linux-gnu"):
        lock = (LOCKS / f"requirements-{target}.lock").read_text()
        assert "beat-this==" in lock and "--hash=sha256:" in lock, target
        if "linux" in target:
            torch = [line for line in lock.splitlines() if line.startswith("torch==")]
            assert len(torch) == 1 and "+cpu" in torch[0], target
            assert "nvidia-" not in lock and "triton" not in lock, target


def test_this_computer_installs_from_its_own_lock():
    assert ma.LOCK_NAME == f"requirements-{ma.uv_target()}.lock"


def test_its_set_up_says_song_analysis_not_the_trainer(tmp_path):
    setup = ma.MusicAnalysis(tmp_path)
    assert setup.done_text == "Song analysis is ready."
    assert "song analysis" in setup.failed_text
