#!/usr/bin/env python3
"""Tach timeout connect/read va deadline tong khi di qua proxy (httpx).

Doc:
  PROXY_HOST / PROXY_PORT / PROXY_USER / PROXY_PASS
  PROXY_CONNECT_TIMEOUT / PROXY_READ_TIMEOUT / PROXY_WRITE_TIMEOUT / PROXY_POOL_TIMEOUT
  JOB_DEADLINE_SECONDS

Khong in mat khau hay proxy URL. Hostname vi du: proxy.example.com
"""
from __future__ import annotations

import os
import sys
import time

import httpx


class BudgetExceeded(RuntimeError):
    pass


def proxy_url() -> str:
    host = os.environ.get("PROXY_HOST", "proxy.example.com")
    port = os.environ.get("PROXY_PORT", "8000")
    user = os.environ["PROXY_USER"]
    password = os.environ["PROXY_PASS"]
    return f"http://{user}:{password}@{host}:{port}"


def build_timeout(remaining: float | None = None) -> httpx.Timeout:
    connect = float(os.environ.get("PROXY_CONNECT_TIMEOUT", "10"))
    read = float(os.environ.get("PROXY_READ_TIMEOUT", "30"))
    write = float(os.environ.get("PROXY_WRITE_TIMEOUT", "30"))
    pool = float(os.environ.get("PROXY_POOL_TIMEOUT", "10"))
    if remaining is not None:
        connect = min(connect, max(0.1, remaining))
        read = min(read, max(0.1, remaining))
        write = min(write, max(0.1, remaining))
        pool = min(pool, max(0.1, remaining))
    return httpx.Timeout(connect=connect, read=read, write=write, pool=pool)


def fetch_with_deadline(url: str, deadline_monotonic: float) -> httpx.Response:
    remaining = deadline_monotonic - time.monotonic()
    if remaining <= 0:
        raise BudgetExceeded("het deadline tong truoc khi goi request")
    timeout = build_timeout(remaining)
    try:
        with httpx.Client(proxy=proxy_url(), timeout=timeout) as client:
            return client.get(url)
    except httpx.ConnectTimeout as exc:
        raise TimeoutError("connect_timeout") from exc
    except httpx.ReadTimeout as exc:
        raise TimeoutError("read_timeout") from exc
    except httpx.PoolTimeout as exc:
        raise TimeoutError("pool_timeout") from exc


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: proxy_timeout_budget.py URL [URL...]", file=sys.stderr)
        return 2
    for key in ("PROXY_USER", "PROXY_PASS"):
        if key not in os.environ:
            print(f"thieu {key}", file=sys.stderr)
            return 2
    budget = float(os.environ.get("JOB_DEADLINE_SECONDS", "300"))
    deadline = time.monotonic() + budget
    exit_code = 0
    for url in sys.argv[1:]:
        try:
            response = fetch_with_deadline(url, deadline)
            print({"url": url, "status": response.status_code, "n": len(response.content)})
        except BudgetExceeded:
            print({"url": url, "error": "job_deadline"})
            exit_code = 1
            break
        except TimeoutError as exc:
            print({"url": url, "error": str(exc)})
            exit_code = 1
        except Exception as exc:
            print({"url": url, "error": type(exc).__name__})
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
