#!/usr/bin/env bash
# Assemble the static site into the LAN web root.
#   ./scripts/deploy.sh            -> /var/www/share/ja-map
#   ./scripts/deploy.sh /some/dir  -> custom target
set -euo pipefail
cd "$(dirname "$0")/.."
DEST="${1:-/var/www/share/ja-map}"

rm -rf "$DEST"
mkdir -p "$DEST/data"
cp index.html "$DEST/"
cp -r vendor "$DEST/"
cp data/web/metros.json data/web/points.json "$DEST/data/"

echo "deployed $(du -sh "$DEST" | cut -f1) -> $DEST"
echo "serve: http://$(hostname -I | awk '{print $1}'):8009/ja-map/"
