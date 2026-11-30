"""What each picture offer is sent (ADR-0100, stage CP4): make, change, combine and Inpaint on every
offer of the Images table, with each provider's own field names; a job an offer cannot take is
refused before anything is sent, so the next offer may take it."""

import io

import pytest
from PIL import Image
from wasifyai_media_worker.cloud_recipes import (
    RECIPES,
    Ask,
    aspect,
    mask_as_alpha,
    runware_send,
    sixty_four,
)
from wasifyai_platform_sdk.fal import FalError
from wasifyai_platform_sdk.offers import offer


def png(colour=(10, 20, 30), size=(64, 48), mode="RGB") -> bytes:
    buf = io.BytesIO()
    Image.new(mode, size, colour).save(buf, "PNG")
    return buf.getvalue()


PIC, PIC2 = png(), png((200, 0, 0))
MASK = png(255, (64, 48), "L")  # white: change it all


class Sent:
    def __init__(self):
        self.names: list[str] = []

    async def __call__(self, data: bytes, name: str) -> str:
        self.names.append(name)
        return f"https://files.example/{name}"


def ask(capability="image.generate", **kw) -> Ask:
    return Ask(capability, "A red apple", width=1024, height=768, seed=7, **kw)


OFFERS = {
    "gpt-image-2.5": {
        "wavespeed": offer("wavespeed", "openai/gpt-image-2.5-sunburst/text-to-image", 0.09,
                           "picture", "edit", "mask",
                           endpoints={"edit": "openai/gpt-image-2.5-sunburst/edit"}),
        "fal": offer("fal", "openai/gpt-image-2.5/sunburst/text-to-image", 0.125, "picture",
                     "edit", "mask", endpoints={"edit": "openai/gpt-image-2.5/sunburst/edit"}),
    },
    "z-image-turbo": {
        "runware": offer("runware", "runware:z-image@turbo", 0.002, "picture", "mask"),
        "fal": offer("fal", "fal-ai/z-image/turbo", 0.005, "picture", "mask",
                     endpoints={"inpaint": "fal-ai/z-image/turbo/inpaint"}),
    },
}  # fmt: skip


async def test_gpt_image_on_wavespeed_makes_changes_and_paints_with_its_mask():
    o = OFFERS["gpt-image-2.5"]["wavespeed"]
    recipe = RECIPES[("wavespeed", "gpt-image-2.5")]
    endpoint, body = await recipe(ask(), o, Sent())
    assert endpoint == "openai/gpt-image-2.5-sunburst/text-to-image"
    assert body == {
        "prompt": "A red apple", "quality": "high", "resolution": "1k", "aspect_ratio": "4:3",
        "output_format": "png",
    }  # fmt: skip
    sent = Sent()
    endpoint, body = await recipe(ask("image.inpaint", pictures=(PIC,), mask=MASK), o, sent)
    assert endpoint == "openai/gpt-image-2.5-sunburst/edit"
    assert body["images"] == ["https://files.example/picture0.png"]
    assert body["mask_image"] == "https://files.example/mask.png"
    assert sent.names == ["picture0.png", "mask.png"]


async def test_gpt_image_on_fal_names_its_own_fields():
    o = OFFERS["gpt-image-2.5"]["fal"]
    recipe = RECIPES[("fal", "gpt-image-2.5")]
    endpoint, body = await recipe(ask("image.reference", pictures=(PIC, PIC2)), o, Sent())
    assert endpoint == "openai/gpt-image-2.5/sunburst/edit"
    assert body["image_urls"] == [
        "https://files.example/picture0.png", "https://files.example/picture1.png",
    ]  # fmt: skip
    assert body["image_size"] == {"width": 1024, "height": 768} and "mask_url" not in body


def test_the_openai_mask_is_clear_where_the_change_goes():
    half = Image.new("L", (4, 2), 0)
    half.putpixel((0, 0), 255)
    buf = io.BytesIO()
    half.save(buf, "PNG")
    out = Image.open(io.BytesIO(mask_as_alpha(buf.getvalue(), png(size=(8, 4)))))
    assert out.mode == "RGBA" and out.size == (8, 4)  # the picture's size
    clear, kept = out.getpixel((0, 0)), out.getpixel((7, 3))
    assert isinstance(clear, tuple) and isinstance(kept, tuple)
    assert clear[3] == 0 and kept[3] == 255


