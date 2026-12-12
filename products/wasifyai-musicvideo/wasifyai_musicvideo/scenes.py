# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""What a scene is asked for and what it depends on (ADR-0112 decisions 3 to 6), as pure functions of the project.

A scene's picture is asked of the image product the way Creative Studio asks for a still (the shared `stills`: the
cast's looks and pictures repeated in every prompt). Its clip is the video product's `video.animate_audio`: the picture,
the scene's slice of sound, an optional last picture, a setting (draft, final, smooth) and a seed. A draft and its
final with the same seed are the same scene (MU0), so Finish remakes the chosen drafts sharp without changing them.

Each take keeps a mark of what it was made from; when the scene changes, the take is out of date and the screen says
so. Times are measured on this computer after the first take, and until then come from MU0."""

import hashlib
import json
from typing import Any

from wasifyai_film import stills

from wasifyai_musicvideo.document import span

DRAFT, FINAL, SMOOTH = "draft", "final", "smooth"
SETTINGS = (DRAFT, FINAL, SMOOTH)
MAX_PROMPT = 500  # the video product's limit
# seconds of work for a second of scene on a 64 GB Mac, low and high, until this computer has made some (MU0: 5 s
# final in 747 to 827 s, smooth 1190 s; a draft is the first pass alone, decoded at half size)
RATE = {DRAFT: (35.0, 60.0), FINAL: (140.0, 170.0), SMOOTH: (215.0, 245.0)}
LOAD_S = 80.0  # the models are read from disk before the first scene
CLIP_BYTES_A_SECOND = {DRAFT: 150 * 1024, FINAL: 600 * 1024, SMOOTH: 1100 * 1024}
SINGS = "Facing the camera, face and mouth clearly visible, singing. No words or subtitles in the picture."


def brief_of(doc: dict[str, Any]) -> dict[str, Any]:
    """The project as the shared still prompts read a brief."""
    return {
        "cast": [{**p, "photos_only": False} for p in doc.get("cast") or []],
        "style": doc.get("style", ""), "shape": doc.get("shape", "landscape"), "fixed": [],
    }  # fmt: skip


def voiced(scene: dict[str, Any]) -> bool:
    """A scene with someone in it and a voice to move to: its picture shows the face, ready to sing or speak."""
    return bool(scene.get("who")) and scene["sound"]["kind"] in ("song", "speech")


def shot_of(scene: dict[str, Any]) -> dict[str, Any]:
    """The scene as the shared still prompts read a shot."""
    return {
        "shows": scene.get("shows") or "", "place": "", "camera": scene.get("camera") or "medium",
        "who": list(scene.get("who") or []), "motion": "Sing" if voiced(scene) else "Animate",
    }  # fmt: skip


def picture_for(scene: dict[str, Any], doc: dict[str, Any], mode: str) -> stills.Still:
    return stills.still_for(shot_of(scene), brief_of(doc), mode)


def picture_mark(scene: dict[str, Any], doc: dict[str, Any]) -> str:
    return stills.inputs_of(shot_of(scene), brief_of(doc))


def last_picture_of(doc: dict[str, Any], scene_id: str, pictures: dict[str, str]) -> str | None:
    """The picture a scene ends on: its own last picture, or the next scene's picture when it joins the next."""
    scenes = doc["scenes"]
    i = next(n for n, s in enumerate(scenes) if s["id"] == scene_id)
    s = scenes[i]
    if s.get("last_picture"):
        return s["last_picture"]
    if s.get("ends_on_next") and i + 1 < len(scenes):
        nxt = scenes[i + 1]
        return nxt.get("picture") or pictures.get(nxt["id"])
    return None


def sound_of(scene: dict[str, Any], doc: dict[str, Any]) -> dict[str, Any]:
    """What the video product's action is given as the scene's sound."""
    sound = scene["sound"]
    if sound["kind"] == "song":
        song = doc.get("song") or {}
        return {"sound_kind": "track", "sound_id": song.get("track_id"), "start": scene["start"]}
    if sound["kind"] == "silence":
        return {"sound_kind": "silence", "sound_id": None, "start": 0.0}
    return {
        "sound_kind": sound["kind"],
        "sound_id": sound.get("id"),
        "start": float(sound.get("start") or 0),
    }


