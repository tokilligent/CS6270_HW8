#!/usr/bin/env bash
# Build build/widget-request-handler.zip for the Python 3.12 x86_64 Lambda runtime.
# boto3 is provided by the runtime, so only jsonschema (and its dependencies) is bundled.
set -euo pipefail
cd "$(dirname "$0")/.."

PKG=build/package
rm -rf "$PKG" build/widget-request-handler.zip
mkdir -p "$PKG/consumer"

pip install --quiet --target "$PKG" \
    --platform manylinux2014_x86_64 --implementation cp --python-version 3.12 \
    --only-binary=:all: "jsonschema>=4,<5"

cp -r request_handler "$PKG/"
cp consumer/__init__.py consumer/models.py "$PKG/consumer/"
find "$PKG" -name "__pycache__" -type d -prune -exec rm -rf {} +

(cd "$PKG" && zip -qr ../widget-request-handler.zip .)
echo "Built build/widget-request-handler.zip ($(du -h build/widget-request-handler.zip | cut -f1))"