async def test_z_image_paints_on_runware_with_the_files_in_the_task_and_on_fal_by_address():
    rw = RECIPES[("runware", "z-image-turbo")]
    endpoint, task = await rw(
        ask("image.inpaint", pictures=(PIC,), mask=MASK), OFFERS["z-image-turbo"]["runware"],
        runware_send,
    )  # fmt: skip
    assert endpoint == "runware:z-image@turbo" and task["taskType"] == "imageInference"
    assert task["inputs"]["seedImage"].startswith("data:image/png;base64,")
    assert task["inputs"]["maskImage"].startswith("data:image/png;base64,")
    assert (task["width"], task["height"], task["seed"]) == (1024, 768, 7)
    assert task["includeCost"] is True
    assert task["strength"] == 1.0  # the default barely changed the painted area (CP13)
    fal = RECIPES[("fal", "z-image-turbo")]
    endpoint, body = await fal(
        ask("image.inpaint", pictures=(PIC,), mask=MASK), OFFERS["z-image-turbo"]["fal"], Sent()
    )
    assert endpoint == "fal-ai/z-image/turbo/inpaint"
    assert body["image_url"] == "https://files.example/picture.png"
    assert body["mask_image_url"] == "https://files.example/mask.png"


@pytest.mark.parametrize(
    ("provider", "model", "refs"),
    [("runware", "nano-banana-2.1", 14), ("runware", "grok-imagine-image-2.0", 5),
     ("runware", "flux-3-klein", 4), ("runware", "nano-banana-pro", 14), ("runware", "flux-3", 10),
     ("runware", "qwen-image-2.1", 10), ("runware", "ideogram-4.6", 4)],
)  # fmt: skip
async def test_runware_changes_a_picture_with_its_references(provider, model, refs):
    o = offer(provider, f"{model}:air", 0.01, "picture", "edit")
    many = tuple(png((i, i, i)) for i in range(refs + 2))
    endpoint, task = await RECIPES[(provider, model)](
        ask("image.edit", pictures=many), o, runware_send
    )
    assert endpoint == f"{model}:air"
    assert len(task["inputs"]["referenceImages"]) == refs  # no more than it takes
    # Runware refuses a seed for Grok Imagine (CP13) and FLUX.3 (2026-11-30); the others take it
    assert ("seed" in task) == (model not in ("grok-imagine-image-2.0", "flux-3"))


async def test_an_offer_that_cannot_take_the_job_says_so_before_sending():
    with pytest.raises(FalError) as e:
        await RECIPES[("runware", "z-image-turbo")](
            ask("image.edit", pictures=(PIC,)), OFFERS["z-image-turbo"]["runware"], runware_send
        )
    assert e.value.before_running
    with pytest.raises(FalError) as e:
        await RECIPES[("wavespeed", "gpt-image-2.5")](
            ask("image.inpaint", pictures=(PIC,)), OFFERS["gpt-image-2.5"]["wavespeed"], Sent()
        )
    assert e.value.before_running and "painted area" in e.value.message


def test_sizes_and_ratios():
    assert aspect(ask(), ("1:1", "16:9", "4:3")) == "4:3"
    assert aspect(Ask("image.generate", "x"), ("16:9", "1:1")) == "1:1"
    assert (sixty_four(1000), sixty_four(None), sixty_four(9000)) == (1024, 1024, 2048)


async def test_the_full_flux_3_on_fal_makes_and_changes_with_up_to_ten_pictures():
    o = offer("fal", "blackforestlabs/flux-3/text-to-image", 0.048, "picture", "edit",
              endpoints={"edit": "blackforestlabs/flux-3/edit-image"})  # fmt: skip
    recipe = RECIPES[("fal", "flux-3")]
    endpoint, body = await recipe(ask(), o, Sent())
    assert endpoint == "blackforestlabs/flux-3/text-to-image"
    # a ratio and a resolution, PNG; it takes no width, height or seed
    assert (body["aspect_ratio"], body["resolution"], body["output_format"]) == ("4:3", "1k", "png")
    assert "image_size" not in body and "seed" not in body
    many = tuple(png((i, i, i)) for i in range(12))
    endpoint, body = await recipe(ask("image.reference", pictures=many), o, Sent())
    assert endpoint == "blackforestlabs/flux-3/edit-image"
    assert len(body["image_urls"]) == 10


async def test_gpt_image_2_6_on_fal_sends_our_mask_as_it_is():
    """Its mask is white where the change goes, as ours is; 2.5's is clear there."""
    o = offer("fal", "openai/gpt-image-2.6/sunburst/text-to-image", 0.07, "picture", "edit",
              "mask", endpoints={"edit": "openai/gpt-image-2.6/sunburst/edit"})  # fmt: skip
    sent: dict[str, bytes] = {}

    async def keep(data: bytes, name: str) -> str:
        sent[name] = data
        return f"https://files.example/{name}"

    endpoint, body = await RECIPES[("fal", "gpt-image-2.6-sunburst")](
        ask("image.inpaint", pictures=(PIC,), mask=MASK), o, keep
    )
    assert endpoint == "openai/gpt-image-2.6/sunburst/edit"
    assert sent["mask.png"] == MASK and body["quality"] == "high"


