# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""Music Video's screen's way in (ADR-0112): projects, the song, the timeline's edits with Undo and Redo, and the runs
that make pictures, scenes, the preview and the finished video. The assistant and MCP use the same functions through
`actions.py`."""

import asyncio
from types import SimpleNamespace
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from wasifyai_film.layout import cut_scores
from wasifyai_platform_sdk import Identity, RouteDeps, parse_ids

from wasifyai_musicvideo import document as d
from wasifyai_musicvideo import scenes as sc
from wasifyai_musicvideo.runtime import (
    PRODUCT_ID,
    NotAvailable,
    Refused,
    add_to_search,
    delete_project,
    jobs_for,
    store_for,
    view,
)
from wasifyai_musicvideo.store import NotFound

Setting = Literal["draft", "final", "smooth"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NewProject(Strict):
    title: str = Field("", max_length=200)
    track_id: str | None = Field(None, max_length=64)
    shape: d.Shape = "landscape"
    style: str = Field("", max_length=200)


class ChangeProject(Strict):
    title: str = Field(min_length=1, max_length=200)


class ChooseSong(Strict):
    track_id: str = Field(min_length=1, max_length=64)
    lyrics: str | None = Field(None, max_length=20000)


class LayOut(Strict):
    cut_speed: int = Field(0, ge=-2, le=2)
    empty: bool = Field(False, description="Start empty: even scenes, not cut on the beats.")


class PlanIt(Strict):
    idea: str = Field(
        min_length=3, max_length=600, description="What the video is about, in any language."
    )
    places: list[str] = Field(default_factory=list, max_length=6)
    cast: list[d.Person] | None = Field(
        default=None, max_length=6,
        description="The people of the video, when the idea has any; left out, the project's cast stays.",
    )  # fmt: skip


class Edits(Strict):
    edits: list[dict[str, Any]] = Field(min_length=1, max_length=50)
    note: str = Field("Edited", max_length=200)


class Make(Strict):
    scenes: list[str] | None = Field(None, max_length=200)
    redo: bool = False


class MakeScenes(Make):
    setting: Setting = "draft"


class Finish(Strict):
    setting: Literal["final", "smooth"] = "final"


class Choose(Strict):
    take: str = Field(min_length=1, max_length=64)


class Keep(Strict):
    title: str = Field(min_length=1, max_length=120)


def title_of(given: str, doc: dict[str, Any]) -> str:
    song = doc.get("song") or {}
    return (given or song.get("title") or "My music video")[:200]


async def song_of(deps: RouteDeps, identity: Identity, track_id: str) -> dict[str, Any]:
    """The song of the Library, as a project keeps it."""
    executor = deps.state.actions
    kind = executor.library.get("track") if executor is not None else None
    if kind is None:
        raise Refused("unavailable", "Songs cannot be read here.")
    ctx = SimpleNamespace(deps=deps, actor=identity, executor=executor)
    item = await kind.get(ctx, track_id)
    if item is None:
        raise Refused("not_found", "That song is not in the library.")
    return d.Song(
        track_id=track_id, title=item.title[:200], seconds=float(item.detail.get("seconds") or 0.1)
    ).model_dump()


def edit_project(
    store: Any, row: dict[str, Any], edits: list[dict[str, Any]], note: str
) -> dict[str, Any]:
    """Make the edits as one new revision, or refuse them all."""
    doc = d.apply_edits(row["doc"], edits, row["facts"].get("beats", []))
    store.save_doc(row["id"], doc, note)
    return doc


def build_routes(deps: RouteDeps) -> APIRouter:
    router = APIRouter(prefix="/musicvideo", tags=[PRODUCT_ID])

    def store() -> Any:
        try:
            return store_for(deps.state)
        except NotAvailable as e:
            raise HTTPException(404, str(e)) from None

    def refuse(e: Refused | d.EditRefused) -> HTTPException:
        if isinstance(e, d.EditRefused):
            return HTTPException(409, {"code": "refused", "message": str(e)})
        return HTTPException(409, {"code": e.code, "message": e.message})

    def row_or_404(identity: Identity, item: str) -> dict[str, Any]:
        try:
            return store().get(identity.tenant_id, identity.user_id, item)
        except NotFound:
            raise HTTPException(404, "project not found") from None

    def brief(row: dict[str, Any], identity: Identity) -> dict[str, Any]:
        """A project as the list shows it."""
        doc = row["doc"]
        return {
            "id": row["id"], "title": row["title"], "song": doc.get("song"), "shape": doc.get("shape"),
            "scenes": len(doc.get("scenes") or []), "updated_at": row["updated_at"], "created_at": row["created_at"],
            "run": store().run_of(row["id"]), "live": jobs_for(deps).active(identity) == row["id"],
        }  # fmt: skip

    async def shown(row: dict[str, Any], identity: Identity) -> dict[str, Any]:
        """One project with everything the screen draws: the document, the song's beats and their scores, where each
        scene stands, Undo and Redo, the run, and links to the preview and the finished video."""
        s = store()
        facts = row["facts"]
        owner = (identity.tenant_id, PRODUCT_ID, identity.user_id)
        videos: dict[str, Any] = {}
        now = view(s, row)
        for kind in ("preview", "export"):
            found = s.video_of(row["id"], kind)
            if found:
                parts = sc.pieces(row["doc"], now)
                current = found["mark"] == sc.video_mark(row["doc"], parts, [kind, found["fps"]])
                url = await deps.storage.url_for(owner, found["rel"]) if deps.storage else None
                videos[kind] = {
                    k: found[k]
                    for k in ("seconds", "bytes", "took_s", "empty", "fps", "created_at")
                } | {"url": url, "current": current}
        return {
            **brief(row, identity), "doc": row["doc"], "problems": d.problems(row["doc"]), "span": d.span(row["doc"]),
            "facts": {k: facts.get(k) for k in ("seconds", "bpm", "beats", "downbeats", "sections", "lines", "lines_timed")} if facts else {},
            "scores": cut_scores(facts.get("beats", []), facts.get("downbeats", []), facts.get("sections", []), facts.get("lines")) if facts.get("beats") else [],
            "history": s.history(row["id"]), "view": now, "videos": videos, "exports": s.exports_of(row["id"]),
        }  # fmt: skip

    @router.get("/status")
    async def status(identity: Identity = Depends(deps.identity)) -> dict[str, Any]:
        store()
        tool = deps.state.music_analysis
        jobs = jobs_for(deps)
        return {
            "analysis_ready": bool(tool is not None and tool.ready()),
            "analysis_problem": (tool.problem() if tool is not None else None) or (None if tool is not None else "Finding the beats of a song is not available here."),
            "scenes": await jobs.scenes_ready(identity.tenant_id) if deps.state.actions is not None else {"ready": False, "step": None},
            "pictures": await jobs.readiness("image.generate") if deps.state.actions is not None else {"ready": False, "step": None},
            "running": jobs.active(identity),
        }  # fmt: skip

    @router.get("/projects")
    async def list_projects(
        ids: str | None = Query(None, max_length=4000), limit: int = Query(50, ge=1, le=200),
        identity: Identity = Depends(deps.identity),
    ) -> dict[str, Any]:  # fmt: skip
        rows = await asyncio.to_thread(
            store().list_projects, identity.tenant_id, identity.user_id, parse_ids(ids), limit
        )
        return {"items": [brief(r, identity) for r in rows]}

    @router.post("/projects", status_code=201)
    async def add_project(
        body: NewProject, identity: Identity = Depends(deps.identity)
    ) -> dict[str, Any]:
        doc = {**d.empty(), "shape": body.shape, "style": body.style}
        if body.track_id:
            try:
                doc["song"] = await song_of(deps, identity, body.track_id)
            except Refused as e:
                raise refuse(e) from None
        row = store().add(identity.tenant_id, identity.user_id, title_of(body.title, doc), doc)
        if doc["song"]:
            try:
                jobs_for(deps).start_analyse(identity, row)
            except Refused:
                pass  # busy with another project: the screen offers Find the beats
        await add_to_search(deps.state, identity, row)
        return await shown(row_or_404(identity, row["id"]), identity)

    @router.get("/projects/{item}")
    async def get_project(item: str, identity: Identity = Depends(deps.identity)) -> dict[str, Any]:
        return await shown(row_or_404(identity, item), identity)

    @router.patch("/projects/{item}")
    async def rename_project(
        item: str, body: ChangeProject, identity: Identity = Depends(deps.identity)
    ) -> dict[str, Any]:
        row_or_404(identity, item)
        row = store().rename(identity.tenant_id, identity.user_id, item, body.title)
        await add_to_search(deps.state, identity, row)
        return await shown(row, identity)

    @router.delete("/projects/{item}", status_code=204)
    async def remove_project(item: str, identity: Identity = Depends(deps.identity)) -> None:
        row_or_404(identity, item)
        await delete_project(deps, identity, item)

    # ---- the song and the timeline ----------------------------------------------------------

    @router.post("/projects/{item}/song")
    async def choose_song(
        item: str, body: ChooseSong, identity: Identity = Depends(deps.identity)
    ) -> dict[str, Any]:
        """A new song: the scenes start over, the beats are found again."""
        row = row_or_404(identity, item)
        try:
            song = await song_of(deps, identity, body.track_id)
        except Refused as e:
            raise refuse(e) from None
        store().save_doc(
            item, {**row["doc"], "song": song, "start": 0, "end": 0, "scenes": []}, "New song"
        )
        store().set_facts(item, {"lyrics": body.lyrics} if body.lyrics else {})
        try:
            jobs_for(deps).start_analyse(identity, row_or_404(identity, item))
        except Refused as e:
            raise refuse(e) from None
        return await shown(row_or_404(identity, item), identity)

    @router.post("/projects/{item}/analyse", status_code=202)
    async def analyse(item: str, identity: Identity = Depends(deps.identity)) -> dict[str, Any]:
        try:
            jobs_for(deps).start_analyse(identity, row_or_404(identity, item))
        except Refused as e:
            raise refuse(e) from None
        return await shown(row_or_404(identity, item), identity)

    @router.post("/projects/{item}/layout")
    async def lay_out(
        item: str, body: LayOut, identity: Identity = Depends(deps.identity)
    ) -> dict[str, Any]:
        """Scenes cut on the beats (or even ones, to start empty). What the old scenes had is replaced."""
        row = row_or_404(identity, item)
        if not row["doc"].get("song"):
            raise HTTPException(409, {"code": "no_song", "message": "Choose a song first."})
        if not body.empty and not row["facts"].get("beats"):
            raise HTTPException(
                409, {"code": "no_beats", "message": "Find the beats first, or start empty."}
            )
        scenes = (
            d.one_scene(row["doc"])
            if body.empty
            else d.laid_out(row["doc"], row["facts"], body.cut_speed)
        )
        store().save_doc(
            item,
            {**row["doc"], "scenes": scenes},
            "Started empty" if body.empty else "Scenes on the beats",
        )
        return await shown(row_or_404(identity, item), identity)

    @router.post("/projects/{item}/edits")
    async def edit(
        item: str, body: Edits, identity: Identity = Depends(deps.identity)
    ) -> dict[str, Any]:
        row = row_or_404(identity, item)
        try:
            edit_project(store(), row, body.edits, body.note)
        except d.EditRefused as e:
            raise refuse(e) from None
        except ValueError as e:  # a field that is not allowed
            raise HTTPException(
                409, {"code": "refused", "message": str(e).splitlines()[0]}
            ) from None
        fresh = row_or_404(identity, item)
        await add_to_search(deps.state, identity, fresh)
        return await shown(fresh, identity)

    @router.post("/projects/{item}/undo")
    async def undo(item: str, identity: Identity = Depends(deps.identity)) -> dict[str, Any]:
        row_or_404(identity, item)
        store().step(item, -1)
        return await shown(row_or_404(identity, item), identity)

    @router.post("/projects/{item}/redo")
    async def redo(item: str, identity: Identity = Depends(deps.identity)) -> dict[str, Any]:
        row_or_404(identity, item)
        store().step(item, 1)
        return await shown(row_or_404(identity, item), identity)

    @router.post("/projects/{item}/plan", status_code=202)
    async def plan_it(
        item: str, body: PlanIt, identity: Identity = Depends(deps.identity)
    ) -> dict[str, Any]:
        """Plan it for me: every scene's words from one sentence. Undo takes the whole plan back."""
        try:
            jobs_for(deps).start_plan(
                identity,
                row_or_404(identity, item),
                body.idea,
                [p.strip()[:40] for p in body.places if p.strip()],
                [p.model_dump() for p in body.cast] if body.cast else None,
            )
        except Refused as e:
            raise refuse(e) from None
        return await shown(row_or_404(identity, item), identity)

    # ---- making -------------------------------------------------------------------------------

    @router.post("/projects/{item}/pictures", status_code=202)
    async def pictures(
        item: str, body: Make, identity: Identity = Depends(deps.identity)
    ) -> dict[str, Any]:
        try:
            jobs_for(deps).start_pictures(
                identity, row_or_404(identity, item), body.scenes, body.redo
            )
        except Refused as e:
            raise refuse(e) from None
        return await shown(row_or_404(identity, item), identity)

    @router.get("/projects/{item}/estimate")
    async def estimate(
        item: str, setting: Setting = "draft", scenes: str | None = Query(None, max_length=4000), redo: bool = False,
        identity: Identity = Depends(deps.identity),
    ) -> dict[str, Any]:  # fmt: skip
        only = [x for x in (scenes or "").split(",") if x] or None
        return await jobs_for(deps).estimate(row_or_404(identity, item), setting, only, redo)

    @router.post("/projects/{item}/scenes", status_code=202)
    async def make_scenes(
        item: str, body: MakeScenes, identity: Identity = Depends(deps.identity)
    ) -> dict[str, Any]:
        try:
            await jobs_for(deps).start_scenes(
                identity, row_or_404(identity, item), body.setting, body.scenes, body.redo
            )
        except Refused as e:
            raise refuse(e) from None
        return await shown(row_or_404(identity, item), identity)

    @router.post("/projects/{item}/finish", status_code=202)
    async def finish(
        item: str, body: Finish, identity: Identity = Depends(deps.identity)
    ) -> dict[str, Any]:
        """Remake every scene sharp (final) or sharp and smooth, each with its chosen take's seed: the same scenes."""
        try:
            await jobs_for(deps).start_scenes(
                identity, row_or_404(identity, item), body.setting, keep_seed=True
            )
        except Refused as e:
            raise refuse(e) from None
        return await shown(row_or_404(identity, item), identity)

    @router.post("/projects/{item}/choose")
    async def choose(
        item: str, body: Choose, identity: Identity = Depends(deps.identity)
    ) -> dict[str, Any]:
        row_or_404(identity, item)
        take = store().take(item, body.take)
        if take is None:
            raise HTTPException(404, "take not found")
        store().choose(item, take["scene_id"], take["kind"], take["id"])
        return await shown(row_or_404(identity, item), identity)

    @router.post("/projects/{item}/preview", status_code=202)
    async def preview(item: str, identity: Identity = Depends(deps.identity)) -> dict[str, Any]:
        try:
            jobs_for(deps).start_join(identity, row_or_404(identity, item), "preview")
        except Refused as e:
            raise refuse(e) from None
        return await shown(row_or_404(identity, item), identity)

    @router.post("/projects/{item}/export", status_code=202)
    async def export(item: str, identity: Identity = Depends(deps.identity)) -> dict[str, Any]:
        try:
            jobs_for(deps).start_join(identity, row_or_404(identity, item), "export")
        except Refused as e:
            raise refuse(e) from None
        return await shown(row_or_404(identity, item), identity)

    @router.post("/projects/{item}/keep")
    async def keep(
        item: str, body: Keep, identity: Identity = Depends(deps.identity)
    ) -> dict[str, Any]:
        """The finished video into Your videos."""
        try:
            video_id = await jobs_for(deps).keep_export(
                identity, row_or_404(identity, item), body.title
            )
        except Refused as e:
            raise refuse(e) from None
        return {"video_id": video_id, **await shown(row_or_404(identity, item), identity)}

    @router.post("/projects/{item}/stop")
    async def stop(item: str, identity: Identity = Depends(deps.identity)) -> dict[str, Any]:
        row_or_404(identity, item)
        await jobs_for(deps).stop_and_wait(identity, item)
        return await shown(row_or_404(identity, item), identity)

    return router
