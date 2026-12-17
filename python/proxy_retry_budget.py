#!/usr/bin/env python3
"""Phan loai loi va retry co ngan sach khi di qua proxy (httpx).

Doc:
  PROXY_HOST / PROXY_PORT / PROXY_USER / PROXY_PASS
  MAX_ATTEMPTS (mac dinh 4)
  MAX_RETRY_SECONDS (mac dinh 90)
  BACKOFF_BASE / BACKOFF_CAP / MAX_RETRY_AFTER

Chi in nhan loi, sticky_id, status — khong in mat khau hay proxy URL.
Hostname vi du: proxy.example.com
"""
from __future__ import annotations

import os
import random
import sys
import time
import uuid
from email.utils import parsedate_to_datetime

import httpx

TRANSIENT_STATUS = {408, 425, 429, 500, 502, 503, 504}
PROXY_AUTH_STATUS = {407}


def classify(exc: Exception | None, response: httpx.Response | None) -> str:
    if isinstance(exc, httpx.ProxyError):
        return "proxy_transport"
    if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
        return "connect"
    if isinstance(exc, (httpx.ReadTimeout, httpx.WriteTimeout, httpx.PoolTimeout)):
        return "timeout"
    if response is not None:
        code = response.status_code
        if code in PROXY_AUTH_STATUS:
            return "proxy_auth"
        if code in TRANSIENT_STATUS:
            return "transient_http"
        if code >= 400:
            return "final_http"
    return "unknown"


def retry_after_seconds(response: httpx.Response | None) -> float | None:
    if response is None:
        return None
    raw = response.headers.get("Retry-After")
    if not raw:
        return None
    raw = raw.strip()
    if raw.isdigit():
        return float(raw)
    try:
        dt = parsedate_to_datetime(raw)
        return max(0.0, dt.timestamp() - time.time())
    except Exception:
        return None


def compute_sleep(attempt: int, response: httpx.Response | None) -> float:
    hinted = retry_after_seconds(response)
    if hinted is not None:
        return min(hinted, float(os.environ.get("MAX_RETRY_AFTER", "60")))
    base = float(os.environ.get("BACKOFF_BASE", "0.8"))
    cap = float(os.environ.get("BACKOFF_CAP", "20"))
    exp = min(cap, base * (2 ** (attempt - 1)))
    return random.uniform(0, exp)


def new_sticky_id() -> str:
    return uuid.uuid4().hex[:12]


def proxy_url(sticky_id: str | None = None) -> str:
    host = os.environ.get("PROXY_HOST", "proxy.example.com")
    port = os.environ.get("PROXY_PORT", "8000")
    user = os.environ["PROXY_USER"]
    if sticky_id:
        user = f"{user}-session-{sticky_id}"
    password = os.environ["PROXY_PASS"]
    return f"http://{user}:{password}@{host}:{port}"


def fetch_with_budget(url: str) -> httpx.Response:
    max_attempts = int(os.environ.get("MAX_ATTEMPTS", "4"))
    deadline = time.monotonic() + float(os.environ.get("MAX_RETRY_SECONDS", "90"))
    sticky = new_sticky_id()
    last_exc: Exception | None = None
    last_resp: httpx.Response | None = None

    for attempt in range(1, max_attempts + 1):
        if time.monotonic() >= deadline:
            raise TimeoutError(f"het ngan sach thoi gian cho {url}")
        try:
            with httpx.Client(proxy=proxy_url(sticky), timeout=20.0) as client:
                response = client.get(url)
                last_resp = response
                label = classify(None, response)
                print(
                    {
                        "url": url,
                        "attempt": attempt,
                        "sticky_id": sticky,
                        "label": label,
                        "status": response.status_code,
                    }
                )
                if label == "proxy_auth":
                    raise httpx.ProxyError("proxy 407 — khong retry")
                if label == "transient_http":
                    if attempt == max_attempts:
                        response.raise_for_status()
                    sleep_for = compute_sleep(attempt, response)
                    time.sleep(min(sleep_for, max(0.0, deadline - time.monotonic())))
                    continue
                if label == "final_http":
                    response.raise_for_status()
                return response
        except (
            httpx.ProxyError,
            httpx.ConnectError,
            httpx.ConnectTimeout,
            httpx.ReadTimeout,
            httpx.WriteTimeout,
            httpx.PoolTimeout,
        ) as exc:
            last_exc = exc
            label = classify(exc, None)
            print({"url": url, "attempt": attempt, "sticky_id": sticky, "label": label})
            if attempt == max_attempts:
                break
            if label in {"proxy_transport", "connect", "timeout"} and attempt >= 2:
                sticky = new_sticky_id()
            sleep_for = compute_sleep(attempt, None)
            time.sleep(min(sleep_for, max(0.0, deadline - time.monotonic())))

    if last_exc:
        raise last_exc
    assert last_resp is not None
    last_resp.raise_for_status()
    return last_resp


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: proxy_retry_budget.py URL", file=sys.stderr)
        return 2
    for key in ("PROXY_USER", "PROXY_PASS"):
        if key not in os.environ:
            print(f"thieu {key}", file=sys.stderr)
            return 2
    try:
        response = fetch_with_budget(sys.argv[1])
        print({"ok": True, "status": response.status_code, "n": len(response.content)})
        return 0
    except Exception as exc:
        print({"ok": False, "error": type(exc).__name__})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