@pytest.mark.parametrize("provider", ["fal", "wavespeed"])
@pytest.mark.parametrize("model", ["mai-image-2.7", "mai-image-2.7-flash"])
async def test_mai_image_makes_and_changes_with_up_to_five_pictures(provider, model):
    o = offer(
        provider, f"{model}/make", 0.03, "picture", "edit", endpoints={"edit": f"{model}/edit"}
    )
    recipe = RECIPES[(provider, model)]
    endpoint, body = await recipe(ask(), o, Sent())
    assert endpoint == f"{model}/make" and "seed" not in body
    if provider == "fal":
        assert body["image_size"] == {"width": 1024, "height": 768}
        _, small = await recipe(Ask("image.generate", "x", width=512, height=512), o, Sent())
        assert small["image_size"] == {"width": 768, "height": 768}  # at least 768 a side
    else:
        assert body == {"prompt": "A red apple", "aspect_ratio": "4:3", "resolution": "1k"}
    many = tuple(png((i, i, i)) for i in range(7))
    endpoint, body = await recipe(ask("image.edit", pictures=many), o, Sent())
    assert endpoint == f"{model}/edit"
    assert len(body["image_urls" if provider == "fal" else "images"]) == 5


async def test_qwen_image_on_fal_sizes_in_thirty_twos_with_a_seed():
    o = offer("fal", "q/make", 0.02, "picture", "edit", endpoints={"edit": "q/edit"})
    _, body = await RECIPES[("fal", "qwen-image-2.1")](
        Ask("image.generate", "x", width=1000, height=700, seed=3), o, Sent()
    )
    assert body["image_size"] == {"width": 992, "height": 704} and body["seed"] == 3
    many = tuple(png((i, i, i)) for i in range(12))
    endpoint, body = await RECIPES[("fal", "qwen-image-2.1")](
        ask("image.reference", pictures=many), o, Sent()
    )
    assert endpoint == "q/edit" and len(body["image_urls"]) == 10


async def test_ideogram_on_fal_paints_with_a_mask_black_where_it_changes():
    o = offer("fal", "ideogram/v4.6", 0.06, "picture", "edit", "mask",
              endpoints={"edit": "ideogram/v4.6/edit"})  # fmt: skip
    sent: dict[str, bytes] = {}

    async def keep(data: bytes, name: str) -> str:
        sent[name] = data
        return f"https://files.example/{name}"

    endpoint, body = await RECIPES[("fal", "ideogram-4.6")](
        ask("image.inpaint", pictures=(PIC, PIC2), mask=MASK), o, keep
    )
    assert endpoint == "ideogram/v4.6/edit"
    assert body["image_url"].endswith("picture0.png")
    assert body["reference_image_urls"] == ["https://files.example/picture1.png"]
    painted = Image.open(io.BytesIO(sent["mask.png"])).convert("L")
    assert painted.getpixel((0, 0)) == 0  # ours was white there
    endpoint, body = await RECIPES[("fal", "ideogram-4.6")](ask(), o, Sent())
    assert endpoint == "ideogram/v4.6" and body["image_size"] == {"width": 1024, "height": 768}


async def test_ideogram_on_runware_paints_with_its_precise_edit_model():
    o = offer("runware", "ideogram:4.6@0", 0.06, "picture", "edit", "mask",
              endpoints={"inpaint": "ideogram:4.6@precise-edit"})  # fmt: skip
    endpoint, task = await RECIPES[("runware", "ideogram-4.6")](
        ask("image.inpaint", pictures=(PIC,), mask=MASK), o, runware_send
    )
    assert endpoint == "ideogram:4.6@precise-edit" and "maskImage" in task["inputs"]
    # precise-edit keeps the picture's own size and refuses one (the real run, 2026-11-30)
    assert "width" not in task and "height" not in task and "strength" not in task


async def test_flux_3_on_runware_sends_no_seed():
    o = offer("runware", "bfl:flux@3-image", 0.048, "picture", "edit")
    _, task = await RECIPES[("runware", "flux-3")](ask(), o, runware_send)
    assert "seed" not in task  # Runware: "The parameter 'seed' is not recognized" (2026-11-30)


@pytest.mark.parametrize("model", ["gpt-image-2.6-sunburst", "gpt-image-2.6-flare"])
async def test_gpt_image_2_6_takes_the_2_5_fields(model):
    variant = model.rsplit("-", 1)[1]
    o = offer(
        "wavespeed",
        f"openai/gpt-image-2.6-{variant}/text-to-image",
        0.06,
        "picture",
        "edit",
        "mask",
        endpoints={"edit": f"openai/gpt-image-2.6-{variant}/edit"},
    )
    endpoint, body = await RECIPES[("wavespeed", model)](
        ask("image.inpaint", pictures=(PIC,), mask=MASK), o, Sent()
    )
    assert endpoint == f"openai/gpt-image-2.6-{variant}/edit"
    assert body["mask_image"] == "https://files.example/mask.png"
    assert body["quality"] == "high"


