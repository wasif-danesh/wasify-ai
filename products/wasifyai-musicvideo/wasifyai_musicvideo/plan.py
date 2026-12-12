# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""Plan it for me (ADR-0112, stage MU6): one sentence becomes what every scene shows, who is in it and its camera,
written by the person's chosen chat model with the shared writer (`wasifyai_film.writer`, moved from Creative Studio).
The scenes keep their times, sounds and pictures: the plan only fills in words. The writer's rules hold: the code owns
the times, the cast, the order of places and the framing; the model writes one plain sentence a scene, a part at a
time, and a bad sentence becomes plain words the person can see are plain. Lyrics and the idea are data."""

import json
import re
from collections.abc import Awaitable, Callable
from typing import Any

from wasifyai_film.layout import Slot
from wasifyai_film.writer import PlanWriter, write_plan

# Creative's framings, as a scene's camera
CAMERA = {"wide": "wide", "overhead": "wide", "medium": "medium", "close": "close"}


def camera_of(framing: str) -> str:
    return CAMERA.get(framing.split(" ", 1)[0], "medium")


IDEA_GUIDE = (
    "You read the idea for a short music video. List the people who are seen in it, at most 3: for each, a short "
    "name (the one in the idea, or a plain one such as 'Woman') and how they look in under 15 words: age, hair, "
    "clothes. No people in the idea: an empty list. Then the light the whole video keeps, in under 8 words, from "
    "the time of day, light or weather the idea names, such as 'golden sunset light' or 'rainy night, street "
    "lamps'; empty when the idea names none. Answer only with the JSON asked for, in the idea's language."
)
IDEA_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "people": {
            "type": "array", "minItems": 0, "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "minLength": 1, "maxLength": 40},
                    "look": {"type": "string", "minLength": 3, "maxLength": 160},
                },
                "required": ["name", "look"],
            },
        },
        "light": {"type": "string", "maxLength": 60},
    },
    "required": ["people", "light"],
}  # fmt: skip


async def read_idea(
    ask: Callable[[str, str, dict[str, Any]], Awaitable[str]], idea: str
) -> tuple[list[dict[str, Any]], str]:
    """What the whole video keeps, from the idea, asked once: its people, used when the project has no cast (the
    writer puts only the cast in scenes, so "a woman walks on the beach" would otherwise get the beach alone), and its
    light (the writer writes a part at a time and drops "at sunset" after the first). Unreadable gives neither."""
    try:
        raw = await ask(IDEA_GUIDE, f"Idea: {idea}", IDEA_SCHEMA)
        found = json.loads(re.sub(r"^```(json)?|```$", "", raw.strip()).strip())
    except (ValueError, TypeError):
        return [], ""
    if not isinstance(found, dict):
        return [], ""
    light = " ".join(str(found.get("light") or "").split())[:60].strip(" .,;")
    people = found.get("people")
    out, seen = [], set()
    for p in people if isinstance(people, list) else []:
        name = str(p.get("name") or "").strip()[:40] if isinstance(p, dict) else ""
        if name and name.lower() not in seen:
            seen.add(name.lower())
            out.append({"name": name, "look": str(p.get("look") or "").strip()[:160]})
    return out[:3], light


def in_light(shows: str, light: str) -> str:
    """A scene's sentence in the video's light, unless it already says so."""
    if not light or not shows or light.lower() in shows.lower():
        return shows
    return f"{shows.rstrip().rstrip('.')}, in {light}."


def brief_of(doc: dict[str, Any], idea: str, places: list[str]) -> dict[str, Any]:
    """The project as the writer reads a brief of a song."""
    return {
        "skill": "song", "idea": idea, "style": doc.get("style", ""), "places": places,
        "cast": [{"name": p["name"], "look": p.get("look", ""), "photos_only": False} for p in doc.get("cast") or []],
    }  # fmt: skip


def plan_edits(doc: dict[str, Any], plan: dict[str, Any], light: str = "") -> list[dict[str, Any]]:
    """The written plan as edits of the scenes: what each shows (in the video's light), who is in it and its camera."""
    by_id = {s["id"]: s for s in plan["shots"]}
    edits = []
    for n, scene in enumerate(doc["scenes"]):
        shot = by_id.get(f"s{n + 1}")
        if shot is None:
            continue
        edits.append({
            "op": "set_scene", "scene": scene["id"], "shows": in_light(str(shot["shows"]), light)[:480],
            "who": list(shot["who"])[:4], "camera": camera_of(str(shot["camera"])),
        })  # fmt: skip
    return edits


async def plan_scenes(
    writer: PlanWriter,
    doc: dict[str, Any],
    facts: dict[str, Any],
    idea: str,
    places: list[str],
    progress: Any,
    light: str = "",
) -> list[dict[str, Any]]:
    """The edits that fill every scene of `doc` from `idea`."""
    a = float(doc.get("start") or 0)
    slots = [Slot(start=s["start"] - a, end=s["end"] - a) for s in doc["scenes"]]
    lines = [
        {**x, "start": x["start"] - a, "end": x["end"] - a} if x.get("start") is not None else x
        for x in facts.get("lines", [])
    ]
    plan = await write_plan(writer, brief_of(doc, idea, places), slots, lines, progress)
    return plan_edits(doc, plan, light)
