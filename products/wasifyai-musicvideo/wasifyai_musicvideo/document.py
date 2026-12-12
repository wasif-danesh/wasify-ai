# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""A Music Video project (ADR-0112 decision 2): a song, the part of it used, the shape, the style, the cast, and a
timeline of scenes that cover that part with no gap. A scene is a stretch of the song with what it shows, its picture
(and a last picture), its sound and how it fits the frame. Pure functions: the screen, the assistant and MCP edit a
project only through `apply_edits`, and every result is checked by `problems`. Times are seconds of the song."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from wasifyai_film.layout import FPS, lay_out

Shape = Literal["landscape", "portrait", "square"]
SoundKind = Literal["song", "track", "speech", "silence"]
Fit = Literal["fill", "fit"]
Anchor = Literal["center", "top", "bottom", "left", "right"]
Camera = Literal["", "close", "medium", "wide"]
SHORTEST_S = 1.0  # a scene shorter than this cannot be read, and the model makes at least 1 s
LONGEST_S = 10.0  # the most the scene model is asked for (MU0 measured 5 s)
PLANNED_S = 5.0  # the longest scene laid out from the beats: what MU0 measured on a 64 GB Mac
MAX_SCENES = 200
MAX_SHOWS = 480  # the video model's limit is 500; the style and the cast's looks are added by code
SNAP_S = 0.25  # a cut within this of a beat goes on the beat
SCENE_FIELDS = (
    "shows",
    "picture",
    "last_picture",
    "ends_on_next",
    "sound",
    "fit",
    "anchor",
    "who",
    "camera",
)


class EditRefused(Exception):
    """An edit that cannot be done, with the sentence the person is shown."""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Person(Strict):
    name: str = Field(min_length=1, max_length=60, description="What the person is called.")
    look: str = Field(
        default="", max_length=240, description="How they look, words used again in every picture."
    )
    pictures: list[str] = Field(
        default_factory=list, max_length=3,
        description="Pictures of them from the library, so every scene starts from the same face.",
    )  # fmt: skip


class Sound(Strict):
    """What a scene moves to. `song` is the project's song at the scene's own time; `track` another song, `speech` a
    speech of the library, from `start`; `silence` nothing. `under` is how loud the project's song stays beneath a sound
    that is not the song, in the finished video (0 silent, 1 as it is)."""

    kind: SoundKind = "song"
    id: str | None = Field(default=None, max_length=64)
    start: float = Field(default=0, ge=0, le=3600)
    under: float = Field(default=0.25, ge=0, le=1)


class Scene(Strict):
    id: str = Field(min_length=1, max_length=16)
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    shows: str = Field(
        default="",
        max_length=MAX_SHOWS,
        description="What the scene shows and how it moves, in any language the models take.",
    )
    who: list[str] = Field(default_factory=list, max_length=4, description="The cast in the scene.")
    camera: Camera = ""
    picture: str | None = Field(
        default=None, max_length=64, description="The picture the scene starts from."
    )
    last_picture: str | None = Field(
        default=None, max_length=64, description="A picture the scene ends on."
    )
    ends_on_next: bool = Field(
        default=False, description="End on the next scene's picture, so the two join."
    )
    sound: Sound = Field(default_factory=lambda: Sound())
    fit: Fit = "fill"
    anchor: Anchor = "center"


class Song(Strict):
    track_id: str = Field(min_length=1, max_length=64)
    title: str = Field(default="", max_length=200)
    seconds: float = Field(gt=0)


class Project(Strict):
    song: Song | None = None
    start: float = Field(default=0, ge=0, description="Where in the song the video starts.")
    end: float = Field(default=0, ge=0, description="Where it ends; 0 is the song's end.")
    shape: Shape = "landscape"
    style: str = Field(default="", max_length=200)
    cast: list[Person] = Field(default_factory=list, max_length=6)
    scenes: list[Scene] = Field(default_factory=list, max_length=MAX_SCENES)


def empty() -> dict[str, Any]:
    return Project().model_dump()


def span(doc: dict[str, Any]) -> tuple[float, float]:
    """The part of the song the video is."""
    song = doc.get("song")
    if not song:
        return 0.0, 0.0
    end = doc.get("end") or song["seconds"]
    return float(doc.get("start") or 0), min(float(end), float(song["seconds"]))


