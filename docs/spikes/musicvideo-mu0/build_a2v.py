"""MU0 spike (ADR-0112): build LTX-2.5 picture + song-slice workflows from the app's ltx-2.5-i2v.json and run them.

Spike code only, not product code. It changes the app's two-pass picture-to-video workflow so that:
  * the scene's slice of the song is encoded with LTX-2.5's audio VAE and frozen (noise mask 0), in both passes,
    instead of the empty audio latent the model would fill with its own sound;
  * optionally, LTXVModalityGuidance (ComfyUI core) adds one extra forward pass per step to strengthen
    audio-to-video sync ("audio strength");
  * optionally, a last picture guides the final frame (LTXVAddGuide at frame -1, cropped after each pass).

Usage: python -I build_a2v.py RUN_NAME [--start S] [--seconds N] [--modality X] [--last last.png] [--seed N] [--temporal]
Writes RUN_NAME.api.json beside the outputs and prints a JSON line with the timing and memory peak.
"""

import argparse
import copy
import json
import pathlib
import subprocess
import time
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[3]
BASE = REPO / "products/wasifyai-video/workflows/ltx-2.5-i2v.json"
HOST = "http://127.0.0.1:8199"
FPS = 24

PROMPT = (
    "A young woman with long wavy dark brunette hair and warm brown eyes, wearing a deep burgundy V-neck top, "
    "sings a heartfelt pop song straight to the camera. Her lips form the words of the lyrics clearly, she breathes "
    "between lines, her head sways gently with the rhythm and her eyebrows lift on the long notes. Warm natural "
    "window light, shallow depth of field, static close-up camera. Audio: a female voice singing a pop song over "
    "acoustic guitar."
)


def build(start: float, seconds: float, modality: float, last: str | None, seed: int, image: str,
          temporal: bool = False) -> dict:
    w = copy.deepcopy(json.loads(BASE.read_text()))
    frames = int(round(seconds * FPS)) // 8 * 8 + 1  # LTX wants 8n + 1 frames
    w["2"]["inputs"]["image"] = image
    w["19"]["inputs"]["text"] = PROMPT
    w["3"]["inputs"]["noise_seed"] = seed
    w["4"]["inputs"]["noise_seed"] = seed
    w["15"]["inputs"]["length"] = frames

    # The song slice, frozen, replaces LTXVEmptyLatentAudio (node 21) in both passes.
    del w["21"]
    w["50"] = {"class_type": "LoadAudio", "inputs": {"audio": "song.wav"}}
    w["51"] = {
        "class_type": "TrimAudioDuration",
        "inputs": {"audio": ["50", 0], "start_index": start, "duration": frames / FPS},
    }
    w["52"] = {"class_type": "LTXVAudioVAEEncode", "inputs": {"audio": ["51", 0], "audio_vae": ["35", 0]}}
    w["53"] = {"class_type": "LTXVFreezeLatent", "inputs": {"latent": ["52", 0]}}
    w["29"]["inputs"]["audio_latent"] = ["53", 0]
    w["5"]["inputs"]["audio_latent"] = ["53", 0]

    if modality > 1.0:
        w["54"] = {
            "class_type": "LTXVModalityGuidance",
            "inputs": {"model": ["33", 0], "modality_scale": modality, "start_percent": 0.0, "end_percent": 1.0},
        }
        w["37"]["inputs"]["model"] = ["54", 0]
        w["38"]["inputs"]["model"] = ["54", 0]

    if last:
        w["60"] = {"class_type": "LoadImage", "inputs": {"image": last}}
        # same size as the first picture (node 42 reads node 11), so both guides share the clip's shape
        w["61"] = {
            "class_type": "ImageScale",
            "inputs": {"image": ["60", 0], "upscale_method": "lanczos", "width": ["42", 0], "height": ["42", 1],
                       "crop": "center"},
        }
        w["62"] = {"class_type": "LTXVPreprocess", "inputs": {"image": ["61", 0], "img_compression": 18}}
        # pass 1: guide the last frame, crop the guide frames off before the upscale
        w["63"] = {
            "class_type": "LTXVAddGuide",
            "inputs": {"positive": ["20", 0], "negative": ["20", 1], "vae": ["34", 0], "latent": ["16", 0],
                       "image": ["62", 0], "frame_idx": -1, "strength": 1.0},
        }
        w["29"]["inputs"]["video_latent"] = ["63", 2]
        w["37"]["inputs"]["positive"] = ["63", 0]
        w["37"]["inputs"]["negative"] = ["63", 1]
        w["64"] = {
            "class_type": "LTXVCropGuides",
            "inputs": {"positive": ["63", 0], "negative": ["63", 1], "latent": ["22", 0]},
        }
        w["8"]["inputs"]["samples"] = ["64", 2]
        # pass 2: the same guide at full size, cropped before decoding
        w["65"] = {
            "class_type": "LTXVAddGuide",
            "inputs": {"positive": ["64", 0], "negative": ["64", 1], "vae": ["34", 0], "latent": ["9", 0],
                       "image": ["62", 0], "frame_idx": -1, "strength": 1.0},
        }
        w["5"]["inputs"]["video_latent"] = ["65", 2]
        w["38"]["inputs"]["positive"] = ["65", 0]
        w["38"]["inputs"]["negative"] = ["65", 1]
        w["66"] = {
            "class_type": "LTXVCropGuides",
            "inputs": {"positive": ["65", 0], "negative": ["65", 1], "latent": ["24", 0]},
        }
        w["28"]["inputs"]["samples"] = ["66", 2]

    if temporal:
        # Finish: LTX-2.5's x2 temporal latent upscaler between the second pass and the decode; 24 -> 48 fps.
        w["70"] = {"class_type": "LatentUpscaleModelLoader",
                   "inputs": {"model_name": "ltx-2.5-latent-temporal-upscaler-x2-bf16-1.0.safetensors"}}
        w["71"] = {"class_type": "LTXVLatentUpsampler",
                   "inputs": {"samples": w["28"]["inputs"]["samples"], "upscale_model": ["70", 0], "vae": ["34", 0]}}
        w["28"]["inputs"]["samples"] = ["71", 0]
        w["72"] = {"class_type": "ComfyMathExpression", "inputs": {"expression": "a*2", "values.a": FPS}}
        w["25"]["inputs"]["fps"] = ["72", 0]
    return w


