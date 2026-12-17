#!/usr/bin/env python3
"""Doc danh sach proxy tu nhieu dinh dang va chuan hoa ve URL proxy.

Dau vao:
  PROXY_LIST_FILE=/duong/dan/proxies.txt   (uu tien), hoac
  PROXY_LIST="dong 1\ndong 2"              (moi dong mot proxy)
  PROXY_DEFAULT_SCHEME=http               (http | https | socks5 | socks5h)

Chi in dang da che mat khau. Khong goi mang, khong kiem tra proxy con song.
Khong ghi URL that ra dia. Hostname trong vi du chi la gia: proxy.example.com
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import sys
from dataclasses import dataclass
from urllib.parse import quote, unquote, urlsplit

ALLOWED_SCHEMES = {"http", "https", "socks5", "socks5h"}
HOST_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class ProxyFormatError(ValueError):
    """Dong proxy khong doc duoc hoac mo ho."""


@dataclass
class ProxyEntry:
    scheme: str
    host: str
    port: int
    username: str | None = None
    password: str | None = None
    line_no: int = 0

    def url(self) -> str:
        """URL proxy dung duoc: user/pass da percent-encode."""
        auth = ""
        if self.username is not None:
            auth = quote(self.username, safe="")
            if self.password is not None:
                auth += ":" + quote(self.password, safe="")
            auth += "@"
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"{self.scheme}://{auth}{host}:{self.port}"

    def redacted(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        auth = ""
        if self.username is not None:
            auth = quote(self.username, safe="")
            if self.password is not None:
                auth += ":***"
            auth += "@"
        return f"{self.scheme}://{auth}{host}:{self.port}"

    def key(self) -> tuple:
        return (self.scheme, self.host.lower(), self.port, self.username, self.password)


def _check_host(host: str) -> str:
    host = host.strip()
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    if not host:
        raise ProxyFormatError("thieu host")
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        pass
    if not HOST_RE.match(host):
        raise ProxyFormatError("host co ky tu khong hop le")
    return host


def _check_port(port: str) -> int:
    port = port.strip()
    if not port.isdigit():
        raise ProxyFormatError("port khong phai so")
    value = int(port)
    if not 1 <= value <= 65535:
        raise ProxyFormatError("port ngoai khoang 1-65535")
    return value


def _from_url(text: str, default_scheme: str) -> ProxyEntry:
    if "://" not in text:
        text = f"{default_scheme}://{text}"
    parts = urlsplit(text)
    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise ProxyFormatError(f"scheme khong ho tro: {scheme}")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ProxyFormatError("URL proxy khong duoc co duong dan/query")
    try:
        host = parts.hostname
        port = parts.port
    except ValueError:
        raise ProxyFormatError("port khong hop le") from None
    if host is None or port is None:
        raise ProxyFormatError("thieu host hoac port")
    username = unquote(parts.username) if parts.username is not None else None
    password = unquote(parts.password) if parts.password is not None else None
    if username is None and password is not None:
        raise ProxyFormatError("co mat khau nhung thieu username")
    return ProxyEntry(scheme, _check_host(host), _check_port(str(port)), username, password)


def _is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value.strip("[]"))
        return True
    except ValueError:
        return False


def _looks_like_hostport(text: str) -> bool:
    text = text.strip()
    m = re.match(r"^(\[[0-9A-Fa-f:.]+\]|[^:\[\]@]+):(\d+)$", text)
    if not m:
        return False
    try:
        _check_host(m.group(1))
        _check_port(m.group(2))
        return True
    except ProxyFormatError:
        return False


def _split_hostport(text: str) -> tuple[str, str]:
    text = text.strip()
    if text.startswith("["):
        host, _, port = text[1:].partition("]")
        return host, port.lstrip(":")
    host, _, port = text.rpartition(":")
    return host, port


def _hostport_entry(text: str, scheme: str) -> ProxyEntry:
    host, port = _split_hostport(text)
    return ProxyEntry(scheme, _check_host(host), _check_port(port))


def parse_line(raw: str, default_scheme: str = "http") -> ProxyEntry:
    line = raw.strip()
    if not line:
        raise ProxyFormatError("dong trong")
    scheme = default_scheme

    if "://" in line:
        return _from_url(line, default_scheme)

    if _looks_like_hostport(line):  # host:port, [IPv6]:port
        return _hostport_entry(line, scheme)

    m = re.match(r"^(\[[0-9A-Fa-f:.]+\]|[^:\[\]@\s]+):(\d+)$", line)
    if m:  # dung dang host:port nhung port sai, bao loi ro rang
        return _hostport_entry(line, scheme)

    m = re.match(r"^(\[[0-9A-Fa-f:.]+\]):(\d+):([^:]+):(.*)$", line)
    if m:  # [IPv6]:port:user:pass
        return ProxyEntry(
            scheme, _check_host(m.group(1)), _check_port(m.group(2)), m.group(3), m.group(4)
        )

    if "@" in line:
        left, right = line.rsplit("@", 1)
        left_hp = _looks_like_hostport(left)
        right_hp = _looks_like_hostport(right)
        if right_hp and not left_hp:
            creds, hostport = left, right  # user:pass@host:port
        elif left_hp and not right_hp:
            hostport, creds = left, right  # host:port@user:pass
        else:
            creds = hostport = ""
        if hostport:
            user, sep, password = creds.partition(":")
            if not sep:
                raise ProxyFormatError("phan thong tin dang nhap thieu dau ':'")
            entry = _hostport_entry(hostport, scheme)
            entry.username, entry.password = user.strip(), password.strip()
            return entry
        # Khong phai dang co '@' lam dau phan cach: '@' nam trong mat khau,
        # tiep tuc thu dang cach nhau bang dau ':'.

    fields = line.split(":")
    if len(fields) != 4:
        raise ProxyFormatError(
            f"khong nhan ra dinh dang ({len(fields)} truong, cach nhau bang ':')"
        )
    a, b, c, d = (f.strip() for f in fields)
    b_num, d_num = b.isdigit(), d.isdigit()
    if b_num and not d_num:
        host, port, user, password = a, b, c, d  # host:port:user:pass
    elif d_num and not b_num:
        user, password, host, port = a, b, c, d  # user:pass:host:port
    elif b_num and d_num:
        if _is_ip(a) and not _is_ip(c):
            host, port, user, password = a, b, c, d
        elif _is_ip(c) and not _is_ip(a):
            user, password, host, port = a, b, c, d
        elif "." in a and "." not in c:
            host, port, user, password = a, b, c, d
        elif "." in c and "." not in a:
            user, password, host, port = a, b, c, d
        else:
            raise ProxyFormatError("mo ho: khong biet host nam o dau")
    else:
        raise ProxyFormatError("khong tim thay port")
    if not user or not password:
        raise ProxyFormatError("username hoac mat khau trong")
    return ProxyEntry(scheme, _check_host(host), _check_port(port), user, password)


def normalize_list(text: str, default_scheme: str = "http") -> dict:
    entries: list[ProxyEntry] = []
    errors: list[dict] = []
    seen: set[tuple] = set()
    duplicates = 0
    for line_no, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        try:
            entry = parse_line(stripped, default_scheme)
        except ProxyFormatError as exc:
            # Khong dua noi dung dong vao loi: dong co the chua mat khau.
            errors.append({"line": line_no, "error": str(exc)})
            continue
        entry.line_no = line_no
        if entry.key() in seen:
            duplicates += 1
            continue
        seen.add(entry.key())
        entries.append(entry)
    return {"entries": entries, "errors": errors, "duplicates": duplicates}


def main() -> int:
    default_scheme = os.environ.get("PROXY_DEFAULT_SCHEME", "http").lower()
    if default_scheme not in ALLOWED_SCHEMES:
        print("PROXY_DEFAULT_SCHEME phai la http, https, socks5 hoac socks5h", file=sys.stderr)
        return 2

    path = os.environ.get("PROXY_LIST_FILE")
    if path:
        with open(path, encoding="utf-8-sig") as fh:
            text = fh.read()
    else:
        text = os.environ.get("PROXY_LIST", "")
    if not text.strip():
        print("Dat PROXY_LIST_FILE hoac PROXY_LIST", file=sys.stderr)
        return 2

    result = normalize_list(text.replace("\\n", "\n"), default_scheme)
    report = {
        "ok": [e.redacted() for e in result["entries"]],
        "duplicates_removed": result["duplicates"],
        "errors": result["errors"],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