def _grid(t: float) -> float:
    return round(round(t * FPS) / FPS, 3)


def snap(t: float, beats: list[float]) -> float:
    """A cut on the nearest beat when one is close, else on the frame grid."""
    near = min(beats, key=lambda b: abs(b - t)) if beats else None
    return _grid(near if near is not None and abs(near - t) <= SNAP_S else t)


def _next_id(scenes: list[dict[str, Any]]) -> str:
    taken = {s["id"] for s in scenes}
    n = len(scenes) + 1
    while f"s{n}" in taken:
        n += 1
    return f"s{n}"


def laid_out(
    doc: dict[str, Any], facts: dict[str, Any], cut_speed: int = 0
) -> list[dict[str, Any]]:
    """Scenes cut on the song's downbeats and sections (the shared layout), over the chosen part, with nothing in them yet."""
    a, b = span(doc)
    if b <= a:
        return []
    shift = [t - a for t in facts.get("beats", []) if a <= t <= b]
    bars = [t - a for t in facts.get("downbeats", []) if a <= t <= b]
    sections = [
        float(x["start"]) - a for x in facts.get("sections", []) if a < float(x["start"]) < b
    ]
    slots = lay_out(shift, bars, b - a, sections, cut_speed, PLANNED_S)
    return [
        Scene(id=f"s{i + 1}", start=_grid(s.start + a), end=_grid(s.end + a)).model_dump()
        for i, s in enumerate(slots)
    ]


