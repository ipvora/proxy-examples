"""Trace HTTP redirects hop-by-hop through a proxy with loop and host guards.

Usage:
    export PROXY_URL="http://user:pass@proxy.example.com:8000"
    export TARGET_URL="https://example.com/landing"
    python3 proxy_redirect_trace.py
"""

import os
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx

REDIRECT_STATUSES = {301, 302, 303, 307, 308}


@dataclass
class Hop:
    step: int
    status_code: int
    url: str
    location: str | None


def trace_redirects(
    start_url: str,
    proxy_url: str,
    max_hops: int = 5,
    allowed_hosts: set[str] | None = None,
    accept_language: str = "vi-VN,vi;q=0.9",
) -> tuple[list[Hop], str]:
    """Follow HTTP redirects manually through a proxy with loop/host checks."""
    timeout = httpx.Timeout(connect=10.0, read=15.0, write=10.0, pool=10.0)
    hops: list[Hop] = []
    visited: set[str] = set()
    current_url = start_url
    method = "GET"

    with httpx.Client(
        proxy=proxy_url,
        timeout=timeout,
        follow_redirects=False,
        headers={"Accept-Language": accept_language},
    ) as client:
        for step in range(1, max_hops + 2):
            if current_url in visited:
                return hops, "loop_detected"
            visited.add(current_url)

            parsed_curr = urlparse(current_url)
            if allowed_hosts and parsed_curr.hostname not in allowed_hosts:
                return hops, f"blocked_host:{parsed_curr.hostname}"

            resp = client.request(method, current_url)
            raw_location = resp.headers.get("location")
            hops.append(
                Hop(
                    step=step,
                    status_code=resp.status_code,
                    url=current_url,
                    location=raw_location,
                )
            )

            if resp.status_code not in REDIRECT_STATUSES or not raw_location:
                return hops, "completed"

            if step > max_hops:
                return hops, "max_hops_exceeded"

            next_url = urljoin(current_url, raw_location)
            next_parsed = urlparse(next_url)
            if next_parsed.scheme not in {"http", "https"}:
                return hops, f"unsupported_scheme:{next_parsed.scheme}"

            if resp.status_code == 303:
                method = "GET"

            if next_parsed.hostname != parsed_curr.hostname:
                client.headers.pop("authorization", None)

            current_url = next_url

    return hops, "max_hops_exceeded"


if __name__ == "__main__":
    proxy = os.environ.get("PROXY_URL")
    if not proxy:
        raise SystemExit(
            "Set PROXY_URL env var first (e.g. http://user:pass@proxy.example.com:8000)"
        )

    target = os.environ.get("TARGET_URL", "https://example.com/landing")
    hops, reason = trace_redirects(
        start_url=target,
        proxy_url=proxy,
        max_hops=5,
        allowed_hosts={"example.com", "www.example.com"},
    )
    print(f"Result: {reason} ({len(hops)} hop(s))")
    for h in hops:
        loc = f" -> {h.location}" if h.location else ""
        print(f"  [{h.step}] {h.status_code} {h.url}{loc}")
