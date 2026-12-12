# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""Build the song-driven LTX-2.5 workflows of Music Video (ADR-0112, measured in docs/spikes/musicvideo-mu0.md) from the
app's own `ltx-2.5-i2v.json`, and their map files. Run it again whenever `ltx-2.5-i2v.json` changes:

    uv run python -I scripts/build_a2v_workflows.py

Six workflows, all with the scene's slice of sound encoded by LTX-2.5's audio VAE and frozen (noise mask 0), so the
picture moves to the sound instead of the model making its own:

    ltx-2.5-a2v-draft        first pass only (8 steps at half size), decoded there: quick, to judge the motion
    ltx-2.5-a2v              both passes (x2 spatial upscaler, 3 refine steps): the final scene
    ltx-2.5-a2v-smooth       the final scene plus the x2 temporal upscaler: 48 frames a second
    ltx-2.5-a2v-ends-*       the same three with a last picture guiding the scene's last frame

The first pass takes the same noise in all six, so a draft and its final or smooth version with the same seed are the
same scene (MU0: the same seed gave the same scene)."""

import copy
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FOLDER = REPO / "products/wasifyai-video/workflows"
BASE = FOLDER / "ltx-2.5-i2v.json"
BASE_MAP = FOLDER / "ltx-2.5-i2v.map.yaml"
TEMPORAL = "ltx-2.5-latent-temporal-upscaler-x2-bf16-1.0.safetensors"


def _audio(w: dict) -> None:
    """The scene's sound, frozen, in place of the empty audio latent (node 21) in both passes."""
    del w["21"]
    w["50"] = {"class_type": "LoadAudio", "inputs": {"audio": "sound.wav"}}
    w["51"] = {
        "class_type": "TrimAudioDuration",
        "inputs": {"audio": ["50", 0], "start_index": 0.0, "duration": 121 / 24},
    }
    w["52"] = {
        "class_type": "LTXVAudioVAEEncode",
        "inputs": {"audio": ["51", 0], "audio_vae": ["35", 0]},
    }
    w["53"] = {"class_type": "LTXVFreezeLatent", "inputs": {"latent": ["52", 0]}}
    w["29"]["inputs"]["audio_latent"] = ["53", 0]
    w["5"]["inputs"]["audio_latent"] = ["53", 0]


def _last_picture(w: dict, two_passes: bool) -> None:
    """A last picture guiding the last frame (LTXVAddGuide at frame -1), cropped off after each pass."""
    w["60"] = {"class_type": "LoadImage", "inputs": {"image": "last.png"}}
    w["61"] = {
        "class_type": "ImageScale",
        "inputs": {"image": ["60", 0], "upscale_method": "lanczos", "width": ["42", 0], "height": ["42", 1],
                   "crop": "center"},
    }  # fmt: skip
    w["62"] = {
        "class_type": "LTXVPreprocess",
        "inputs": {"image": ["61", 0], "img_compression": 18},
    }
    w["63"] = {
        "class_type": "LTXVAddGuide",
        "inputs": {"positive": ["20", 0], "negative": ["20", 1], "vae": ["34", 0], "latent": ["16", 0],
                   "image": ["62", 0], "frame_idx": -1, "strength": 1.0},
    }  # fmt: skip
    w["29"]["inputs"]["video_latent"] = ["63", 2]
    w["37"]["inputs"]["positive"] = ["63", 0]
    w["37"]["inputs"]["negative"] = ["63", 1]
    w["64"] = {
        "class_type": "LTXVCropGuides",
        "inputs": {"positive": ["63", 0], "negative": ["63", 1], "latent": ["22", 0]},
    }
    if not two_passes:
        return
    w["8"]["inputs"]["samples"] = ["64", 2]
    w["65"] = {
        "class_type": "LTXVAddGuide",
        "inputs": {"positive": ["64", 0], "negative": ["64", 1], "vae": ["34", 0], "latent": ["9", 0],
                   "image": ["62", 0], "frame_idx": -1, "strength": 1.0},
    }  # fmt: skip
    w["5"]["inputs"]["video_latent"] = ["65", 2]
    w["38"]["inputs"]["positive"] = ["65", 0]
    w["38"]["inputs"]["negative"] = ["65", 1]
    w["66"] = {
        "class_type": "LTXVCropGuides",
        "inputs": {"positive": ["65", 0], "negative": ["65", 1], "latent": ["24", 0]},
    }
    w["28"]["inputs"]["samples"] = ["66", 2]


