# ADR-0113: A CPU engine worker on the web: Motion graphics and song beats without a Mac

- **Status:** Proposed (2026-12-10). EW0 run 2026-12-10 (`docs/spikes/engine-worker-ew0.md`): song beats and
  Motion graphics work on the home lab. EW1 and EW2 built 2026-12-10 (see "Built"); EW3 run on the home lab 2026-12-12, Music Video included. Edit speech was in scope,
  then taken out by the owner on 2026-12-10: it is a desktop-only feature.
- **Date:** 2026-12-10
- **Asked by:** the owner, 2026-12-10, after the home lab was found to lack menu items that localhost has
  ("the home lab should have every web app menu item that localhost has").
- **Carries out:** ADR-0099 decision 4 ("Tools that are not models stay on the service's own CPU workers on the web:
  the Motion graphics render, song analysis, reading documents and FFmpeg") and its consequence "A CPU worker stays for
  the tools of decision 4". Reading documents (the notebooks worker) and FFmpeg (the API and the media worker) are in
  the chart; the Motion graphics render and song analysis are not.
- **Keeps:** ADR-0087 (engine workers and their queue; the worker is the same program), ADR-0077 (the Motion graphics
  sandbox), ADR-0090 and ADR-0112 (song beats for Creative Studio and Music Video), ADR-0066 (speech models), ADR-0100
  (everything else on the cloud), CLAUDE.md rules 1 (same images everywhere) and 14 (multi-arch).

## Context

The web sends heavy work in two directions: cloud models through the admin's keys (Admin › Media), and engine jobs on
a Redis queue that an **engine worker** takes (ADR-0087, `services/engine-worker`). On localhost, `make dev` starts
an engine worker natively on the Mac over the desktop app's data folder (`scripts/worker.sh`). The Helm chart has no
engine worker, so on the home lab (and any web deployment) these menu items are linked but their jobs are never taken:

| Menu item | Engine job | Model? |
|---|---|---|
| Motion graphics | `builder`: HyperFrames in a sandboxed headless Chrome, then FFmpeg | No |
| Creative Studio (a song's beats), Music Video | `analysis`: beat_this small (an 8 MB checkpoint) and librosa on PyTorch | A tiny one; "under 2 s for a 90 s song" on the processor (`docs/spikes/creative-cs0.md`) |

Out of scope: Edit speech (dots.tts Edit, a local model that no cloud provider offers; desktop only by the owner,
2026-12-10), Train's writing, decision and video families (desktop only by the cloud plan, or a GPU), lip sync on
MuseTalk (Apple silicon only), the Indian-language engine, 3D on Pixal3D.

What the code already has, and what it lacks, on Linux:

| Part | Linux today |
|---|---|
| The worker program | Pure Python over Redis and S3; loads every component from a data folder (`DESKTOP_DATA_DIR`) and installs them through Admin › Workers set-up jobs |
| Music analysis | Lock only for `aarch64-apple-darwin` (`products/wasifyai-voice/analysis/`); a Linux lock is needed |
| Video Builder | Pins only for darwin-arm64 (Node and Chrome headless shell for mac-arm64; the npm packages carry a darwin FFmpeg 4.4). Linux needs its own Node and Chrome pins and FFmpeg. The sandbox (`video_builder_sandbox.py`) says Linux is "not measured"; it removes `--no-sandbox`, so Chrome's own sandbox must work inside the pod |

The home lab's nodes are amd64.

## Decision (proposed)

1. **One CPU engine worker in the Helm chart**, behind `engineWorker.enabled` (off in `values.yaml`, on in
   `values/staging.yaml`). It runs the existing `services/engine-worker` program, unchanged in role: the same queue,
   heartbeats and Admin › Workers.
2. **A new image `engine-worker`** (linux/amd64 and linux/arm64), built by the ci `images` job with the others. It
   holds the Python code only; components and models are fetched onto its volume by Admin › Workers, after the admin
   sees each size, as on the Mac. No model is baked into the image.
3. **A persistent volume** for the worker's data folder (Motion graphics and song analysis, about 2.1 GB), so a
   restart does not fetch again.
4. **Components offered on Linux:** Video Builder (new linux pins) and music analysis (a new Linux lock). Others stay
   "not available on this computer", as the manifests already say.
5. **No model serves on the web** (ADR-0099 decision 2 is kept): beat_this small is part of the song analysis tool,
   not a model a person chooses. Edit speech is desktop only: hidden in the web's menu, with no page and no "Edit the
   words" buttons there (owner, 2026-12-10).
6. **The Chrome sandbox is not weakened.** If Chrome's own sandbox cannot run in an unprivileged pod, the pod gets
   the narrowest setting that lets it (a seccomp profile or user namespaces), never `--no-sandbox` and never a
   privileged pod. If none works, Motion graphics stays on the Mac worker and this ADR says so. Chosen by the owner on
   2026-12-10: **a seccomp profile of our own** (`deploy/seccomp/wasifyai-engine-worker.json`), not `Unconfined`.

## Stages

| Stage | What | Gate |
|---|---|---|
| EW0 | Spike on a Linux container on this Mac (amd64 under emulation is too slow to time; an arm64 container times the same code) and once on the home lab: install the components; render one Motion graphics template inside the sandbox; find beats in one song; edit one sentence with dots.tts Edit and time it (it was in scope then) | written in `docs/spikes/engine-worker-ew0.md`; the owner reads it |
| EW1 | Linux pins and locks: Video Builder (Node, Chrome headless shell, FFmpeg) for linux-x64 (linux-arm64 has no browser build); `scripts/lock-music-analysis.sh` for Linux; component tests | `make test` |
| EW2 | The image and the chart: `services/engine-worker/Containerfile`, the ci images list, `templates/engine-worker.yaml` with its volume and resources, `engineWorker` values; `make helm-lint` with every overlay | `make helm-lint`, `make kind-up` + a smoke job |
| EW3 | On the home lab (owner's yes to deploy): the admin sets up the two components in Admin › Workers; Motion graphics, a Creative Studio song and a Music Video song each run once through the web page | each screen walked; the parity ledger and `apps/web/lib/parity.ts` updated |

## Consequences

- The web gets every menu item localhost has except Edit speech (desktop only), the trainers that need a GPU or the
  desktop, MuseTalk lip sync (the cloud lip sync stands in) and the Indian-language engine.
- One more pod and image to keep up; one more volume (about 2 GB) on the home lab.
- The wasify-os plan's rule "no local models" is kept.

## Built

**EW1 (2026-12-10).** The Linux pins and locks, with nothing new run on the home lab (EW0 measured these same pins):

- Motion graphics: `components/manifests/linux-x64.yaml` pins Node 22.23.1 linux-x64 and the Chrome headless shell
  152.0.7977.30 linux64 and offers the part on `linux-x64`; `linux-arm64.yaml` pins Node for arm64 but offers nothing
  (`platforms: []`), because Chrome for Testing has no linux-arm64 build: the screen says "not available" there. The
  package lock is unchanged (it already carries `@ffmpeg-installer/linux-x64`). `_layout` finds the browser in its
  platform's folder (`SHELL_FOLDER`); the quarantine step runs only on macOS; the launcher also drops `--no-zygote`.
- Song beats: `MusicAnalysis.supported` is Apple silicon or Linux; on Linux it installs with `--torch-backend cpu`;
  `LOCK_NAME` is this computer's lock. `scripts/lock-music-analysis.sh` also writes
  `requirements-x86_64-unknown-linux-gnu.lock` and `requirements-aarch64-unknown-linux-gnu.lock` (39 packages,
  `torch==2.15.0+cpu`, no CUDA; the same packages EW0 installed). Its set-up now says "Song analysis is ready."
- Edit speech made desktop only on the web (owner, 2026-12-10): `voice.edit` is `desktop-only` in
  `apps/web/lib/parity.ts` and hidden by `apps/web/lib/menu.ts`; the web has no `/voice/edit` page; the Library and the
  voice pages show no "Edit the words" there.
- Tests: `services/api/tests/test_music_analysis_setup.py` (new), and Linux cases in
  `test_video_builder_runtime.py` and `test_video_builder_sandbox.py`.

**EW2 (2026-12-10).** The image and the chart; nothing deployed on the home lab:

- The worker runs only what `WORKER_PARTS` names (`settings.py`; empty is every part, as on a Mac). The chart sets
  `builder,analysis`: the speech engine is `NoSpeech`, so the worker lists no model, takes no speech job and offers
  no model fetch (`admin.fetch_model`), only setting up its parts. Tests: `services/engine-worker/tests/test_parts.py`.
- The image `services/engine-worker/Containerfile`: Python 3.12 on Debian bookworm, the worker with the voice, video
  and training packages (the training one was missing from EW0's list), Chrome's libraries, `tini` as PID 1, user
  1000, `DESKTOP_DATA_DIR=/data`. 963 MB (arm64). Built by the ci `images` job with the others.
- The seccomp profile, written by `deploy/seccomp/make-profile.py` from moby's `default.json` at a pinned commit
  (checked by SHA-256): the standard filter as it applies to a pod with no capabilities on amd64 and arm64, plus
  `clone` with namespace flags, `unshare` and `chroot`. k3s reads a `Localhost` profile in the OCI format, which
  has no capability conditions, so they are resolved there (copied as it is, moby's file would allow `bpf` and
  `mount` to everyone). Checked on this Mac (arm64, Podman, non-root, every capability dropped): Debian's Chromium
  runs headless **with its sandbox** under the profile, and refuses ("No usable sandbox!") under the same filter
  without the three additions.
- The chart: `templates/engine-worker.yaml`, a StatefulSet with a 10 Gi volume, uid 1000, no capabilities, no
  privilege escalation, the profile as `Localhost` (`engineWorker.seccompProfile`). `engineWorker.enabled` is off
  in `values.yaml` and in staging, on in `values/local.yaml`; `values/cloud/homelab.yaml` names its storage class.
  `make kind-up` mounts the profile into the kind node (`deploy/kind/cluster.yaml`) and builds the image;
  `make kind-test` checks the worker.
- In a container under the profile, the worker told the queue it is there with Motion graphics and song beats and
  no model, and an `admin.fetch_engine` job set up song analysis in 20 s.
- On a kind cluster (arm64) with the profile mounted into the node, the chart's engine worker and Redis ran: uid
  1000, the `Localhost` profile loaded, on the queue with no model and no model fetch, and a user namespace made
  inside the pod; the same image under `RuntimeDefault` was refused ("Operation not permitted"). The whole
  `make kind-up` + `make kind-test` did not run: the Podman VM's 60 GB disk filled while building the web image, so
  the new smoke checks in `scripts/kind-smoke.sh` ran by hand, and the rest of the stack was not installed.

**Found in EW3 (2026-12-12).** A Mac worker never needed Motion graphics set up from the web: the desktop app had done
it. The CPU worker does, so `admin.fetch_engine` takes `video-builder` (the desktop's own component,
`video_builder_part`), the worker lists its size under `setup`, Admin › Models and workers has a Motion graphics row
under Trainers and tools, and the web's Motion graphics screen points there instead of offering a download it cannot
start.

**EW3 run (2026-12-12, the home lab).** The worker runs as `wasifyai-engine-worker-0` on a 10Gi `local-path` volume,
uid 1000 under the `Localhost` profile, with no models. From Admin › Models and workers: song analysis set up in 19 s,
Motion graphics in 18 s (346 MB). A Creative Studio project from a new song (MiniMax Music 2.6 on Runware, $0.15) had
its beats read on the worker in 18.5 s and was planned into 51 shots on the beat; no pictures or clips were made. An
Animated title rendered on the worker in 39 s, its words checked, and plays. The first render failed: the image had no
`ps`, which the sandbox uses to measure a render and stop what it leaves, so `procps` went into the Containerfile
(EW0 and EW2 had tried setup and the sandbox, never a whole render). Music Video, once merged (PR 63), was walked the same day:
a project from that song, cut on its beats (the analysis Creative Studio had saved, so no new job), planned by
Sonnet 5.5 into 51 scenes, two pictures and two clips on LTX-2.5 Fast (fal.ai, about 41 s each) and the preview
(180 s, 17 s to make); about $1.55 in all.

**Before EW3 (the wasify-os repo, the owner's yes).** Every k3s node that may run the worker needs the file at
`/var/lib/kubelet/seccomp/profiles/wasifyai-engine-worker.json` (k3s's kubelet uses `/var/lib/kubelet`), copied
from this repo's `deploy/seccomp/`. It gets there by a DaemonSet in wasify-os (`infra/cluster/apps/seccomp-profiles.yaml`,
owner 2026-12-11), not the node image, which holds no app; copy the JSON there when it changes here. Then images are built (a tag or a manual run of ci), and `engineWorker.enabled:
true` goes into `values/cloud/homelab.yaml`. A node without the file cannot start the pod (it waits with
`CreateContainerError`), so the file goes on before the switch.

## Owner's answers

- 2026-12-10: the scope is the tools (Motion graphics, song beats) and Edit speech; after EW0, "Include Edit speech"
  and go on with EW1.
- 2026-12-10, later: "I don't think it's a necessary feature on web": Edit speech is desktop only and the Edit speech
  work here is undone.
- 2026-12-10: Chrome's sandbox gets user namespaces through a seccomp profile of our own (not `Unconfined`); go on
  with EW2.
- 2026-12-11: the profile reaches the nodes by a cluster DaemonSet in wasify-os (written and tried on kind, not applied).
- 2026-12-11: "Yes, apply it": the DaemonSet went onto the home lab; then the worker was switched on there (EW3).
