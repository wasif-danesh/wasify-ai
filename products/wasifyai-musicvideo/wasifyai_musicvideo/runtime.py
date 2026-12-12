# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""Music Video at run time (ADR-0112): one run at a time for a person, each a task whose children are the other
products' own actions, so every picture and every clip is an item of the Library like any other (searchable, with
its "Made with", ADR-0111). Each take is saved the moment it is made: stopping, a crash or closing the app loses only
the one under way, and going on makes only what is missing.

Runs: `analyse` (the song's beats and lines, through the voice product's `music.analyse`), `pictures` (the image
product), `scenes` (the video product's `video.animate_audio`, at draft, final or smooth), `finish` (the chosen
drafts remade sharp with their own seeds), `preview` (pictures and clips joined over the song, small and quick) and
`export` (the finished video at full size, with the soundtrack mixed)."""

import asyncio
import logging
import shutil
import tempfile
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import imageio_ffmpeg
from wasifyai_film import stills
from wasifyai_film.cut import SIZES, render_command
from wasifyai_film.preview import PREVIEW_SIZES, run_ffmpeg
from wasifyai_film.writer import PlanWriter, WriterFailed
from wasifyai_platform_sdk import Identity, RouteDeps, RunContext, search_text, set_context
from wasifyai_platform_sdk.context import reset_context

from wasifyai_musicvideo import scenes as sc
from wasifyai_musicvideo.document import EditRefused, apply_edits, index_words, span
from wasifyai_musicvideo.plan import plan_scenes, read_idea
from wasifyai_musicvideo.soundtrack import soundtrack_command
from wasifyai_musicvideo.store import MusicVideoStore

log = logging.getLogger(__name__)

PRODUCT_ID = "wasifyai-musicvideo"
KIND = "musicvideo_project"
FFMPEG_TIMEOUT_S = 3600
GIVE_UP_AFTER = 3  # takes that fail in a row: something is wrong, so stop and say what


class NotAvailable(Exception):
    """This deployment has no Music Video yet (desktop first; the web is stage MU7)."""


class Refused(Exception):
    """A request that cannot be done now, with the sentence the person is shown."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


# where a scene's model is chosen, when the one chosen cannot make one (MU7)
CHOOSE_LTX = (
    "Choose LTX-2.5 for Video: on this computer, or LTX-2.5 Fast or Pro in the model button's Cloud "
    "tab (on the web, an admin chooses it in Admin › Media)."
)


def store_for(state: Any) -> MusicVideoStore:
    existing = state.musicvideo_store
    if existing is not None:
        return existing
    if not state.desktop_dir:
        raise NotAvailable("Music Video is on the desktop app for now.")
    state.musicvideo_store = MusicVideoStore.in_folder(Path(state.desktop_dir) / "musicvideo")
    return state.musicvideo_store


def jobs_for(deps: RouteDeps) -> "Jobs":
    if deps.state.musicvideo_jobs is None:
        deps.state.musicvideo_jobs = Jobs(deps)
    return deps.state.musicvideo_jobs


def lyrics_of(row: dict[str, Any]) -> str:
    return " ".join(x.get("text", "") for x in row["facts"].get("lines", []))


async def add_to_search(state: Any, identity: Identity, row: dict[str, Any]) -> None:
    """Make a project searchable by its words (ADR-0041): best effort, never fails the request."""
    index = state.creation_index
    if index is None:
        return
    try:
        words = index_words(row["title"], row["doc"], lyrics_of(row))
        await index.index(
            identity.tenant_id, PRODUCT_ID, identity.user_id, KIND, row["id"], search_text(*words)
        )
    except Exception:
        log.warning("the project could not be added to search", exc_info=True)


def free_bytes(folder: Any) -> int:
    return shutil.disk_usage(folder).free


def view(store: MusicVideoStore, row: dict[str, Any]) -> dict[str, Any]:
    return sc.scene_view(row["doc"], store.takes_of(row["id"]), store.chosen_of(row["id"]))


def lengths(row: dict[str, Any]) -> dict[str, float]:
    return {s["id"]: sc.length(s) for s in row["doc"]["scenes"]}


