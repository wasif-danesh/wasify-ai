# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""The sound of a song-driven scene (ADR-0112): a slice of a song or speech, or silence, as the WAV the
`audio` mode's workflows load. The model hears exactly the scene's frames, so the slice is cut to them."""

import asyncio
import logging
import tempfile
from pathlib import Path

from wasifyai_video.videos import ffmpeg_path

log = logging.getLogger(__name__)
RATE = 48000  # what LTX-2.5's audio VAE takes; ffmpeg converts whatever the source is
TIMEOUT_S = 120


class SoundError(Exception):
    """ffmpeg could not cut the sound. The details go to the log."""


async def slice_wav(data: bytes | None, start: float, seconds: float) -> bytes:
    """`seconds` of `data` from `start`, as 16-bit stereo WAV; silence when `data` is None. A slice past the
    end of the sound is padded with silence, so it is always exactly as long as the scene."""
    with tempfile.TemporaryDirectory(prefix="wasifyai-sound-") as tmp:
        out = Path(tmp) / "slice.wav"
        if data is None:
            source = ["-f", "lavfi", "-i", f"anullsrc=r={RATE}:cl=stereo"]
        else:
            src = Path(tmp) / "source"
            await asyncio.to_thread(src.write_bytes, data)
            source = ["-ss", f"{max(0.0, start):.4f}", "-i", str(src)]
        command = [
            ffmpeg_path(), "-nostdin", "-v", "error", "-y", *source,
            "-af", "apad", "-t", f"{seconds:.4f}", "-ac", "2", "-ar", str(RATE), "-c:a", "pcm_s16le", str(out),
        ]  # fmt: skip
        proc = await asyncio.create_subprocess_exec(
            *command, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE
        )
        try:
            _, err = await asyncio.wait_for(proc.communicate(), TIMEOUT_S)
        except BaseException:
            proc.kill()
            await proc.wait()
            raise
        if proc.returncode != 0 or not out.exists():
            log.warning("the sound could not be cut: %s", err.decode(errors="replace")[-400:])
            raise SoundError("the sound could not be cut")
        return await asyncio.to_thread(out.read_bytes)
