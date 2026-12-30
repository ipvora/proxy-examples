"""Runnable example: controlling connection pools and keep-alive over a residential proxy.

Usage:
    export PROXY_URL="http://user:pass@proxy-host:port"
    python3 proxy_connection_pool.py --mode pooled https://example.com/ https://example.com/robots.txt
    python3 proxy_connection_pool.py --mode fresh https://example.com/
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Iterable


def run_httpx_pooled(proxy_url: str, urls: Iterable[str], keepalive_expiry: float = 20.0) -> None:
    import httpx

    limits = httpx.Limits(
        max_connections=10,
        max_keepalive_connections=5,
        keepalive_expiry=keepalive_expiry,
    )
    timeout = httpx.Timeout(connect=10.0, read=20.0, write=10.0, pool=5.0)

    with httpx.Client(
        proxy=proxy_url,
        limits=limits,
        timeout=timeout,
        follow_redirects=True,
    ) as client:
        for url in urls:
            resp = client.get(url)
            print(f"[httpx:pooled] {resp.status_code} {len(resp.content)} bytes -> {url}")


def run_httpx_fresh(proxy_url: str, urls: Iterable[str]) -> None:
    import httpx

    limits = httpx.Limits(max_connections=5, max_keepalive_connections=0)
    timeout = httpx.Timeout(connect=10.0, read=20.0, write=10.0, pool=5.0)

    for url in urls:
        with httpx.Client(
            proxy=proxy_url,
            limits=limits,
            timeout=timeout,
            headers={"Connection": "close"},
            follow_redirects=True,
        ) as client:
            resp = client.get(url)
            print(f"[httpx:fresh]  {resp.status_code} {len(resp.content)} bytes -> {url}")


def run_requests_pooled(proxy_url: str, urls: Iterable[str], pool_maxsize: int = 8) -> None:
    import requests
    from requests.adapters import HTTPAdapter

    with requests.Session() as session:
        session.proxies.update({"http": proxy_url, "https": proxy_url})
        adapter = HTTPAdapter(pool_connections=4, pool_maxsize=pool_maxsize, pool_block=True)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        for url in urls:
            resp = session.get(url, timeout=(10.0, 20.0))
            print(f"[requests:pooled] {resp.status_code} {len(resp.content)} bytes -> {url}")


def run_requests_fresh(proxy_url: str, urls: Iterable[str]) -> None:
    import requests

    for url in urls:
        with requests.Session() as session:
            session.proxies.update({"http": proxy_url, "https": proxy_url})
            resp = session.get(url, headers={"Connection": "close"}, timeout=(10.0, 20.0))
            print(f"[requests:fresh]  {resp.status_code} {len(resp.content)} bytes -> {url}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Demo connection pool & keep-alive over proxy.")
    parser.add_argument("--lib", choices=["httpx", "requests"], default="httpx")
    parser.add_argument("--mode", choices=["pooled", "fresh"], default="pooled")
    parser.add_argument("urls", nargs="+", help="One or more target URLs")
    args = parser.parse_args()

    proxy_url = os.environ.get("PROXY_URL")
    if not proxy_url:
        print("Error: set PROXY_URL environment variable first.", file=sys.stderr)
        return 2

    if args.lib == "httpx":
        if args.mode == "pooled":
            run_httpx_pooled(proxy_url, args.urls)
        else:
            run_httpx_fresh(proxy_url, args.urls)
    else:
        if args.mode == "pooled":
            run_requests_pooled(proxy_url, args.urls)
        else:
            run_requests_fresh(proxy_url, args.urls)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
