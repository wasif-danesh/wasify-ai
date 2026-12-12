#!/usr/bin/env bash
# Compiles the song analysis tool's hashed locks (ADR-0090) into the repository, one per platform:
#   products/wasifyai-voice/analysis/requirements-aarch64-apple-darwin.lock       the desktop on Apple silicon
#   products/wasifyai-voice/analysis/requirements-x86_64-unknown-linux-gnu.lock   the web's engine worker (ADR-0113)
#   products/wasifyai-voice/analysis/requirements-aarch64-unknown-linux-gnu.lock  the same on arm64
# The Apple-silicon lock is resolved on the Mac this runs on (see lock-trainer.sh for why). The Linux locks name
# PyTorch's CPU build (`--torch-backend cpu`): a plain Linux lock pulls about 3 GB of CUDA packages, even on arm64
# (docs/spikes/engine-worker-ew0.md); the install passes the same flag (MusicAnalysis.install_args).
# Run it when products/wasifyai-voice/analysis/requirements.in changes, and commit the result.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ "$(uname -s)-$(uname -m)" != "Darwin-arm64" ]; then
  echo "lock-music-analysis.sh must run on an Apple-silicon Mac (its first lock is for Apple silicon)" >&2
  exit 1
fi
DIR="products/wasifyai-voice/analysis"
uv pip compile "$DIR/requirements.in" --python-version 3.12 --generate-hashes --no-header --quiet \
  -o "$DIR/requirements-aarch64-apple-darwin.lock"
echo "wrote $DIR/requirements-aarch64-apple-darwin.lock"
for target in x86_64-unknown-linux-gnu aarch64-unknown-linux-gnu; do
  uv pip compile "$DIR/requirements.in" --python-version 3.12 --python-platform "$target" \
    --torch-backend cpu --generate-hashes --no-header --quiet -o "$DIR/requirements-$target.lock"
  echo "wrote $DIR/requirements-$target.lock"
done