def clip_prompt(scene: dict[str, Any], doc: dict[str, Any]) -> str:
    """What the scene's clip is asked for: what it shows, the cast's looks, the style and what is heard. The model must
    be told what the picture shows, or it draws something else."""
    names = set(scene.get("who") or [])
    people = [
        f"{p['name']}: {p['look'][:140]}."
        for p in doc.get("cast") or []
        if p["name"] in names and p.get("look")
    ]
    style = f"{doc['style']}." if doc.get("style") else ""
    heard = {
        "song": "Audio: the song.",
        "track": "Audio: music.",
        "speech": "Audio: a voice speaking.",
        "silence": "Audio: silence.",
    }[scene["sound"]["kind"]]
    sing = (
        "The person sings the words, lips in time with the voice."
        if voiced(scene) and scene["sound"]["kind"] == "song"
        else ("The person speaks the words, lips in time with the voice." if voiced(scene) else "")
    )
    shows = (scene.get("shows") or "").strip() or "The scene moves gently with the music."
    tail = " ".join(x for x in (sing, *people, style, heard) if x)
    room = MAX_PROMPT - len(tail) - 1
    return f"{shows[:room].rstrip()} {tail}".strip()


def clip_mark(
    scene: dict[str, Any], doc: dict[str, Any], picture: str | None, last: str | None
) -> str:
    """What a clip depends on: its picture and last picture, what it is asked, and its sound at its time and length."""
    body = [
        picture,
        last,
        clip_prompt(scene, doc),
        sound_of(scene, doc),
        round(scene["end"] - scene["start"], 3),
    ]
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]


def length(scene: dict[str, Any]) -> float:
    return round(scene["end"] - scene["start"], 3)


def measured(takes: list[dict[str, Any]], lengths: dict[str, float], setting: str) -> float | None:
    """Seconds of work a second of scene at this setting, on this computer, once a clip has been made."""
    rates = [
        t["took_s"] / lengths[t["scene_id"]] for t in takes
        if t["kind"] == "clip" and t["setting"] == setting and t["took_s"] and lengths.get(t["scene_id"])
    ][-12:]  # fmt: skip
    return sum(rates) / len(rates) if rates else None


def estimate(
    seconds: float, count: int, setting: str, seen: float | None, free: int, first: bool
) -> dict[str, Any]:
    """What making `count` clips of `seconds` in all will take: a range, the disk, whether it fits."""
    low, high = (seen * 0.85, seen * 1.15) if seen else RATE[setting]
    load = LOAD_S if first and count else 0.0
    need = int(seconds * CLIP_BYTES_A_SECOND[setting])
    fit = "fits" if free >= need + 5 * 2**30 else "tight" if free >= need + 2**30 else "too_big"
    return {
        "count": count, "seconds": round(seconds, 1), "seconds_low": round(seconds * low + load),
        "seconds_high": round(seconds * high + load), "bytes": need, "free_bytes": free, "fit": fit,
        "measured": bool(seen), "setting": setting,
    }  # fmt: skip


# a scene in the cloud, upload to download (MU7's paid run, 2026-12-10: 48 s on fal.ai, 64 s on
# Runware for 4.5 s of song); one scene at a time
CLOUD_SCENE_S = (40.0, 90.0)


