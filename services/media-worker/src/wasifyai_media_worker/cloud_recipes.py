"""What each cloud offer of a picture or clip model is sent (ADR-0100, stages CP4 and CP5).

A job is read once into an `Ask` (its words, size, seed, pictures, mask, clip and length). A
recipe turns an `Ask` into the provider's request for one offer: the endpoint (the offer's own for
the job's verb: make, edit, inpaint, animate, extend) and the body, with every input file sent the
way that provider takes it (`Send`: fal.ai's and WaveSpeed's file stores answer an address; Runware
takes the file inside the task). The field names are each provider's published schema, read in
`docs/spikes/fal-v1-fa0-inputs.md` and `docs/spikes/cloud-v1-cp0.md`.

    RECIPES[(provider, model)]   the recipe of the catalogue's model on that provider
    ask_of(job, files)            the `Ask` of a media worker job"""

import asyncio
import io
import shutil
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from PIL import Image
from wasifyai_platform_sdk import JobRequest
from wasifyai_platform_sdk.fal import FalError, data_uri
from wasifyai_platform_sdk.offers import Offer

# a file to the provider, answered as what its request names: an address, or the file itself
Send = Callable[[bytes, str], Awaitable[str]]


@dataclass(frozen=True)
class Ask:
    capability: str
    prompt: str
    width: int | None = None
    height: int | None = None
    seed: int | None = None
    pictures: tuple[bytes, ...] = ()  # the picture to change, then any others to combine
    mask: bytes | None = None  # white where the change goes
    video: bytes | None = None  # the clip to extend
    audio: bytes | None = None  # the sound a scene moves to
    seconds: float | None = None  # the clip's length
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def verb(self) -> str:
        """The offer's endpoint for this job: make, edit, inpaint, animate, extend, or
        animate_audio (a scene, at any setting: the cloud makes one)."""
        if self.capability.startswith("video.animate_audio"):
            return "animate_audio"
        return VERBS.get(self.capability, "make")


VERBS = {
    "image.edit": "edit",
    "image.reference": "edit",
    "image.inpaint": "inpaint",
    "video.animate": "animate",
    "video.extend": "extend",
}


def _bad(message: str) -> FalError:
    """A job this offer cannot take, found before anything is sent: the next offer may."""
    return FalError("invalid_input", message, before_running=True)


def _positive(x: Any) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool) and x > 0


def ask_of(job: JobRequest, files: dict[str, bytes] | None) -> Ask:
    files = files or {}
    prompt = job.inputs.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        raise FalError("invalid_input", "The request has no description.")
    w, h, seed = job.inputs.get("width"), job.inputs.get("height"), job.inputs.get("seed")
    frames = job.inputs.get("length")
    heard = job.inputs.get("audio_seconds")  # a scene is as long as its sound
    # a look taught on a cloud model: its address there, which the model loads (stage CP10)
    urls = job.inputs.get("lora_urls") or {}
    loras = [
        {"path": urls[x["name"]]["url"], "scale": float(x.get("weight", 1.0))}
        for x in job.inputs.get("loras") or []
        if isinstance(x, dict) and isinstance(urls.get(x.get("name")), dict)
    ]
    return Ask(
        capability=job.capability, prompt=prompt.strip(),
        width=w if isinstance(w, int) else None, height=h if isinstance(h, int) else None,
        seed=seed if isinstance(seed, int) else None,
        pictures=tuple(files[n] for n in ("image", "image2") if n in files),
        mask=files.get("mask"), video=files.get("video"), audio=files.get("audio"),
        seconds=float(heard) if _positive(heard) and heard is not None
        else frames / 24 if isinstance(frames, int) and frames > 0 else None,
        extra={"loras": loras} if loras else {},
    )  # fmt: skip


# ---- the shapes the providers take --------------------------------------------------------------


def aspect(ask: Ask, allowed: tuple[str, ...]) -> str:
    """The allowed ratio nearest the job's size ("1:1" when it gave none)."""
    if not (ask.width and ask.height):
        return "1:1" if "1:1" in allowed else allowed[0]

    def value(r: str) -> float:
        a, b = r.split(":")
        return float(a) / float(b)

    want = ask.width / ask.height
    return min(allowed, key=lambda r: abs(value(r) - want))


def fal_size(ask: Ask) -> dict[str, int] | None:
    """fal.ai's own size: width and height (a multiple of 16)."""
    if not (ask.width and ask.height):
        return None
    return {"width": round(ask.width / 16) * 16, "height": round(ask.height / 16) * 16}


