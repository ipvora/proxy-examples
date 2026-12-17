#!/usr/bin/env python3
"""Bao cao bien moi truong proxy theo quy tac urllib.

Khong goi mang. Khong in mat khau.
Chi dung hostname gia trong vi du: proxy.example.com
"""
from __future__ import annotations

import json
import os
import sys
from urllib.parse import urlsplit, urlunsplit
from urllib.request import getproxies_environment, proxy_bypass_environment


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


def proxy_env_names() -> list[str]:
    names = []
    for name in os.environ:
        if len(name) > 5 and name[-6] == "_" and name[-5:].lower() == "proxy":
            names.append(name)
    return sorted(names)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python proxy_env_report.py URL", file=sys.stderr)
        return 2

    target = sys.argv[1]
    parts = urlsplit(target)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        print("URL must be http or https and include a host", file=sys.stderr)
        return 2

    proxies = getproxies_environment()
    scheme = parts.scheme
    chosen = proxies.get(scheme) or proxies.get("all")
    bypass = proxy_bypass_environment(parts.hostname, proxies)

    report = {
        "target": target,
        "target_scheme": scheme,
        "proxy_env_names": proxy_env_names(),
        "urllib_proxies_redacted": {
            key: redact_proxy_url(value) for key, value in sorted(proxies.items())
        },
        "urllib_chosen_for_scheme": redact_proxy_url(chosen) if chosen else None,
        "urllib_no_proxy_bypass": bypass,
        "note": (
            "Bao cao nay theo urllib. curl bo qua HTTP_PROXY viet hoa "
            "va co the hieu CIDR trong NO_PROXY; dung so sanh bang curl rieng."
        ),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
