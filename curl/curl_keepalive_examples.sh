#!/usr/bin/env bash
# Compare keep-alive reuse vs fresh proxy tunnel using curl.
# Requires: export PROXY_URL="http://user:pass@proxy-host:port"
set -euo pipefail

: "${PROXY_URL:?Please export PROXY_URL before running this script}"

echo "=== 1. With keep-alive (reuses proxy tunnel for same host) ==="
curl -sS -v --proxy "$PROXY_URL" \
  https://example.com/ \
  https://example.com/robots.txt >/dev/null

echo "=== 2. Without keep-alive (opens fresh proxy tunnel per request) ==="
curl -sS -v --no-keepalive --proxy "$PROXY_URL" \
  https://example.com/ \
  https://example.com/robots.txt >/dev/null