def estimate_cloud(
    lengths: list[float], setting: str, offers: list[Any], model: str
) -> dict[str, Any]:
    """`estimate` for scenes made in the cloud: no disk to fill here, a time from the paid run, and
    the price, each scene on the cheapest offer (they bill the scene's sound at 1080p)."""
    dollars = sum(
        min(o.price.of({"count": 1, "seconds": x, "resolution": "1080p"}) for o in offers)
        for x in lengths
        if offers
    )
    low, high = CLOUD_SCENE_S
    return {
        "count": len(lengths), "seconds": round(sum(lengths), 1),
        "seconds_low": round(len(lengths) * low), "seconds_high": round(len(lengths) * high),
        "bytes": 0, "free_bytes": 0, "fit": "fits", "measured": False, "setting": setting,
        "cloud": {"model": model, "dollars": round(dollars, 2)},
    }  # fmt: skip


def better(setting: str, than: str) -> bool:
    """Whether a take at `setting` is at least as good as `than` (draft < final < smooth)."""
    return SETTINGS.index(setting) >= SETTINGS.index(than)


def scene_view(
    doc: dict[str, Any], takes: list[dict[str, Any]], chosen: dict[tuple[str, str], str]
) -> dict[str, Any]:
    """Where each scene stands: its takes (out of date or not), what is chosen, and what is missing."""
    by_id = {t["id"]: t for t in takes}
    pictures = {
        s["id"]: by_id[chosen[(s["id"], "picture")]]["item_id"]
        for s in doc["scenes"] if (s["id"], "picture") in chosen and chosen[(s["id"], "picture")] in by_id
    }  # fmt: skip
    out, no_picture, no_clip, stale = {}, [], [], []
    for s in doc["scenes"]:
        picture = s.get("picture") or pictures.get(s["id"])
        last = last_picture_of(doc, s["id"], pictures)
        marks = {"picture": picture_mark(s, doc), "clip": clip_mark(s, doc, picture, last)}
        mine = [
            {k: t[k] for k in ("id", "kind", "item_id", "setting", "seed", "prompt", "took_s", "created_at")}
            | {"out_of_date": t["inputs"] != marks[t["kind"]], "chosen": chosen.get((s["id"], t["kind"])) == t["id"]}
            for t in takes if t["scene_id"] == s["id"]
        ]  # fmt: skip
        clip = next((t for t in mine if t["kind"] == "clip" and t["chosen"]), None)
        out[s["id"]] = {"takes": mine, "picture": picture, "last_picture": last, "clip": clip}
        if not picture:
            no_picture.append(s["id"])
        if clip is None:
            no_clip.append(s["id"])
        elif clip["out_of_date"]:
            stale.append(s["id"])
    return {"scenes": out, "no_picture": no_picture, "no_clip": no_clip, "out_of_date": stale}


def pieces(doc: dict[str, Any], view: dict[str, Any], clips: bool = True) -> list[dict[str, Any]]:
    """The timeline for ffmpeg, from the start of the chosen part: each scene's chosen clip, else its picture, else
    black; framed as the scene says."""
    a, _ = span(doc)
    out = []
    for s in doc["scenes"]:
        found = view["scenes"][s["id"]]
        clip = found["clip"] if clips else None
        kind, item = (
            ("video", clip["item_id"])
            if clip
            else ("image", found["picture"])
            if found["picture"]
            else (None, None)
        )
        out.append({
            "scene_id": s["id"], "start": round(s["start"] - a, 3), "end": round(s["end"] - a, 3), "kind": kind,
            "item_id": item, "fit": s.get("fit", "fill"), "anchor": s.get("anchor", "center"), "fade": False, "camera": "", "stale": bool(clip and clip["out_of_date"]),
        })  # fmt: skip
    return out


def video_mark(doc: dict[str, Any], parts: list[dict[str, Any]], extra: Any = None) -> str:
    """Changes when anything the joined video shows or plays changes, so an old one can say it is out of date."""
    a, b = span(doc)
    body = [
        [
            p["start"],
            p["end"],
            p["kind"],
            p["item_id"],
            p["fit"],
            p["anchor"],
            p.get("stale", False),
        ]
        for p in parts
    ] + [
        [(doc.get("song") or {}).get("track_id"), a, b, doc.get("shape")],
        [s["sound"] for s in doc["scenes"]],
        extra,
    ]
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()[:16]
