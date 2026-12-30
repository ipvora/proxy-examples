"""
Minh hoa dinh tuyen chon loc (split-routing) qua proxy dan cu bang httpx.

Chi gui cac ten mien nam trong danh sach cho phep (PROXY_TARGET_DOMAINS)
di qua PROXY_URL; toan bo localhost, dia chi noi bo va ten mien ngoai pham vi
di truc tiep de tranh ton dung luong proxy va tranh loi 502/403.

Cach chay (chi dung bien moi truong gia dinh):
    export PROXY_URL="http://user:pass@proxy.example.com:8000"
    export PROXY_TARGET_DOMAINS="example.com,shop.example.org"
    python3 proxy_split_routing.py
"""

from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass
from typing import Iterable
from urllib.parse import urlparse

import httpx


@dataclass(frozen=True)
class RouteDecision:
    url: str
    host: str
    via_proxy: bool
    reason: str


def _normalize_domains(raw: Iterable[str]) -> tuple[str, ...]:
    cleaned: list[str] = []
    for item in raw:
        host = item.strip().lower().lstrip(".")
        if host:
            cleaned.append(host)
    return tuple(dict.fromkeys(cleaned))


def is_local_or_private_host(host: str) -> bool:
    """Tra ve True neu host la localhost, ten mien noi bo hoac IP private/loopback."""
    lowered = host.strip().lower().rstrip(".")
    if not lowered or lowered == "localhost" or lowered.endswith(".local") or lowered.endswith(".internal"):
        return True
    try:
        ip = ipaddress.ip_address(lowered)
        return (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
        )
    except ValueError:
        return False


def matches_domain_list(host: str, domains: tuple[str, ...]) -> bool:
    lowered = host.strip().lower().rstrip(".")
    for domain in domains:
        if lowered == domain or lowered.endswith(f".{domain}"):
            return True
    return False


class SplitRouteClient:
    """Quan ly 2 httpx.Client rieng: 1 di thang (direct), 1 di qua proxy."""

    def __init__(
        self,
        proxy_url: str | None,
        proxy_domains: Iterable[str],
        bypass_domains: Iterable[str] = (),
        timeout: httpx.Timeout | None = None,
    ) -> None:
        self.proxy_url = proxy_url
        self.proxy_domains = _normalize_domains(proxy_domains)
        self.bypass_domains = _normalize_domains(bypass_domains)
        effective_timeout = timeout or httpx.Timeout(connect=10.0, read=20.0, write=10.0, pool=5.0)

        # trust_env=False de tranh bien moi truong HTTP_PROXY/HTTPS_PROXY
        # vo tinh keo luu luong noi bo di qua proxy.
        self._direct = httpx.Client(trust_env=False, timeout=effective_timeout)
        self._proxied = (
            httpx.Client(proxy=proxy_url, trust_env=False, timeout=effective_timeout)
            if proxy_url
            else None
        )

    def decide(self, url: str) -> RouteDecision:
        parsed = urlparse(url)
        host = parsed.hostname or ""

        if is_local_or_private_host(host):
            return RouteDecision(url=url, host=host, via_proxy=False, reason="local_or_private")

        if matches_domain_list(host, self.bypass_domains):
            return RouteDecision(url=url, host=host, via_proxy=False, reason="explicit_bypass")

        if self._proxied is not None and matches_domain_list(host, self.proxy_domains):
            return RouteDecision(url=url, host=host, via_proxy=True, reason="matched_proxy_domain")

        return RouteDecision(url=url, host=host, via_proxy=False, reason="default_direct")

    def request(self, method: str, url: str, **kwargs) -> tuple[RouteDecision, httpx.Response]:
        decision = self.decide(url)
        client = self._proxied if (decision.via_proxy and self._proxied is not None) else self._direct
        response = client.request(method, url, **kwargs)
        return decision, response

    def close(self) -> None:
        self._direct.close()
        if self._proxied is not None:
            self._proxied.close()

    def __enter__(self) -> "SplitRouteClient":
        return self

    def __exit__(self, *args) -> None:
        self.close()


def build_httpx_mounts_example(proxy_url: str, target_domains: Iterable[str]) -> dict[str, httpx.BaseTransport]:
    """
    Cach thu hai: dung tinh nang mounts cua httpx khi danh sach ten mien co dinh.
    Chi cac pattern duoc khai bao moi di qua proxy; cac host khac di thang.
    """
    mounts: dict[str, httpx.BaseTransport] = {
        "all://": httpx.HTTPTransport(),
    }
    for domain in _normalize_domains(target_domains):
        mounts[f"https://{domain}"] = httpx.HTTPTransport(proxy=proxy_url)
        mounts[f"https://*.{domain}"] = httpx.HTTPTransport(proxy=proxy_url)
    return mounts


if __name__ == "__main__":
    proxy_url = os.environ.get("PROXY_URL")
    raw_targets = os.environ.get("PROXY_TARGET_DOMAINS", "example.com,shop.example.org")
    target_domains = [d.strip() for d in raw_targets.split(",") if d.strip()]

    sample_urls = [
        "http://127.0.0.1:8080/health",
        "https://api.internal.local/v1/jobs",
        "https://storage.example.net/backups/run-01.json",
        "https://www.example.com/vi/pricing",
        "https://cdn.example.com/assets/app.js",
        "https://shop.example.org/products/123",
    ]

    with SplitRouteClient(
        proxy_url=proxy_url,
        proxy_domains=target_domains,
        bypass_domains=["cdn.example.com"],
    ) as router:
        for u in sample_urls:
            d = router.decide(u)
            route_label = "PROXY" if d.via_proxy else "DIRECT"
            print(f"[{route_label:6s}] ({d.reason:20s}) {d.url}")
