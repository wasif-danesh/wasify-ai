"""What the video product can do, for the action catalogue (ADR-0068): make a clip from words,
make a picture of the library move, carry on a clip of the library, and the library's clips as a
kind of creation."""

import asyncio
import math
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from wasifyai_platform_sdk.actions import (
    Action,
    ActionContext,
    ActionRefused,
    CallBinding,
    LibraryItem,
    LibraryKind,
    Outcome,
    RunBinding,
    need_product,
)
from wasifyai_platform_sdk.actions.helpers import need_deps, stage_picture, stage_sound
from wasifyai_platform_sdk.made_with import MadeWith

from wasifyai_video.builder.actions import actions as builder_actions
from wasifyai_video.builder.actions import library_kinds as builder_library_kinds
from wasifyai_video.builder.runtime import add_to_search
from wasifyai_video.index import index_text
from wasifyai_video.routes import extension_of, file_name, save_copy
from wasifyai_video.schemas import FPS, MAX_PROMPT_CHARS, Quality
from wasifyai_video.sound import SoundError, slice_wav
from wasifyai_video.videos import PosterError, VideoRecord, poster_of, video_store

PRODUCT_ID = "wasifyai-video"
Shape = Literal["landscape", "portrait", "square"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def model_field() -> Any:
    """The optional `model` of a video action (ADR-0097)."""
    return Field(
        None, pattern=r"^[a-z0-9][a-z0-9.-]{0,63}$",
        description="Which video model makes it, by its id (as the Models page names it, for "
        "example wan2.2-14b); leave it out for the default model.",
    )  # fmt: skip


def _chosen(p: Any) -> dict:
    return {"model": p.model} if p.model else {}


class GenerateIn(Strict):
    prompt: str = Field(
        min_length=1, max_length=MAX_PROMPT_CHARS,
        description="What happens in the clip, in clear concrete words, in English.",
    )  # fmt: skip
    shape: Shape = Field("landscape", description="The shape of the picture.")
    seconds: Literal[5, 8] = Field(5, description="How long the clip is.")
    model: str | None = model_field()


class AnimateIn(Strict):
    image_id: str = Field(min_length=1, max_length=64, description="The picture to set moving.")
    prompt: str = Field(
        min_length=1, max_length=MAX_PROMPT_CHARS, description="What should move, in English."
    )
    seconds: Literal[5, 8] = Field(5, description="How long the clip is.")
    quality: Quality = Field(
        "final",
        description=(
            "final, or draft: about four times as quick and softer, to see the motion before "
            "making it well."
        ),
    )
    model: str | None = model_field()


class SceneIn(Strict):
    image_id: str = Field(
        min_length=1, max_length=64, description="The picture the scene starts from."
    )
    prompt: str = Field(
        min_length=1,
        max_length=MAX_PROMPT_CHARS,
        description="What the scene shows and how it moves, and what is heard, in English.",
    )
    sound_kind: Literal["track", "speech", "silence"] = Field(
        "track", description="Where the scene's sound comes from: a song, a speech, or silence."
    )
    sound_id: str | None = Field(
        None, max_length=64, description="The song or speech of the library; none for silence."
    )
    start: float = Field(
        0, ge=0, le=3600, description="Where in the sound the scene starts, in seconds."
    )
    seconds: float = Field(5, ge=1, le=10, description="How long the scene is, in seconds.")
    last_image_id: str | None = Field(
        None, max_length=64, description="A picture the scene ends on, when it should."
    )
    setting: Literal["draft", "final", "smooth"] = Field(
        "draft",
        description=(
            "draft (about a third of the time, half size, to judge the motion), final (sharp) or "
            "smooth (final at twice the frame rate). The same seed makes the same scene."
        ),
    )
    seed: int | None = Field(
        None, ge=0, lt=2**31, description="Repeat a scene: the seed of its take."
    )
    model: str | None = model_field()


class SceneOut(BaseModel):
    video_id: str
    product_id: str
    uri: str
    prompt: str
    seconds: int
    width: int
    height: int
    seed: int
    setting: str


class ExtendIn(Strict):
    video_id: str = Field(min_length=1, max_length=64, description="The video to carry on.")
    prompt: str = Field(
        min_length=1, max_length=MAX_PROMPT_CHARS,
        description=(
            "What should keep happening, in English. The motion in the last second of the video "
            "carries on whatever this says: it describes, it does not change the action."
        ),
    )  # fmt: skip
    seconds: Literal[5, 8] = Field(5, description="How much is added: about 5 or about 8 seconds.")
    model: str | None = model_field()


class VideoOut(BaseModel):
    video_id: str
    product_id: str
    uri: str
    prompt: str
    seconds: int
    width: int
    height: int


def _made(outputs: dict, prompt: str) -> Outcome | None:
    if outputs.get("status") != "done" or not outputs.get("video_id"):
        return None
    seconds = int(outputs.get("seconds", 0))
    width, height = int(outputs.get("width", 0)), int(outputs.get("height", 0))
    return Outcome.ok(
        {
            "video_id": outputs["video_id"], "product_id": PRODUCT_ID, "prompt": prompt,
            "uri": f"wasify://creation/video/{outputs['video_id']}", "seconds": seconds,
            "width": width, "height": height,
        },
        f'The video was made ({seconds} seconds, {width}x{height}) from "{prompt}" and saved to '
        "the library.",
    )  # fmt: skip


def _generate_input(p: GenerateIn, ctx: ActionContext) -> dict:
    return {
        "mode": "text", "prompt": p.prompt, "shape": p.shape, "seconds": p.seconds, **_chosen(p)
    }  # fmt: skip


def _generate_result(outputs: dict, p: GenerateIn) -> Outcome | None:
    return _made(outputs, p.prompt)


async def _picture_data(ctx: ActionContext, image_id: str) -> bytes:
    """The picture's file, through the library kind the image product declares."""
    kind = ctx.library.get("image")
    data = await kind.read(ctx, image_id) if kind and kind.read else None
    if data is None:
        raise ActionRefused("not_found", "That picture is not in the library.")
    return data


async def _animate_check(p: AnimateIn, ctx: ActionContext) -> None:
    await _picture_data(ctx, p.image_id)


async def _animate_input(p: AnimateIn, ctx: ActionContext) -> dict:
    key = await stage_picture(ctx, PRODUCT_ID, await _picture_data(ctx, p.image_id))
    return {
        "mode": "image", "prompt": p.prompt, "image_key": key, "seconds": p.seconds,
        "source_image_id": p.image_id, "quality": p.quality, **_chosen(p),
    }  # fmt: skip


def _animate_result(outputs: dict, p: AnimateIn) -> Outcome | None:
    return _made(outputs, p.prompt)


def scene_frames(seconds: float) -> int:
    """The fewest frames that cover `seconds`: 8n + 1 at 24 a second, from 25 to 241. A clip is
    never shorter than its scene, so the cut never has to loop it."""
    return min(241, max(25, math.ceil((round(seconds * FPS) - 1) / 8) * 8 + 1))


async def _sound_data(ctx: ActionContext, p: SceneIn) -> bytes | None:
    if p.sound_kind == "silence":
        return None
    kind = ctx.library.get(p.sound_kind)
    data = await kind.read(ctx, p.sound_id) if kind and kind.read and p.sound_id else None
    if data is None:
        what = "song" if p.sound_kind == "track" else "speech"
        raise ActionRefused("not_found", f"That {what} is not in the library.")
    return data


async def _scene_check(p: SceneIn, ctx: ActionContext) -> None:
    await _picture_data(ctx, p.image_id)
    if p.last_image_id:
        await _picture_data(ctx, p.last_image_id)
    await _sound_data(ctx, p)


async def _scene_input(p: SceneIn, ctx: ActionContext) -> dict:
    frames = scene_frames(p.seconds)
    try:
        wav = await slice_wav(await _sound_data(ctx, p), p.start, frames / FPS)
    except SoundError:
        raise ActionRefused("unreadable_sound", "The sound could not be read.") from None
    out = {
        "mode": "audio", "prompt": p.prompt, "frames": frames, "setting": p.setting,
        "image_key": await stage_picture(ctx, PRODUCT_ID, await _picture_data(ctx, p.image_id)),
        "audio_key": await stage_sound(ctx, PRODUCT_ID, wav, frames / FPS),
        "source_image_id": p.image_id, **_chosen(p),
    }  # fmt: skip
    if p.last_image_id:
        out["image2_key"] = await stage_picture(
            ctx, PRODUCT_ID, await _picture_data(ctx, p.last_image_id)
        )
    if p.seed is not None:
        out["seed"] = p.seed
    return out


def _scene_result(outputs: dict, p: SceneIn) -> Outcome | None:
    made = _made(outputs, p.prompt)
    if made is None:
        return None
    made.output.update(seed=int(outputs.get("seed", 0)), setting=p.setting)
    return made


async def _source(ctx: ActionContext, video_id: str) -> VideoRecord:
    found = await video_store(need_deps(ctx).engine).get(
        ctx.actor.tenant_id, ctx.actor.user_id, video_id
    )
    if found is None or found.status != "done" or not found.video_key:
        raise ActionRefused("not_found", "That video is not in the library.")
    return found


async def _extend_check(p: ExtendIn, ctx: ActionContext) -> None:
    await _source(ctx, p.video_id)


def _extend_input(p: ExtendIn, ctx: ActionContext) -> dict:
    return {
        "mode": "extend", "prompt": p.prompt, "source_id": p.video_id, "seconds": p.seconds,
        **_chosen(p),
    }  # fmt: skip


def _extend_result(outputs: dict, p: ExtendIn) -> Outcome | None:
    return _made(outputs, p.prompt)


MAX_KEEP_BYTES = 2 * 2**30


class KeepIn(Strict):
    from_kind: str = Field(
        min_length=1, max_length=40, pattern=r"^[a-z0-9_]+$",
        description="The kind of creation whose video it is, such as creative_project.",
    )  # fmt: skip
    from_id: str = Field(min_length=1, max_length=64, description="Its id.")
    title: str = Field(min_length=1, max_length=120, description="What the video is called.")
    made_from: list[str] = Field(
        default_factory=list, max_length=200,
        description="The clips it was joined from: its Made with is theirs together.",
    )  # fmt: skip
    fps: Literal[24, 48] = Field(24, description="Its frame rate: 48 for a video of smooth scenes.")


async def made_with_of(store: Any, tenant: str, user: str, ids: list[str]) -> dict[str, Any] | None:
    """What made a video joined from clips (ADR-0111): the clips' model (the one most of them
    used), local unless one ran in the cloud, their costs and times added up. None when no clip
    says."""
    found = [
        MadeWith.from_json(v.made_with)
        for i in dict.fromkeys(ids)
        if (v := await store.get(tenant, user, i))
    ]
    known = [m for m in found if m is not None and m.model]
    if not known:
        return None
    counts: dict[str, int] = {}
    for m in known:
        counts[m.model] = counts.get(m.model, 0) + 1
    model = max(counts, key=lambda k: counts[k])
    first = next(m for m in known if m.model == model)
    costs = [m.cost for m in known if m.cost is not None]
    times = [m.seconds for m in known if m.seconds is not None]
    return MadeWith(
        model=model, title=first.title,
        where="cloud" if any(m.where == "cloud" for m in known) else "local",
        provider=first.provider, provider_title=first.provider_title,
        cost=round(sum(costs), 4) if costs else None, cost_from=first.cost_from if costs else None,
        seconds=round(sum(times), 1) if times else None,
    ).to_json()  # fmt: skip


async def _keep(p: KeepIn, ctx: ActionContext) -> Outcome:
    """A finished video made by another product (a cut of Creative Studio) becomes a video of the
    library, laid out as the product's own: a new file every time."""
    deps = need_deps(ctx)
    kind = ctx.library.get(p.from_kind)
    data = await kind.read(ctx, p.from_id) if kind and kind.read else None
    if not data:
        return Outcome.refused("There is no finished video there yet.", "not_found")
    if len(data) > MAX_KEEP_BYTES:
        return Outcome.refused("That video is too large to keep.", "too_large")
    try:
        width, height, poster = await poster_of(data)
    except PosterError:
        return Outcome.refused("That is not a video that can be played.", "invalid_input")
    video_id = str(uuid.uuid4())
    store = video_store(deps.engine)
    seconds = max(1, round(float(mp4_seconds(data))))
    await store.add(
        VideoRecord(
            id=video_id, tenant_id=ctx.actor.tenant_id, product_id=PRODUCT_ID,
            user_id=ctx.actor.user_id, thread_id=None, run_id=None, mode="kept", status="working",
            prompt=p.title, seconds=seconds, frames=seconds * p.fps, fps=p.fps,
            created_at=datetime.now(UTC),
        )
    )  # fmt: skip
    try:
        with deps.acting_as(ctx.actor, PRODUCT_ID):
            video_key, poster_key = f"{video_id}/video.mp4", f"{video_id}/poster.jpg"
            await deps.storage.put(video_key, data, "video/mp4")
            await deps.storage.put(poster_key, poster, "image/jpeg")
        made = await made_with_of(store, ctx.actor.tenant_id, ctx.actor.user_id, p.made_from)
        await store.finish(
            ctx.actor.tenant_id, video_id, width, height, video_key, poster_key, made_with=made
        )
    except Exception:
        await store.fail(ctx.actor.tenant_id, video_id, "The video could not be saved.")
        raise
    await add_to_search(deps.state, ctx.actor, "video", video_id, index_text(p.title))
    return Outcome.ok(
        {
            "video_id": video_id, "product_id": PRODUCT_ID, "prompt": p.title,
            "uri": f"wasify://creation/video/{video_id}", "seconds": seconds,
            "width": width, "height": height,
        },
        f'"{p.title}" is saved to your videos ({seconds} seconds, {width}x{height}).',
    )  # fmt: skip


def mp4_seconds(mp4: bytes) -> float:
    """The length an MP4 says it has, from its movie header; 0 when it cannot be read."""
    at = mp4.find(b"mvhd")
    if at < 0:
        return 0.0
    version = mp4[at + 4]
    if version == 1:
        scale = int.from_bytes(mp4[at + 24 : at + 28], "big")
        length = int.from_bytes(mp4[at + 28 : at + 36], "big")
    else:
        scale = int.from_bytes(mp4[at + 16 : at + 20], "big")
        length = int.from_bytes(mp4[at + 20 : at + 24], "big")
    return length / scale if scale else 0.0


def actions() -> list[Action]:
    return [
        Action(
            id="video.generate", title="Make a video",
            summary="Make a short video clip from a description.",
            description=(
                "Make a short video clip (5 or 8 seconds) from a description and save it to the "
                "person's library. It takes minutes on this computer and only one clip is made "
                "at a time, so it returns a job handle when it is not done within the wait. To "
                "set a picture moving, use video.animate."
            ),
            input=GenerateIn, output=VideoOut,
            examples=({"prompt": "waves rolling onto a beach at sunrise"},
                      {"prompt": "a paper boat on a rainy street", "shape": "portrait",
                       "seconds": 5}),
            effect="make", flags=("costly",), requires=(need_product(PRODUCT_ID),), long=True,
            product=PRODUCT_ID,
            bind=RunBinding(PRODUCT_ID, "video", _generate_input, _generate_result),
            ui="video.create",
        ),
        Action(
            id="video.animate", title="Animate a picture",
            summary="Make a picture of the library move.",
            description=(
                "Turn a picture the person has in the library into a short clip (5 or 8 seconds) "
                "by saying what should move. Takes minutes; returns a job handle when it is not "
                "done within the wait."
            ),
            input=AnimateIn, output=VideoOut,
            examples=({"image_id": "0b7c1f9e-0000-4000-8000-000000000000",
                       "prompt": "the clouds drift slowly to the left"},),
            effect="make", flags=("costly",), requires=(need_product(PRODUCT_ID),), long=True,
            product=PRODUCT_ID,
            bind=RunBinding(PRODUCT_ID, "video", _animate_input, _animate_result,
                            check=_animate_check),
            ui="video.animate",
        ),
        Action(
            id="video.animate_audio", title="Make a scene move to a sound",
            summary="Make a picture move and sing to a slice of a song or speech.",
            description=(
                "Music Video's scene (ADR-0112): a picture of the library becomes a clip of 1 to "
                "10 seconds that moves to a slice of a song or speech of the library, so the lips "
                "and the motion follow it; optionally it ends on a second picture. A 5 s scene "
                "takes minutes as a draft and 12 to 14 minutes final on a 64 GB Mac. Returns its "
                "seed: the same seed with the final setting makes the same scene sharp. With a "
                "cloud LTX-2.5 chosen for Video (Fast with a fal.ai key, Pro with a Runware key) "
                "a scene of 2 to 10 seconds is made there, about $0.13 to $0.17 a second of its "
                "sound; the cloud makes one quality whatever the setting, and does not end on a "
                "second picture."
            ),
            input=SceneIn, output=SceneOut,
            examples=({"image_id": "0b7c1f9e-0000-4000-8000-000000000000",
                       "prompt": "She sings to the camera, her head swaying gently",
                       "sound_kind": "track", "sound_id": "0b7c1f9e-0000-4000-8000-000000000001",
                       "start": 12.0, "seconds": 5},),
            effect="make", flags=("costly",), requires=(need_product(PRODUCT_ID),), long=True,
            product=PRODUCT_ID,
            bind=RunBinding(PRODUCT_ID, "video", _scene_input, _scene_result, check=_scene_check),
            ui="musicvideo",
        ),
        Action(
            id="video.keep", title="Keep a finished video",
            summary="Save a finished video made by another tool to your videos.",
            description=(
                "Save the finished video of another creation, such as a Creative Studio project, "
                "to the person's videos as a new file. It takes a few seconds."
            ),
            input=KeepIn, output=VideoOut,
            examples=(
                {"from_kind": "creative_project", "from_id": "0" * 32, "title": "Dawn drive"},
            ),
            effect="make", flags=("private",), requires=(need_product(PRODUCT_ID),),
            product=PRODUCT_ID, bind=CallBinding(_keep), ui="creative",
        ),
        Action(
            id="video.extend", title="Extend a video",
            summary="Carry on a video of the library for about 5 or 8 more seconds.",
            description=(
                "Make a video of the library longer: its last second starts a new part, which is "
                "joined on, so the motion carries on (about 5 or 8 seconds more, saved as a new "
                "video; the original stays). It works on a video of any length, and its picture "
                "gets a little softer each time it is carried on, so two or three rounds is a "
                "sensible stop. What the prompt "
                "says steers only weakly: describe what keeps happening, not a change of "
                "action. Takes minutes; returns a job handle when it is not done within the wait."
            ),
            input=ExtendIn, output=VideoOut,
            examples=({"video_id": "0b7c1f9e-0000-4000-8000-000000000000",
                       "prompt": "the fox keeps walking through the snow"},),
            effect="make", flags=("costly",), requires=(need_product(PRODUCT_ID),), long=True,
            product=PRODUCT_ID,
            bind=RunBinding(PRODUCT_ID, "video", _extend_input, _extend_result,
                            check=_extend_check),
            ui="video.extend",
        ),
        *builder_actions(),  # Motion graphics (ADR-0077): videos written as HTML
    ]  # fmt: skip


# ---- the library's clips ----------------------------------------------------------------------


def _item(v: VideoRecord) -> LibraryItem:
    return LibraryItem(
        kind="video", id=v.id, title=v.prompt[:120],
        created_at=v.created_at.isoformat() if v.created_at else None,
        detail={"seconds": v.seconds, "status": v.status, "width": v.width, "height": v.height},
    )  # fmt: skip


async def _list(ctx: ActionContext, limit: int) -> list[LibraryItem]:
    rows = await video_store(need_deps(ctx).engine).list(
        ctx.actor.tenant_id, ctx.actor.user_id, limit, None, None
    )
    return [_item(v) for v in rows]


async def _get(ctx: ActionContext, item_id: str) -> LibraryItem | None:
    found = await video_store(need_deps(ctx).engine).get(
        ctx.actor.tenant_id, ctx.actor.user_id, item_id
    )
    return _item(found) if found else None


async def _delete(ctx: ActionContext, item_id: str) -> bool:
    deps = need_deps(ctx)
    store = video_store(deps.engine)
    video = await store.get(ctx.actor.tenant_id, ctx.actor.user_id, item_id)
    if video is None:
        return False
    if video.status == "working":
        raise ActionRefused("busy", "That video is still being made.")
    with deps.acting_as(ctx.actor, PRODUCT_ID):  # its files first, then the record
        for key in (video.video_key, video.poster_key):
            if not key:
                continue
            try:
                await deps.storage.delete(key)
            except FileNotFoundError:
                pass
    await store.delete(ctx.actor.tenant_id, ctx.actor.user_id, item_id)
    await deps.unindex(ctx.actor, PRODUCT_ID, item_id)  # out of search too (ADR-0041)
    return True


async def _read(ctx: ActionContext, item_id: str) -> bytes | None:
    """A clip's bytes, for what brings it somewhere else (a project of scenes, ADR-0096)."""
    deps = need_deps(ctx)
    clip = await video_store(deps.engine).get(ctx.actor.tenant_id, ctx.actor.user_id, item_id)
    if clip is None or not clip.video_key:
        return None
    with deps.acting_as(ctx.actor, PRODUCT_ID):
        try:
            return await deps.storage.get(clip.video_key)
        except FileNotFoundError:
            return None


async def _export(ctx: ActionContext, item_id: str, folder: Path) -> Path | None:
    deps = need_deps(ctx)
    video = await video_store(deps.engine).get(ctx.actor.tenant_id, ctx.actor.user_id, item_id)
    if video is None or video.status != "done" or not video.video_key:
        return None
    with deps.acting_as(ctx.actor, PRODUCT_ID):
        try:
            data = await deps.storage.get(video.video_key)
        except FileNotFoundError:
            return None
    return await asyncio.to_thread(
        save_copy, folder, file_name(video.prompt, ""), extension_of(video.video_key), data
    )


async def _keep_clip(ctx: ActionContext, data: bytes, name: str) -> LibraryItem:
    """A clip attached in the chat, made a clip of the library as the Import button does (CE2)."""
    import tempfile

    from wasifyai_platform_sdk import UploadError

    from wasifyai_video.keep import add_clip, title_of
    from wasifyai_video.videos import ClipError

    deps = need_deps(ctx)
    with tempfile.TemporaryDirectory(prefix="wasifyai-video-") as tmp:
        source = Path(tmp) / "attached.mp4"
        await asyncio.to_thread(source.write_bytes, data)
        try:
            made = await add_clip(deps, video_store(deps.engine), ctx.actor, source, title_of(name))
        except (ClipError, PosterError) as e:
            raise UploadError(422, str(e)) from None
    return _item(made)


def library_kinds() -> list[LibraryKind]:
    return [
        LibraryKind(
            "video",
            PRODUCT_ID,
            "video",
            _list,
            _get,
            _delete,
            None,
            _export,
            _read,
            takes=("video",),
            keep=_keep_clip,
        ),  # fmt: skip
        *builder_library_kinds(),
    ]


__all__ = ["actions", "library_kinds"]