def one_scene(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Start empty: the chosen part as scenes of at most the planned length, cut on the frame grid."""
    a, b = span(doc)
    out, at = [], a
    while b - at > 1e-6:
        end = b if b - at <= PLANNED_S + SHORTEST_S else at + PLANNED_S
        out.append(Scene(id=f"s{len(out) + 1}", start=_grid(at), end=_grid(end)).model_dump())
        at = end
    return out


def problems(doc: dict[str, Any]) -> list[str]:
    """What is wrong with a project, in sentences. Empty when it can be made."""
    out: list[str] = []
    scenes = doc.get("scenes") or []
    a, b = span(doc)
    if not scenes:
        return out
    if abs(scenes[0]["start"] - a) > 0.05 or abs(scenes[-1]["end"] - b) > 0.05:
        out.append("The scenes do not cover the chosen part of the song.")
    for prev, s in zip(scenes, scenes[1:], strict=False):
        if abs(prev["end"] - s["start"]) > 0.001:
            out.append(f"There is a gap or an overlap after scene {scenes.index(prev) + 1}.")
    names = {p["name"] for p in doc.get("cast") or []}
    for n, s in enumerate(scenes, 1):
        length = s["end"] - s["start"]
        if length < SHORTEST_S - 0.001 or length > LONGEST_S + 0.001:
            out.append(
                f"Scene {n} is {length:.1f} s long; a scene is from {SHORTEST_S:g} to {LONGEST_S:g} seconds."
            )
        if any(w not in names for w in s.get("who") or []):
            out.append(f"Scene {n} names someone who is not in the cast.")
        if s["sound"]["kind"] in ("track", "speech") and not s["sound"].get("id"):
            out.append(f"Scene {n} has no sound chosen.")
    if len({s["id"] for s in scenes}) != len(scenes):
        out.append("Two scenes have the same id.")
    return out


def _at(scenes: list[dict[str, Any]], scene_id: str) -> int:
    for i, s in enumerate(scenes):
        if s["id"] == scene_id:
            return i
    raise EditRefused("There is no such scene.")


def _beats_from(beats: list[float], t: float, by: int) -> float:
    after = [b for b in beats if b > t + 0.01]
    before = [b for b in beats if b < t - 0.01]
    if by > 0:
        return after[by - 1] if len(after) >= by else (after[-1] if after else t)
    return before[by] if len(before) >= -by else (before[0] if before else t)


def _move_cut(scenes: list[dict[str, Any]], i: int, to: float) -> None:
    """The cut after scene `i` goes to `to`: scene i ends there, scene i + 1 starts there."""
    if i + 1 >= len(scenes):
        raise EditRefused("The last scene ends where the video does.")
    if not scenes[i]["start"] + SHORTEST_S <= to <= scenes[i + 1]["end"] - SHORTEST_S:
        raise EditRefused(f"A scene must stay at least {SHORTEST_S:g} second long.")
    scenes[i]["end"] = scenes[i + 1]["start"] = to


def apply_edits(
    doc: dict[str, Any], edits: list[dict[str, Any]], beats: list[float]
) -> dict[str, Any]:
    """A new project with the edits made, in order. Nothing is changed when one is refused (the caller keeps the old).
    Ops: set_project (the title is the row's, not here), set_scene, set_cut (`at` seconds), move_cut (`by` beats),
    split (`at`), merge (with the next), set_cast, clear_scenes. Laying the scenes out from the beats is `laid_out`."""
    out = Project.model_validate(doc).model_dump()
    scenes = out["scenes"]
    for e in edits:
        op = e.get("op")
        if op == "set_project":
            for key in ("shape", "style", "start", "end"):
                if key in e:
                    out[key] = e[key]
            if "start" in e or "end" in e:
                a, b = span(out)
                if b - a < SHORTEST_S:
                    raise EditRefused("The chosen part of the song is too short.")
                if scenes:  # the scenes follow the new part: the first and last are cut or grown
                    scenes[:] = [
                        s
                        for s in scenes
                        if s["end"] > a + SHORTEST_S / 2 and s["start"] < b - SHORTEST_S / 2
                    ] or [Scene(id="s1", start=a, end=b).model_dump()]
                    scenes[0]["start"], scenes[-1]["end"] = _grid(a), _grid(b)
        elif op == "set_scene":
            s = scenes[_at(scenes, str(e.get("scene")))]
            for key in SCENE_FIELDS:
                if key in e:
                    s[key] = e[key]
            Scene.model_validate(s)
        elif op == "set_cut":
            i = _at(scenes, str(e.get("scene")))
            _move_cut(scenes, i, snap(float(e.get("at", 0)), beats))
        elif op == "move_cut":
            i = _at(scenes, str(e.get("scene")))
            by = int(e.get("by", 0))
            to = (
                _beats_from(beats, scenes[i]["end"], by)
                if beats
                else _grid(scenes[i]["end"] + by * 0.5)
            )
            _move_cut(scenes, i, to)
        elif op == "split":
            i = _at(scenes, str(e.get("scene")))
            s = scenes[i]
            at = snap(float(e.get("at", (s["start"] + s["end"]) / 2)), beats)
            if not s["start"] + SHORTEST_S <= at <= s["end"] - SHORTEST_S:
                raise EditRefused(f"Both parts must be at least {SHORTEST_S:g} second long.")
            if len(scenes) >= MAX_SCENES:
                raise EditRefused(f"A project has at most {MAX_SCENES} scenes.")
            new = {
                **s,
                "id": _next_id(scenes),
                "start": at,
                "last_picture": None,
                "ends_on_next": False,
            }
            s["end"] = at
            s["ends_on_next"] = False
            scenes.insert(i + 1, new)
        elif op == "merge":
            i = _at(scenes, str(e.get("scene")))
            if i + 1 >= len(scenes):
                raise EditRefused("The last scene has nothing after it to join.")
            if scenes[i + 1]["end"] - scenes[i]["start"] > LONGEST_S + 0.001:
                raise EditRefused(f"Together they would be longer than {LONGEST_S:g} seconds.")
            scenes[i]["end"] = scenes[i + 1]["end"]
            scenes[i]["ends_on_next"] = scenes[i + 1]["ends_on_next"]
            scenes[i]["last_picture"] = scenes[i + 1]["last_picture"]
            del scenes[i + 1]
        elif op == "set_cast":
            out["cast"] = [Person.model_validate(p).model_dump() for p in e.get("cast") or []]
        elif op == "clear_scenes":
            scenes[:] = one_scene(out)
        else:
            raise EditRefused(f"There is no edit called {op!r}.")
    checked = Project.model_validate(out).model_dump()
    found = problems(checked)
    if found:
        raise EditRefused(found[0])
    return checked


def index_words(title: str, doc: dict[str, Any], lyrics: str) -> list[str]:
    """What a project is found by in My creations (ADR-0041): its title, song, style, cast, scenes and lyrics."""
    song = doc.get("song") or {}
    return [
        title, song.get("title", ""), doc.get("style", ""),
        *(f"{p['name']} {p.get('look', '')}" for p in doc.get("cast") or []),
        *(s.get("shows", "") for s in doc.get("scenes") or []), lyrics,
    ]  # fmt: skip
