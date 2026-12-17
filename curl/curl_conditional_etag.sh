#!/usr/bin/env bash
# Trich tu bai 16 (ipvora, tieng Viet). PROXY_URL doc tu bien moi truong; khong echo.
set -euo pipefail

URL="${1:-https://example.com/san-pham/mau}"

# Lan dau: tai va luu ETag. Lan sau: gui lai ETag da luu
curl --proxy "$PROXY_URL" --silent --show-error \
  --etag-save /tmp/page.etag --etag-compare /tmp/page.etag \
  --output /tmp/page.html \
  --write-out "http_code=%{http_code} size_download=%{size_download}\n" \
  "$URL"