def sixty_four(side: int | None, top: int = 2048) -> int:
    """Runware's sides: a multiple of 64 from 128 to `top`."""
    n = side if isinstance(side, int) else 1024
    return min(top, max(128, round(n / 64) * 64))


def mask_as_alpha(mask: bytes, picture: bytes | None) -> bytes:
    """OpenAI's mask is a picture whose clear pixels are the ones to change: ours is white where
    the change goes. Made at the picture's size."""
    m = Image.open(io.BytesIO(mask)).convert("L")
    if picture is not None:
        size = Image.open(io.BytesIO(picture)).size
        if m.size != size:
            m = m.resize(size)
    out = Image.new("RGBA", m.size, (0, 0, 0, 255))
    out.putalpha(m.point([0 if v >= 128 else 255 for v in range(256)]))
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()


async def _all(send: Send, pictures: tuple[bytes, ...], most: int) -> list[str]:
    if not pictures:
        raise _bad("The picture for this job is missing.")
    return [await send(p, f"picture{i}.png") for i, p in enumerate(pictures[:most])]


# ---- pictures ---------------------------------------------------------------------------------


Recipe = Callable[[Ask, Offer, Send], Awaitable[tuple[str, dict[str, Any]]]]


async def gpt_image_fal(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    return await _gpt_fal(ask, o, send, white_changes=False)


async def gpt_image_26_fal(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """GPT Image 2.6 on fal.ai: 2.5's fields, but its mask is white where the change goes (ours)."""
    return await _gpt_fal(ask, o, send, white_changes=True)


async def _gpt_fal(
    ask: Ask, o: Offer, send: Send, white_changes: bool
) -> tuple[str, dict[str, Any]]:
    body: dict[str, Any] = {"prompt": ask.prompt, "quality": "high", "output_format": "png"}
    size = fal_size(ask)
    if size:
        body["image_size"] = size
    if ask.verb == "make":
        return o.endpoint, body
    body["image_urls"] = await _all(send, ask.pictures, 16)
    if ask.verb == "inpaint":
        if ask.mask is None:
            raise _bad("The painted area for this job is missing.")
        mask = ask.mask if white_changes else mask_as_alpha(ask.mask, ask.pictures[0])
        body["mask_url"] = await send(mask, "mask.png")
    return o.endpoint_for("edit"), body


GPT_RATIOS = ("1:1", "3:2", "2:3", "16:9", "9:16", "4:3", "3:4")


async def gpt_image_wavespeed(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    body: dict[str, Any] = {
        "prompt": ask.prompt, "quality": "high", "resolution": "1k",
        "aspect_ratio": aspect(ask, GPT_RATIOS), "output_format": "png",
    }  # fmt: skip
    if ask.verb == "make":
        return o.endpoint, body
    body["images"] = await _all(send, ask.pictures, 16)
    if ask.verb == "inpaint":
        if ask.mask is None:
            raise _bad("The painted area for this job is missing.")
        body["mask_image"] = await send(mask_as_alpha(ask.mask, ask.pictures[0]), "mask.png")
    return o.endpoint_for("edit"), body


BANANA_RATIOS = ("1:1", "21:9", "16:9", "3:2", "4:3", "5:4", "4:5", "3:4", "2:3", "9:16")


async def nano_banana_wavespeed(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    body: dict[str, Any] = {
        "prompt": ask.prompt, "aspect_ratio": aspect(ask, BANANA_RATIOS), "resolution": "1k",
        "output_format": "png",
    }  # fmt: skip
    if ask.verb == "make":
        return o.endpoint, body
    body["images"] = await _all(send, ask.pictures, 14)
    return o.endpoint_for("edit"), body


async def grok_image_fal(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    ratios = ("1:1", "2:1", "16:9", "4:3", "3:2", "2:3", "3:4", "9:16", "1:2")
    body: dict[str, Any] = {
        "prompt": ask.prompt, "aspect_ratio": aspect(ask, ratios), "resolution": "1k",
        "quality": "medium", "output_format": "png",
    }  # fmt: skip
    if ask.verb == "make":
        return o.endpoint, body
    body["image_urls"] = await _all(send, ask.pictures, 5)
    return o.endpoint_for("edit"), body


async def klein_fal(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    body: dict[str, Any] = {"prompt": ask.prompt, "output_format": "png"}
    size = fal_size(ask)
    if size:
        body["image_size"] = size
    if ask.seed is not None:
        body["seed"] = ask.seed
    if ask.extra.get("loras"):  # a look trained on fal.ai (stage CP10): its own endpoint
        body["loras"] = ask.extra["loras"]
        return o.endpoint_for("lora"), body
    if ask.verb == "make":
        return o.endpoint, body
    body["image_urls"] = await _all(send, ask.pictures, 4)
    return o.endpoint_for("edit"), body


FLUX3_RATIOS = ("21:9", "2:1", "16:9", "3:2", "7:5", "4:3", "5:4", "1:1", "4:5", "3:4", "5:7",
                "2:3", "9:16", "1:2")  # fmt: skip


async def flux3_fal(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """The full FLUX.3 on fal.ai: a ratio and a resolution (no width, height or seed; its own
    default format is JPEG), up to 10 pictures to change or combine."""
    body: dict[str, Any] = {"prompt": ask.prompt, "resolution": "1k", "output_format": "png"}
    if ask.verb == "make":
        body["aspect_ratio"] = aspect(ask, FLUX3_RATIOS)
        return o.endpoint, body
    body["image_urls"] = await _all(send, ask.pictures, 10)
    return o.endpoint_for("edit"), body


def mai_fal(edit_most: int = 5) -> Recipe:
    """MAI-Image-2.7 (and Flash) on fal.ai: a size of at least 768 a side, up to 5 pictures to
    change or combine; no seed."""

    async def recipe(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
        body: dict[str, Any] = {"prompt": ask.prompt, "output_format": "png"}
        size = fal_size(ask)
        if size:
            least = min(size["width"], size["height"])
            if least < 768:  # its smallest side; scaled up, the shape kept
                k = 768 / least
                size = {s: round(v * k / 16) * 16 for s, v in size.items()}
            body["image_size"] = size
        if ask.verb == "make":
            return o.endpoint, body
        body["image_urls"] = await _all(send, ask.pictures, edit_most)
        return o.endpoint_for("edit"), body

    return recipe


MAI_RATIOS = ("1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "21:9", "9:21", "4:1", "1:4")


async def mai_wavespeed(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """MAI-Image-2.7 (and Flash) on WaveSpeed: a ratio and 1k to make; its edit takes only the words
    and up to 5 pictures (no size, format or seed)."""
    if ask.verb == "make":
        return o.endpoint, {
            "prompt": ask.prompt, "aspect_ratio": aspect(ask, MAI_RATIOS), "resolution": "1k",
        }  # fmt: skip
    return o.endpoint_for("edit"), {
        "prompt": ask.prompt, "images": await _all(send, ask.pictures, 5),
    }  # fmt: skip


def thirty_two(side: int, least: int = 256) -> int:
    return max(least, round(side / 32) * 32)


async def qwen_fal(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """Qwen-Image-2.1 on fal.ai: a size in multiples of 32, a seed, up to 10 pictures to change or
    combine."""
    body: dict[str, Any] = {"prompt": ask.prompt, "output_format": "png"}
    if ask.width and ask.height:
        body["image_size"] = {"width": thirty_two(ask.width), "height": thirty_two(ask.height)}
    if ask.seed is not None:
        body["seed"] = ask.seed
    if ask.verb == "make":
        return o.endpoint, body
    body["image_urls"] = await _all(send, ask.pictures, 10)
    return o.endpoint_for("edit"), body


def black_changes(mask: bytes) -> bytes:
    """Ideogram's mask is black where the change goes: ours is white there."""
    m = Image.open(io.BytesIO(mask)).convert("L").point(lambda v: 255 - v)
    buf = io.BytesIO()
    m.save(buf, "PNG")
    return buf.getvalue()


async def ideogram_fal(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """Ideogram 4.6 on fal.ai: a size in multiples of 32 and medium quality to make; its edit takes
    one picture, up to 4 others to draw from (3 with a mask) and a mask black where it changes."""
    body: dict[str, Any] = {"prompt": ask.prompt, "quality": "medium"}
    if ask.seed is not None:
        body["seed"] = ask.seed
    if ask.verb == "make":
        if ask.width and ask.height:
            body["image_size"] = {"width": thirty_two(ask.width), "height": thirty_two(ask.height)}
        return o.endpoint, body
    if not ask.pictures:
        raise _bad("The picture for this job is missing.")
    body["image_url"] = await send(ask.pictures[0], "picture0.png")
    others = ask.pictures[1:]
    if ask.verb == "inpaint":
        if ask.mask is None:
            raise _bad("The painted area for this job is missing.")
        body["mask_url"] = await send(black_changes(ask.mask), "mask.png")
        others = others[:3]
    if others:
        body["reference_image_urls"] = [
            await send(p, f"picture{i + 1}.png") for i, p in enumerate(others[:4])
        ]
    return o.endpoint_for("edit"), body


async def z_image_fal(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    body: dict[str, Any] = {"prompt": ask.prompt, "output_format": "png"}
    size = fal_size(ask)
    if size:
        body["image_size"] = size
    if ask.seed is not None:
        body["seed"] = ask.seed
    if ask.extra.get("loras"):  # a look trained on a cloud model (stage CP10): its own endpoint
        if ask.verb != "make":
            raise _bad("A look is used on Z-Image Turbo only to make a picture.")
        body["loras"] = ask.extra["loras"]
        return o.endpoint_for("lora"), body
    if ask.verb == "make":
        return o.endpoint, body
    if ask.verb != "inpaint" or ask.mask is None or not ask.pictures:
        raise _bad("Z-Image Turbo on fal.ai paints over part of a picture; it does not change one.")
    body["image_url"] = await send(ask.pictures[0], "picture.png")
    body["mask_image_url"] = await send(ask.mask, "mask.png")
    return o.endpoint_for("inpaint"), body


def runware_image(
    refs: int, quality: str | None = None, seed: bool = True, inpaint_sized: bool = True
) -> Recipe:
    """A Runware `imageInference` task: references for change and combine (up to `refs`), the
    picture and mask for Inpaint (`inputs.seedImage`, `inputs.maskImage`). Some models refuse a
    seed (`seed=False`: Grok Imagine, CP13; FLUX.3, 2026-11-30). Ideogram's precise-edit refuses a
    size and keeps the picture's own (`inpaint_sized=False`, 2026-11-30)."""

    async def recipe(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
        task: dict[str, Any] = {
            "taskType": "imageInference", "positivePrompt": ask.prompt, "numberResults": 1,
            "outputFormat": "PNG", "width": sixty_four(ask.width), "height": sixty_four(ask.height),
            "includeCost": True,
        }  # fmt: skip
        if seed and ask.seed is not None:
            task["seed"] = ask.seed
        if quality:
            task["settings"] = {"quality": quality}
        if ask.verb == "edit":
            if not refs:
                raise _bad("This model does not change pictures on Runware.")
            task["inputs"] = {"referenceImages": await _all(send, ask.pictures, refs)}
        elif ask.verb == "inpaint":
            if ask.mask is None or not ask.pictures:
                raise _bad("The picture or the painted area for this job is missing.")
            task["inputs"] = {
                "seedImage": await send(ask.pictures[0], "picture.png"),
                "maskImage": await send(ask.mask, "mask.png"),
            }
            if inpaint_sized:
                task["strength"] = 1.0  # Runware's default barely changes the painted area (CP13)
            else:
                del task["width"], task["height"]
        return o.endpoint_for(ask.verb), task

    return recipe


async def runware_send(data: bytes, name: str) -> str:
    """Runware takes a picture inside the task, as a data URI: nothing goes up first (a clip or a
    voice goes up first: `RunwareTasks.upload`)."""
    return data_uri(data)


# ---- clips ------------------------------------------------------------------------------------
#
# A clip is made at 720p (768p for MiniMax H3) without sound, at the length nearest what was asked
# that the model takes. Extend sends the clip and asks for it back with the new part after it (the
# whole of what was sent, then the new seconds): the video product keeps its own clip up to what it
# sent and joins the rest (`extend_whole`).


def seconds_in(ask: Ask, lowest: int, highest: int, default: int) -> int:
    want = round(ask.seconds) if ask.seconds else default
    return max(lowest, min(highest, want))


WIDE = ("16:9", "9:16")
SEVEN = ("16:9", "4:3", "1:1", "3:4", "9:16", "21:9")


async def _clip(send: Send, ask: Ask) -> str:
    if ask.video is None:
        raise _bad("The clip to extend is missing.")
    return await send(ask.video, "clip.mp4")


async def _first(send: Send, ask: Ask) -> str:
    if not ask.pictures:
        raise _bad("The picture for this job is missing.")
    return await send(ask.pictures[0], "picture.png")


def runware_video(
    lowest: int, highest: int, size: str, extend: str | None = None, seed: bool = True,
    audio: bool = True,
) -> Recipe:  # fmt: skip
    """A Runware `videoInference` task: the first frame for animate (`inputs.frameImages`), the
    clip for extend (`inputs.video`, with `settings.operation` where the model asks for it).
    Runware refuses a field a model does not take (CP13): `seed=False` where it takes no seed,
    `audio=False` where it has no sound switch (a clip without sound is asked for where it has)."""

    async def recipe(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
        task: dict[str, Any] = {
            "taskType": "videoInference", "positivePrompt": ask.prompt,
            "duration": seconds_in(ask, lowest, highest, 5), "resolution": size,
            "outputFormat": "MP4", "includeCost": True,
        }  # fmt: skip
        if audio:
            task["settings"] = {"audio": False}
        if seed and ask.seed is not None:
            task["seed"] = ask.seed
        if ask.verb == "animate":
            task["inputs"] = {"frameImages": [{"image": await _first(send, ask), "frame": "first"}]}
        elif ask.verb == "extend":
            if extend is None:
                raise _bad("This model does not extend a clip on Runware.")
            task["inputs"] = {"video": await _clip(send, ask)}
            if extend:
                task.setdefault("settings", {})["operation"] = extend
        return o.endpoint_for(ask.verb), task

    return recipe


async def omni_wavespeed(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    body: dict[str, Any] = {
        "prompt": ask.prompt, "duration": seconds_in(ask, 3, 15, 8),
        "aspect_ratio": aspect(ask, WIDE), "resolution": "720p",
    }  # fmt: skip
    if ask.verb == "animate":
        body["image"] = await _first(send, ask)
    elif ask.verb == "extend":
        raise _bad("Gemini Omni does not extend a clip on WaveSpeed.")
    return o.endpoint_for(ask.verb), body


async def seedance_wavespeed(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    body: dict[str, Any] = {
        "prompt": ask.prompt, "duration": seconds_in(ask, 4, 30, 5), "resolution": "720p",
        "generate_audio": False,
    }  # fmt: skip
    if ask.verb == "animate":
        body["image"] = await _first(send, ask)
    elif ask.verb == "extend":
        body["video"] = await _clip(send, ask)
    else:
        body["aspect_ratio"] = aspect(ask, SEVEN)
    return o.endpoint_for(ask.verb), body


async def h3_fal(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    body: dict[str, Any] = {
        "prompt": ask.prompt, "duration": seconds_in(ask, 5, 10, 5), "resolution": "768P",
    }  # fmt: skip
    if ask.seed is not None:
        body["seed"] = ask.seed
    if ask.verb == "extend":
        body |= {"video_url": await _clip(send, ask), "output": "extended"}
        return o.endpoint_for("extend"), body
    body["prompt_expansion_mode"] = "balanced"
    if ask.verb == "animate":
        body["image_url"] = await _first(send, ask)
    else:
        body["aspect_ratio"] = aspect(ask, SEVEN)
    return o.endpoint_for(ask.verb), body


async def grok_video_fal(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    body: dict[str, Any] = {
        "prompt": ask.prompt, "duration": seconds_in(ask, 1, 15, 6), "resolution": "720p",
    }  # fmt: skip
    if ask.verb == "animate":
        body["image_url"] = await _first(send, ask)
    elif ask.verb == "extend":
        raise _bad("Grok Imagine Video does not extend a clip.")
    else:
        body["aspect_ratio"] = aspect(ask, ("16:9", "4:3", "3:2", "1:1", "2:3", "3:4", "9:16"))
    return o.endpoint_for(ask.verb), body


# ---- the video models added 2026-11-30 (docs/spikes/video-models-2026-11.md) ----------------

# Runware's sizes at 720p for a model that takes no `resolution` without a picture (Kling 3.0: none
# at all; Wan 3.0: only with a first frame), by ratio
KLING_RUNWARE = {"16:9": (1280, 720), "1:1": (960, 960), "9:16": (720, 1280)}
WAN_RUNWARE = KLING_RUNWARE | {"4:3": (1104, 832), "3:4": (832, 1104)}
FIVE = ("16:9", "9:16", "1:1", "4:3", "3:4")


def _sized(task: dict[str, Any], ask: Ask, sizes: dict[str, tuple[int, int]]) -> None:
    task["width"], task["height"] = sizes[aspect(ask, tuple(sizes))]


async def kling_runware(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """Kling 3.0 Standard: no seed and no `resolution`; a size from its three on make (left out
    with a first frame, which sets it); its sound switch under `providerSettings.klingai`."""
    task: dict[str, Any] = {
        "taskType": "videoInference", "positivePrompt": ask.prompt,
        "duration": seconds_in(ask, 3, 15, 5), "outputFormat": "MP4", "includeCost": True,
        "providerSettings": {"klingai": {"sound": False}},
    }  # fmt: skip
    if ask.verb == "animate":
        task["inputs"] = {"frameImages": [{"image": await _first(send, ask), "frame": "first"}]}
    elif ask.verb == "extend":
        raise _bad("Kling 3.0 does not extend a clip.")
    else:
        _sized(task, ask, KLING_RUNWARE)
    return o.endpoint_for(ask.verb), task


async def wan_runware(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """Wan 3.0: `resolution` only with a first frame, else a size; `settings.audio` off."""
    task: dict[str, Any] = {
        "taskType": "videoInference", "positivePrompt": ask.prompt,
        "duration": seconds_in(ask, 2, 30, 5), "outputFormat": "MP4", "includeCost": True,
        "settings": {"audio": False},
    }  # fmt: skip
    if ask.seed is not None:
        task["seed"] = ask.seed
    if ask.verb == "animate":
        task["resolution"] = "720p"
        task["inputs"] = {"frameImages": [{"image": await _first(send, ask), "frame": "first"}]}
    elif ask.verb == "extend":
        raise _bad("Wan 3.0 does not extend a clip on Runware.")
    else:
        _sized(task, ask, WAN_RUNWARE)
    return o.endpoint_for(ask.verb), task


async def kling_wavespeed(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """Kling 3.0 Standard: no resolution field (720p) and no seed; `sound` off."""
    body: dict[str, Any] = {
        "prompt": ask.prompt, "duration": seconds_in(ask, 3, 15, 5), "sound": False,
    }  # fmt: skip
    if ask.verb == "animate":
        body["image"] = await _first(send, ask)
    elif ask.verb == "extend":
        raise _bad("Kling 3.0 does not extend a clip.")
    else:
        body["aspect_ratio"] = aspect(ask, ("16:9", "9:16", "1:1"))
    return o.endpoint_for(ask.verb), body


async def wan_fal(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """Wan 3.0: the first frame is `start_image_url`; `audio` off."""
    body: dict[str, Any] = {
        "prompt": ask.prompt, "duration": seconds_in(ask, 2, 30, 5), "resolution": "720p",
        "audio": False,
    }  # fmt: skip
    if ask.seed is not None:
        body["seed"] = ask.seed
    if ask.verb == "animate":
        body["start_image_url"] = await _first(send, ask)
    elif ask.verb == "extend":
        raise _bad("Wan 3.0 does not extend a clip on fal.ai.")
    else:
        body["aspect_ratio"] = aspect(ask, SEVEN[:5])
    return o.endpoint_for(ask.verb), body


async def happyhorse_wavespeed(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """HappyHorse 1.0: always with sound (no switch). Extend's `duration` is the new part, and
    the answer is the whole clip."""
    body: dict[str, Any] = {
        "prompt": ask.prompt, "duration": seconds_in(ask, 3, 15, 5), "resolution": "720p",
    }  # fmt: skip
    if ask.seed is not None:
        body["seed"] = ask.seed
    if ask.verb == "animate":
        body["image"] = await _first(send, ask)
    elif ask.verb == "extend":
        body["video"] = await _clip(send, ask)
    else:
        body["aspect_ratio"] = aspect(ask, FIVE)
    return o.endpoint_for(ask.verb), body


async def happyhorse_fal(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """HappyHorse 1.0 on fal.ai: always with sound; no extend."""
    body: dict[str, Any] = {
        "prompt": ask.prompt, "duration": seconds_in(ask, 3, 15, 5), "resolution": "720p",
    }  # fmt: skip
    if ask.seed is not None:
        body["seed"] = ask.seed
    if ask.verb == "animate":
        body["image_url"] = await _first(send, ask)
    elif ask.verb == "extend":
        raise _bad("HappyHorse does not extend a clip on fal.ai.")
    else:
        body["aspect_ratio"] = aspect(ask, FIVE)
    return o.endpoint_for(ask.verb), body


def _heard(ask: Ask, most: int) -> None:
    """A scene's sound must be as long as the provider takes (2 s up to `most`)."""
    if ask.audio is None:
        raise _bad("The sound for this scene is missing.")
    if ask.seconds is not None and not 2 <= ask.seconds <= most + 0.05:
        raise _bad(f"A scene in the cloud is 2 to {most} seconds long.")


def _upright(picture: bytes) -> bool:
    """Whether a picture is taller than wide (a picture that cannot be read counts as wide)."""
    try:
        with Image.open(io.BytesIO(picture)) as im:
            return im.height > im.width
    except (OSError, ValueError):
        return False


async def ltx_fal(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """LTX-2.5 Fast: an even length from 6 to 20 s at 24 frames a second, no seed, sound off. A
    scene (`audio-to-video/fast`) is the sound's length (2 to 20 s) from the first picture; it
    takes no seed and no setting."""
    if ask.verb == "animate_audio":
        _heard(ask, 20)
        scene: dict[str, Any] = {
            "audio_url": await send(ask.audio or b"", "sound.wav"),
            "image_url": await _first(send, ask), "prompt": ask.prompt, "aspect_ratio": "auto",
        }  # fmt: skip
        return o.endpoint_for("animate_audio"), scene
    body: dict[str, Any] = {
        "prompt": ask.prompt, "duration": min(20, max(6, 2 * round(seconds_in(ask, 6, 20, 6) / 2))),
        "resolution": "720p", "fps": 24, "generate_audio": False,
    }  # fmt: skip
    if ask.verb == "animate":
        body["image_url"] = await _first(send, ask)
    elif ask.verb == "extend":
        raise _bad("LTX-2.5 does not extend a clip in the cloud.")
    else:
        body["aspect_ratio"] = aspect(ask, WIDE)
    return o.endpoint_for(ask.verb), body


async def ltx_wavespeed(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """LTX-2.5 on WaveSpeed: 5 to 20 s, always with sound (no switch)."""
    body: dict[str, Any] = {
        "prompt": ask.prompt, "duration": seconds_in(ask, 5, 20, 6), "resolution": "720p",
        "seed": ask.seed if ask.seed is not None else -1,
    }  # fmt: skip
    if ask.verb == "animate":
        body["image"] = await _first(send, ask)
    elif ask.verb == "extend":
        raise _bad("LTX-2.5 does not extend a clip in the cloud.")
    else:
        body["aspect_ratio"] = aspect(ask, WIDE)
    return o.endpoint_for(ask.verb), body


async def _as_mp3(sound: bytes) -> bytes:
    """A WAV as MP3: Runware takes MP3, MP4, OGG or M4A sound, never WAV (MU7's paid run,
    2026-12-10). Other sound is sent as it is. The ffmpeg is the one `imageio-ffmpeg` brings (the
    desktop's engine has it), else the one on the PATH."""
    if sound[:4] != b"RIFF":
        return sound
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        exe = shutil.which("ffmpeg")
    if not exe:
        raise _bad("This computer has no ffmpeg to send the sound to Runware.")
    p = await asyncio.create_subprocess_exec(
        exe, "-hide_banner", "-loglevel", "error", "-f", "wav", "-i", "pipe:0",
        "-c:a", "libmp3lame", "-b:a", "192k", "-f", "mp3", "pipe:1",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )  # fmt: skip
    out, _ = await p.communicate(sound)
    if p.returncode != 0 or not out:
        raise _bad("The scene's sound could not be turned into MP3 for Runware.")
    return out


async def ltx_pro_runware(ask: Ask, o: Offer, send: Send) -> tuple[str, dict[str, Any]]:
    """LTX-2.5 Pro on Runware: 6, 8 or 10 s at 720p, the first picture for animate. A scene is
    the sound's length (2 to 10 s) at 1080p, with the picture as its one reference (Runware takes
    no first frame with a sound)."""
    task: dict[str, Any] = {
        "taskType": "videoInference", "positivePrompt": ask.prompt, "fps": 24,
        "outputFormat": "MP4", "includeCost": True,
    }  # fmt: skip
    if ask.verb == "animate_audio":
        _heard(ask, 10)
        picture = await _first(send, ask)
        tall = _upright(ask.pictures[0])
        task |= {"width": 1080 if tall else 1920, "height": 1920 if tall else 1080}
        task["inputs"] = {
            "audio": await send(await _as_mp3(ask.audio or b""), "sound.mp3"),
            "referenceImages": [picture],
        }
        return o.endpoint_for("animate_audio"), task
    if ask.verb == "extend":
        raise _bad("LTX-2.5 does not extend a clip in the cloud.")
    tall = bool(ask.width and ask.height and ask.height > ask.width)
    if ask.verb == "animate":
        tall = _upright(ask.pictures[0]) if ask.pictures else tall
        task["inputs"] = {"frameImages": [{"image": await _first(send, ask), "frame": "first"}]}
    want = round(ask.seconds) if ask.seconds else 6
    task |= {"duration": min((6, 8, 10), key=lambda d: abs(d - want)),
             "width": 720 if tall else 1280, "height": 1280 if tall else 720}  # fmt: skip
    return o.endpoint_for(ask.verb), task


# the offers whose Extend answers only the new part, which begins where the clip it was sent ends
# (CP13: Seedance on Runware; on WaveSpeed it is the same ByteDance model, not yet seen); every
# other offer answers the clip it was sent, then the new part
EXTEND_NEW_PART_ONLY = {("runware", "seedance-2.5"), ("wavespeed", "seedance-2.5")}

RECIPES: dict[tuple[str, str], Recipe] = {
    ("wavespeed", "gpt-image-2.5"): gpt_image_wavespeed,
    ("fal", "gpt-image-2.5"): gpt_image_fal,
    ("runware", "nano-banana-2.1"): runware_image(14),
    ("wavespeed", "nano-banana-2.1"): nano_banana_wavespeed,
    ("runware", "grok-imagine-image-2.0"): runware_image(5, "medium", seed=False),
    ("fal", "grok-imagine-image-2.0"): grok_image_fal,
    ("runware", "flux-3-klein"): runware_image(4),
    ("fal", "flux-3-klein"): klein_fal,
    ("runware", "z-image-turbo"): runware_image(0),
    ("fal", "z-image-turbo"): z_image_fal,
    ("wavespeed", "gpt-image-2.6-sunburst"): gpt_image_wavespeed,
    ("fal", "gpt-image-2.6-sunburst"): gpt_image_26_fal,
    ("wavespeed", "gpt-image-2.6-flare"): gpt_image_wavespeed,
    ("fal", "gpt-image-2.6-flare"): gpt_image_26_fal,
    ("runware", "nano-banana-pro"): runware_image(14),
    ("wavespeed", "nano-banana-pro"): nano_banana_wavespeed,
    ("runware", "flux-3"): runware_image(10, seed=False),
    ("fal", "flux-3"): flux3_fal,
    ("fal", "mai-image-2.7"): mai_fal(),
    ("wavespeed", "mai-image-2.7"): mai_wavespeed,
    ("fal", "mai-image-2.7-flash"): mai_fal(),
    ("wavespeed", "mai-image-2.7-flash"): mai_wavespeed,
    ("runware", "qwen-image-2.1"): runware_image(10),
    ("fal", "qwen-image-2.1"): qwen_fal,
    ("runware", "ideogram-4.6"): runware_image(4, inpaint_sized=False),
    ("fal", "ideogram-4.6"): ideogram_fal,
    ("runware", "gemini-omni-flash-1.2"): runware_video(3, 15, "720p", "", seed=False, audio=False),
    ("wavespeed", "gemini-omni-flash-1.2"): omni_wavespeed,
    ("runware", "seedance-2.5"): runware_video(4, 30, "720p", "extend"),
    ("wavespeed", "seedance-2.5"): seedance_wavespeed,
    ("runware", "minimax-h3-max"): runware_video(5, 15, "768p", audio=False),
    ("fal", "minimax-h3-max"): h3_fal,
    ("runware", "minimax-h3-max-turbo"): runware_video(5, 15, "768p", audio=False),
    ("fal", "minimax-h3-max-turbo"): h3_fal,
    ("runware", "grok-imagine-video-1.5-lite"): runware_video(
        1, 15, "720p", seed=False, audio=False
    ),
    ("fal", "grok-imagine-video-1.5-lite"): grok_video_fal,
    ("runware", "kling-3.0"): kling_runware,
    ("wavespeed", "kling-3.0"): kling_wavespeed,
    ("runware", "wan-3.0"): wan_runware,
    ("fal", "wan-3.0"): wan_fal,
    ("wavespeed", "happyhorse-1.0"): happyhorse_wavespeed,
    ("fal", "happyhorse-1.0"): happyhorse_fal,
    ("fal", "ltx-2.5-fast"): ltx_fal,
    ("wavespeed", "ltx-2.5-fast"): ltx_wavespeed,
    ("runware", "ltx-2.5-pro"): ltx_pro_runware,
}
