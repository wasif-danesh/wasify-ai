# EW0: the engine worker's CPU jobs on Linux (ADR-0113)

Run 2026-12-10 (owner: "Yes, run EW0"). Each part was set up with the app's own installer and run with the app's own
code (`services/engine-worker`, `wasifyai_api`), never a stand-in. Places:

- **Mac, linux/arm64 container** (Podman on Apple silicon, 8 CPUs): native, so its times are real arm64 times.
- **Mac, linux/amd64 container**: emulated; used only to get the installs right, never for times.
- **Home lab**, one pod on `wasify-w-1` (Intel Core i7-6700, 4 cores / 8 threads, 2015), namespace `ew0-spike`,
  deleted afterwards. The code went in as a 14 MB bundle of the working tree (no `.env`); the dots.tts Edit file was
  copied over the LAN from the Mac (no download).

Nothing in the repo was changed for the spike: the Linux pins, the lock and two code changes were applied in a scratch
script (`ew0_patch.py`, described below) and are EW1's work.

## Results

| Job | Mac arm64 container | Home lab (i7-6700) | Mac, Apple GPU (for comparison) |
|---|---|---|---|
| Edit speech, dots.tts Edit Q8, 10 steps, a 5 s sentence | 110 to 125 s (23 to 25 s per second of speech) | 158 to 169 s (**33 s per second**) | about 9 s (1.7 s per second; `docs/listening/samples/manifest.json`) |
| Edit speech, 4 steps | 88 s (18 s per second) | not run | |
| Song beats, a 30 s song | set up 26 s; 4.7 s first, 2.0 s after | set up 24 s; 11.2 s first, 5.1 s after | under 2 s for 90 s (`creative-cs0.md`) |
| Motion graphics: the sandbox tests (`test_video_builder_hostile.py`) | could not run (no Chrome for Testing on linux-arm64) | **12 passed** in 110 s | pass in CI |
| Motion graphics: the template tests (`test_video_builder_templates.py`, not the 90 s ones) | | **93 passed, 2 skipped** in 15 min; a template about 40 s, a lower third with alpha 92 s | |

The beats on Linux matched the Mac's for the same song (46 beats, 100 BPM).

Sizes on the worker's volume: Motion graphics 776 MB, song analysis 1.3 GB (CPU PyTorch), audio.cpp about 55 MB,
dots.tts Edit 2.8 GB: about **5 GB** with Edit speech, about 2.1 GB without it.

**Later the same day the owner took Edit speech out of ADR-0113: it stays desktop only.** Its rows above are kept as a
record of the measurement.

## What EW1 and EW2 need (found here)

1. **Edit speech misses the ADR's gate** (10 s of work per second of speech): 33 s per second on the home lab, so a
   30-second clip (the model's limit) takes about **16 minutes**. Fewer steps help little (4 steps: 18 s per second on
   arm64). The owner then made Edit speech desktop only (2026-12-10), so the worker does not carry it.
2. **Song analysis is fenced to Apple silicon in code** (`TrainingSetup.supported` is `apple_silicon()`); EW1 lifts it
   for Linux. Its lock must name **PyTorch's CPU build**: a plain Linux lock pulls about 3 GB of CUDA packages even on
   arm64. `uv pip compile --torch-backend cpu` per platform makes it (39 packages, no `nvidia-*`), and the install needs
   `--torch-backend cpu` too, through the existing `install_args` hook. Its setup says "The trainer is ready.", a
   wording slip to fix while there.
3. **Motion graphics on Linux** needs, in `components/manifests/linux-x64.yaml`: Node 22.23.1 linux-x64 (56,887,015
   bytes, `7a8cb04b…fc129` from nodejs.org's SHASUMS256) and the Chrome headless shell 152.0.7977.30 linux64
   (119,388,396 bytes, `1b150320…55221`, measured here); `_layout` must name the browser's folder per platform (it is
   fixed to `chrome-headless-shell-mac-arm64`); the `xattr` step is macOS only. The package lock already carries the
   Linux FFmpeg packages and they work. **Chrome for Testing has no linux-arm64 build**, so Motion graphics stays "not
   available" on arm64 Linux (the image is still multi-arch; the component says so in words).
4. **The browser launcher must also drop `--no-zygote`** on Linux: HyperFrames passes it, and Chrome refuses it with its
   sandbox on. With that, Chrome's own sandbox runs (the hostile tests prove the filter and the sandbox hold).
5. **The pod needs user namespaces for Chrome's sandbox.** On the home lab, a pod with the default filter
   (`seccompProfile: RuntimeDefault`) cannot create them ("Operation not permitted"); with `Unconfined`, a pod running as
   uid 1000 with every capability dropped and no privilege escalation can. Chrome refuses to sandbox as root, so the pod
   must run as non-root anyway. Two ways (owner's choice):
   - **A seccomp profile of our own** (the default one plus `unshare`/`clone` with user namespaces), as `Localhost`:
     narrowest, but the file must be on every node, which is a wasify-os feature (`/var/lib/kubelet/seccomp/`).
   - **`Unconfined` for the worker pod only**, still non-root with no capabilities: simpler, wider.
   The emulated amd64 container on the Mac cannot make user namespaces at all, so this can only be checked on real
   amd64 hardware.
6. **The worker pod needs an init process** (for example `tini`): renders leave the browser's children to PID 1, and in
   the spike pod (`sleep` as PID 1) 512 zombie Chrome processes piled up over the tests.
7. Chrome's system libraries on Debian bookworm: `libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2
   libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2 libpango-1.0-0 libcairo2
   libdbus-1-3 libexpat1 fonts-liberation` (`libgomp1` was for audio.cpp, no longer needed).
8. The worker's Python environment installs on Linux with `uv sync --frozen --no-dev --package wasifyai-engine-worker
   --package wasifyai-voice --package wasifyai-video` (the products are not dependencies of the worker package).
   EW2 found `--package wasifyai-training` is needed too (the worker imports the trainers' modules at start).

## Not covered

- A whole 90-second Motion graphics render on the home lab (the nightly CI's long test), and a render through the web
  page and the queue: EW3.
- Edit speech with more threads or another quantisation; dots.tts Edit only speaks English and Chinese.
- Arm64 Linux for Motion graphics (no browser build); Windows.
