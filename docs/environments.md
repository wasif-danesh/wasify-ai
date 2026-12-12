# Environments

One set of container images and Helm charts; three environments. Code never branches on
environment. Differences live in env vars and Helm values overlays.

## Summary

| | Dev | Staging | Prod |
|---|---|---|---|
| Where | MacBook (Apple Silicon) | Home lab | AWS, GCP or Azure |
| Orchestration | Podman + `compose.yaml`; `kind` for chart testing | k3s + Argo CD | EKS / GKE / AKS + Argo CD |
| LLM | Hosted vendors via LiteLLM (Claude Sonnet 5.5 by default, ADR-0100 as amended 2026-11-24) | same | same |
| Media | Stub worker, or the cloud models of Admin › Media | Cloud models (Runware, WaveSpeed, fal.ai) | same |
| Postgres | Container | CloudNativePG | Managed (RDS, Cloud SQL, Azure Flexible Server) |
| Redis | Container | In-cluster | Managed |
| Object storage | SeaweedFS | SeaweedFS | S3, GCS or Azure Blob |
| Search embeddings | bge-m3 on llama.cpp (container) | same, in-cluster on the CPU | same |
| Secrets | `.env` (gitignored) | SOPS / External Secrets | External Secrets from cloud secret manager |
| Deploys | Manual | Auto-sync from `main` | Promotion only (tag or PR) |

The web runs one model of its own, bge-m3 for search on the CPU (the `embedder` StatefulSet; ADR-0100's
amendment of 2026-11-13). Otherwise it runs only cloud models (ADR-0099; ADR-0100, stage CP11): text goes through LiteLLM to the
vendors of Admin › Models, and every picture, clip, voice, song, lip sync, 3D model and look to the
cheapest offer of the model chosen in Admin › Media, with the service's Runware, WaveSpeed and
fal.ai keys there (per tenant, encrypted in the `secrets` table). The chart has no ComfyUI, Ollama
or GPU workload; the media worker runs in `COMFYUI_MODE=cloud`, where a picture or clip job carries
its offers and the name each key is kept under, never the key. The desktop app keeps its own
models (ComfyUI and the rest) on the person's computer. The GPU notes below are older history.

The tools that are not models run on the chart's **CPU engine worker** (ADR-0113; `engineWorker`, off by default):
the Motion graphics render (Chrome and FFmpeg) and a song's beats. It takes jobs from the engine queue like a Mac's
worker, with `WORKER_PARTS=builder,analysis`, so it lists no model; its parts are set up on its volume from
Admin › Workers. It runs as uid 1000 with no capabilities and the seccomp profile
`deploy/seccomp/wasifyai-engine-worker.json` (the standard filter plus the namespace calls Chrome's own sandbox
needs), which must be on every node at `/var/lib/kubelet/seccomp/profiles/` before `engineWorker.enabled` is
turned on (on the home lab a DaemonSet in the wasify-os repo copies it onto every node, `infra/cluster/apps/seccomp-profiles.yaml`; `make kind-up` mounts it into the kind node).
Motion graphics is offered on amd64 nodes only (Chrome for Testing has no linux-arm64 build). Edit speech is
desktop only.

## Dev (MacBook)

- **Engine:** Podman + Podman Desktop. Scripts use `${CONTAINER_ENGINE:-podman}` so Colima or
  Docker also work.
- **Containers:** API, Next.js, LiteLLM, media worker, the embedder (bge-m3), Postgres, Redis, SeaweedFS.
- **Native on the host:** nothing by default. Text runs on cloud models and media returns placeholders or
  runs on cloud providers, so `make setup` and `make dev` do not need Ollama or ComfyUI.
- **Optional, on the host:** an admin can bind a model to Ollama, and `COMFYUI_MODE=real` drives a ComfyUI.
  Containers on macOS cannot use the Metal GPU, so both run natively and containers reach them at
  `host.containers.internal`, configured through `OLLAMA_BASE_URL` / `COMFYUI_BASE_URL`.
