"""Giu cookie jar va kiem tra IP exit khi dung sticky session.

Chi dung cho viec ban duoc phep (trang cua ban, staging, hoac tai khoan
ban duoc phep quan ly). Dat bien moi truong truoc khi chay:

  export PROXY_URL="http://user:pass@host:port"
  export SESSION_CHECK_URL="https://api.ipify.org"
  python session_cookie_jar.py https://example.com/app

Khong hard-code hostname hay thong tin dang nhap that.
Script chi cho biet IP exit tai hai thoi diem con trung nhau hay khong;
khong chung nhan nha cung cap da giu sticky dung so phut.
"""
from __future__ import annotations

import json
import os
import sys
from urllib.parse import urlsplit, urlunsplit

import httpx

DEFAULT_CHECK_URL = "https://api.ipify.org"
DEFAULT_TIMEOUT = 20.0


def redact_proxy_url(url: str) -> str:
    parts = urlsplit(url)
    host = parts.hostname or ""
    port = f":{parts.port}" if parts.port else ""
    if parts.username or parts.password is not None:
        user = parts.username or ""
        auth = f"{user}:***" if parts.password is not None else user
        netloc = f"{auth}@{host}{port}"
    else:
        netloc = f"{host}{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def exit_ip(client: httpx.Client, check_url: str) -> str:
    resp = client.get(check_url)
    resp.raise_for_status()
    return resp.text.strip()


def main() -> int:
    proxy_url = (os.environ.get("PROXY_URL") or "").strip()
    if not proxy_url:
        print("missing PROXY_URL", file=sys.stderr)
        return 2
    if len(sys.argv) < 2:
        print("usage: python session_cookie_jar.py URL", file=sys.stderr)
        return 2

    target = sys.argv[1]
    check_url = (os.environ.get("SESSION_CHECK_URL") or DEFAULT_CHECK_URL).strip()
    timeout = float(os.environ.get("SESSION_TIMEOUT") or DEFAULT_TIMEOUT)

    with httpx.Client(
        proxy=proxy_url,
        timeout=timeout,
        follow_redirects=True,
    ) as client:
        first = exit_ip(client, check_url)
        response = client.get(target)
        later = exit_ip(client, check_url)
        changed = later != first
        report = {
            "proxy": redact_proxy_url(proxy_url),
            "target": target,
            "target_status": response.status_code,
            "final_url": str(response.url),
            "cookie_names": sorted(client.cookies.keys()),
            "exit_ip_first": first,
            "exit_ip_later": later,
            "exit_ip_changed": changed,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1 if changed else 0


if __name__ == "__main__":
    raise SystemExit(main())
