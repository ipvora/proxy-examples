#!/usr/bin/env bash
set -euo pipefail

# Placeholder-only examples: export PROXY_URL and DOWNLOAD_URL before running.
: "${PROXY_URL:?Set PROXY_URL, e.g. http://user:pass@proxy-host:port}"
: "${DOWNLOAD_URL:?Set DOWNLOAD_URL, e.g. https://example.com/public-dataset.tar.gz}"
OUTPUT_FILE="${OUTPUT_FILE:-dataset.tar.gz}"

echo "==> 1. Inspect Accept-Ranges, Content-Length, ETag, Last-Modified"
curl -sSI --proxy "$PROXY_URL" "$DOWNLOAD_URL" \
  | grep -iE '^(http/|accept-ranges|content-length|etag|last-modified):' || true

echo "==> 2. Download with automatic resume (-C -) and bounded retries"
curl -fL \
  --proxy "$PROXY_URL" \
  --connect-timeout 10 \
  --max-time 300 \
  --retry 4 \
  --retry-delay 3 \
  -C - \
  -o "${OUTPUT_FILE}.part" \
  "$DOWNLOAD_URL"

mv "${OUTPUT_FILE}.part" "$OUTPUT_FILE"
echo "Saved: $OUTPUT_FILE"

# Tip for 5 Mbps static residential IPs: add --limit-rate 300K to keep bandwidth headroom for other jobs.
