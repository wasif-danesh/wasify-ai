# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""What Music Video can do, for the action catalogue (ADR-0068, ADR-0112): start a project from a song, change its
timeline, make its pictures and scenes, finish them, join the preview and the finished video and keep it in Your
videos, and projects as a kind of creation. Every making action asks first wherever it comes from (`costly`), and each
waits for its run and says what was made."""

import asyncio
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from wasifyai_platform_sdk.actions import (
    CHAT,
    Action,
    ActionContext,
    CallBinding,
    LibraryItem,
    LibraryKind,
    Outcome,
    need_product,
)
from wasifyai_platform_sdk.actions.helpers import need_deps

from wasifyai_musicvideo import document as d
from wasifyai_musicvideo import scenes as sc
from wasifyai_musicvideo.routes import edit_project, song_of, title_of
from wasifyai_musicvideo.runtime import (
    KIND,
    PRODUCT_ID,
    Refused,
    add_to_search,
    delete_project,
    jobs_for,
    read_video,
    store_for,
    view,
)
from wasifyai_musicvideo.store import NotFound

HERE = need_product(PRODUCT_ID)
SAMPLE_TRACK = "0b7c1f9e-0000-4000-8000-000000000000"
SAMPLE_PROJECT = "2a9c3d4e5f60718293a4b5c6d7e8f901"
GONE = "That project is not in the library."
Setting = Literal["draft", "final", "smooth"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NewIn(Strict):
    track_id: str = Field(min_length=1, max_length=64, description="The song in the library.")
    title: str = Field(
        "",
        max_length=200,
        description="What the project is called; the song's title when left out.",
    )
    shape: d.Shape = Field("landscape", description="landscape (16:9), portrait (9:16) or square.")
    style: str = Field(
        "",
        max_length=200,
        description="A look for every picture, such as 'warm film photo, golden hour'.",
    )
    start: float = Field(0, ge=0, description="Use the song from this second.")
    end: float = Field(0, ge=0, description="Use the song up to this second; 0 is its end.")
    cut_speed: int = Field(0, ge=-2, le=2, description="-2 few long scenes ... +2 many short ones.")
    lyrics: str | None = Field(
        None, max_length=20000, description="The words of the song, when it was not made here."
    )


class CastPerson(Strict):
    name: str = Field(min_length=1, max_length=60, description="What the person is called.")
    look: str = Field(default="", max_length=240, description="How they look, in a few words.")


class PlanIn(Strict):
    project_id: str = Field(min_length=1, max_length=64)
    idea: str = Field(
        min_length=3, max_length=600, description="What the video is about, in any language."
    )
    places: list[str] = Field(
        default_factory=list,
        max_length=6,
        description="Where it happens, in order; the model suggests some when left out.",
    )
    cast: list[CastPerson] = Field(
        default_factory=list, max_length=6,
        description=(
            "The people the idea is about, each with a short name and how they look (for 'a woman walks on the "
            "beach': name 'Woman', look 'a woman in her thirties, long dark hair, white dress'). Only the cast can "
            "be in a scene. Left empty, the project's cast stays."
        ),
    )  # fmt: skip


class ProjectIn(Strict):
    project_id: str = Field(min_length=1, max_length=64)


class EditIn(ProjectIn):
    edits: list[dict[str, Any]] = Field(
        min_length=1, max_length=50,
        description=(
            "Edits in order, all or none: {op: set_scene, scene, shows?, who?, camera?, picture?, last_picture?, "
            "ends_on_next?, sound?: {kind: song|track|speech|silence, id?, start?, under?}, fit?: fill|fit, "
            "anchor?: center|top|bottom|left|right}; {op: set_cut, scene, at}; {op: move_cut, scene, by} (beats); "
            "{op: split, scene, at?}; {op: merge, scene}; {op: set_cast, cast: [{name, look, pictures}]}; "
            "{op: set_project, shape?, style?, start?, end?}."
        ),
    )  # fmt: skip


class MakeIn(ProjectIn):
    scenes: list[str] | None = Field(
        None, max_length=200, description="Only these scenes; all that need it when left out."
    )
    redo: bool = Field(
        False, description="Make again what is out of date (or, with scenes, those scenes)."
    )


class ScenesIn(MakeIn):
    setting: Setting = Field(
        "draft",
        description="draft (quick, half size), final (sharp) or smooth (sharp, 48 frames a second).",
    )


class FinishIn(ProjectIn):
    setting: Literal["final", "smooth"] = "final"


class ChooseIn(ProjectIn):
    take_id: str = Field(min_length=1, max_length=64)


class ExportIn(ProjectIn):
    title: str = Field(
        "", max_length=120, description="The name in Your videos; the project's when left out."
    )


class ProjectOut(BaseModel):
    project_id: str
    uri: str
    title: str
    scenes: int
    problems: list[str] = []


class ReadOut(ProjectOut):
    song: dict[str, Any] | None
    shape: str
    style: str
    cast: list[dict[str, Any]]
    timeline: list[dict[str, Any]]
    missing_pictures: int
    missing_scenes: int
    out_of_date: int
    run: dict[str, Any] | None


class MadeOut(BaseModel):
    project_id: str
    made: int
    failed: int
    message: str | None = None


class ExportOut(BaseModel):
    project_id: str
    video_id: str
    uri: str
    seconds: float


def _item(row: dict[str, Any]) -> LibraryItem:
    doc = row["doc"]
    return LibraryItem(
        kind=KIND, id=row["id"], title=row["title"][:120], created_at=row["created_at"],
        detail={"scenes": len(doc.get("scenes") or []), "song": (doc.get("song") or {}).get("title"), "shape": doc.get("shape")},
    )  # fmt: skip


def _row(ctx: ActionContext, project: str) -> dict[str, Any] | None:
    try:
        return store_for(need_deps(ctx).state).get(ctx.actor.tenant_id, ctx.actor.user_id, project)
    except NotFound:
        return None


def _out(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "project_id": row["id"], "uri": f"wasify://creation/{KIND}/{row['id']}", "title": row["title"],
        "scenes": len(row["doc"]["scenes"]), "problems": d.problems(row["doc"]),
    }  # fmt: skip


async def _wait(ctx: ActionContext, item: str) -> dict[str, Any]:
    """Wait for the run just started; stopping the action stops it. Returns how it ended."""
    deps = need_deps(ctx)
    jobs = jobs_for(deps)
    try:
        await jobs.wait(ctx.actor, item)
    except asyncio.CancelledError:
        await jobs.stop_and_wait(ctx.actor, item)
        raise
    return store_for(deps.state).run_of(item) or {}


def _ended(item: str, run: dict[str, Any], what: str) -> Outcome:
    made, failed = (
        int(run.get("finished", 0)) - int(run.get("failed", 0)),
        int(run.get("failed", 0)),
    )
    out = {"project_id": item, "made": made, "failed": failed, "message": run.get("error")}
    if run.get("status") == "done":
        return Outcome.ok(
            out, f"{made} {what} made." + (f" {failed} could not be made." if failed else "")
        )
    return Outcome.ok(
        out, run.get("error") or f"It stopped after {made} {what}. What was made is kept."
    )


async def _new(p: NewIn, ctx: ActionContext) -> Outcome:
    deps = need_deps(ctx)
    store, jobs = store_for(deps.state), jobs_for(deps)
    try:
        song = await song_of(deps, ctx.actor, p.track_id)
    except Refused as e:
        return Outcome.refused(e.message, e.code)
    doc = {
        **d.empty(),
        "song": song,
        "shape": p.shape,
        "style": p.style,
        "start": p.start,
        "end": p.end,
    }
    a, b = d.span(doc)
    if b - a < d.SHORTEST_S:
        return Outcome.refused("That part of the song is too short.", "too_short")
    row = store.add(ctx.actor.tenant_id, ctx.actor.user_id, title_of(p.title, doc), doc)
    if p.lyrics:
        store.set_facts(row["id"], {"lyrics": p.lyrics})
    try:
        jobs.start_analyse(ctx.actor, store.get(ctx.actor.tenant_id, ctx.actor.user_id, row["id"]))
        run = await _wait(ctx, row["id"])
    except Refused as e:
        store.delete(ctx.actor.tenant_id, ctx.actor.user_id, row["id"])
        return Outcome.refused(e.message, e.code)
    fresh = store.get(ctx.actor.tenant_id, ctx.actor.user_id, row["id"])
    beats = run.get("status") == "done" and fresh["facts"].get("beats")
    scenes = (
        d.laid_out(fresh["doc"], fresh["facts"], p.cut_speed)
        if beats
        else d.one_scene(fresh["doc"])
    )
    store.save_doc(
        row["id"],
        {**fresh["doc"], "scenes": scenes},
        "Scenes on the beats" if beats else "Started empty",
    )
    fresh = store.get(ctx.actor.tenant_id, ctx.actor.user_id, row["id"])
    await add_to_search(deps.state, ctx.actor, fresh)
    note = (
        ""
        if beats
        else f" The beats could not be found ({run.get('error') or 'no analysis'}), so the scenes are even."
    )
    return Outcome.ok(
        _out(fresh),
        f'The project "{fresh["title"]}" has {len(scenes)} scenes over {b - a:.0f} seconds of the song.{note} '
        "Nothing has been made yet: say what each scene shows, then make the pictures and the scenes.",
    )


async def _read(p: ProjectIn, ctx: ActionContext) -> Outcome:
    row = _row(ctx, p.project_id)
    if row is None:
        return Outcome.refused(GONE, "not_found")
    store = store_for(need_deps(ctx).state)
    now = view(store, row)
    timeline = [
        {"scene": s["id"], "start": s["start"], "end": s["end"], "shows": s["shows"], "who": s["who"],
         "sound": s["sound"]["kind"], "has_picture": bool(now["scenes"][s["id"]]["picture"]),
         "clip": (now["scenes"][s["id"]]["clip"] or {}).get("setting")}
        for s in row["doc"]["scenes"]
    ]  # fmt: skip
    doc = row["doc"]
    return Outcome.ok(
        {
            **_out(row), "song": doc.get("song"), "shape": doc["shape"], "style": doc["style"], "cast": doc["cast"],
            "timeline": timeline, "missing_pictures": len(now["no_picture"]), "missing_scenes": len(now["no_clip"]),
            "out_of_date": len(now["out_of_date"]), "run": store.run_of(row["id"]),
        },
        f'"{row["title"]}" has {len(timeline)} scenes; {len(now["no_picture"])} need a picture and {len(now["no_clip"])} need their clip.',
    )  # fmt: skip


async def _edit(p: EditIn, ctx: ActionContext) -> Outcome:
    deps = need_deps(ctx)
    row = _row(ctx, p.project_id)
    if row is None:
        return Outcome.refused(GONE, "not_found")
    try:
        edit_project(store_for(deps.state), row, p.edits, "Changed by the assistant")
    except d.EditRefused as e:
        return Outcome.refused(str(e), "bad_edit")
    except ValueError as e:
        return Outcome.refused(str(e).splitlines()[0], "bad_edit")
    fresh = store_for(deps.state).get(ctx.actor.tenant_id, ctx.actor.user_id, p.project_id)
    await add_to_search(deps.state, ctx.actor, fresh)
    return Outcome.ok(
        _out(fresh), f"The project was changed. It has {len(fresh['doc']['scenes'])} scenes."
    )


async def _undo(p: ProjectIn, ctx: ActionContext) -> Outcome:
    deps = need_deps(ctx)
    if _row(ctx, p.project_id) is None:
        return Outcome.refused(GONE, "not_found")
    if not store_for(deps.state).step(p.project_id, -1):
        return Outcome.refused("There is nothing to undo.", "nothing_to_undo")
    fresh = store_for(deps.state).get(ctx.actor.tenant_id, ctx.actor.user_id, p.project_id)
    await add_to_search(deps.state, ctx.actor, fresh)
    return Outcome.ok(_out(fresh), "The last change was taken back.")


async def _plan(p: PlanIn, ctx: ActionContext) -> Outcome:
    row = _row(ctx, p.project_id)
    if row is None:
        return Outcome.refused(GONE, "not_found")
    try:
        jobs_for(need_deps(ctx)).start_plan(
            ctx.actor, row, p.idea, [x.strip()[:40] for x in p.places if x.strip()],
            [x.model_dump() for x in p.cast] or None,
        )  # fmt: skip
    except Refused as e:
        return Outcome.refused(e.message, e.code)
    run = await _wait(ctx, row["id"])
    if run.get("status") != "done":
        return Outcome.error(run.get("error") or "The plan could not be written.", "failed")
    fresh = store_for(need_deps(ctx).state).get(ctx.actor.tenant_id, ctx.actor.user_id, row["id"])
    return Outcome.ok(
        _out(fresh),
        f'Every scene of "{fresh["title"]}" says what it shows now. Nothing is made yet; it can be changed or undone in Music Video.',
    )


async def _pictures(p: MakeIn, ctx: ActionContext) -> Outcome:
    row = _row(ctx, p.project_id)
    if row is None:
        return Outcome.refused(GONE, "not_found")
    try:
        jobs_for(need_deps(ctx)).start_pictures(ctx.actor, row, p.scenes, p.redo)
    except Refused as e:
        return Outcome.refused(e.message, e.code)
    return _ended(row["id"], await _wait(ctx, row["id"]), "pictures")


async def _scenes(p: ScenesIn, ctx: ActionContext) -> Outcome:
    row = _row(ctx, p.project_id)
    if row is None:
        return Outcome.refused(GONE, "not_found")
    try:
        await jobs_for(need_deps(ctx)).start_scenes(ctx.actor, row, p.setting, p.scenes, p.redo)
    except Refused as e:
        return Outcome.refused(e.message, e.code)
    return _ended(row["id"], await _wait(ctx, row["id"]), "scenes")


async def _finish(p: FinishIn, ctx: ActionContext) -> Outcome:
    row = _row(ctx, p.project_id)
    if row is None:
        return Outcome.refused(GONE, "not_found")
    try:
        await jobs_for(need_deps(ctx)).start_scenes(ctx.actor, row, p.setting, keep_seed=True)
    except Refused as e:
        return Outcome.refused(e.message, e.code)
    return _ended(row["id"], await _wait(ctx, row["id"]), "scenes")


async def _choose(p: ChooseIn, ctx: ActionContext) -> Outcome:
    row = _row(ctx, p.project_id)
    if row is None:
        return Outcome.refused(GONE, "not_found")
    store = store_for(need_deps(ctx).state)
    take = store.take(row["id"], p.take_id)
    if take is None:
        return Outcome.refused("That take is not in this project.", "not_found")
    store.choose(row["id"], take["scene_id"], take["kind"], take["id"])
    return Outcome.ok(_out(row), f"That {take['kind']} is used for its scene now.")


async def _preview(p: ProjectIn, ctx: ActionContext) -> Outcome:
    row = _row(ctx, p.project_id)
    if row is None:
        return Outcome.refused(GONE, "not_found")
    try:
        jobs_for(need_deps(ctx)).start_join(ctx.actor, row, "preview")
    except Refused as e:
        return Outcome.refused(e.message, e.code)
    run = await _wait(ctx, row["id"])
    if run.get("status") != "done":
        return Outcome.error(run.get("error") or "The preview could not be joined.", "failed")
    return Outcome.ok({**_out(row)}, "The preview is ready in Music Video.")


async def _export(p: ExportIn, ctx: ActionContext) -> Outcome:
    deps = need_deps(ctx)
    row = _row(ctx, p.project_id)
    if row is None:
        return Outcome.refused(GONE, "not_found")
    jobs = jobs_for(deps)
    try:
        jobs.start_join(ctx.actor, row, "export")
    except Refused as e:
        return Outcome.refused(e.message, e.code)
    run = await _wait(ctx, row["id"])
    if run.get("status") != "done":
        return Outcome.error(run.get("error") or "The video could not be made.", "failed")
    try:
        video = await jobs.keep_export(ctx.actor, row, p.title or row["title"])
    except Refused as e:
        return Outcome.refused(e.message, e.code)
    a, b = d.span(row["doc"])
    return Outcome.ok(
        {
            "project_id": row["id"],
            "video_id": video,
            "uri": f"wasify://creation/video/{video}",
            "seconds": round(b - a, 1),
        },
        f'"{p.title or row["title"]}" is saved to Your videos.',
    )


async def _read_video(ctx: ActionContext, item_id: str) -> bytes | None:
    """The project's finished video, for the video product to keep (musicvideo.export)."""
    if _row(ctx, item_id) is None:
        return None
    deps = need_deps(ctx)
    return await read_video(deps, store_for(deps.state), ctx.actor, item_id)


