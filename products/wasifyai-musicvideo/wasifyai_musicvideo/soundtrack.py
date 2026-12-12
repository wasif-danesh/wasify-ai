# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""The finished video's sound (ADR-0112 Finish, stage MU4): the song over the chosen part, and where a scene has a sound
of its own (another song, a speech, silence) that sound at the scene's time with the song turned down beneath it to
the scene's `under` (0 silent, 1 as it is). The model's own audio is never used: what it gives back is the song
passed through its audio encoder, close but not the same (docs/spikes/musicvideo-mu0.md), so the original is laid
under the pictures. A pure function of the windows: the ffmpeg call."""

from pathlib import Path
from typing import Any

RATE = 48000


def soundtrack_command(
    ffmpeg: str, song: Path, start: float, end: float, windows: list[dict[str, Any]], out: Path
) -> list[str]:
    """`windows`: {start, end (seconds from the video's start), path (a sound file, or None for silence), from (where in
    that sound), under (how loud the song stays)}. The result is exactly `end - start` seconds of 16-bit stereo WAV."""
    length = max(0.0, end - start)
    inputs = ["-ss", f"{start:.4f}", "-t", f"{length:.4f}", "-i", str(song)]
    duck = "".join(
        f",volume=enable='between(t,{w['start']:.4f},{w['end']:.4f})':volume={float(w['under']):.3f}"
        for w in windows
    )
    graph = [
        f"[0:a]aresample={RATE},aformat=channel_layouts=stereo,apad{duck},atrim=0:{length:.4f}[song]"
    ]
    labels = ["[song]"]
    n = 1
    for w in windows:
        if not w.get("path"):
            continue  # silence: only the song beneath it
        span = max(0.0, w["end"] - w["start"])
        inputs += [
            "-ss",
            f"{float(w.get('from') or 0):.4f}",
            "-t",
            f"{span:.4f}",
            "-i",
            str(w["path"]),
        ]
        delay = round(w["start"] * 1000)
        graph.append(
            f"[{n}:a]aresample={RATE},aformat=channel_layouts=stereo,afade=t=out:st={max(0.0, span - 0.05):.4f}:d=0.05,"
            f"adelay={delay}:all=1[s{n}]"
        )
        labels.append(f"[s{n}]")
        n += 1
    if len(labels) > 1:
        graph.append(
            f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0,atrim=0:{length:.4f}[mix]"
        )
        last = "[mix]"
    else:
        last = "[song]"
    return [
        ffmpeg, "-nostdin", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(graph), "-map", last,
        "-ac", "2", "-ar", str(RATE), "-c:a", "pcm_s16le", str(out),
    ]  # fmt: skip
