"""Kiem tra suc khoe proxy dan cu truoc khi chay CI.

Chi dung cho viec kiem thu ban duoc phep. Dat bien moi truong truoc khi chay, vi du:
  export PROXY_URL="http://user:pass@host:port"
  export EXPECTED_COUNTRY="VN"
Khong hard-code hostname hay thong tin dang nhap that.
"""
from __future__ import annotations

import json
import os
import sys
import time
from urllib.parse import urlsplit, urlunsplit

import httpx

IPIFY_URL = os.environ.get("HEALTHCHECK_IP_URL", "https://api.ipify.org")
IPINFO_URL = os.environ.get("HEALTHCHECK_GEO_URL", "https://ipinfo.io/json")
MAX_SECONDS = float(os.environ.get("HEALTHCHECK_MAX_SECONDS", "20"))
EXPECTED_COUNTRY = (os.environ.get("EXPECTED_COUNTRY") or "").strip().upper()


def redact_proxy_url(url: str) -> str:
    """Che mat khau trong URL truoc khi ghi log."""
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


def classify_http(status: int, where: str) -> str:
    if status == 407:
        return "proxy_auth"
    if status == 401:
        return f"target_unauthorized:{where}"
    if status == 429:
        return f"rate_limited:{where}"
    if status in {502, 503, 504}:
        return f"gateway:{where}"
    if status >= 400:
        return f"http_{status}:{where}"
    return "ok"


def classify_exception(exc: BaseException) -> str:
    if isinstance(exc, httpx.ProxyError):
        return "proxy_connect"
    if isinstance(exc, (httpx.ConnectTimeout, httpx.TimeoutException)):
        return "timeout"
    if isinstance(exc, httpx.ConnectError):
        return "connect"
    if isinstance(exc, httpx.HTTPStatusError):
        return f"http_{exc.response.status_code}"
    name = type(exc).__name__
    if "SSL" in name or "TLS" in name:
        return "tls"
    return f"error:{name}"


def timed_get(client: httpx.Client, url: str) -> dict:
    started = time.perf_counter()
    try:
        response = client.get(url)
        elapsed = time.perf_counter() - started
        return {
            "url": url,
            "ok": True,
            "status": response.status_code,
            "elapsed_seconds": round(elapsed, 3),
            "classification": classify_http(response.status_code, url),
            "retry_after": response.headers.get("Retry-After"),
            "body": response.text,
        }
    except Exception as exc:  # noqa: BLE001 — can ghi loai loi de CI doc duoc
        elapsed = time.perf_counter() - started
        return {
            "url": url,
            "ok": False,
            "status": None,
            "elapsed_seconds": round(elapsed, 3),
            "classification": classify_exception(exc),
            "error": f"{type(exc).__name__}: {exc}",
            "body": None,
        }


def main() -> int:
    proxy_url = os.environ.get("PROXY_URL")
    report = {
        "proxy_url_redacted": redact_proxy_url(proxy_url) if proxy_url else None,
        "expected_country": EXPECTED_COUNTRY or None,
        "max_seconds": MAX_SECONDS,
        "exit_ip": None,
        "country": None,
        "steps": [],
        "notes": [],
        "passed": False,
    }

    if not proxy_url:
        report["notes"].append("Thiếu biến môi trường PROXY_URL.")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2

    with httpx.Client(proxy=proxy_url, timeout=MAX_SECONDS, follow_redirects=True) as client:
        ip_step = timed_get(client, IPIFY_URL)
        report["steps"].append({k: v for k, v in ip_step.items() if k != "body"})
        if ip_step["ok"] and ip_step["status"] == 200:
            report["exit_ip"] = (ip_step["body"] or "").strip() or None
        elif ip_step["ok"]:
            report["notes"].append(
                f"api.ipify.org trả HTTP {ip_step['status']}; chưa lấy được IP exit."
            )
        else:
            report["notes"].append(
                f"Không gọi được URL kiểm tra IP: {ip_step['classification']}."
            )

        geo_step = timed_get(client, IPINFO_URL)
        body_preview = geo_step.get("body")
        report["steps"].append({k: v for k, v in geo_step.items() if k != "body"})
        if geo_step["ok"] and geo_step["status"] == 200 and body_preview:
            try:
                payload = json.loads(body_preview)
            except json.JSONDecodeError:
                report["notes"].append("ipinfo.io/json không phải JSON hợp lệ.")
            else:
                report["country"] = (payload.get("country") or "").upper() or None
                if payload.get("ip") and not report["exit_ip"]:
                    report["exit_ip"] = payload.get("ip")

    ip_elapsed = report["steps"][0]["elapsed_seconds"] if report["steps"] else None
    if ip_elapsed is not None and ip_elapsed > MAX_SECONDS:
        report["notes"].append(
            f"Bước lấy IP mất {ip_elapsed}s, vượt ngưỡng {MAX_SECONDS}s "
            "bạn đã đặt cho job này."
        )

    if not report["exit_ip"]:
        report["notes"].append("Không có IP exit; dừng trước khi chạy test geo.")
    if EXPECTED_COUNTRY and report["country"] and report["country"] != EXPECTED_COUNTRY:
        report["notes"].append(
            f"Quốc gia trên dịch vụ geo là {report['country']}, "
            f"khác EXPECTED_COUNTRY={EXPECTED_COUNTRY}."
        )
    if EXPECTED_COUNTRY and not report["country"]:
        report["notes"].append("Không lấy được mã quốc gia để đối chiếu.")

    hard_fail_classes = {"proxy_auth", "proxy_connect", "timeout", "tls", "connect"}
    for step in report["steps"]:
        cls = step.get("classification") or ""
        if cls in hard_fail_classes or cls.startswith("gateway:"):
            report["notes"].append(f"Bước {step['url']} phân loại là {cls}.")

    report["passed"] = bool(report["exit_ip"]) and not any(
        "khác EXPECTED_COUNTRY" in n
        or n.startswith("Thiếu ")
        or n.startswith("Không có IP exit")
        or n.startswith("Không gọi được")
        or n.startswith("Không lấy được mã quốc gia")
        or "vượt ngưỡng" in n
        or "phân loại là" in n
        for n in report["notes"]
    )

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
