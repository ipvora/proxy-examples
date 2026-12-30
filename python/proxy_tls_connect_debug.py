"""Chẩn đoán đường hầm HTTPS (HTTP CONNECT) và lỗi TLS qua proxy dân cư.

Chạy thử với biến môi trường:
    export PROXY_URL="http://user:pass@proxy-host:port"
    export TARGET_URL="https://example.com/"
    python3 proxy_tls_connect_debug.py
"""

from __future__ import annotations

import os
import ssl
import sys
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

try:
    import certifi
except ImportError:  # pragma: no cover
    certifi = None  # type: ignore[assignment]

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None  # type: ignore[assignment]


def redact_proxy_url(raw_url: str) -> str:
    """Ẩn username và password trong URL proxy trước khi ghi log."""
    parts = urlsplit(raw_url)
    host = parts.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port = f":{parts.port}" if parts.port else ""
    auth = "***:***@" if (parts.username or parts.password) else ""
    netloc = f"{auth}{host}{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def build_safe_proxy_url(
    scheme: str,
    host: str,
    port: int,
    username: str | None = None,
    password: str | None = None,
) -> str:
    """Tạo URL proxy chuẩn và URL-encode mật khẩu chứa ký tự đặc biệt."""
    if username is not None:
        safe_user = quote(username, safe="")
        safe_pass = quote(password or "", safe="")
        return f"{scheme}://{safe_user}:{safe_pass}@{host}:{port}"
    return f"{scheme}://{host}:{port}"


def inspect_ca_environment() -> dict[str, Any]:
    """Liệt kê kho CA và phiên bản OpenSSL mà Python đang sử dụng."""
    default_paths = ssl.get_default_verify_paths()
    return {
        "openssl_version": ssl.OPENSSL_VERSION,
        "requests_ca_bundle": os.environ.get("REQUESTS_CA_BUNDLE"),
        "curl_ca_bundle": os.environ.get("CURL_CA_BUNDLE"),
        "ssl_cert_file": os.environ.get("SSL_CERT_FILE"),
        "default_cafile": default_paths.cafile,
        "certifi_where": certifi.where() if certifi is not None else None,
    }


def diagnose_https_through_proxy(
    target_url: str,
    proxy_url: str,
    timeout: tuple[float, float] = (10.0, 20.0),
    ca_bundle: str | bool = True,
) -> dict[str, Any]:
    """Gửi yêu cầu HEAD qua proxy và phân loại lỗi theo từng chặng."""
    if requests is None:
        raise RuntimeError("Cần cài đặt gói 'requests' (pip install requests).")

    proxies = {"http": proxy_url, "https": proxy_url}
    result: dict[str, Any] = {
        "target_url": target_url,
        "proxy": redact_proxy_url(proxy_url),
        "ok": False,
        "stage": None,
        "status_code": None,
        "error_type": None,
        "hint": None,
    }

    try:
        resp = requests.head(
            target_url,
            proxies=proxies,
            timeout=timeout,
            verify=ca_bundle,
            allow_redirects=False,
        )
        result["ok"] = True
        result["stage"] = "completed"
        result["status_code"] = resp.status_code
        return result
    except requests.exceptions.ProxyError as exc:
        msg = str(exc)
        result["stage"] = "proxy_connect"
        result["error_type"] = type(exc).__name__
        if "407" in msg:
            result["hint"] = "Lỗi 407: kiểm tra lại user/pass và đảm bảo đã URL-encode ký tự đặc biệt."
        elif "WRONG_VERSION_NUMBER" in msg:
            result["hint"] = "Nhầm scheme proxy: thử đổi https:// thành http:// cho cổng HTTP proxy."
        elif "403" in msg or "502" in msg:
            result["hint"] = "Cổng proxy từ chối dựng đường hầm hoặc IP thoát tạm lỗi; kiểm tra cổng đích và thử lại."
        else:
            result["hint"] = f"Lỗi ở chặng nối proxy: {msg[:180]}"
        return result
    except requests.exceptions.SSLError as exc:
        msg = str(exc)
        result["stage"] = "tls_handshake"
        result["error_type"] = type(exc).__name__
        if "CERTIFICATE_VERIFY_FAILED" in msg:
            result["hint"] = (
                "Xác thực chứng chỉ thất bại: cập nhật certifi, kiểm tra đồng hồ hệ thống "
                "hoặc chỉ định CA bundle hợp lệ (không dùng verify=False)."
            )
        elif "EOF" in msg or "UNEXPECTED_EOF" in msg:
            result["hint"] = "Kết nối đóng đột ngột giữa lúc bắt tay TLS; kiểm tra độ ổn định nút thoát hoặc retry."
        else:
            result["hint"] = f"Lỗi tầng TLS với máy chủ đích: {msg[:180]}"
        return result
    except requests.exceptions.Timeout as exc:
        result["stage"] = "timeout"
        result["error_type"] = type(exc).__name__
        result["hint"] = "Quá thời gian chờ (connect hoặc read); cân nhắc điều chỉnh timeout phù hợp."
        return result


def main() -> int:
    proxy_url = os.environ.get("PROXY_URL")
    target_url = os.environ.get("TARGET_URL", "https://example.com/")

    print("CA environment:", inspect_ca_environment())
    if not proxy_url:
        print("Chưa đặt PROXY_URL; thoát chế độ kiểm tra cấu hình.", file=sys.stderr)
        return 0

    ca_bundle: str | bool = os.environ.get("REQUESTS_CA_BUNDLE") or True
    report = diagnose_https_through_proxy(target_url, proxy_url, ca_bundle=ca_bundle)
    print("Diagnosis:", report)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