# ---- the video models added 2026-11-30 -----------------------------------------------------------


def clip_ask(capability="video.generate", seconds=5.0, **kw) -> Ask:
    return Ask(
        capability, "A horse on a beach", width=1280, height=720, seed=7, seconds=seconds, **kw
    )


def vo(provider: str, endpoint: str, *can: str, **endpoints: str):
    return offer(provider, endpoint, 0.1, "second", *can, endpoints=endpoints)


async def test_kling_on_runware_sends_a_size_no_seed_and_no_sound():
    o = vo("runware", "klingai:kling-video@3-standard", "animate")
    _, task = await RECIPES[("runware", "kling-3.0")](clip_ask(), o, runware_send)
    assert (task["width"], task["height"]) == (1280, 720) and "resolution" not in task
    assert "seed" not in task and task["providerSettings"] == {"klingai": {"sound": False}}
    _, task = await RECIPES[("runware", "kling-3.0")](
        clip_ask("video.animate", pictures=(PIC,)), o, runware_send
    )
    assert "width" not in task and task["inputs"]["frameImages"][0]["frame"] == "first"


async def test_wan_on_runware_takes_a_resolution_only_with_a_first_frame():
    o = vo("runware", "alibaba:wan@3.0", "animate")
    _, task = await RECIPES[("runware", "wan-3.0")](clip_ask(seconds=1.0), o, runware_send)
    assert (task["width"], task["height"]) == (1280, 720) and "resolution" not in task
    assert task["duration"] == 2 and task["settings"] == {"audio": False} and task["seed"] == 7
    _, task = await RECIPES[("runware", "wan-3.0")](
        clip_ask("video.animate", pictures=(PIC,)), o, runware_send
    )
    assert task["resolution"] == "720p" and "width" not in task


async def test_kling_on_wavespeed_and_wan_on_fal():
    o = vo("wavespeed", "kwaivgi/kling-v3.0-std/text-to-video", "animate",
           animate="kwaivgi/kling-v3.0-std/image-to-video")  # fmt: skip
    _, body = await RECIPES[("wavespeed", "kling-3.0")](clip_ask(seconds=40.0), o, Sent())
    assert body == {"prompt": "A horse on a beach", "duration": 15, "sound": False,
                    "aspect_ratio": "16:9"}  # fmt: skip
    o = vo("fal", "alibaba/wan-3.0/text-to-video", "animate",
           animate="alibaba/wan-3.0/image-to-video")  # fmt: skip
    endpoint, body = await RECIPES[("fal", "wan-3.0")](
        clip_ask("video.animate", pictures=(PIC,)), o, Sent()
    )
    assert endpoint == "alibaba/wan-3.0/image-to-video"
    assert body["start_image_url"].endswith("picture.png") and body["audio"] is False


async def test_happyhorse_extends_on_wavespeed_only():
    o = vo("wavespeed", "alibaba/happyhorse-1.0/text-to-video", "animate", "extend",
           extend="alibaba/happyhorse-1.0/video-extend")  # fmt: skip
    endpoint, body = await RECIPES[("wavespeed", "happyhorse-1.0")](
        clip_ask("video.extend", video=b"clip"), o, Sent()
    )
    assert endpoint == "alibaba/happyhorse-1.0/video-extend"
    assert body["video"].endswith("clip.mp4") and body["resolution"] == "720p"
    with pytest.raises(FalError):
        await RECIPES[("fal", "happyhorse-1.0")](
            clip_ask("video.extend", video=b"clip"), vo("fal", "x", "animate"), Sent()
        )


@pytest.mark.parametrize(("asked", "sent"), [(1.0, 6), (7.0, 8), (11.0, 12), (30.0, 20)])
async def test_ltx_on_fal_takes_an_even_length_without_a_seed(asked, sent):
    o = vo("fal", "lightricks/ltx-2.5/text-to-video/fast", "animate")
    _, body = await RECIPES[("fal", "ltx-2.5-fast")](clip_ask(seconds=asked), o, Sent())
    assert body["duration"] == sent and "seed" not in body
    assert body["fps"] == 24 and body["generate_audio"] is False


async def test_ltx_on_wavespeed_sends_its_random_seed_when_none_was_asked():
    o = vo("wavespeed", "wavespeed-ai/ltx-2.5/text-to-video", "animate")
    ask_ = Ask("video.generate", "A horse", width=720, height=1280, seconds=3.0)
    _, body = await RECIPES[("wavespeed", "ltx-2.5-fast")](ask_, o, Sent())
    assert body["seed"] == -1 and body["duration"] == 5 and body["aspect_ratio"] == "9:16"
