"""Kiem tra ro ri DNS/WebRTC/IPv6 khi chay Playwright qua proxy.

Chi dung cho viec kiem thu ban duoc phep. Dat bien moi truong truoc khi chay, vi du:
  export PROXY_URL="http://user:pass@host:port"
Khong hard-code hostname hay thong tin dang nhap that.
"""
import ipaddress
import json
import os
import re
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

PROXY_URL = os.environ.get("PROXY_URL")
STUN_URL = os.environ.get("STUN_URL", "stun:stun.l.google.com:19302")
ICE_WAIT_MS = int(os.environ.get("ICE_WAIT_MS", "5000"))

IPV4_RE = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
# IPv6 trong ICE candidate thường đứng giữa hai khoảng trắng.
IPV6_RE = re.compile(r"\b([0-9a-fA-F:]{2,}:[0-9a-fA-F:]{2,})\b")


def playwright_proxy(proxy_url):
    """Chuyển http://user:pass@host:port thành dict mà Playwright yêu cầu."""
    parts = urlsplit(proxy_url)
    if not parts.hostname or not parts.port:
        raise ValueError("PROXY_URL cần có hostname và port")
    proxy = {"server": f"{parts.scheme}://{parts.hostname}:{parts.port}"}
    if parts.username:
        proxy["username"] = parts.username
        proxy["password"] = parts.password or ""
    return proxy


def parse_ip(text):
    text = (text or "").strip()
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        return None


def is_public_ip(ip):
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


def ips_from_candidate(candidate):
    found = []
    for match in list(IPV4_RE.finditer(candidate)) + list(IPV6_RE.finditer(candidate)):
        ip = parse_ip(match.group(1))
        if ip:
            found.append(ip)
    return found


def collect_webrtc_candidates(page):
    return page.evaluate(
        """
        async ({stunUrl, waitMs}) => {
          if (typeof RTCPeerConnection === "undefined") {
            return {disabled: true, candidates: []};
          }
          const pc = new RTCPeerConnection({
            iceServers: [{urls: stunUrl}],
          });
          const candidates = [];
          pc.createDataChannel("leak-check");
          const done = new Promise((resolve) => {
            const timer = setTimeout(() => resolve(candidates), waitMs);
            pc.onicecandidate = (event) => {
              if (!event.candidate) {
                clearTimeout(timer);
                resolve(candidates);
                return;
              }
              candidates.push(event.candidate.candidate);
            };
          });
          const offer = await pc.createOffer();
          await pc.setLocalDescription(offer);
          const list = await done;
          pc.close();
          return {disabled: false, candidates: list};
        }
        """,
        {"stunUrl": STUN_URL, "waitMs": ICE_WAIT_MS},
    )


def main():
    if not PROXY_URL:
        raise SystemExit("Thiếu biến môi trường PROXY_URL")

    report = {
        "exit_ip": None,
        "exit_country": None,
        "api64_ip": None,
        "webrtc_disabled": False,
        "webrtc_host_ips": [],
        "webrtc_public_ips": [],
        "webrtc_leak_ips": [],
        "ipv6_bypass": False,
        "notes": [],
    }

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(proxy=playwright_proxy(PROXY_URL))
        page = context.new_page()
        try:
            page.goto("https://api.ipify.org?format=json", timeout=30_000)
            exit_ip = parse_ip(json.loads(page.inner_text("body")).get("ip", ""))
            report["exit_ip"] = exit_ip

            page.goto("https://ipinfo.io/json", timeout=30_000)
            info = json.loads(page.inner_text("body"))
            if not report["exit_ip"]:
                report["exit_ip"] = parse_ip(info.get("ip", ""))
            report["exit_country"] = info.get("country")

            page.goto("https://api64.ipify.org?format=json", timeout=30_000)
            report["api64_ip"] = parse_ip(
                json.loads(page.inner_text("body")).get("ip", "")
            )

            rtc = collect_webrtc_candidates(page)
            report["webrtc_disabled"] = bool(rtc.get("disabled"))
            host_ips, public_ips = [], []
            for candidate in rtc.get("candidates") or []:
                for ip in ips_from_candidate(candidate):
                    if is_public_ip(ip):
                        public_ips.append(ip)
                    else:
                        host_ips.append(ip)
            report["webrtc_host_ips"] = sorted(set(host_ips))
            report["webrtc_public_ips"] = sorted(set(public_ips))
        except Exception as exc:
            report["notes"].append(repr(exc))
        finally:
            context.close()
            browser.close()

    exit_ip = report["exit_ip"]
    if not exit_ip:
        report["notes"].append(
            "Không lấy được IP exit; các bước so sánh phía sau chưa đáng tin."
        )
    else:
        report["webrtc_leak_ips"] = [
            ip for ip in report["webrtc_public_ips"] if ip != exit_ip
        ]
        api64 = report["api64_ip"]
        if api64 and api64 != exit_ip:
            try:
                report["ipv6_bypass"] = ipaddress.ip_address(api64).version == 6
            except ValueError:
                report["ipv6_bypass"] = False
            if not report["ipv6_bypass"]:
                report["notes"].append(
                    f"api64 trả về {api64}, khác IP exit; "
                    "kiểm tra lại xem phiên proxy có bị xoay giữa các bước không."
                )

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