async def _list(ctx: ActionContext, limit: int) -> list[LibraryItem]:
    rows = await asyncio.to_thread(
        store_for(need_deps(ctx).state).list_projects,
        ctx.actor.tenant_id,
        ctx.actor.user_id,
        None,
        limit,
    )
    return [_item(r) for r in rows]


async def _get(ctx: ActionContext, item_id: str) -> LibraryItem | None:
    row = _row(ctx, item_id)
    return _item(row) if row else None


async def _delete(ctx: ActionContext, item_id: str) -> bool:
    return await delete_project(need_deps(ctx), ctx.actor, item_id)


async def _rename(ctx: ActionContext, item_id: str, name: str) -> bool:
    deps = need_deps(ctx)
    try:
        row = store_for(deps.state).rename(ctx.actor.tenant_id, ctx.actor.user_id, item_id, name)
    except NotFound:
        return False
    await add_to_search(deps.state, ctx.actor, row)
    return True


TIME = (
    "On a 64 GB Mac a 5 s scene takes a few minutes as a draft and 12 to 14 minutes final; a 3-minute song is hours "
    "of work, so make drafts first and finish once they are right."
)


def actions() -> list[Action]:
    return [
        Action(
            id="musicvideo.new", title="Start a music video",
            summary="Start a Music Video project from a song of the library: its scenes cut on the beats.",
            description=(
                "Start a music video of a song in the library (or a part of it, start to end): the beats and the sung "
                "lines are found, then the song is cut into scenes on its downbeats and sections, each up to 5 "
                "seconds. Nothing is made yet. Use it when the person wants a music video where the singer and the "
                "dancers move to the real song; then say what each scene shows with musicvideo.edit."
            ),
            input=NewIn, output=ProjectOut, examples=({"track_id": SAMPLE_TRACK, "title": "Dawn drive"},),
            effect="make", flags=("private",), requires=(HERE,), long=True, product=PRODUCT_ID,
            bind=CallBinding(_new), ui="musicvideo",
        ),
        Action(
            id="musicvideo.plan", title="Plan a music video for me",
            summary="Write what every scene shows, who is in it and its camera, from one sentence.",
            description=(
                "Plan it for me: from one sentence (any language) the chosen chat model writes what every scene of a "
                "Music Video project shows, who of the cast is in it and its camera, following the song's sections "
                "and words; the singer's close ups fall where a line is sung. The scenes keep their times, sounds and "
                "pictures. Only the cast can be in a scene: when the idea has people and the project has no cast, give them "
                "in `cast`. Nothing is made. About a minute with an 8B chat model. One Undo takes it back."
            ),
            input=PlanIn, output=ProjectOut, examples=({"project_id": SAMPLE_PROJECT, "idea": "A woman drives home along the coast at dawn", "cast": [{"name": "Mira", "look": "a woman in her thirties, short dark hair"}]},),
            effect="change", flags=("private",), requires=(HERE, CHAT), long=True, product=PRODUCT_ID,
            bind=CallBinding(_plan), ui="musicvideo",
        ),
        Action(
            id="musicvideo.read", title="Read a music video project",
            summary="The timeline of a Music Video project: its scenes, what each shows and what is made.",
            description="Read a Music Video project: its song, shape, style, cast and every scene with its time, what it shows, its sound and whether its picture and clip are made.",
            input=ProjectIn, output=ReadOut, examples=({"project_id": SAMPLE_PROJECT},),
            effect="read", requires=(HERE,), product=PRODUCT_ID, bind=CallBinding(_read), ui="musicvideo",
        ),
        Action(
            id="musicvideo.edit", title="Change a music video's timeline",
            summary="Change scenes: what they show, who is in them, their cuts, pictures, sound and framing.",
            description=(
                "Change a Music Video project: what a scene shows (any language), who of the cast is in it, its "
                "picture or last picture (pictures of the library), whether it ends on the next scene's picture, its "
                "sound (the song, another song, a speech, or silence), how it fits the frame; move a cut to a time or "
                "by beats, split or join scenes, set the cast. Scenes always cover the chosen part of the song and are "
                "1 to 10 seconds. Each call can be undone."
            ),
            input=EditIn, output=ProjectOut,
            examples=({"project_id": SAMPLE_PROJECT, "edits": [{"op": "set_scene", "scene": "s1", "shows": "She sings at a window at dawn", "who": ["Mira"]}]},),
            effect="change", requires=(HERE,), product=PRODUCT_ID, bind=CallBinding(_edit), ui="musicvideo",
        ),
        Action(
            id="musicvideo.undo", title="Undo a music video change",
            summary="Take back the last change to a Music Video project.",
            description="Take back the last change to a Music Video project's timeline, cast or settings.",
            input=ProjectIn, output=ProjectOut, examples=({"project_id": SAMPLE_PROJECT},),
            effect="change", requires=(HERE,), product=PRODUCT_ID, bind=CallBinding(_undo), ui="musicvideo",
        ),
        Action(
            id="musicvideo.make_pictures", title="Make a music video's pictures",
            summary="Make the picture every scene starts from. Costly: one picture a scene.",
            description=(
                "Make the first picture of every scene that has none (or of the scenes named), as one job; people of "
                "the cast with words but no pictures get two portraits first so every scene shows the same face. "
                "About 35 to 40 seconds a picture on a Mac. Each is saved as it is made."
            ),
            input=MakeIn, output=MadeOut, examples=({"project_id": SAMPLE_PROJECT},),
            effect="make", flags=("private", "costly"), requires=(HERE,), long=True, product=PRODUCT_ID,
            bind=CallBinding(_pictures), ui="musicvideo",
        ),
        Action(
            id="musicvideo.make_scenes", title="Make a music video's scenes",
            summary="Make each scene move and sing to its slice of the song. Costly: minutes per scene.",
            description=(
                "Make the clip of every scene that has a picture and no clip at this setting (or of the scenes named): "
                "the picture moves and sings to the scene's own slice of the song, so lips and motion follow the real "
                f"music. {TIME} Each scene is saved as it is made; stopping keeps them."
            ),
            input=ScenesIn, output=MadeOut, examples=({"project_id": SAMPLE_PROJECT, "setting": "draft"},),
            effect="make", flags=("private", "costly"), requires=(HERE,), long=True, product=PRODUCT_ID,
            bind=CallBinding(_scenes), ui="musicvideo",
        ),
        Action(
            id="musicvideo.finish", title="Finish a music video's scenes",
            summary="Remake the chosen drafts sharp (final) or sharp and smooth: the same scenes.",
            description=(
                f"Remake every scene at final (sharp, twice the size) or smooth (also 48 frames a second), each with "
                f"its chosen take's seed, so each is the same scene as its draft. {TIME}"
            ),
            input=FinishIn, output=MadeOut, examples=({"project_id": SAMPLE_PROJECT, "setting": "final"},),
            effect="make", flags=("private", "costly"), requires=(HERE,), long=True, product=PRODUCT_ID,
            bind=CallBinding(_finish), ui="musicvideo",
        ),
        Action(
            id="musicvideo.choose_take", title="Choose a scene's take",
            summary="Use another picture or clip that was made for a scene.",
            description="Choose which of the pictures or clips made for a scene of a Music Video project is used.",
            input=ChooseIn, output=ProjectOut, examples=({"project_id": SAMPLE_PROJECT, "take_id": "5" * 32},),
            effect="change", requires=(HERE,), product=PRODUCT_ID, bind=CallBinding(_choose), ui="musicvideo",
        ),
        Action(
            id="musicvideo.preview", title="Preview a music video",
            summary="Join the pictures and the scenes made so far over the song, small and quick.",
            description="Join what a Music Video project has so far (each scene's clip, else its picture, else black) over the song, small and quick, to watch it whole. A minute or two.",
            input=ProjectIn, output=ProjectOut, examples=({"project_id": SAMPLE_PROJECT},),
            effect="make", flags=("private",), requires=(HERE,), long=True, product=PRODUCT_ID,
            bind=CallBinding(_preview), ui="musicvideo",
        ),
        Action(
            id="musicvideo.export", title="Export a music video",
            summary="Make the finished music video with its song and keep it in Your videos.",
            description=(
                "Join every scene's chosen clip at full size over the original song (with any scene's own sound mixed "
                "in) and save it to Your videos as a new video. Every scene needs its clip first. A few minutes."
            ),
            input=ExportIn, output=ExportOut, examples=({"project_id": SAMPLE_PROJECT, "title": "Dawn drive"},),
            effect="make", flags=("private",), requires=(HERE,), long=True, product=PRODUCT_ID,
            bind=CallBinding(_export), ui="musicvideo",
        ),
    ]  # fmt: skip


def library_kinds() -> list[LibraryKind]:
    return [
        LibraryKind(
            KIND, PRODUCT_ID, "music video project", _list, _get, _delete, _rename, read=_read_video
        )
    ]


__all__ = ["actions", "library_kinds", "sc"]
