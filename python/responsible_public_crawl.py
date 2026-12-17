"""Thu thập dữ liệu công khai có kiểm soát: robots.txt, rate limit, lọc PII.

Chỉ dùng cho trang và dữ liệu bạn được phép thu thập.
Đặt biến môi trường trước khi chạy, ví dụ:
  export PROXY_URL="http://user:pass@host:port"
  export TARGET_URL="https://example.com/products"
  export PURPOSE="theo doi gia niem yet cong khai, giu 90 ngay"
"""
from __future__ import annotations

import csv
import os
import re
import time
import urllib.robotparser
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests

TARGET_URL = os.environ.get("TARGET_URL", "https://example.com/products")
PURPOSE = os.environ.get(
    "PURPOSE",
    "theo doi gia niem yet cong khai, giu 90 ngay",
)
PROXY_URL = os.environ.get("PROXY_URL")  # để trống thì đi trực tiếp
USER_AGENT = os.environ.get(
    "CRAWL_USER_AGENT",
    "PublicPriceResearchBot/1.0 (contact: research@example.com)",
)
MIN_INTERVAL_SEC = float(os.environ.get("MIN_INTERVAL_SEC", "3"))
OUTPUT_CSV = os.environ.get("OUTPUT_CSV", "public_prices.csv")

# Mẫu nhận diện thô, không đủ để khẳng định "đã tuân thủ".
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
# Số điện thoại Việt Nam ở dạng phổ biến: +84 hoặc 0, rồi 9–10 chữ số.
VN_PHONE_RE = re.compile(
    r"(?:\+?84|0)(?:\s|\.|-)?(?:3|5|7|8|9)\d(?:[\s.\-]?\d){7,8}"
)
# Căn cước 12 chữ số đi riêng, tránh nuốt nhầm giá tiền.
CCCD_RE = re.compile(r"(?<!\d)\d{12}(?!\d)")

PRICE_RE = re.compile(
    r"(?:(?:\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,]\d{0,2})?)\s?(?:₫|đ|VND|vnđ)",
    re.I,
)


def proxy_dict(proxy_url: str | None) -> dict[str, str] | None:
    if not proxy_url:
        return None
    return {"http": proxy_url, "https": proxy_url}


def allowed_by_robots(url: str, user_agent: str) -> bool:
    parts = urlsplit(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    parser = urllib.robotparser.RobotFileParser()
    parser.set_url(robots_url)
    try:
        parser.read()
    except Exception:
        # Không đọc được robots.txt thì dừng lại để người vận hành quyết định,
        # đừng mặc định "cứ crawl".
        print(f"Khong doc duoc robots.txt tai {robots_url}")
        return False
    return parser.can_fetch(user_agent, url)


class RateLimiter:
    def __init__(self, min_interval: float) -> None:
        self.min_interval = min_interval
        self._last = 0.0

    def wait(self) -> None:
        now = time.monotonic()
        delay = self.min_interval - (now - self._last)
        if delay > 0:
            time.sleep(delay)
        self._last = time.monotonic()


def redact_personal_data(text: str) -> str:
    """Che các mẫu thường gặp trước khi ghi ra đĩa."""
    text = EMAIL_RE.sub("[redacted-email]", text)
    text = VN_PHONE_RE.sub("[redacted-phone]", text)
    text = CCCD_RE.sub("[redacted-id]", text)
    return text


def extract_public_prices(html: str) -> list[str]:
    return PRICE_RE.findall(html)


def fetch(url: str, session: requests.Session, limiter: RateLimiter) -> requests.Response:
    limiter.wait()
    response = session.get(url, timeout=30)
    if response.status_code == 429:
        retry_after = response.headers.get("Retry-After", "30")
        try:
            wait_s = min(float(retry_after), 120)
        except ValueError:
            wait_s = 30
        time.sleep(wait_s)
        limiter.wait()
        response = session.get(url, timeout=30)
    response.raise_for_status()
    return response


def main() -> None:
    if not allowed_by_robots(TARGET_URL, USER_AGENT):
        raise SystemExit(f"robots.txt khong cho phep: {TARGET_URL}")

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html"})
    proxies = proxy_dict(PROXY_URL)
    if proxies:
        session.proxies.update(proxies)

    limiter = RateLimiter(MIN_INTERVAL_SEC)
    response = fetch(TARGET_URL, session, limiter)
    html = redact_personal_data(response.text)
    prices = extract_public_prices(html)

    new_file = not os.path.exists(OUTPUT_CSV)
    with open(OUTPUT_CSV, "a", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        if new_file:
            writer.writerow(["collected_at_utc", "source_url", "purpose", "price_text"])
        collected_at = datetime.now(timezone.utc).isoformat()
        for price in prices:
            writer.writerow([collected_at, TARGET_URL, PURPOSE, price])

    print(f"Da luu {len(prices)} gia tu {TARGET_URL}")


if __name__ == "__main__":
    main()
