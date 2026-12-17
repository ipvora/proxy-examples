#!/usr/bin/env python3
"""Kiểm tra lại trang công khai qua proxy dân cư bằng request có điều kiện (httpx).

Đọc:
  PROXY_URL              # ví dụ http://USER:PASS@proxy.example.com:8000 (không in ra)
  EXIT_COUNTRY           # nhãn quốc gia IP thoát do bạn đặt, ví dụ VN, US, JP
  VARY_PROFILE           # tùy chọn: ngôn ngữ/biến thể bạn gửi, mặc định vi-VN
  CACHE_DIR              # thư mục cache, mặc định ./page_cache
  MAX_CACHE_AGE_DAYS     # bản cache cũ hơn mức này sẽ tải lại toàn bộ, mặc định 7

Khong in mat khau hay proxy URL. Hostname vi du: proxy.example.com, example.com
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

import httpx

USER_AGENT = "public-page-recheck/1.0 (+mailto:you@example.com)"


def cache_key(method: str, url: str, country: str, profile: str) -> str:
    raw = "\n".join([method, url, country.upper(), profile])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class PageCache:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def paths(self, key: str) -> tuple[Path, Path]:
        return self.root / f"{key}.json", self.root / f"{key}.body"

    def load(self, key: str) -> tuple[dict, bytes] | None:
        meta_path, body_path = self.paths(key)
        if not (meta_path.exists() and body_path.exists()):
            return None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            return meta, body_path.read_bytes()
        except (json.JSONDecodeError, OSError):
            return None  # cache hong: coi nhu chua co

    def save(self, key: str, meta: dict, body: bytes) -> None:
        meta_path, body_path = self.paths(key)
        tmp_body = body_path.with_suffix(".body.tmp")
        tmp_meta = meta_path.with_suffix(".json.tmp")
        tmp_body.write_bytes(body)
        tmp_meta.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        tmp_body.replace(body_path)  # ghi tmp roi thay the de tranh file dang do
        tmp_meta.replace(meta_path)


def conditional_headers(meta: dict | None) -> dict[str, str]:
    if not meta or meta.get("vary", "").strip() == "*":
        return {}
    etag = meta.get("etag")
    # If-None-Match dung so sanh yeu, nen ETag yeu (W/...) van gui lai duoc
    if etag:
        return {"If-None-Match": etag}
    if meta.get("last_modified"):
        return {"If-Modified-Since": meta["last_modified"]}
    return {}


def meta_from_response(response: httpx.Response, url: str, country: str, profile: str) -> dict:
    return {
        "url": url,
        "exit_country": country.upper(),
        "profile": profile,
        "etag": response.headers.get("etag"),
        "last_modified": response.headers.get("last-modified"),
        "content_type": response.headers.get("content-type", ""),
        "content_language": response.headers.get("content-language", ""),
        "vary": response.headers.get("vary", ""),
        "stored_at": time.time(),
    }


def recheck(client: httpx.Client, cache: PageCache, url: str,
            country: str, profile: str, max_age_days: float) -> dict:
    key = cache_key("GET", url, country, profile)
    cached = cache.load(key)
    had_cache = cached is not None
    if cached:
        age_days = (time.time() - float(cached[0].get("stored_at", 0))) / 86400
        if age_days > max_age_days:
            cached = None  # qua cu: tai lai day du de lam moi ban cache

    headers = {"User-Agent": USER_AGENT, "Accept-Language": profile}
    cond = conditional_headers(cached[0] if cached else None)
    response = client.get(url, headers={**headers, **cond})
    downloaded = response.num_bytes_downloaded

    if response.status_code == 304 and cached and cond:
        meta, body = cached
        meta["checked_at"] = time.time()
        cache.save(key, meta, body)
        return {"url": url, "result": "not_modified", "bytes": downloaded}

    if response.status_code == 200:
        body = response.content
        previous = cached[1] if cached else None
        result = "first_fetch" if not had_cache else (
            "refreshed" if previous is None else (
            "unchanged_body" if previous == body else "changed"))
        meta = meta_from_response(response, url, country, profile)
        if "no-store" in response.headers.get("cache-control", "").lower():
            result += "_no_store"  # trang yeu cau khong luu: khong ghi cache
            for path in cache.paths(key):
                path.unlink(missing_ok=True)
        else:
            cache.save(key, meta, body)
        return {"url": url, "result": result, "bytes": downloaded}

    if response.status_code == 304:
        # 304 nhung khong co ban cache tuong ung: lay lai ban day du
        response = client.get(url, headers=headers)
        downloaded += response.num_bytes_downloaded
        if response.status_code == 200:
            if "no-store" not in response.headers.get("cache-control", "").lower():
                cache.save(key, meta_from_response(response, url, country, profile),
                           response.content)
            return {"url": url, "result": "refetched_after_304", "bytes": downloaded}

    # Khong ghi de cache khi gap loi, 403, 404, 429...
    return {"url": url, "result": f"http_{response.status_code}", "bytes": downloaded}


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: proxy_conditional_cache.py URL [URL...]", file=sys.stderr)
        return 2
    if "PROXY_URL" not in os.environ:
        print("thieu PROXY_URL", file=sys.stderr)
        return 2
    country = os.environ.get("EXIT_COUNTRY", "VN")
    profile = os.environ.get("VARY_PROFILE", "vi-VN")
    cache = PageCache(Path(os.environ.get("CACHE_DIR", "page_cache")))
    max_age = float(os.environ.get("MAX_CACHE_AGE_DAYS", "7"))

    exit_code = 0
    timeout = httpx.Timeout(connect=10.0, read=30.0, write=30.0, pool=10.0)
    with httpx.Client(proxy=os.environ["PROXY_URL"], timeout=timeout,
                      follow_redirects=True) as client:
        for url in sys.argv[1:]:
            try:
                print(recheck(client, cache, url, country, profile, max_age))
            except httpx.HTTPError as exc:
                # Chi in ten loai loi, khong in thong bao co the chua URL proxy
                print({"url": url, "result": type(exc).__name__})
                exit_code = 1
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