def _first_pass_only(w: dict, ends: bool) -> None:
    """Decode the first pass at its half size; the upscale and the refine pass are left out."""
    for node in ("3", "5", "6", "8", "9", "23", "24", "26", "38", "40"):
        del w[node]
    w["28"]["inputs"]["samples"] = ["64", 2] if ends else ["22", 0]
    w["17"]["inputs"]["samples"] = ["22", 1]


def _temporal(w: dict) -> None:
    """LTX-2.5's x2 temporal latent upscaler between the second pass and the decode: 24 to 48 frames a second."""
    w["70"] = {"class_type": "LatentUpscaleModelLoader", "inputs": {"model_name": TEMPORAL}}
    w["71"] = {
        "class_type": "LTXVLatentUpsampler",
        "inputs": {
            "samples": w["28"]["inputs"]["samples"],
            "upscale_model": ["70", 0],
            "vae": ["34", 0],
        },
    }
    w["28"]["inputs"]["samples"] = ["71", 0]
    w["72"] = {
        "class_type": "ComfyMathExpression",
        "inputs": {"expression": "a*2", "values.a": ["18", 0]},
    }
    w["25"]["inputs"]["fps"] = ["72", 0]


NOTES = {
    "draft": "the first pass only (8 steps at half size), decoded there: quick and soft, to judge the motion",
    "final": "both passes: the x2 spatial upscaler and 3 refine steps, as in ltx-2.5-i2v",
    "smooth": "both passes, then the x2 temporal upscaler before the decode: 48 frames a second, twice the frames",
}


def _map(name: str, setting: str, ends: bool) -> str:
    seeds = '    - { node: "4", field: noise_seed }\n' + (
        "" if setting == "draft" else '    - { node: "3", field: noise_seed }\n'
    )
    models = [
        "diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors",
        "text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",
        "vae/ltx-2.5-video-vae-bf16.safetensors",
        "vae/ltx-2.5-audio-vae-bf16.safetensors",
        *([] if setting == "draft" else ["latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors"]),
        *([f"latent_upscale_models/{TEMPORAL}"] if setting == "smooth" else []),
    ]  # fmt: skip
    guided = '    - { node: "37", field: model }\n' + (
        "" if setting == "draft" else '    - { node: "38", field: model }\n'
    )
    return (
        f"# made by scripts/build_a2v_workflows.py from ltx-2.5-i2v.json; do not edit by hand\n"
        f"workflow: {name}.json\n"
        f"notes: >\n"
        f"  Music Video (ADR-0112, docs/spikes/musicvideo-mu0.md): a picture and a slice of sound to video with LTX-2.5.\n"
        f"  The sound is encoded with the audio VAE and frozen, so the picture moves and sings to it; {NOTES[setting]}."
        + (" A last picture guides the scene's last frame." if ends else "")
        + "\nmodels:\n"
        + "".join(f"  - {m}\n" for m in models)
        + "inputs:\n"
        + '  prompt: { node: "19", field: text }\n'
        + "  seed:\n"
        + seeds
        + '  megapixels: { node: "11", field: megapixels }\n'
        + '  length: { node: "15", field: length }\n'
        + '  audio_seconds: { node: "51", field: duration }\n'
        + '  image: { node: "2", field: image }\n'
        + ('  image2: { node: "60", field: image }\n' if ends else "")
        + '  audio: { node: "50", field: audio }\n'
        + "outputs:\n"
        + '  video: { node: "1", type: video }\n'
        + "lora_chain:\n  loader: LoraLoaderModelOnly\n  max: 2\n"
        + '  from: { node: "33", output: 0 }\n  to:\n'
        + guided
    )


def build(setting: str, ends: bool) -> dict:
    w = copy.deepcopy(json.loads(BASE.read_text()))
    _audio(w)
    if ends:
        _last_picture(w, two_passes=setting != "draft")
    if setting == "draft":
        _first_pass_only(w, ends)
    if setting == "smooth":
        _temporal(w)
    w["1"]["inputs"]["filename_prefix"] = "video/wasifyai-musicvideo"
    return w


def main() -> None:
    for setting in ("draft", "final", "smooth"):
        for ends in (False, True):
            name = (
                "ltx-2.5-a2v"
                + ("-ends" if ends else "")
                + ("" if setting == "final" else f"-{setting}")
            )
            (FOLDER / f"{name}.json").write_text(json.dumps(build(setting, ends), indent=1) + "\n")
            (FOLDER / f"{name}.map.yaml").write_text(_map(name, setting, ends))
            print(name)


if __name__ == "__main__":
    main()
