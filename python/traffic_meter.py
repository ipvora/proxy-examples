"""Do va ghi nhat ky dung luong HTTP khi di qua proxy dan cu.

Chi dung cho viec ban duoc phep (trang cua ban, staging, hoac du lieu
cong khai duoc phep thu thap). Dat bien moi truong truoc khi chay:

  export PROXY_URL="http://user:pass@host:port"
  python traffic_meter.py urls.txt

Khong hard-code hostname hay thong tin dang nhap that.
Day la uoc luong tang ung dung, khong phai ban sao hoa don.
"""
from __future__ import annotations

import json
import os
import sys
import time
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

DEFAULT_MAX_PER_RESPONSE = 1 * 1024 * 1024  # 1 MiB
DEFAULT_MAX_TOTAL = 10 * 1024 * 1024  # 10 MiB
DEFAULT_TIMEOUT = 20.0
TEXT_PREFIXES = (
    "text/",
    "application/json",
    "application/javascript",
    "application/xml",
    "application/xhtml+xml",
    "application/ld+json",
    "application/problem+json",
)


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


def is_mostly_text(content_type: str) -> bool:
    ctype = content_type.split(";")[0].strip().lower()
    return any(ctype.startswith(prefix) for prefix in TEXT_PREFIXES)


def parse_int_env(name: str, default: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    return int(raw)


def load_urls(path: str) -> list[str]:
    urls: list[str] = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line and not line.startswith("#"):
                urls.append(line)
    return urls


def measure_one(
    client: httpx.Client, url: str, max_per_response: int
) -> dict[str, Any]:
    started = time.monotonic()
    record: dict[str, Any] = {
        "url": url,
        "status": None,
        "final_url": "",
        "content_type": "",
        "hops": 0,
        "bytes_downloaded": 0,
        "bytes_decompressed": 0,
        "truncated": False,
        "skipped_non_text": False,
        "error": None,
        "elapsed_seconds": 0.0,
    }
    try:
        with client.stream("GET", url) as resp:
            history = list(resp.history)
            record["hops"] = len(history) + 1
            record["status"] = resp.status_code
            record["final_url"] = str(resp.url)
            record["content_type"] = resp.headers.get("content-type", "")

            hist_downloaded = sum(item.num_bytes_downloaded for item in history)
            hist_decompressed = 0
            for item in history:
                try:
                    hist_decompressed += len(item.content)
                except httpx.HTTPError:
                    pass
            record["bytes_downloaded"] = hist_downloaded
            record["bytes_decompressed"] = hist_decompressed

            if not is_mostly_text(record["content_type"]):
                record["skipped_non_text"] = True
                # Khong doc body; payload co the da dang chuyen va van bi tinh.
                record["elapsed_seconds"] = round(time.monotonic() - started, 3)
                return record

            chunks = bytearray()
            truncated = False
            for chunk in resp.iter_bytes():
                if len(chunks) + len(chunk) > max_per_response:
                    remain = max_per_response - len(chunks)
                    if remain > 0:
                        chunks.extend(chunk[:remain])
                    truncated = True
                    break
                chunks.extend(chunk)

            record["truncated"] = truncated
            record["bytes_downloaded"] = hist_downloaded + resp.num_bytes_downloaded
            record["bytes_decompressed"] = hist_decompressed + len(chunks)
    except httpx.TimeoutException:
        record["error"] = "timeout"
    except httpx.ProxyError as exc:
        record["error"] = f"proxy: {exc}"
    except httpx.HTTPError as exc:
        record["error"] = f"http: {exc}"

    record["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return record


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    proxy_url = (os.environ.get("PROXY_URL") or "").strip()
    if not proxy_url:
        print("Missing PROXY_URL", file=sys.stderr)
        return 2
    if not args:
        print("Usage: python traffic_meter.py urls.txt", file=sys.stderr)
        return 2

    urls = load_urls(args[0])
    if not urls:
        print("No URLs in file", file=sys.stderr)
        return 2

    max_per = parse_int_env("MAX_BYTES_PER_RESPONSE", DEFAULT_MAX_PER_RESPONSE)
    max_total = parse_int_env("MAX_BYTES_TOTAL", DEFAULT_MAX_TOTAL)
    timeout = float(os.environ.get("REQUEST_TIMEOUT") or DEFAULT_TIMEOUT)
    headers = {"Accept-Encoding": "gzip, deflate, br"}
    results: list[dict[str, Any]] = []
    downloaded_total = 0
    budget_exceeded = False

    with httpx.Client(
        proxy=proxy_url,
        timeout=timeout,
        follow_redirects=True,
        headers=headers,
    ) as client:
        for url in urls:
            if downloaded_total >= max_total:
                budget_exceeded = True
                results.append(
                    {
                        "url": url,
                        "error": "skipped_total_budget",
                        "bytes_downloaded": 0,
                        "bytes_decompressed": 0,
                    }
                )
                continue
            record = measure_one(client, url, max_per)
            results.append(record)
            downloaded_total += int(record.get("bytes_downloaded") or 0)
            if downloaded_total >= max_total:
                budget_exceeded = True

    report = {
        "proxy_url_redacted": redact_proxy_url(proxy_url),
        "url_count": len(urls),
        "bytes_downloaded_total": downloaded_total,
        "bytes_downloaded_total_mib": round(downloaded_total / (1024 * 1024), 4),
        "max_bytes_per_response": max_per,
        "max_bytes_total": max_total,
        "budget_exceeded": budget_exceeded,
        "results": results,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    has_transport_error = any(
        (row.get("error") and row.get("error") != "skipped_total_budget")
        for row in results
    )
    return 1 if (budget_exceeded or has_transport_error) else 0


if __name__ == "__main__":
    sys.exit(main())
