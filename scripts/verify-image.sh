#!/usr/bin/env bash
# Build an image locally and run the same Trivy gate as CI.
# Usage: ./scripts/verify-image.sh <context-dir> <name>
set -euo pipefail
ctx="$1"; name="$2"
docker build -q -t "scan/$name:test" "$ctx" > /dev/null
echo "build OK: scan/$name:test"
if docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.69.3 image \
    --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 --quiet "scan/$name:test" > "/tmp/trivy-$name.txt" 2>&1; then
  echo "साफ़: $name में कोई fixable HIGH/CRITICAL नहीं"
else
  echo "FAIL: $name"; tail -30 "/tmp/trivy-$name.txt"; exit 1
fi