class Jobs:
    """One run at a time for a person; the desktop has one person."""

    def __init__(self, deps: RouteDeps):
        self._deps = deps
        self._jobs: dict[str, tuple[str, asyncio.Task[None]]] = {}

    def store(self) -> MusicVideoStore:
        return store_for(self._deps.state)

    @staticmethod
    def _who(identity: Identity) -> str:
        return f"{identity.tenant_id}/{identity.user_id}"

    def active(self, identity: Identity) -> str | None:
        job = self._jobs.get(self._who(identity))
        return job[0] if job and not job[1].done() else None

    async def wait(self, identity: Identity, item: str) -> None:
        job = self._jobs.get(self._who(identity))
        if job and job[0] == item and not job[1].done():
            await asyncio.shield(job[1])

    async def stop_and_wait(self, identity: Identity, item: str) -> None:
        job = self._jobs.get(self._who(identity))
        if job and job[0] == item and not job[1].done():
            job[1].cancel()
            await asyncio.gather(job[1], return_exceptions=True)

    def _begin(
        self,
        identity: Identity,
        item: str,
        kind: str,
        stage: str,
        total: int,
        work: Callable[[], Awaitable[None]],
    ) -> None:
        if self.active(identity) is not None:
            raise Refused(
                "busy", "Something is being made for a project. Wait for it, or stop it first."
            )
        store = self.store()
        store.begin_run(item, kind, stage, total)

        async def run() -> None:
            token = set_context(RunContext(identity.tenant_id, PRODUCT_ID, identity.user_id))
            try:
                await work()
                found = store.run_of(item)
                if found and found["status"] == "running":
                    store.end_run(item, "done", None)
            except asyncio.CancelledError:
                if not getattr(self._deps.state, "closing", False):
                    store.end_run(item, "stopped", None)
                raise
            except Refused as e:
                store.end_run(item, "failed", e.message)
            except Exception:
                log.exception("a Music Video run failed")
                store.end_run(item, "failed", "It stopped on a problem. What was made is kept.")
            finally:
                reset_context(token)

        self._jobs[self._who(identity)] = (item, asyncio.create_task(run()))

    def _executor(self) -> Any:
        executor = self._deps.state.actions
        if executor is None:
            raise Refused("unavailable", "Nothing can be made here.")
        return executor

    async def _act(self, identity: Identity, name: str, params: dict[str, Any]) -> Any:
        return await self._executor().run_action(
            name, params, "window", actor=identity, person_approved=True
        )

    def _row(self, identity: Identity, item: str) -> dict[str, Any]:
        return self.store().get(identity.tenant_id, identity.user_id, item)

    async def readiness(self, action_id: str) -> dict[str, Any]:
        """Whether what an action needs is here: the same words its own screen gives."""
        executor = self._executor()
        action = executor.registry.get(action_id)
        if action is None:
            return {"ready": False, "step": "This cannot be made here."}
        found = await executor.readiness(action)
        return {"ready": found.state == "ready", "step": found.step or found.reason or None}

    # ---- the song ----------------------------------------------------------------------------

    def start_analyse(self, identity: Identity, row: dict[str, Any]) -> None:
        if not row["doc"].get("song"):
            raise Refused("no_song", "Choose a song first.")
        self._begin(
            identity,
            row["id"],
            "analyse",
            "Finding the beats and the words",
            1,
            lambda: self._analyse(identity, row["id"]),
        )

    async def _analyse(self, identity: Identity, item: str) -> None:
        row = self._row(identity, item)
        params: dict[str, Any] = {"track_id": row["doc"]["song"]["track_id"]}
        if row["facts"].get("lyrics") is not None:
            params["lyrics"] = row["facts"]["lyrics"]
        done = await self._act(identity, "music.analyse", params)
        if done.status != "ok":
            raise Refused("not_made", done.text or "The beats of the song could not be found.")
        facts = {
            **done.output,
            **({"lyrics": row["facts"]["lyrics"]} if "lyrics" in row["facts"] else {}),
        }
        self.store().set_facts(item, facts)
        self.store().run_progress(item, "", 1)
        await add_to_search(self._deps.state, identity, self._row(identity, item))

    # ---- Plan it for me -----------------------------------------------------------------------

    def start_plan(
        self, identity: Identity, row: dict[str, Any], idea: str, places: list[str],
        cast: list[dict[str, Any]] | None = None,
    ) -> None:  # fmt: skip
        """Fill every scene's words from one sentence, with the person's chosen chat model. `cast`, when given, becomes
        the project's cast in the same change (so one Undo takes both back): the writer puts only the cast in scenes."""
        if not row["doc"]["scenes"]:
            raise Refused("no_scenes", "Cut the song into scenes first.")
        caps = (self._deps.state.caps or {}).get(PRODUCT_ID)
        if caps is None:
            raise Refused("needs_setup", "Choose a chat model first: it writes the plan.")
        self._begin(
            identity,
            row["id"],
            "plan",
            "Writing the plan",
            1,
            lambda: self._plan(identity, row["id"], idea, places, cast),
        )

    async def _plan(
        self, identity: Identity, item: str, idea: str, places: list[str],
        cast: list[dict[str, Any]] | None = None,
    ) -> None:  # fmt: skip
        store = self.store()
        caps = self._deps.state.caps[PRODUCT_ID]

        async def ask(system: str, prompt: str, schema: dict[str, Any]) -> str:
            return await caps.text.complete("chat", system, prompt, schema)

        saved: dict[str, Any] = {}
        writer = PlanWriter(ask, saved, lambda step, data: None, lambda step, asked, said: None)
        row = self._row(identity, item)
        store.run_progress(item, "Reading the idea")
        found, light = await read_idea(ask, idea)
        if not cast and not row["doc"]["cast"]:
            cast = found
        people = [{"op": "set_cast", "cast": cast}] if cast else []
        doc_now = {**row["doc"], "cast": cast} if cast else row["doc"]
        try:
            edits = await plan_scenes(
                writer, doc_now, row["facts"], idea, places, lambda stage, _share: store.run_progress(item, stage), light,
            )  # fmt: skip
        except WriterFailed as e:
            raise Refused("not_made", str(e)) from None
        fresh = self._row(
            identity, item
        )  # the scenes may have been changed meanwhile: only those that are still there
        ids = {s["id"] for s in fresh["doc"]["scenes"]}
        try:
            doc = apply_edits(
                fresh["doc"],
                people + [e for e in edits if e["scene"] in ids],
                fresh["facts"].get("beats", []),
            )
        except EditRefused as e:
            raise Refused("not_made", str(e)) from None
        store.save_doc(item, doc, "Planned from an idea")
        store.run_progress(item, "", 1)
        await add_to_search(self._deps.state, identity, self._row(identity, item))

    # ---- pictures ----------------------------------------------------------------------------

    def _wanted_pictures(
        self, row: dict[str, Any], only: list[str] | None, redo: bool
    ) -> list[str]:
        now = view(self.store(), row)
        out = []
        for s in row["doc"]["scenes"]:
            if only is not None and s["id"] not in only:
                continue
            found = now["scenes"][s["id"]]
            if s.get("picture"):  # a picture of the library the person chose: theirs
                continue
            chosen = next(
                (t for t in found["takes"] if t["kind"] == "picture" and t["chosen"]), None
            )
            if chosen is None or (redo and chosen["out_of_date"]) or only is not None:
                out.append(s["id"])
        return out

    def start_pictures(
        self,
        identity: Identity,
        row: dict[str, Any],
        only: list[str] | None = None,
        redo: bool = False,
    ) -> None:
        if not row["doc"]["scenes"]:
            raise Refused("no_scenes", "There are no scenes yet.")
        wanted = self._wanted_pictures(row, only, redo)
        if not wanted:
            raise Refused("nothing", "Every scene has its picture.")
        self._begin(
            identity,
            row["id"],
            "pictures",
            "Getting ready",
            len(wanted),
            lambda: self._pictures(identity, row["id"], wanted),
        )

    async def _portraits(self, identity: Identity, item: str) -> None:
        """People with words but no pictures get two, so every scene starts from the same face."""
        store = self.store()
        row = self._row(identity, item)
        brief = sc.brief_of(row["doc"])
        plan = {"shots": [sc.shot_of(s) for s in row["doc"]["scenes"]]}
        for person in stills.needs_portraits(plan, brief):
            store.run_progress(item, f"Making pictures of {person['name']}")
            ids: list[str] = []
            for prompt in stills.portrait_prompts(person, row["doc"].get("style", "")):
                done = await self._act(
                    identity, "image.generate", {"prompt": prompt, "size": "square"}
                )
                if done.status != "ok":
                    raise Refused("not_made", done.text or "A picture could not be made.")
                ids.append(done.output["image_id"])
            fresh = self._row(identity, item)
            cast = [
                {**p, "pictures": ids} if p["name"] == person["name"] else p
                for p in fresh["doc"]["cast"]
            ]
            store.save_doc(item, {**fresh["doc"], "cast": cast}, f"Pictures of {person['name']}")

    async def _pictures(self, identity: Identity, item: str, wanted: list[str]) -> None:
        store = self.store()
        await self._portraits(identity, item)
        finished = failed = in_a_row = 0
        problem = ""
        for scene_id in wanted:
            row = self._row(identity, item)  # afresh: the project can change meanwhile
            scene = next((s for s in row["doc"]["scenes"] if s["id"] == scene_id), None)
            if scene is None:
                finished += 1
                continue
            number = row["doc"]["scenes"].index(scene) + 1
            store.run_progress(item, f"Making the picture of scene {number}", finished, failed)
            ask = sc.picture_for(scene, row["doc"], stills.REFERENCE)
            started = time.monotonic()
            done = await self._act(identity, ask.action, ask.params)
            if done.status == "ok" and done.output.get("image_id"):
                in_a_row = 0
                store.add_take(
                    item, scene_id, "picture", done.output["image_id"], ask.mode, None, sc.picture_mark(scene, row["doc"]),
                    ask.prompt, round(time.monotonic() - started, 1), choose=True,
                )  # fmt: skip
            else:
                failed += 1
                in_a_row += 1
                problem = done.text or "A picture could not be made."
                if done.status == "needs_setup" or in_a_row >= GIVE_UP_AFTER:
                    store.end_run(item, "failed", f"{problem} What was made is kept.")
                    return
            finished += 1
            store.run_progress(item, "", finished, failed)
        if failed:
            store.end_run(item, "failed", f"{failed} could not be made: {problem} Try those again.")

    # ---- scenes (clips) ----------------------------------------------------------------------

    def _wanted_clips(
        self, row: dict[str, Any], only: list[str] | None, setting: str, redo: bool
    ) -> tuple[list[str], int]:
        """The scenes a run makes, and how many of those have no picture yet."""
        now = view(self.store(), row)
        out, no_picture = [], 0
        for s in row["doc"]["scenes"]:
            if only is not None and s["id"] not in only:
                continue
            found = now["scenes"][s["id"]]
            clip = found["clip"]
            done = (
                clip is not None and not clip["out_of_date"] and sc.better(clip["setting"], setting)
            )
            if done and not redo and only is None:
                continue
            if not found["picture"]:
                no_picture += 1
                continue
            out.append(s["id"])
        return out, no_picture

    async def estimate(
        self, row: dict[str, Any], setting: str, only: list[str] | None = None, redo: bool = False
    ) -> dict[str, Any]:
        """The honest panel: how many scenes, how many seconds of video, the time as a range, the disk, whether it fits."""
        store = self.store()
        wanted, no_picture = self._wanted_clips(row, only, setting, redo)
        long = lengths(row)
        takes = store.takes_of(row["id"])
        cloud = await self._cloud_scenes(row.get("tenant_id"))
        if cloud is not None or not self._deps.state.desktop_dir:  # the web: only in the cloud
            model, offers = cloud or ("", [])
            made = sc.estimate_cloud([long[s] for s in wanted], setting, offers, model)
            ready = await self.scenes_ready(row.get("tenant_id"))
            return {**made, "scenes": wanted, "no_picture": no_picture, **ready}
        folder = self._deps.state.desktop_dir or tempfile.gettempdir()
        made = sc.estimate(
            sum(long[s] for s in wanted), len(wanted), setting, sc.measured(takes, long, setting),
            free_bytes(folder), first=not any(t["kind"] == "clip" for t in takes),
        )  # fmt: skip
        return {
            **made,
            "scenes": wanted,
            "no_picture": no_picture,
            **await self.readiness("video.animate_audio"),
        }

    async def scenes_ready(self, tenant: str | None) -> dict[str, Any]:
        """Whether scenes can be made: on the cloud model chosen for Video when there is one (the
        only way on the web), else with LTX-2.5 on this computer."""
        cloud = await self._cloud_scenes(tenant)
        if cloud is not None:
            model, offers = cloud
            if offers:
                return {"ready": True, "step": None}
            return {
                "ready": False,
                "step": f"{model} cannot make a scene from a song. {CHOOSE_LTX}",
            }
        if not self._deps.state.desktop_dir:
            return {"ready": False, "step": CHOOSE_LTX}
        return await self.readiness("video.animate_audio")

    async def _cloud_scenes(self, tenant: str | None) -> tuple[str, list[Any]] | None:
        """When Video is set to a cloud model (the person's own key on the desktop, the admin's on
        the web): its title and the offers of it that can make a scene from a song (MU7). None:
        scenes are made on this computer."""
        keys = getattr(self._deps.state, "own_keys", None)
        if keys is None:
            return None
        for_tenant = getattr(keys, "for_tenant", None)  # the web's providers hold every tenant
        if for_tenant is not None and tenant:
            keys = for_tenant(tenant)
        route = await keys.route("video")
        if route is None or not route.choices:
            return None
        offers = [c.offer for c in route.choices if "animate_audio" in c.offer.can]
        return route.title or route.model, offers

    def _seed(self, found: dict[str, Any]) -> int | None:
        """The seed a scene is remade with: its chosen clip's when that is up to date, else its newest up-to-date one."""
        clips = [
            t
            for t in found["takes"]
            if t["kind"] == "clip" and not t["out_of_date"] and t["seed"] is not None
        ]
        chosen = next((t for t in clips if t["chosen"]), None)
        pick = chosen or (clips[-1] if clips else None)
        return int(pick["seed"]) if pick else None

    async def start_scenes(
        self, identity: Identity, row: dict[str, Any], setting: str, only: list[str] | None = None,
        redo: bool = False, keep_seed: bool = False,
    ) -> dict[str, Any]:  # fmt: skip
        """Make the scenes' clips at `setting`. `keep_seed` (Finish) remakes each scene with its chosen take's seed, so
        a draft becomes the same scene, sharp. A run that cannot fit is refused before anything is made."""
        if setting not in sc.SETTINGS:
            raise Refused("invalid", "Choose draft, final or smooth.")
        if not row["doc"].get("song"):
            raise Refused("no_song", "Choose a song first.")
        ask = await self.estimate(row, setting, only, redo)
        if not ask["ready"]:
            raise Refused("needs_setup", ask["step"] or "The video model is not set up yet.")
        if ask["fit"] == "too_big":
            raise Refused("too_big", "There is not enough room on the disk for these scenes.")
        if not ask["scenes"]:
            if ask["no_picture"]:
                raise Refused("no_picture", "Make or choose the scenes' pictures first.")
            raise Refused("nothing", "Every scene is made at this setting.")
        kind = "finish" if keep_seed else "scenes"
        wanted = ask["scenes"]
        self._begin(
            identity,
            row["id"],
            kind,
            "Getting ready",
            len(wanted),
            lambda: self._scenes(identity, row["id"], wanted, setting, keep_seed),
        )
        return ask

    async def _scenes(
        self, identity: Identity, item: str, wanted: list[str], setting: str, keep_seed: bool
    ) -> None:
        store = self.store()
        finished = failed = in_a_row = 0
        problem = ""
        for scene_id in wanted:
            row = self._row(identity, item)
            scene = next((s for s in row["doc"]["scenes"] if s["id"] == scene_id), None)
            now = view(store, row)
            found = now["scenes"].get(scene_id)
            if scene is None or found is None or not found["picture"]:
                finished += 1
                continue
            number = row["doc"]["scenes"].index(scene) + 1
            word = {"draft": "draft of", "final": "final", "smooth": "smooth"}[setting]
            store.run_progress(
                item,
                f"Making the {word} scene {number} of {len(row['doc']['scenes'])}",
                finished,
                failed,
            )
            params: dict[str, Any] = {
                "image_id": found["picture"], "prompt": sc.clip_prompt(scene, row["doc"]), **sc.sound_of(scene, row["doc"]),
                "seconds": sc.length(scene), "setting": setting,
            }  # fmt: skip
            if found["last_picture"]:
                params["last_image_id"] = found["last_picture"]
            seed = self._seed(found) if keep_seed else None
            if seed is not None:
                params["seed"] = seed
            started = time.monotonic()
            done = await self._act(identity, "video.animate_audio", params)
            if done.status == "ok" and done.output.get("video_id"):
                in_a_row = 0
                mark = sc.clip_mark(scene, row["doc"], found["picture"], found["last_picture"])
                store.add_take(
                    item, scene_id, "clip", done.output["video_id"], setting, done.output.get("seed"), mark,
                    params["prompt"], round(time.monotonic() - started, 1), choose=True,
                )  # fmt: skip
            else:
                failed += 1
                in_a_row += 1
                problem = done.text or "A scene could not be made."
                if done.status == "needs_setup" or in_a_row >= GIVE_UP_AFTER:
                    store.end_run(item, "failed", f"{problem} What was made is kept.")
                    return
            finished += 1
            store.run_progress(item, "", finished, failed)
        if failed:
            store.end_run(item, "failed", f"{failed} could not be made: {problem} Try those again.")

    # ---- joining: the preview and the finished video ------------------------------------------

    async def _read(self, identity: Identity, kind: str, item_id: str) -> bytes | None:
        executor = self._executor()
        ctx = SimpleNamespace(deps=self._deps, actor=identity, executor=executor)
        found = executor.library.get(kind)
        return await found.read(ctx, item_id) if found and found.read and item_id else None

    def start_join(self, identity: Identity, row: dict[str, Any], kind: str) -> None:
        """`preview` (pictures and clips, small and quick) or `export` (full size, the soundtrack mixed)."""
        if not row["doc"].get("song") or not row["doc"]["scenes"]:
            raise Refused("no_scenes", "There are no scenes yet.")
        if self._deps.storage is None:
            raise Refused("unavailable", "File storage is not available.")
        now = view(self.store(), row)
        parts = sc.pieces(row["doc"], now)
        if not any(p["item_id"] for p in parts):
            raise Refused("nothing", "There are no pictures or scenes to join yet.")
        if kind == "export" and any(p["kind"] != "video" for p in parts):
            raise Refused(
                "not_ready",
                "Every scene needs its clip before the video can be finished. Make the missing scenes, or watch the preview.",
            )
        stage = "Joining the preview" if kind == "preview" else "Making the video"
        self._begin(
            identity, row["id"], kind, stage, 1, lambda: self._join(identity, row["id"], kind)
        )

    async def _join(self, identity: Identity, item: str, kind: str) -> None:
        store = self.store()
        row = self._row(identity, item)
        doc = row["doc"]
        now = view(store, row)
        parts = sc.pieces(doc, now)
        settings = {t["setting"] for s in now["scenes"].values() if (t := s["clip"])}
        fps = 48 if kind == "export" and settings == {sc.SMOOTH} else 24
        a, b = span(doc)
        mark = sc.video_mark(doc, parts, [kind, fps])
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="wasifyai-musicvideo-") as tmp:
            folder = Path(tmp)
            files: dict[tuple[str, str], Path] = {}
            for n, p in enumerate(parts):
                store.run_progress(item, f"Getting scene {n + 1} of {len(parts)}")
                key = (p["kind"], p["item_id"])
                if not p["item_id"] or key in files:
                    continue
                data = await self._read(identity, p["kind"], p["item_id"])
                if data is None:
                    continue  # deleted from the Library since: black, and the screen says so
                path = folder / f"{len(files)}.{'png' if p['kind'] == 'image' else 'mp4'}"
                await asyncio.to_thread(path.write_bytes, data)
                files[key] = path
            for p in parts:
                p["path"] = files.get((p["kind"], p["item_id"])) if p["item_id"] else None
                if p["path"] is None:
                    p["kind"] = None
            song = await self._read(identity, "track", doc["song"]["track_id"])
            if song is None:
                raise Refused("no_song", "The song is not in the Library any more.")
            song_path = folder / "song"
            await asyncio.to_thread(song_path.write_bytes, song)
            store.run_progress(
                item, "Mixing the sound" if kind == "export" else "Joining the preview"
            )
            sounds: dict[tuple[str, str], Path] = {}
            windows = []
            for s in doc["scenes"]:
                sound = s["sound"]
                if sound["kind"] == "song":
                    continue
                path = None
                if sound["kind"] in ("track", "speech") and sound.get("id"):
                    key = (sound["kind"], sound["id"])
                    if key not in sounds:
                        data = await self._read(identity, sound["kind"], sound["id"])
                        if data is not None:
                            sounds[key] = folder / f"sound-{len(sounds)}"
                            await asyncio.to_thread(sounds[key].write_bytes, data)
                    path = sounds.get(key)
                windows.append(
                    {
                        "start": s["start"] - a,
                        "end": s["end"] - a,
                        "path": path,
                        "from": float(sound.get("start") or 0),
                        "under": float(sound.get("under", 0.25)),
                    }
                )
            mixed = folder / "soundtrack.wav"
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            code, err = await run_ffmpeg(
                soundtrack_command(ffmpeg, song_path, a, b, windows, mixed),
                FFMPEG_TIMEOUT_S,
                cwd=folder,
            )
            if code != 0:
                log.warning("the soundtrack could not be mixed: %s", err)
                raise Refused("not_made", "The sound could not be mixed.")
            out = folder / f"{kind}.mp4"
            size = PREVIEW_SIZES[doc["shape"]] if kind == "preview" else SIZES[doc["shape"]]
            store.run_progress(item, "Joining the scenes")
            command = render_command(
                ffmpeg, parts, mixed, b - a, None, size, out, draft=kind == "preview", fps=fps
            )
            code, err = await run_ffmpeg(command, FFMPEG_TIMEOUT_S, cwd=folder)
            if code != 0:
                log.warning("the %s could not be joined: %s", kind, err)
                raise Refused("not_made", "The scenes could not be joined.")
            data = await asyncio.to_thread(out.read_bytes)
        assert self._deps.storage is not None
        owner = (identity.tenant_id, PRODUCT_ID, identity.user_id)
        rel = f"{kind}s/{item}/{int(time.time() * 1000)}.mp4"
        old = store.video_of(item, kind)
        await self._deps.storage.put_for(owner, rel, data, "video/mp4")
        store.set_video(
            item, kind, rel, mark, round(b - a, 3), len(data), round(time.monotonic() - started, 1),
            sum(1 for p in parts if not p["kind"]), fps,
        )  # fmt: skip
        if old and old["rel"] != rel:
            await self._deps.storage.delete_for(owner, old["rel"])
        store.run_progress(item, "", 1)

    async def keep_export(self, identity: Identity, row: dict[str, Any], title: str) -> str:
        """The finished video into Your videos, through the video product's own action: a new video every time."""
        found = self.store().video_of(row["id"], "export")
        if found is None:
            raise Refused("not_made", "Make the video first.")
        now = view(self.store(), row)
        clips = [c["item_id"] for x in now["scenes"].values() if (c := x["clip"])]
        done = await self._act(
            identity, "video.keep",
            {"from_kind": KIND, "from_id": row["id"], "title": title[:120], "made_from": clips, "fps": found["fps"]},
        )  # fmt: skip
        if done.status != "ok":
            raise Refused("not_kept", done.text or "The video could not be kept.")
        self.store().add_export(row["id"], done.output["video_id"], found["mark"], title)
        return done.output["video_id"]


async def read_video(
    deps: RouteDeps, store: MusicVideoStore, identity: Identity, item: str, kind: str = "export"
) -> bytes | None:
    """The project's joined video, for the video product to keep."""
    found = store.video_of(item, kind)
    if found is None or deps.storage is None:
        return None
    return await deps.storage.get_for(
        (identity.tenant_id, PRODUCT_ID, identity.user_id), found["rel"]
    )


async def delete_project(deps: RouteDeps, identity: Identity, item: str) -> bool:
    """Stops what is being made, removes the project and its joined videos and takes it out of search. What it made
    stays in the Library: the pictures and clips are the person's own."""
    jobs = jobs_for(deps)
    await jobs.stop_and_wait(identity, item)
    store = store_for(deps.state)
    joined = [found for kind in ("preview", "export") if (found := store.video_of(item, kind))]
    if not store.delete(identity.tenant_id, identity.user_id, item):
        return False
    await deps.unindex(identity, PRODUCT_ID, item)
    if deps.storage is not None:
        owner = (identity.tenant_id, PRODUCT_ID, identity.user_id)
        for found in joined:
            try:
                await deps.storage.delete_for(owner, found["rel"])
            except FileNotFoundError:
                pass
    return True