def comfy_pid() -> int:
    out = subprocess.run(["/usr/sbin/lsof", "-nP", "-tiTCP:8199", "-sTCP:LISTEN"], capture_output=True, text=True)
    return int(out.stdout.split()[0])


def footprint_mb(pid: int) -> float:
    """Physical footprint of the ComfyUI process (what Activity Monitor calls Memory), in MB."""
    out = subprocess.run(["/usr/bin/footprint", "-p", str(pid)], capture_output=True, text=True).stdout
    for line in out.splitlines():
        if "phys_footprint:" in line:
            num, unit = line.split("phys_footprint:")[1].split()[:2]
            return float(num) * {"KB": 1 / 1024, "MB": 1, "GB": 1024}[unit]
    return 0.0


def run(name: str, w: dict, out_dir: pathlib.Path) -> dict:
    w["1"]["inputs"]["filename_prefix"] = f"mu0/{name}"
    (out_dir / f"{name}.api.json").write_text(json.dumps(w, indent=1))
    req = urllib.request.Request(f"{HOST}/prompt", json.dumps({"prompt": w}).encode(), {"Content-Type": "application/json"})
    pid_ = comfy_pid()
    t0 = time.time()
    prompt_id = json.loads(urllib.request.urlopen(req).read())["prompt_id"]
    peak = 0.0
    while True:
        time.sleep(5)
        peak = max(peak, footprint_mb(pid_))
        hist = json.loads(urllib.request.urlopen(f"{HOST}/history/{prompt_id}").read())
        if prompt_id in hist:
            h = hist[prompt_id]
            break
    status = h.get("status", {})
    files = [f["filename"] for o in h.get("outputs", {}).values() for k in o.values() if isinstance(k, list)
             for f in k if isinstance(f, dict) and "filename" in f]
    msgs = [m for m in status.get("messages", []) if m[0] == "execution_error"]
    return {"run": name, "ok": status.get("status_str") == "success", "elapsed_s": round(time.time() - t0),
            "peak_gb": round(peak / 1024, 1), "files": files, "error": msgs[0][1].get("exception_message") if msgs else None}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--start", type=float, default=10.0)
    ap.add_argument("--seconds", type=float, default=5.0)
    ap.add_argument("--modality", type=float, default=1.0)
    ap.add_argument("--last")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--image", default="first.png")
    ap.add_argument("--temporal", action="store_true")
    ap.add_argument("--out", default=".")
    a = ap.parse_args()
    result = run(a.name, build(a.start, a.seconds, a.modality, a.last, a.seed, a.image, a.temporal), pathlib.Path(a.out))
    result.update(start=a.start, seconds=a.seconds, modality=a.modality, last=a.last, seed=a.seed, temporal=a.temporal)
    print(json.dumps(result), flush=True)
