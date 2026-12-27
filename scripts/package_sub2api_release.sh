#!/usr/bin/env bash
# Build GitHub Release archives for sub2api.sh and its page assets.
# Usage: bash scripts/package_sub2api_release.sh [version]
# Output: dist/sub2api-intel-test.tar.gz, dist/sub2api-model-status.tar.gz,
#         dist/sub2api-bundle.tar.gz, dist/SHA256SUMS
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

VERSION="${1:-$(git -C "$ROOT_DIR" describe --tags --abbrev=0 2>/dev/null || echo dev)}"
DIST_DIR="$ROOT_DIR/dist"
STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/sub2api-release.XXXXXX")"
trap 'rm -rf -- "$STAGE_DIR"' EXIT

INTEL_FILES=(server.py runner.py index.html app.js styles.css nginx_patch.py tunnel_patch.py refresh_menu.py)
STATUS_FILES=(server.py index.html app.js styles.css nginx_patch.py refresh_menu.py)

for f in "${INTEL_FILES[@]}"; do
  [ -f "sub2api-intel-test/$f" ] || { echo "missing sub2api-intel-test/$f" >&2; exit 1; }
done
for f in "${STATUS_FILES[@]}"; do
  [ -f "sub2api-model-status/$f" ] || { echo "missing sub2api-model-status/$f" >&2; exit 1; }
done

rm -rf "$DIST_DIR"
mkdir -p "$DIST_DIR"

# Component tarballs: extracted directly into /usr/local/lib/sub2api/<component>/ by sub2api.sh.
mkdir -p "$STAGE_DIR/sub2api-intel-test" "$STAGE_DIR/sub2api-model-status"
cp "${INTEL_FILES[@]/#/sub2api-intel-test/}" "$STAGE_DIR/sub2api-intel-test/"
cp "${STATUS_FILES[@]/#/sub2api-model-status/}" "$STAGE_DIR/sub2api-model-status/"
printf '%s\n' "$VERSION" > "$STAGE_DIR/sub2api-intel-test/VERSION"
printf '%s\n' "$VERSION" > "$STAGE_DIR/sub2api-model-status/VERSION"
tar -C "$STAGE_DIR" -czf "$DIST_DIR/sub2api-intel-test.tar.gz" sub2api-intel-test
tar -C "$STAGE_DIR" -czf "$DIST_DIR/sub2api-model-status.tar.gz" sub2api-model-status

# Full bundle: script + both asset dirs + docs, for machines without git.
mkdir -p "$STAGE_DIR/full"
cp sub2api.sh "$STAGE_DIR/full/"
cp -r "$STAGE_DIR/sub2api-intel-test" "$STAGE_DIR/sub2api-model-status" "$STAGE_DIR/full/"
mkdir -p "$STAGE_DIR/full/docs"
cp docs/sub2api.md docs/sub2api-intel-test.md docs/sub2api-model-status.md "$STAGE_DIR/full/docs/" 2>/dev/null || true
printf '%s\n' "$VERSION" > "$STAGE_DIR/full/RELEASE_VERSION"
tar -C "$STAGE_DIR/full" -czf "$DIST_DIR/sub2api-bundle.tar.gz" sub2api.sh sub2api-intel-test sub2api-model-status docs RELEASE_VERSION

(
  cd "$DIST_DIR"
  sha256sum sub2api-intel-test.tar.gz sub2api-model-status.tar.gz sub2api-bundle.tar.gz > SHA256SUMS
)

echo "Built release artifacts in $DIST_DIR:"
ls -lh "$DIST_DIR"
