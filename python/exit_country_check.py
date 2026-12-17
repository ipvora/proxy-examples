"""Kiem tra quoc gia IP thoat roi moi goi trang dich.

Chi dung cho viec ban duoc phep (trang cong khai, staging, hoac tai khoan
ban duoc phep quan ly). Dat bien moi truong truoc khi chay:

  export PROXY_URL="http://user:pass@host:port"
  export EXPECTED_COUNTRY="JP"
  python exit_country_check.py https://example.com/

Tuy chon:
  EXIT_CHECK_URL     mac dinh https://ifconfig.co/json
  EXIT_TIMEOUT       mac dinh 20.0
  ACCEPT_LANGUAGE    ghi de header; neu thieu va khong co goi y built-in thi bo qua

Khong hard-code hostname hay thong tin dang nhap that.
Script chi so sanh country_iso ma dich vu echo tra ve voi EXPECTED_COUNTRY;
khong chung nhan nha cung cap da dinh tuyen dung, va khong danh gia noi dung trang.
"""
from __future__ import annotations

import json
import os
import sys
from urllib.parse import urlsplit, urlunsplit

import httpx

DEFAULT_CHECK_URL = "https://ifconfig.co/json"
DEFAULT_TIMEOUT = 20.0

MARKET_HINTS = {
    "VN": {"accept_language": "vi-VN,vi;q=0.9,en;q=0.5", "tz": "Asia/Ho_Chi_Minh"},
    "US": {"accept_language": "en-US,en;q=0.9", "tz": "America/New_York"},
    "JP": {"accept_language": "ja-JP,ja;q=0.9,en;q=0.5", "tz": "Asia/Tokyo"},
    "DE": {"accept_language": "de-DE,de;q=0.9,en;q=0.5", "tz": "Europe/Berlin"},
    "FR": {"accept_language": "fr-FR,fr;q=0.9,en;q=0.5", "tz": "Europe/Paris"},
    "NL": {"accept_language": "nl-NL,nl;q=0.9,en;q=0.5", "tz": "Europe/Amsterdam"},
}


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


def load_exit_view(client: httpx.Client, check_url: str) -> dict:
    response = client.get(check_url, headers={"Accept": "application/json"})
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError("exit check did not return a JSON object")
    return data


def headers_for(country: str) -> dict[str, str]:
    override = (os.environ.get("ACCEPT_LANGUAGE") or "").strip()
    hint = MARKET_HINTS.get(country.upper())
    accept_language = override or (hint["accept_language"] if hint else "")
    headers = {"Accept": "text/html,application/json;q=0.9,*/*;q=0.8"}
    if accept_language:
        headers["Accept-Language"] = accept_language
    return headers


def main() -> int:
    proxy_url = (os.environ.get("PROXY_URL") or "").strip()
    if not proxy_url:
        print("missing PROXY_URL", file=sys.stderr)
        return 2
    expected = (os.environ.get("EXPECTED_COUNTRY") or "").strip().upper()
    if not expected:
        print("missing EXPECTED_COUNTRY", file=sys.stderr)
        return 2
    if len(sys.argv) < 2:
        print("usage: python exit_country_check.py URL", file=sys.stderr)
        return 2

    target = sys.argv[1]
    check_url = (os.environ.get("EXIT_CHECK_URL") or DEFAULT_CHECK_URL).strip()
    timeout = float(os.environ.get("EXIT_TIMEOUT") or DEFAULT_TIMEOUT)
    request_headers = headers_for(expected)

    with httpx.Client(
        proxy=proxy_url,
        timeout=timeout,
        follow_redirects=True,
        headers=request_headers,
    ) as client:
        view = load_exit_view(client, check_url)
        country = str(view.get("country_iso") or "").upper()
        matched = country == expected
        target_status = None
        final_url = None
        content_language = None
        if matched:
            response = client.get(target)
            target_status = response.status_code
            final_url = str(response.url)
            content_language = response.headers.get("Content-Language")
        report = {
            "proxy": redact_proxy_url(proxy_url),
            "expected_country": expected,
            "exit_ip": view.get("ip"),
            "country_iso": country or None,
            "country_name": view.get("country"),
            "time_zone": view.get("time_zone"),
            "hint_tz": (MARKET_HINTS.get(expected) or {}).get("tz"),
            "accept_language": request_headers.get("Accept-Language"),
            "matched": matched,
            "target": target,
            "target_status": target_status,
            "final_url": final_url,
            "content_language": content_language,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if matched else 1


if __name__ == "__main__":
    raise SystemExit(main())