- **Media worker modes:** `COMFYUI_MODE=stub` (the default in `.env.example`) returns placeholder
  images and audio, so every machine can run the whole media flow with no key. `COMFYUI_MODE=cloud`
  (the chart's default) runs each job on the cloud offers it came with. `COMFYUI_MODE=real` drives
  a ComfyUI at `COMFYUI_BASE_URL` (the desktop app's own way).
- **Heavy models:** ACE-Step and FLUX.2 klein may be slow or incomplete on Apple Silicon. Set
  `COMFYUI_BASE_URL` to the home lab ComfyUI over Tailscale, or run the worker in stub mode
  (returns sample files) for UI work.
- **Kubernetes testing:** `kind` with Podman (`KIND_EXPERIMENTAL_PROVIDER=podman`). Prefer
  `kind` over `k3d` on Podman.
- **Socket-based tools** (Testcontainers, kind): set `DOCKER_HOST` to the Podman machine
  socket.

## Where the infrastructure code lives (owner, 2026-12-07)

| Layer | Repo |
|---|---|
| The home lab: Proxmox VMs, the k3s nodes (Wasify OS images), Argo CD and the storage class | `wasify-os` (`infra/proxmox/`, `infra/cluster/`) |
| The app: images, the Helm chart, values per environment, the Argo CD Application, secrets scripts | this repo (`deploy/`, `scripts/`) |
| The public cloud: project, cluster, node pools, buckets, managed databases, IAM | this repo, `infra/tofu/` (not written yet) |

This repo never provisions the home lab. CI here must never run `tofu apply` from a pull request; an apply is
run by hand or from a protected workflow, and the OpenTofu state and cloud credentials stay out of Git.

## Staging (home lab)

- **Cluster:** six k3s nodes (three control plane, three workers), VMs on the owner's Proxmox cluster, made
  and updated by the `wasify-os` repo. No GPU: the web runs cloud models only (ADR-0099).
- **Storage:** the `local-path-hdd` StorageClass from `wasify-os`.
- **Access:** LAN at home, Tailscale from outside. No ports forwarded from the internet.
- **Addresses:** the app on `wasifyai.192.168.1.20.nip.io`; media (presigned links) on `storage.192.168.1.20.nip.io`,
  through the chart's optional `storage.ingress` with `storage.publicEndpoint` set to the same host (a link is signed
  for it). Only signed links open: the bucket is private.
- **Deploys:** Argo CD (installed by `wasify-os`) syncs this repo's chart from `main` automatically
  (`deploy/argocd/application-staging.yaml`).

## Prod (cloud)

- **Primary cloud:** GCP (ADR-0015). Keep AWS and Azure deployable but not running.
- **Node pools:** CPU pool (API, Next.js, LiteLLM, workers' control) and GPU pool (ComfyUI,
  vLLM) with taints and tolerations.
- **GPU nodes:** 24 GB L4 / A10-class to match staging. Node autoscaling is per cloud
  (Karpenter, GKE autoscaler, AKS autoscaler) in the OpenTofu layer. Pod autoscaling is KEDA
  on queue depth.
- **Identity:** workload identity per cloud (EKS Pod Identity, GKE Workload Identity, Azure
  Workload Identity) via service-account annotations in the cloud overlay.

## Portability traps

| Trap | Mitigation |
|---|---|
| Azure Blob does not speak the S3 API | Storage interface with S3 and Azure Blob adapters |
| Cloud-specific queues and functions | Not allowed in the core; Redis + Kubernetes jobs instead |
| Load-balancer annotations | Only in Gateway config in the cloud overlay |
| Redis Cluster-only commands | Avoid; plain connection string |
| Postgres extensions | Only pgvector and standard features (available on all three) |
| GPU drivers | GPU Operator, or the cloud-managed driver toggle in the overlay |
| arm64 Mac vs amd64 servers | Multi-arch images for every service |

## Delivery pipeline

```
push / PR ─► GitHub Actions: lint, test, helm and kind ──► (release tag or manual run only) buildah multi-arch build ─► GHCR
main      ─► Argo CD auto-sync ─► staging (home lab)
release   ─► tag or promotion PR ─► Argo CD ─► prod
```

- Helm values: `deploy/helm/wasifyai/values.yaml` (base), then `values/{local,staging,prod}.yaml`,
  then `values/cloud/{homelab,gcp,...}.yaml` (ADR-0016).
- Local Kubernetes: `make kind-up`, `make kind-test`, `make kind-down` (kind on Podman).
- Home lab setup: [runbooks/homelab-k3s.md](runbooks/homelab-k3s.md).
- Notebooks and speech on the web profile (switches, gateway aliases, the worker): [runbooks/web-notebooks-voice.md](runbooks/web-notebooks-voice.md).
- CI also installs charts into a `kind` cluster as a smoke test.
- The two 90 second Video Builder renders (about 7 minutes each on a runner with no GPU) run nightly in
  `.github/workflows/video-builder-nightly.yml`, or by hand from the Actions tab; `desktop.yml`'s
  `video-builder` job skips them unless `WASIFYAI_LONG_RENDERS=1`. On a Mac they always run.
- Occasionally smoke-test a second cloud so portability does not rot.
