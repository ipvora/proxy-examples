#!/usr/bin/env bash
# Trace HTTP redirects through a proxy without printing credentials.
# Usage:
#   export PROXY_URL="http://user:pass@proxy.example.com:8000"
#   export TARGET_URL="https://example.com/landing"
#   bash curl_trace_redirects.sh

set -euo pipefail

: "${PROXY_URL:?Set PROXY_URL env var (e.g. http://user:pass@proxy.example.com:8000)}"
TARGET_URL="${TARGET_URL:-https://example.com/landing}"

echo "=== First hop (no auto-follow) ==="
curl --proxy "$PROXY_URL" --silent --show-error --head \
  --max-time 15 \
  -H "Accept-Language: vi-VN,vi;q=0.9" \
  "$TARGET_URL" | grep -iE '^(HTTP/|location:|set-cookie:|cache-control:|vary:)' || true

echo ""
echo "=== Up to 5 hops (HEAD) ==="
curl --proxy "$PROXY_URL" --silent --show-error --head \
  --location --max-redirs 5 --max-time 20 \
  -H "Accept-Language: vi-VN,vi;q=0.9" \
  --write-out "\nfinal_url=%{url_effective} num_redirects=%{num_redirects} http_code=%{http_code}\n" \
  "$TARGET_URL" | grep -iE '^(HTTP/|location:|final_url=)' || true
