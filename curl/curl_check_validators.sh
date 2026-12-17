#!/usr/bin/env bash
# Trich tu bai 16 (ipvora, tieng Viet). PROXY_URL doc tu bien moi truong; khong echo.
set -euo pipefail

URL="${1:-https://example.com/san-pham/mau}"

# PROXY_URL doc tu moi truong, khong echo de tranh lo mat khau.
curl --proxy "$PROXY_URL" --silent --show-error \
  --dump-header /tmp/headers.txt --output /dev/null \
  -H "Accept-Language: vi-VN" \
  "$URL"
grep -iE '^(HTTP/|etag:|last-modified:|vary:|cache-control:)' /tmp/headers.txt
