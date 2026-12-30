#!/usr/bin/env bash
set -euo pipefail

# Đặt biến môi trường trước khi chạy (không ghi cứng host hoặc mật khẩu):
# export PROXY_URL="http://user:pass@proxy-host:port"
# export TARGET_URL="https://example.com/"

: "${PROXY_URL:?Cần đặt biến môi trường PROXY_URL}"
TARGET_URL="${TARGET_URL:-https://example.com/}"

# 1. Xem chi tiết chặng HTTP CONNECT và bắt tay TLS (ẩn Proxy-Authorization trong log)
curl -I -v \
  --proxy "$PROXY_URL" \
  --connect-timeout 10 \
  --max-time 25 \
  "$TARGET_URL" 2>&1 | sed -E 's/(Proxy-Authorization: Basic )[A-Za-z0-9+/=]+/\1[REDACTED]/g'

# 2. Tùy chọn chỉ định kho CA cụ thể (không dùng -k / --insecure):
# curl -I --proxy "$PROXY_URL" --cacert "/path/to/cacert.pem" "$TARGET_URL"
