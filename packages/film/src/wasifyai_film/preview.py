# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""The preview (ADR-0090 decision 8, shared by ADR-0112): stills with a camera move, cut on the planned times over the
song, joined by ffmpeg as a quick draft; and the one way both products run ffmpeg."""

import asyncio
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from wasifyai_film.cut import render_command

PREVIEW_SIZES = {"landscape": (1280, 720), "portrait": (720, 1280), "square": (960, 960)}


def preview_mark(shots: list[dict[str, Any]], chosen: dict[str, str]) -> str:
    """Changes when the shots' times, cameras or chosen takes do, so an old preview can say so."""
    body = [[s["id"], s["start"], s["end"], s["camera"], chosen.get(s["id"])] for s in shots]
    return hashlib.sha256(json.dumps(body).encode()).hexdigest()[:16]


def free_bytes(folder: Any) -> int:
    return shutil.disk_usage(folder).free


def preview_command(
    ffmpeg: str,
    shots: list[dict[str, Any]],
    files: dict[str, tuple[str, Path]],
    song: Path,
    shape: str,
    out: Path,
) -> list[str]:
    """The ffmpeg call: each shot for its planned time, the same join as the Cut step's, as a quick draft."""
    pieces = [
        {"start": s["start"], "end": s["end"], "camera": s["camera"], "fade": False,
         "kind": files[s["id"]][0] if s["id"] in files else None,
         "path": files[s["id"]][1] if s["id"] in files else None}
        for s in shots
    ]  # fmt: skip
    return render_command(
        ffmpeg, pieces, song, shots[-1]["end"], None, PREVIEW_SIZES[shape], out, draft=True
    )


async def run_ffmpeg(
    command: list[str], timeout_s: float, cwd: Path | None = None
) -> tuple[int, str]:
    """Run an ffmpeg call to the end; its exit code and the last of what it wrote. Stopped, it is killed first."""
    process = await asyncio.create_subprocess_exec(
        *command, cwd=cwd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE
    )
    try:
        _, err = await asyncio.wait_for(process.communicate(), timeout_s)
    except BaseException:
        process.kill()
        await process.wait()
        raise
    return process.returncode or 0, err.decode(errors="replace")[-800:]
