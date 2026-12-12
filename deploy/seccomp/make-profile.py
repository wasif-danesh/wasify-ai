"""Writes deploy/seccomp/wasifyai-engine-worker.json, the seccomp profile of the web's
engine worker (ADR-0113).

It is the container runtimes' standard filter (moby's default.json at a pinned commit, the
one `RuntimeDefault` follows) as it applies to a pod with no capabilities on amd64 and arm64,
plus one change: Chrome's own sandbox may make user, PID and network namespaces and enter an
empty root (`clone` with namespace flags, `unshare`, `chroot`). Those are what the standard
filter refuses to a pod without CAP_SYS_ADMIN, so Chrome for Motion graphics could not
sandbox itself (docs/spikes/engine-worker-ew0.md). Everything else stays as the standard
filter has it.

k3s and containerd read a `Localhost` profile in the OCI format, which has no capability or
architecture conditions: that is why the conditions are resolved here instead of copying
moby's file as it is (as it is, its CAP_SYS_ADMIN rule would allow `bpf`, `mount` and the
rest to everyone).

    python3 -I deploy/seccomp/make-profile.py   # fetches the pin, checks its SHA-256, writes

Run it when the pin changes, and commit the result. Put the file on every node at
/var/lib/kubelet/seccomp/profiles/wasifyai-engine-worker.json (on the home lab, a DaemonSet
in the wasify-os repo does this: infra/cluster/apps/seccomp-profiles.yaml).
"""

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

COMMIT = "9ee3204f0d0cfa19ca2c6a7b0fcf5a2b353954ae"  # moby/profiles, 2026-11-10
URL = f"https://raw.githubusercontent.com/moby/profiles/{COMMIT}/seccomp/default.json"
SHA256 = "3320527d4568265ac97a077609b1bfd4cfd0d789eeb9239b7e094b1526675406"
ARCHES = {"amd64", "arm64"}  # what the images are built for (CLAUDE.md rule 14)
KEEP_ARCH = {"SCMP_ARCH_X86_64", "SCMP_ARCH_AARCH64"}
CHROME = ["clone", "unshare", "chroot"]  # Chrome's namespace sandbox; nothing else is added
OUT = Path(__file__).with_name("wasifyai-engine-worker.json")


def applies(rule: dict) -> bool:
    """Whether a rule of moby's file applies to a pod with no capabilities on our arches."""
    inc, exc = rule.get("includes") or {}, rule.get("excludes") or {}
    if inc.get("caps"):
        return False  # a rule for a capability this pod does not have
    if inc.get("arches") and not ARCHES & set(inc["arches"]):
        return False
    return not (exc.get("arches") and ARCHES <= set(exc["arches"]))


def main() -> None:
    raw = urllib.request.urlopen(URL, timeout=60).read()  # noqa: S310 (a fixed https address)
    got = hashlib.sha256(raw).hexdigest()
    if got != SHA256:
        sys.exit(f"moby's default.json at {COMMIT} is not the pinned file (sha256 {got})")
    moby = json.loads(raw)
    syscalls = []
    for rule in moby["syscalls"]:
        if not applies(rule):
            continue
        out = {"names": rule["names"], "action": rule["action"]}
        for key in ("args", "errnoRet"):
            if rule.get(key) is not None:
                out[key] = rule[key]
        syscalls.append(out)
    syscalls.append({"names": CHROME, "action": "SCMP_ACT_ALLOW"})
    arches = [a for a in moby["archMap"] if a["architecture"] in KEEP_ARCH]
    profile = {
        "defaultAction": moby["defaultAction"],
        "defaultErrnoRet": moby["defaultErrnoRet"],
        "architectures": [a["architecture"] for a in arches]
        + [s for a in arches for s in a["subArchitectures"]],
        "syscalls": syscalls,
    }
    OUT.write_text(json.dumps(profile, indent=1) + "\n")
    print(f"wrote {OUT} from moby/profiles {COMMIT} (sha256 {got})")


if __name__ == "__main__":
    main()
