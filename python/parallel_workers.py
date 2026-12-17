"""Gioi han so worker song song khi goi HTTP qua proxy dan cu.

Moi worker giu mot httpx.AsyncClient rieng, khong dung chung cookie jar.
Tong so worker duoc gioi han boi MAX_CONCURRENCY.

Chi dung cho URL cong khai hoac he thong ban duoc phep. Dat bien moi truong:

  export PROXY_URL="http://user:pass@host:port"
  export MAX_CONCURRENCY="4"
  python parallel_workers.py urls.txt

Tuy chon:
  REQUEST_TIMEOUT   mac dinh 20.0
  MAX_RETRIES       mac dinh 2 (khong thu lai khi gap 407)
  RETRY_BACKOFF     mac dinh 1.5 (he so nhan khi chua co Retry-After)
  ALLOWED_HOSTS     danh sach host cach nhau boi dau phay; neu dat, chi goi dung host nay

Khong hard-code hostname hay thong tin dang nhap that.
Cach gan sticky session (neu can) phu thuoc tai lieu nha cung cap;
hay cau hinh trong PROXY_URL truoc khi chay. Script khong tu chen session id.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from urllib.parse import urlsplit, urlunsplit

import httpx

DEFAULT_TIMEOUT = 20.0
DEFAULT_CONCURRENCY = 4
DEFAULT_RETRIES = 2
DEFAULT_BACKOFF = 1.5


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


def env_float(name: str, default: float) -> float:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    return float(raw)


def env_int(name: str, default: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    return int(raw)


def load_proxy_url() -> str:
    proxy_url = (os.environ.get("PROXY_URL") or "").strip()
    if not proxy_url:
        raise SystemExit("missing PROXY_URL")
    parts = urlsplit(proxy_url)
    if parts.scheme not in {"http", "https", "socks5", "socks5h"}:
        raise SystemExit("PROXY_URL scheme must be http, https, socks5, or socks5h")
    if not parts.hostname:
        raise SystemExit("PROXY_URL is missing a host")
    return proxy_url


def load_allowed_hosts() -> set[str] | None:
    raw = (os.environ.get("ALLOWED_HOSTS") or "").strip()
    if not raw:
        return None
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def read_urls(path: str, allowed: set[str] | None) -> list[str]:
    urls: list[str] = []
    with open(path, encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = urlsplit(line)
            if parts.scheme not in {"http", "https"} or not parts.hostname:
                raise SystemExit(
                    f"invalid URL on line {line_no}: only http/https is allowed"
                )
            if parts.username or parts.password is not None:
                raise SystemExit(
                    f"invalid URL on line {line_no}: do not put credentials in the target URL"
                )
            host = parts.hostname.lower()
            if allowed is not None and host not in allowed:
                raise SystemExit(f"URL host {host} is not in ALLOWED_HOSTS")
            urls.append(line)
    if not urls:
        raise SystemExit("url list is empty")
    return urls


def retry_after_seconds(response: httpx.Response, attempt: int, backoff: float) -> float:
    raw = response.headers.get("Retry-After")
    if raw:
        try:
            return max(0.0, float(raw))
        except ValueError:
            pass
    return backoff * (2 ** attempt)


def downloaded_bytes(response: httpx.Response) -> int:
    value = getattr(response, "num_bytes_downloaded", None)
    if isinstance(value, int) and value >= 0:
        return value
    return len(response.content)


async def fetch_one(
    client: httpx.AsyncClient,
    url: str,
    timeout: float,
    max_retries: int,
    backoff: float,
) -> dict:
    last_error: str | None = None
    for attempt in range(max_retries + 1):
        try:
            response = await client.get(url, timeout=timeout)
            status = response.status_code
            if status == 407:
                return {
                    "url": url,
                    "ok": False,
                    "status": status,
                    "error": "proxy_auth_required",
                    "attempts": attempt + 1,
                }
            if status in {429, 502, 503, 504}:
                if attempt >= max_retries:
                    return {
                        "url": url,
                        "ok": False,
                        "status": status,
                        "error": "retries_exhausted",
                        "attempts": attempt + 1,
                    }
                delay = retry_after_seconds(response, attempt, backoff)
                await asyncio.sleep(delay)
                continue
            return {
                "url": url,
                "ok": 200 <= status < 400,
                "status": status,
                "final_url": str(response.url),
                "bytes": downloaded_bytes(response),
                "attempts": attempt + 1,
            }
        except httpx.TimeoutException:
            last_error = "timeout"
            if attempt >= max_retries:
                break
            await asyncio.sleep(backoff * (2 ** attempt))
        except httpx.RequestError as exc:
            last_error = type(exc).__name__
            if attempt >= max_retries:
                break
            await asyncio.sleep(backoff * (2 ** attempt))
    return {
        "url": url,
        "ok": False,
        "status": None,
        "error": last_error or "request_failed",
        "attempts": max_retries + 1,
    }


async def worker(
    worker_id: int,
    proxy_url: str,
    queue: asyncio.Queue[str | None],
    timeout: float,
    max_retries: int,
    backoff: float,
    results: list[dict],
) -> None:
    limits = httpx.Limits(max_connections=2, max_keepalive_connections=2)
    async with httpx.AsyncClient(
        proxy=proxy_url,
        limits=limits,
        follow_redirects=True,
    ) as client:
        while True:
            url = await queue.get()
            try:
                if url is None:
                    return
                try:
                    result = await fetch_one(
                        client, url, timeout, max_retries, backoff
                    )
                except Exception as exc:  # noqa: BLE001 - keep a worker alive
                    result = {
                        "url": url,
                        "ok": False,
                        "status": None,
                        "error": type(exc).__name__,
                        "attempts": 1,
                    }
                result["worker"] = worker_id
                results.append(result)
                print(json.dumps(result, ensure_ascii=False), flush=True)
            finally:
                queue.task_done()


async def async_main(urls: list[str], proxy_url: str) -> int:
    concurrency = env_int("MAX_CONCURRENCY", DEFAULT_CONCURRENCY)
    if concurrency < 1:
        raise SystemExit("MAX_CONCURRENCY must be >= 1")
    timeout = env_float("REQUEST_TIMEOUT", DEFAULT_TIMEOUT)
    max_retries = env_int("MAX_RETRIES", DEFAULT_RETRIES)
    backoff = env_float("RETRY_BACKOFF", DEFAULT_BACKOFF)
    if max_retries < 0:
        raise SystemExit("MAX_RETRIES must be >= 0")

    queue: asyncio.Queue[str | None] = asyncio.Queue()
    for url in urls:
        queue.put_nowait(url)
    results: list[dict] = []
    workers = min(concurrency, len(urls))
    tasks = [
        asyncio.create_task(
            worker(i, proxy_url, queue, timeout, max_retries, backoff, results)
        )
        for i in range(workers)
    ]
    await queue.join()
    for _ in tasks:
        queue.put_nowait(None)
    await asyncio.gather(*tasks)

    failed = sum(1 for item in results if not item.get("ok"))
    summary = {
        "workers": workers,
        "total": len(results),
        "failed": failed,
        "proxy": redact_proxy_url(proxy_url),
    }
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return 1 if failed else 0


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: python parallel_workers.py urls.txt")
    proxy_url = load_proxy_url()
    urls = read_urls(sys.argv[1], load_allowed_hosts())
    code = asyncio.run(async_main(urls, proxy_url))
    raise SystemExit(code)


if __name__ == "__main__":
    main()
