# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""Music Video (ADR-0112): the project and its edits, what a scene is asked for, the runs that make pictures and
scenes (kill and go on), Finish with the same seeds, and the preview and the finished video, which are real ffmpeg
joins with the real sound mix. Only the other products (pictures, scenes, the song's beats) are stand-ins."""

import asyncio
import io
import json
import math
import struct
import subprocess
import time
import wave
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import imageio_ffmpeg
import pytest
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient
from PIL import Image
from wasifyai_film.cut import frame_filter, render_command
from wasifyai_musicvideo import document as d
from wasifyai_musicvideo import scenes as sc
from wasifyai_musicvideo.actions import actions, library_kinds
from wasifyai_musicvideo.index import MusicVideoIndexSource
from wasifyai_musicvideo.routes import build_routes
from wasifyai_musicvideo.runtime import store_for
from wasifyai_musicvideo.soundtrack import soundtrack_command
from wasifyai_musicvideo.store import MusicVideoStore, NotFound
from wasifyai_platform_sdk import EngineServices, Identity, RouteDeps
from wasifyai_platform_sdk.offers import offer
from wasifyai_platform_sdk.storage import LocalFileStorage, ScopedStorage

BASE = "/products/wasifyai-musicvideo/musicvideo"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
OPEN: list[TestClient] = []


@pytest.fixture(autouse=True)
def close_clients() -> Iterator[None]:
    yield
    while OPEN:
        OPEN.pop().__exit__(None, None, None)


def tone(seconds: float, hz: float = 440.0, rate: int = 16000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(
            b"".join(
                struct.pack("<h", int(8000 * math.sin(2 * math.pi * hz * i / rate)))
                for i in range(int(rate * seconds))
            )
        )
    return out.getvalue()


def png(
    colour: tuple[int, int, int] = (90, 120, 200), size: tuple[int, int] = (1344, 768)
) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, "PNG")
    return out.getvalue()


@cache
def clip(seconds: float, fps: int = 24) -> bytes:
    """A small real clip, as the video product would give back."""
    done = subprocess.run(
        [FFMPEG, "-v", "error", "-f", "lavfi", "-i", f"testsrc=size=320x192:rate={fps}:duration={seconds}", "-pix_fmt", "yuv420p", "-f", "mp4", "-movflags", "frag_keyframe+empty_moov", "pipe:1"],
        capture_output=True, check=True,
    )  # fmt: skip
    return done.stdout


def probe(data: bytes, tmp: Path) -> dict[str, Any]:
    path = tmp / f"probe-{time.monotonic_ns()}.mp4"
    path.write_bytes(data)
    out = subprocess.run(
        [FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True, text=True
    ).stderr
    dur = (
        next(line for line in out.splitlines() if "Duration" in line)
        .split("Duration: ")[1]
        .split(",")[0]
    )
    h, m, s = dur.split(":")
    video = next(line for line in out.splitlines() if "Video:" in line)
    size = next(
        p.strip().split(" ")[0]
        for p in video.split(",")
        if "x" in p.strip().split(" ")[0] and p.strip()[0].isdigit()
    )
    fps = float(next(p for p in video.split(",") if " fps" in p).strip().split(" ")[0])
    return {
        "seconds": int(h) * 3600 + int(m) * 60 + float(s),
        "size": size,
        "fps": fps,
        "audio": "Audio:" in out,
    }


SONG_S = 12.0
FACTS = {
    "track_id": "song", "title": "Dawn", "seconds": SONG_S, "bpm": 120.0,
    "beats": [i * 0.5 for i in range(int(SONG_S * 2))], "downbeats": [i * 2.0 for i in range(int(SONG_S / 2))],
    "sections": [{"start": 0.0, "end": 6.0, "label": "verse"}, {"start": 6.0, "end": SONG_S, "label": "chorus"}],
    "lines": [{"start": 1.0, "end": 3.0, "text": "golden morning light"}], "lines_timed": True,
}  # fmt: skip


class Others:
    """The other products, through the action executor: the song's beats, pictures, scenes and keeping a video.
    `hold` keeps the scene calls waiting from the second one on, so a run can be caught half way."""

    def __init__(self, fail: set[str] | None = None, setup: str | None = None):
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.fail = fail or set()
        self.setup = setup
        self.hold: asyncio.Event | None = None
        self.kept: list[dict[str, Any]] = []
        self.registry = SimpleNamespace(get=lambda _: object())
        self.made: dict[str, float] = {}  # video id -> seconds

        async def read_image(_ctx: Any, _id: str) -> bytes:
            return png()

        async def read_song(_ctx: Any, item: str) -> bytes:
            return tone(SONG_S if item == "song" else 3.0, 440 if item == "song" else 880)

        async def read_video(_ctx: Any, item: str) -> bytes:
            return clip(self.made.get(item, 2.0))

        async def get_song(_ctx: Any, item: str) -> Any:
            if item not in ("song", "other"):
                return None
            return SimpleNamespace(
                title="Dawn" if item == "song" else "Other",
                detail={"seconds": SONG_S if item == "song" else 3.0},
            )

        self.library = {
            "image": SimpleNamespace(read=read_image),
            "track": SimpleNamespace(read=read_song, get=get_song),
            "speech": SimpleNamespace(read=read_song, get=get_song),
            "video": SimpleNamespace(read=read_video),
        }

    async def readiness(self, _action: Any) -> Any:
        if self.setup:
            return SimpleNamespace(state="needs_setup", step=self.setup, reason="")
        return SimpleNamespace(state="ready", step="", reason="")

    async def run_action(
        self,
        action: str,
        params: dict[str, Any],
        _origin: str,
        *,
        actor: Any,
        person_approved: bool = False,
    ) -> Any:
        assert person_approved
        self.calls.append((action, params))
        n = len(self.calls)
        if action in self.fail:
            return SimpleNamespace(
                status="error", output={}, text="The model stopped.", code="failed"
            )
        if action == "music.analyse":
            return SimpleNamespace(status="ok", output=FACTS, text="", code=None)
        if action in ("image.generate", "image.reference"):
            return SimpleNamespace(
                status="ok", output={"image_id": f"{n:032d}"}, text="", code=None
            )
        if action == "video.animate_audio":
            if self.hold is not None and sum(1 for c in self.calls if c[0] == action) >= 2:
                await self.hold.wait()
            vid = f"v{n:031d}"
            self.made[vid] = params["seconds"]
            return SimpleNamespace(
                status="ok",
                output={
                    "video_id": vid,
                    "seed": params.get("seed", 1000 + n),
                    "setting": params["setting"],
                },
                text="",
                code=None,
            )
        if action == "video.keep":
            self.kept.append(params)
            return SimpleNamespace(status="ok", output={"video_id": "k" * 32}, text="", code=None)
        raise AssertionError(action)


def setup(tmp_path: Path, others: Others) -> tuple[EngineServices, TestClient]:
    state = EngineServices()
    state.desktop_dir = tmp_path  # type: ignore[assignment]
    state.actions = others  # type: ignore[assignment]
    state.storage = ScopedStorage(LocalFileStorage(tmp_path / "files", "http://x", "secret"))  # type: ignore[assignment]
    state.indexed = []  # type: ignore[attr-defined]

    async def index(*a: Any) -> None:
        state.indexed.append(a)  # type: ignore[attr-defined]

    state.creation_index = SimpleNamespace(index=index, remove=index)
    state.music_analysis = SimpleNamespace(ready=lambda: True, problem=lambda: None)
    app = FastAPI()

    def who(x_user: str = Header("u1")) -> Identity:
        return Identity("t1", x_user)

    app.include_router(build_routes(RouteDeps(state, who)), prefix="/products/wasifyai-musicvideo")
    c = TestClient(app)
    c.__enter__()  # the runs are tasks, so the loop has to last from one request to the next
    OPEN.append(c)
    return state, c


def wait_run(c: TestClient, item: str, seconds: float = 60.0) -> dict[str, Any]:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        row = c.get(f"{BASE}/projects/{item}").json()
        if not row["live"]:
            return row
        time.sleep(0.02)
    raise AssertionError("the run did not finish")


def project(c: TestClient, **over: Any) -> dict[str, Any]:
    made = c.post(f"{BASE}/projects", json={"track_id": "song", **over})
    assert made.status_code == 201, made.text
    row = wait_run(c, made.json()["id"])
    assert row["run"]["status"] == "done", row["run"]
    laid = c.post(f"{BASE}/projects/{row['id']}/layout", json={})
    assert laid.status_code == 200, laid.text
    return laid.json()


# ---- the project and its edits -------------------------------------------------------------


def test_a_song_is_cut_into_scenes_on_its_downbeats_that_cover_it_with_no_gap(tmp_path: Path):
    _, c = setup(tmp_path, Others())
    row = project(c)
    scenes = row["doc"]["scenes"]
    assert row["title"] == "Dawn" and row["doc"]["song"]["seconds"] == SONG_S
    assert scenes[0]["start"] == 0 and scenes[-1]["end"] == SONG_S and not row["problems"]
    assert all(1 <= s["end"] - s["start"] <= 5 for s in scenes)
    assert all(s["start"] in FACTS["downbeats"] or s["start"] == 6.0 for s in scenes)
    assert row["scores"] and max(x["score"] for x in row["scores"]) <= 1
    assert row["facts"]["lines"][0]["text"] == "golden morning light"


def test_edits_keep_the_timeline_whole_and_undo_takes_them_back(tmp_path: Path):
    _, c = setup(tmp_path, Others())
    row = project(c)
    item, first = row["id"], row["doc"]["scenes"][0]
    url = f"{BASE}/projects/{item}"
    done = c.post(
        f"{url}/edits",
        json={
            "edits": [
                {
                    "op": "set_scene",
                    "scene": first["id"],
                    "shows": "Sie singt am Fenster",
                    "sound": {"kind": "silence"},
                    "fit": "fit",
                    "anchor": "top",
                }
            ]
        },
    )
    assert done.status_code == 200, done.text
    s1 = done.json()["doc"]["scenes"][0]
    assert (
        s1["shows"] == "Sie singt am Fenster"
        and s1["sound"]["kind"] == "silence"
        and s1["fit"] == "fit"
    )
    split = c.post(
        f"{url}/edits",
        json={"edits": [{"op": "split", "scene": first["id"], "at": first["start"] + 1.1}]},
    ).json()
    assert len(split["doc"]["scenes"]) == len(row["doc"]["scenes"]) + 1
    assert split["doc"]["scenes"][1]["start"] == first["start"] + 1.0  # on the beat
    refused = c.post(
        f"{url}/edits",
        json={"edits": [{"op": "set_cut", "scene": first["id"], "at": first["start"] + 0.2}]},
    )
    assert refused.status_code == 409 and "at least 1 second" in refused.json()["detail"]["message"]
    nobody = c.post(
        f"{url}/edits", json={"edits": [{"op": "set_scene", "scene": first["id"], "who": ["Mira"]}]}
    )
    assert nobody.status_code == 409 and "not in the cast" in nobody.json()["detail"]["message"]
    back = c.post(f"{url}/undo").json()
    assert len(back["doc"]["scenes"]) == len(row["doc"]["scenes"]) and back["history"]["can_redo"]
    again = c.post(f"{url}/redo").json()
    assert len(again["doc"]["scenes"]) == len(row["doc"]["scenes"]) + 1


def test_a_project_is_found_by_its_words_in_any_language_and_leaves_search_when_deleted(
    tmp_path: Path,
):
    state, c = setup(tmp_path, Others())
    row = project(c, title="Morgenlied", style="film photo")
    c.post(
        f"{BASE}/projects/{row['id']}/edits",
        json={"edits": [{"op": "set_scene", "scene": "s1", "shows": "ভোরের আলোয় গান"}]},
    )
    words = state.indexed[-1][-1]  # type: ignore[attr-defined]
    assert "Morgenlied" in words and "ভোরের আলোয় গান" in words and "golden morning light" in words
    source = MusicVideoIndexSource(
        SimpleNamespace(
            dialect=SimpleNamespace(name="sqlite"),
            url=SimpleNamespace(database=str(tmp_path / "wasifyai.db")),
        )  # type: ignore[arg-type]
    )  # type: ignore[arg-type]
    found = asyncio.run(source.page(None, 10))
    assert found[0].item_id == row["id"] and "ভোরের" in found[0].text
    assert found[0].text == words  # the very words saving gave (`same_words`)
    assert (
        c.get(f"{BASE}/projects", params={"ids": row["id"]}).json()["items"][0]["id"] == row["id"]
    )
    assert c.delete(f"{BASE}/projects/{row['id']}").status_code == 204
    assert asyncio.run(source.present([row["id"]])) == set()
    assert c.get(f"{BASE}/projects/{row['id']}").status_code == 404


def test_a_project_without_beats_starts_with_even_scenes():
    doc = {**d.empty(), "song": {"track_id": "x", "title": "", "seconds": 13.0}}
    scenes = d.one_scene(doc)
    assert [(s["start"], s["end"]) for s in scenes] == [(0.0, 5.0), (5.0, 10.0), (10.0, 13.0)]
    assert not d.problems({**doc, "scenes": scenes})


# ---- what a scene is asked for ---------------------------------------------------------------


DOC: dict[str, Any] = {
    **d.empty(), "song": {"track_id": "song", "title": "Dawn", "seconds": 10.0}, "style": "warm film photo",
    "cast": [{"name": "Mira", "look": "short dark hair, green jacket", "pictures": ["a" * 32, "b" * 32]}],
    "scenes": [
        {**d.Scene(id="s1", start=0, end=4).model_dump(), "shows": "Mira sings at a window", "who": ["Mira"], "ends_on_next": True},
        {**d.Scene(id="s2", start=4, end=10).model_dump(), "shows": "The city wakes", "sound": {"kind": "speech", "id": "sp", "start": 2.0, "under": 0.1}},
    ],
}  # fmt: skip


def test_a_scene_with_a_singer_shows_her_face_and_moves_to_its_own_slice_of_the_song():
    s1, s2 = DOC["scenes"]
    still = sc.picture_for(s1, DOC, "reference")
    assert still.action == "image.reference" and still.params["image_ids"] == ["a" * 32, "b" * 32]
    assert "short dark hair" in still.prompt
    prompt = sc.clip_prompt(s1, DOC)
    assert (
        prompt.startswith("Mira sings at a window")
        and "lips in time" in prompt
        and "warm film photo" in prompt
        and len(prompt) <= 500
    )
    assert sc.sound_of(s1, DOC) == {"sound_kind": "track", "sound_id": "song", "start": 0}
    assert sc.sound_of(s2, DOC) == {"sound_kind": "speech", "sound_id": "sp", "start": 2.0}
    assert (
        sc.last_picture_of(DOC, "s1", {"s2": "p2"}) == "p2"
        and sc.last_picture_of(DOC, "s2", {}) is None
    )
    long = {**s1, "shows": "x " * 240}
    assert len(sc.clip_prompt(long, DOC)) <= 500


def test_a_take_goes_out_of_date_when_what_it_was_made_from_changes():
    takes = [
        {
            "id": "t1",
            "scene_id": "s1",
            "kind": "clip",
            "item_id": "v1",
            "setting": "draft",
            "seed": 7,
            "prompt": "",
            "took_s": 40.0,
            "created_at": "",
            "inputs": sc.clip_mark(DOC["scenes"][0], DOC, "p1", None),
        }
    ]
    docp = {
        **DOC,
        "scenes": [{**DOC["scenes"][0], "picture": "p1", "ends_on_next": False}, DOC["scenes"][1]],
    }
    fresh = sc.scene_view(docp, takes, {("s1", "clip"): "t1"})
    assert fresh["scenes"]["s1"]["clip"]["out_of_date"] is False and fresh["no_clip"] == ["s2"]
    moved = {**docp, "scenes": [{**docp["scenes"][0], "end": 5}, {**docp["scenes"][1], "start": 5}]}
    assert sc.scene_view(moved, takes, {("s1", "clip"): "t1"})["out_of_date"] == ["s1"]


def test_the_estimate_is_a_range_from_mu0_until_this_computer_has_made_scenes():
    first = sc.estimate(30, 6, "final", None, 100 * 2**30, first=True)
    assert (
        first["seconds_low"] == round(30 * 140 + 80)
        and first["seconds_high"] == round(30 * 170 + 80)
        and first["fit"] == "fits"
    )
    seen = sc.measured(
        [{"kind": "clip", "setting": "draft", "took_s": 200.0, "scene_id": "s1"}],
        {"s1": 5.0},
        "draft",
    )
    assert seen == 40.0
    assert sc.estimate(5, 1, "draft", seen, 2**30, first=False)["fit"] == "too_big"


# ---- the shared cut and the sound mix (real ffmpeg) ------------------------------------------


def test_a_picture_of_another_shape_fills_the_frame_from_its_anchor_or_fits_on_black(
    tmp_path: Path,
):
    tall = tmp_path / "tall.png"
    tall.write_bytes(png((200, 30, 30), (400, 1000)))
    for fit, anchor in (("fill", "top"), ("fit", "center")):
        out = tmp_path / f"{fit}.png"
        subprocess.run(
            [
                FFMPEG,
                "-v",
                "error",
                "-y",
                "-i",
                str(tall),
                "-vf",
                frame_filter(320, 180, fit, anchor),
                "-frames:v",
                "1",
                str(out),
            ],
            check=True,
        )
        image = Image.open(out).convert("RGB")
        assert image.size == (320, 180)
        left = image.getpixel((5, 90))
        assert isinstance(left, tuple)
        assert (left[0] > 150) == (
            fit == "fill"
        )  # filled: red to the edge; fitted: black bars at the sides


def test_the_soundtrack_lays_a_scene_sound_over_the_song_turned_down_and_is_exactly_as_long(
    tmp_path: Path,
):
    song, other = tmp_path / "song.wav", tmp_path / "other.wav"
    song.write_bytes(tone(10.0, 440))
    other.write_bytes(tone(3.0, 880))
    out = tmp_path / "mix.wav"
    windows = [
        {"start": 2.0, "end": 4.0, "path": other, "from": 0.5, "under": 0.0},
        {"start": 6.0, "end": 7.0, "path": None, "from": 0, "under": 0.0},
    ]
    subprocess.run(soundtrack_command(FFMPEG, song, 1.0, 9.0, windows, out), check=True)
    with wave.open(str(out)) as w:
        assert w.getnchannels() == 2 and w.getframerate() == 48000
        frames = w.getnframes()
        data = w.readframes(frames)
    assert abs(frames / 48000 - 8.0) < 0.01
    samples = struct.unpack(f"<{frames * 2}h", data)

    def loud(a: float, b: float) -> float:
        part = samples[int(a * 48000) * 2 : int(b * 48000) * 2 : 2]
        return max(abs(x) for x in part)

    assert loud(0.2, 1.8) > 4000  # the song
    assert loud(6.1, 6.9) < 50  # silence: the song turned all the way down
    assert loud(2.2, 3.8) > 4000  # the other sound in its window


def test_the_cut_keeps_creative_defaults_and_takes_a_frame_rate(tmp_path: Path):
    a = tmp_path / "a.mp4"
    a.write_bytes(clip(2.0))
    song = tmp_path / "s.wav"
    song.write_bytes(tone(2.0))
    out = tmp_path / "o.mp4"
    command = render_command(
        FFMPEG,
        [{"start": 0, "end": 2, "kind": "video", "path": a, "fade": False}],
        song,
        2.0,
        None,
        (320, 180),
        out,
        draft=True,
        fps=48,
    )
    subprocess.run(command, check=True, cwd=tmp_path)
    found = probe(out.read_bytes(), tmp_path)
    assert found["fps"] == 48 and abs(found["seconds"] - 2.0) < 0.1 and found["audio"]


# ---- the runs ---------------------------------------------------------------------------------


def test_pictures_then_draft_scenes_then_finish_with_the_same_seeds_then_the_finished_video(
    tmp_path: Path,
):
    others = Others()
    state, c = setup(tmp_path, others)
    row = project(c)
    item = row["id"]
    url = f"{BASE}/projects/{item}"
    s_ids = [s["id"] for s in row["doc"]["scenes"]]
    c.post(f"{url}/edits", json={"edits": [
        {"op": "set_cast", "cast": [{"name": "Mira", "look": "short dark hair"}]},
        {"op": "set_scene", "scene": s_ids[0], "shows": "Mira sings", "who": ["Mira"]},
        {"op": "set_scene", "scene": s_ids[1], "sound": {"kind": "track", "id": "other", "start": 0, "under": 0.0}},
    ]})  # fmt: skip
    early = c.post(f"{url}/scenes", json={"setting": "draft"})
    assert early.status_code == 409 and "pictures" in early.json()["detail"]["message"]
    assert c.post(f"{url}/pictures", json={}).status_code == 202
    row = wait_run(c, item)
    assert row["run"]["status"] == "done", row["run"]
    asked = [a for a, _ in others.calls]
    assert asked[1:3] == ["image.generate", "image.generate"]  # Mira's two portraits first
    assert (
        asked[3] == "image.reference"
    )  # her scene starts from them; the scenes with nobody are plain pictures
    assert asked.count("image.reference") == 1 and asked.count("image.generate") + asked.count(
        "image.reference"
    ) == 2 + len(s_ids)
    assert row["doc"]["cast"][0]["pictures"] and not row["view"]["no_picture"]
    estimate = c.get(f"{url}/estimate", params={"setting": "draft"}).json()
    assert estimate["count"] == len(s_ids) and estimate["ready"] and not estimate["measured"]
    assert c.post(f"{url}/scenes", json={"setting": "draft"}).status_code == 202
    row = wait_run(c, item)
    assert row["run"]["status"] == "done" and not row["view"]["no_clip"]
    scene_calls = [p for a, p in others.calls if a == "video.animate_audio"]
    assert [p["seconds"] for p in scene_calls] == [
        s["end"] - s["start"] for s in row["doc"]["scenes"]
    ]
    assert (
        scene_calls[0]["sound_kind"] == "track"
        and scene_calls[0]["sound_id"] == "song"
        and scene_calls[0]["start"] == 0
    )
    assert scene_calls[1]["sound_id"] == "other" and "lips in time" in scene_calls[0]["prompt"]
    assert all("seed" not in p and p["setting"] == "draft" for p in scene_calls)
    seeds = {s: row["view"]["scenes"][s]["clip"]["seed"] for s in s_ids}

    # Finish: each scene again at final, with its own seed
    assert c.post(f"{url}/finish", json={"setting": "final"}).status_code == 202
    row = wait_run(c, item)
    final = [p for a, p in others.calls if a == "video.animate_audio"][len(s_ids) :]
    assert [p["seed"] for p in final] == [seeds[s] for s in s_ids] and all(
        p["setting"] == "final" for p in final
    )
    assert all(row["view"]["scenes"][s]["clip"]["setting"] == "final" for s in s_ids)
    nothing = c.post(f"{url}/finish", json={"setting": "final"})
    assert nothing.status_code == 409 and nothing.json()["detail"]["code"] == "nothing"

    # the preview and the finished video: real joins, exactly the song's length
    assert c.post(f"{url}/preview").status_code == 202
    row = wait_run(c, item)
    assert row["run"]["status"] == "done", row["run"]
    assert row["videos"]["preview"]["current"] and row["videos"]["preview"]["empty"] == 0
    assert c.post(f"{url}/export").status_code == 202
    row = wait_run(c, item)
    assert row["run"]["status"] == "done", row["run"]
    store = store_for(state)
    found = store.video_of(item, "export")
    data = asyncio.run(state.storage.get_for(("t1", "wasifyai-musicvideo", "u1"), found["rel"]))  # type: ignore[union-attr]
    shown = probe(data, tmp_path)
    assert (
        abs(shown["seconds"] - SONG_S) < 0.15
        and shown["size"] == "1920x1080"
        and shown["audio"]
        and shown["fps"] == 24
    )
    kept = c.post(f"{url}/keep", json={"title": "Dawn video"}).json()
    assert kept["video_id"] == "k" * 32 and len(others.kept) == 1
    asked = others.kept[0]
    assert {k: asked[k] for k in ("from_kind", "from_id", "title", "fps")} == {
        "from_kind": "musicvideo_project", "from_id": item, "title": "Dawn video", "fps": 24,
    }  # fmt: skip
    assert sorted(asked["made_from"]) == sorted(
        row["view"]["scenes"][s]["clip"]["item_id"] for s in s_ids
    )
    assert kept["exports"][0]["video_id"] == "k" * 32

    # a change to a scene makes its clip and the videos out of date
    after = c.post(
        f"{url}/edits",
        json={"edits": [{"op": "set_scene", "scene": s_ids[2], "shows": "Something else"}]},
    ).json()
    assert after["view"]["out_of_date"] == [s_ids[2]] and not after["videos"]["export"]["current"]


def test_a_stopped_scene_run_keeps_what_was_made_and_going_on_makes_only_the_rest(tmp_path: Path):
    others = Others()
    _, c = setup(tmp_path, others)
    row = project(c)
    item = row["id"]
    url = f"{BASE}/projects/{item}"
    c.post(f"{url}/pictures", json={})
    wait_run(c, item)
    others.hold = asyncio.Event()
    c.post(f"{url}/scenes", json={"setting": "draft"})
    end = time.monotonic() + 10
    while (
        sum(1 for a, _ in others.calls if a == "video.animate_audio") < 2 and time.monotonic() < end
    ):
        time.sleep(0.02)
    stopped = c.post(f"{url}/stop").json()
    assert (
        stopped["run"]["status"] == "stopped"
        and len(stopped["view"]["no_clip"]) == len(row["doc"]["scenes"]) - 1
    )
    others.hold = None
    before = sum(1 for a, _ in others.calls if a == "video.animate_audio")
    c.post(f"{url}/scenes", json={"setting": "draft"})
    done = wait_run(c, item)
    assert not done["view"]["no_clip"]
    assert (
        sum(1 for a, _ in others.calls if a == "video.animate_audio") - before
        == len(row["doc"]["scenes"]) - 1
    )


def test_scenes_are_refused_while_the_model_is_not_set_up_and_failures_stop_after_three(
    tmp_path: Path,
):
    others = Others()
    _, c = setup(tmp_path, others)
    row = project(c)
    url = f"{BASE}/projects/{row['id']}"
    c.post(f"{url}/pictures", json={})
    wait_run(c, row["id"])
    others.setup = "Get the video model first."
    refused = c.post(f"{url}/scenes", json={"setting": "draft"})
    assert (
        refused.status_code == 409
        and refused.json()["detail"]["message"] == "Get the video model first."
    )
    others.setup = None
    others.fail = {"video.animate_audio"}
    c.post(f"{url}/scenes", json={"setting": "draft"})
    done = wait_run(c, row["id"])
    assert done["run"]["status"] == "failed" and "The model stopped." in done["run"]["error"]
    assert sum(1 for a, _ in others.calls if a == "video.animate_audio") == 3
    unfinished = c.post(f"{url}/export")
    assert unfinished.status_code == 409 and unfinished.json()["detail"]["code"] == "not_ready"


def test_another_person_cannot_see_or_change_a_project(tmp_path: Path):
    _, c = setup(tmp_path, Others())
    row = project(c)
    assert c.get(f"{BASE}/projects/{row['id']}", headers={"x-user": "u2"}).status_code == 404
    assert c.post(f"{BASE}/projects/{row['id']}/undo", headers={"x-user": "u2"}).status_code == 404
    assert c.get(f"{BASE}/projects", headers={"x-user": "u2"}).json()["items"] == []


def test_a_store_left_with_a_run_going_says_it_was_interrupted(tmp_path: Path):
    store = MusicVideoStore.in_folder(tmp_path)
    row = store.add("t1", "u1", "x", d.empty())
    store.begin_run(row["id"], "scenes", "Making", 3)
    store.close()
    again = MusicVideoStore.in_folder(tmp_path)
    found = again.run_of(row["id"])
    assert found is not None and found["status"] == "interrupted"
    with pytest.raises(NotFound):
        again.get("t1", "u2", row["id"])


# ---- the actions (ADR-0068) -----------------------------------------------------------------


def test_every_making_action_asks_first_and_every_action_has_its_screen():
    found = {a.id: a for a in actions()}
    assert set(found) >= {
        "musicvideo.new",
        "musicvideo.edit",
        "musicvideo.make_pictures",
        "musicvideo.make_scenes",
        "musicvideo.finish",
        "musicvideo.export",
    }
    for name in ("musicvideo.make_pictures", "musicvideo.make_scenes", "musicvideo.finish"):
        assert "costly" in found[name].flags and found[name].long
    assert all(a.ui == "musicvideo" for a in found.values())
    assert library_kinds()[0].kind == "musicvideo_project"
    json.dumps([a.input.model_json_schema() for a in found.values()])


# ---- Plan it for me (MU6) ---------------------------------------------------------------------


class Writer:
    """A stand-in chat model that follows the writer's schemas, with fresh words each time."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def complete(self, _name: str, _system: str, prompt: str, schema: dict[str, Any]) -> str:
        self.calls.append(prompt)
        key = schema["required"][0]
        n = schema["properties"][key].get("minItems", 3)
        if key == "people":
            return json.dumps(
                {
                    "people": [{"name": "Woman", "look": "long dark hair, white dress"}],
                    "light": "golden sunset light.",
                }
            )
        if key == "beats":
            return json.dumps(
                {
                    "beats": [
                        {
                            "what": f"Mira reaches landmark number {i} on the coast road",
                            "who": "Mira",
                        }
                        for i in range(n)
                    ]
                }
            )
        out = []
        for _ in range(n):
            mark = "".join(chr(97 + (len(self.calls) * 7 + len(out) + k) % 26) for k in range(4))
            out.append(f"Mira carries the {mark} lantern past the {mark}x harbour wall slowly.")
        return json.dumps({key: out})


def test_plan_it_for_me_fills_every_scene_from_one_sentence_and_one_undo_takes_it_back(
    tmp_path: Path,
):
    state, c = setup(tmp_path, Others())
    model = Writer()
    state.caps = {
        "wasifyai-musicvideo": SimpleNamespace(text=SimpleNamespace(complete=model.complete))
    }
    row = project(c)
    url = f"{BASE}/projects/{row['id']}"
    c.post(
        f"{url}/edits",
        json={"edits": [{"op": "set_cast", "cast": [{"name": "Mira", "look": "short dark hair"}]}]},
    )
    assert (
        c.post(
            f"{url}/plan",
            json={
                "idea": "Mira drives home along the coast at dawn",
                "places": ["coast road", "harbour"],
            },
        ).status_code
        == 202
    )
    done = wait_run(c, row["id"])
    assert done["run"]["status"] == "done", done["run"]
    scenes = done["doc"]["scenes"]
    assert all(s["shows"] for s in scenes) and all(
        s["camera"] in ("close", "medium", "wide") for s in scenes
    )
    assert any("Mira" in s["who"] for s in scenes)
    assert [(s["start"], s["end"]) for s in scenes] == [
        (s["start"], s["end"]) for s in row["doc"]["scenes"]
    ]
    assert (
        "coast at dawn" in model.calls[0] and done["history"]["undo_note"] == "Planned from an idea"
    )
    back = c.post(f"{url}/undo").json()
    assert all(not s["shows"] for s in back["doc"]["scenes"])


def test_plan_it_for_me_needs_a_chat_model_and_scenes(tmp_path: Path):
    state, c = setup(tmp_path, Others())
    made = c.post(f"{BASE}/projects", json={"track_id": "song"}).json()
    wait_run(c, made["id"])
    no_scenes = c.post(f"{BASE}/projects/{made['id']}/plan", json={"idea": "A walk by the sea"})
    assert no_scenes.status_code == 409 and no_scenes.json()["detail"]["code"] == "no_scenes"
    c.post(f"{BASE}/projects/{made['id']}/layout", json={})
    state.caps = {}
    no_model = c.post(f"{BASE}/projects/{made['id']}/plan", json={"idea": "A walk by the sea"})
    assert no_model.status_code == 409 and no_model.json()["detail"]["code"] == "needs_setup"


def test_plan_it_for_me_can_bring_the_people_of_the_idea_and_one_undo_takes_both_back(
    tmp_path: Path,
):
    state, c = setup(tmp_path, Others())
    model = Writer()
    state.caps = {
        "wasifyai-musicvideo": SimpleNamespace(text=SimpleNamespace(complete=model.complete))
    }
    row = project(c)
    url = f"{BASE}/projects/{row['id']}"
    assert row["doc"]["cast"] == []
    body = {
        "idea": "A woman walks along the beach at sunset",
        "cast": [{"name": "Mira", "look": "long dark hair, white dress"}],
    }
    assert c.post(f"{url}/plan", json=body).status_code == 202
    done = wait_run(c, row["id"])
    assert done["run"]["status"] == "done", done["run"]
    assert [p["name"] for p in done["doc"]["cast"]] == ["Mira"]
    assert any("Mira" in s["who"] for s in done["doc"]["scenes"])
    assert "white dress" in model.calls[1]
    back = c.post(f"{url}/undo").json()
    assert back["doc"]["cast"] == [] and all(not s["shows"] for s in back["doc"]["scenes"])


def test_plan_it_for_me_finds_who_is_in_the_idea_when_the_project_has_no_cast(tmp_path: Path):
    state, c = setup(tmp_path, Others())
    model = Writer()
    state.caps = {
        "wasifyai-musicvideo": SimpleNamespace(text=SimpleNamespace(complete=model.complete))
    }
    row = project(c)
    url = f"{BASE}/projects/{row['id']}"
    assert (
        c.post(f"{url}/plan", json={"idea": "A woman walks along the beach at sunset"}).status_code
        == 202
    )
    done = wait_run(c, row["id"])
    assert done["run"]["status"] == "done", done["run"]
    assert done["doc"]["cast"] == [
        {"name": "Woman", "look": "long dark hair, white dress", "pictures": []}
    ]
    assert "a woman walks" in model.calls[0].lower() and "white dress" in model.calls[1]
    assert all(x["shows"].endswith(", in golden sunset light.") for x in done["doc"]["scenes"])
    back = c.post(f"{url}/undo").json()
    assert back["doc"]["cast"] == []


async def test_an_answer_about_the_idea_that_cannot_be_read_gives_nothing():
    from wasifyai_musicvideo.plan import read_idea

    async def junk(_s: str, _p: str, _schema: dict[str, Any]) -> str:
        return "not json"

    async def twice(_s: str, _p: str, _schema: dict[str, Any]) -> str:
        people = [
            {"name": "Ana", "look": "red coat"},
            {"name": "ana", "look": "x"},
            {"look": "no name"},
        ]
        return json.dumps({"people": people, "light": " snowy  morning "})

    assert await read_idea(junk, "two friends") == ([], "")
    assert await read_idea(twice, "Ana in the snow") == (
        [{"name": "Ana", "look": "red coat"}],
        "snowy morning",
    )


def test_every_scene_keeps_the_light_of_the_idea_once():
    from wasifyai_musicvideo.plan import in_light

    assert (
        in_light("She walks on the sand.", "golden sunset light")
        == "She walks on the sand, in golden sunset light."
    )
    assert (
        in_light("Wide beach in Golden sunset light", "golden sunset light")
        == "Wide beach in Golden sunset light"
    )
    assert in_light("She walks.", "") == "She walks."


# ---- scenes in the cloud (MU7) ----------------------------------------------------------------


def _route(title: str, *offers: Any) -> SimpleNamespace:
    return SimpleNamespace(
        model=title.lower(), title=title, choices=[SimpleNamespace(offer=o) for o in offers]
    )


class Keys:
    """The person's keys on the desktop: Video set to a cloud model (or not)."""

    def __init__(self, route: Any) -> None:
        self._route = route

    async def route(self, product: str) -> Any:
        assert product == "video"
        return self._route


class WebKeys:
    """The web's providers: one keys service per tenant."""

    def __init__(self, route: Any) -> None:
        self.tenants: list[str] = []
        self._route = route

    def for_tenant(self, tenant: str) -> Keys:
        self.tenants.append(tenant)
        return Keys(self._route)


FAST = offer("fal", "f", 0.13, "second", "animate_audio", setting="resolution",
             by={"720p": 0.09, "1080p": 0.13}, minimum=0.26)  # fmt: skip
PRO = offer("runware", "r", 0.12, "second", "animate_audio", setting="resolution",
            by={"720p": 0.12, "1080p": 0.17}, minimum=0.34)  # fmt: skip
SEEDANCE = offer("fal", "s", 0.3, "second", "animate")


def _with_pictures(tmp_path: Path, keys: Any, *, web: bool = False) -> tuple[TestClient, dict, str]:
    state, c = setup(tmp_path, Others())
    state.own_keys = keys  # type: ignore[attr-defined]
    row = project(c)
    url = f"{BASE}/projects/{row['id']}"
    assert c.post(f"{url}/pictures", json={}).status_code == 202
    row = wait_run(c, row["id"])
    if web:  # the web: no folder of this computer's, the store on Postgres
        state.musicvideo_store = store_for(state)
        state.desktop_dir = None  # type: ignore[assignment]
    return c, row, url


def test_scenes_in_the_cloud_are_priced_on_the_cheapest_offer_with_no_disk_check(tmp_path: Path):
    c, row, url = _with_pictures(tmp_path, Keys(_route("LTX-2.5 Fast", PRO, FAST)))
    ask = c.get(f"{url}/estimate", params={"setting": "final"}).json()
    long = [s["end"] - s["start"] for s in row["doc"]["scenes"]]
    want = sum(max(0.26, 0.13 * x) for x in long)  # fal.ai is cheaper for every scene
    assert ask["ready"] and ask["fit"] == "fits" and ask["count"] == len(long)
    assert ask["cloud"] == {"model": "LTX-2.5 Fast", "dollars": round(want, 2)}
    assert ask["seconds_low"] == len(long) * 40 and ask["seconds_high"] == len(long) * 90
    # the draft costs the same: the cloud makes one quality
    assert c.get(f"{url}/estimate", params={"setting": "draft"}).json()["cloud"] == ask["cloud"]


def test_a_cloud_video_model_that_cannot_make_scenes_says_which_to_choose(tmp_path: Path):
    c, _, url = _with_pictures(tmp_path, Keys(_route("Seedance 2.5", SEEDANCE)))
    ask = c.get(f"{url}/estimate", params={"setting": "draft"}).json()
    assert not ask["ready"] and ask["step"].startswith("Seedance 2.5 cannot make a scene")
    started = c.post(f"{url}/scenes", json={"setting": "draft"})
    assert started.status_code == 409 and "LTX-2.5 Fast or Pro" in started.text


def test_on_the_web_scenes_follow_the_admins_video_model_for_the_projects_tenant(tmp_path: Path):
    keys = WebKeys(_route("LTX-2.5 Pro", PRO))
    c, _, url = _with_pictures(tmp_path, keys, web=True)
    ask = c.get(f"{url}/estimate", params={"setting": "draft"}).json()
    assert ask["ready"] and ask["cloud"]["model"] == "LTX-2.5 Pro" and keys.tenants[-1] == "t1"


def test_on_the_web_with_no_cloud_video_model_the_scenes_wait_for_an_admin(tmp_path: Path):
    c, _, url = _with_pictures(tmp_path, WebKeys(None), web=True)
    ask = c.get(f"{url}/estimate", params={"setting": "draft"}).json()
    assert not ask["ready"] and "Admin › Media" in ask["step"] and ask["fit"] == "fits"
    status = c.get(f"{BASE}/status").json()["scenes"]
    assert not status["ready"] and status["step"] == ask["step"]  # the screen says the same at once
