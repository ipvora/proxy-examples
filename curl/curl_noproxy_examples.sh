#!/usr/bin/env bash
# Minh hoa quy tac NO_PROXY va --noproxy voi curl.
# Khong chua thong tin dang nhap that; chi dung bien moi truong gia dinh.
set -euo pipefail

: "${PROXY_URL:=http://user:pass@proxy.example.com:8000}"

# 1. Bo qua proxy cho localhost, mang noi bo va ten mien luu tru
export HTTP_PROXY="$PROXY_URL"
export HTTPS_PROXY="$PROXY_URL"
export NO_PROXY="localhost,127.0.0.1,::1,.internal.local,storage.example.net"

# Request toi dich cong khai di qua proxy
curl -sS -o /dev/null -w "target status=%{http_code} remote_ip=%{remote_ip}\n" \
  "https://example.com/"

# Request toi host trong NO_PROXY di truc tiep
curl -sS --noproxy "localhost,127.0.0.1,.internal.local" \
  -o /dev/null -w "health status=%{http_code}\n" \
  "http://127.0.0.1:8080/health" || true

# 2. Ep mot lenh curl cu the bo qua moi proxy tu moi truong
curl -sS --noproxy "*" -o /dev/null -w "direct status=%{http_code}\n" \
  "https://storage.example.net/health" || true
