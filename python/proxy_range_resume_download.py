#!/usr/bin/env python3
"""Stream large file downloads through a residential proxy with HTTP Range resume,
If-Range validation, and optional SHA-256 verification.

Required environment variables (placeholders only — never commit real credentials):
  PROXY_URL       e.g. http://user:pass@proxy-host:port or socks5h://user:pass@proxy-host:port
  DOWNLOAD_URL    e.g. https://example.com/public-file.bin

Optional environment variables:
  OUTPUT_FILE     Destination file path (default: downloaded_file.bin)
  EXPECTED_SHA256 Expected lowercase/uppercase hex SHA-256 checksum
"""

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Optional, Tuple

import requests
from requests.exceptions import ChunkedEncodingError, ConnectionError, ReadTimeout

CONTENT_RANGE_RE = re.compile(r"^bytes\s+(\d+)-(\d+)/(\d+|\*)$")
CONTENT_RANGE_UNSAT_RE = re.compile(r"^bytes\s+\*/(\d+)$")


def parse_content_range(header_value: str) -> Optional[Tuple[int, int, Optional[int]]]:
    match = CONTENT_RANGE_RE.match(header_value.strip())
    if not match:
        return None
    start = int(match.group(1))
    end = int(match.group(2))
    total = None if match.group(3) == "*" else int(match.group(3))
    return start, end, total


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            block = fh.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def load_meta(meta_path: Path) -> dict:
    if not meta_path.exists():
        return {}
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_meta(meta_path: Path, data: dict) -> None:
    tmp = meta_path.with_suffix(meta_path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, meta_path)


def download_with_resume(
    url: str,
    dest_path: Path,
    proxy_url: str,
    expected_sha256: Optional[str] = None,
    max_attempts: int = 5,
    chunk_size: int = 65536,
    connect_timeout: float = 10.0,
    read_timeout: float = 30.0,
) -> Path:
    part_path = dest_path.with_name(dest_path.name + ".part")
    meta_path = dest_path.with_name(dest_path.name + ".meta.json")
    proxies = {"http": proxy_url, "https": proxy_url}

    session = requests.Session()
    session.trust_env = False

    meta = load_meta(meta_path)

    for attempt in range(1, max_attempts + 1):
        local_size = part_path.stat().st_size if part_path.exists() else 0
        headers = {"Accept-Encoding": "identity"}

        if local_size > 0:
            headers["Range"] = f"bytes={local_size}-"
            validator = meta.get("etag") or meta.get("last_modified")
            if validator:
                headers["If-Range"] = validator

        try:
            with session.get(
                url,
                headers=headers,
                proxies=proxies,
                stream=True,
                timeout=(connect_timeout, read_timeout),
            ) as resp:
                if resp.status_code == 407:
                    raise RuntimeError("HTTP 407: check credentials in PROXY_URL.")

                if resp.status_code == 416:
                    cr = resp.headers.get("Content-Range", "")
                    m = CONTENT_RANGE_UNSAT_RE.match(cr.strip())
                    if m and local_size == int(m.group(1)):
                        break
                    part_path.unlink(missing_ok=True)
                    meta_path.unlink(missing_ok=True)
                    meta = {}
                    continue

                if resp.status_code in (429, 502, 503, 504):
                    raise ConnectionError(f"Transient upstream/proxy status: HTTP {resp.status_code}")

                resp.raise_for_status()

                etag = resp.headers.get("ETag")
                last_mod = resp.headers.get("Last-Modified")

                if resp.status_code == 206:
                    parsed = parse_content_range(resp.headers.get("Content-Range", ""))
                    if not parsed or parsed[0] != local_size:
                        raise RuntimeError(
                            f"Content-Range mismatch for local offset {local_size}: "
                            f"{resp.headers.get('Content-Range')}"
                        )
                    total_bytes = parsed[2]
                    mode = "ab"
                elif resp.status_code == 200:
                    cl = resp.headers.get("Content-Length")
                    total_bytes = int(cl) if cl and cl.isdigit() else None
                    mode = "wb"
                    local_size = 0
                else:
                    raise RuntimeError(f"Unexpected HTTP status: {resp.status_code}")

                meta = {
                    "url": url,
                    "etag": etag,
                    "last_modified": last_mod,
                    "total_bytes": total_bytes,
                }
                save_meta(meta_path, meta)

                written = local_size
                with part_path.open(mode) as fh:
                    for chunk in resp.iter_content(chunk_size=chunk_size):
                        if not chunk:
                            continue
                        fh.write(chunk)
                        written += len(chunk)

                if total_bytes is not None and written < total_bytes:
                    raise ChunkedEncodingError(
                        f"Stream ended early: received {written}/{total_bytes} bytes"
                    )
                break

        except (ChunkedEncodingError, ConnectionError, ReadTimeout) as exc:
            if attempt == max_attempts:
                raise RuntimeError(f"Failed after {max_attempts} attempts: {exc}") from exc
            sleep_s = min(2 ** attempt, 15)
            print(f"[attempt {attempt}/{max_attempts}] Interrupted ({exc}), retrying in {sleep_s}s...")
            time.sleep(sleep_s)

    if expected_sha256:
        actual = sha256_file(part_path)
        if actual.lower() != expected_sha256.lower():
            part_path.unlink(missing_ok=True)
            meta_path.unlink(missing_ok=True)
            raise ValueError(f"SHA-256 mismatch: expected {expected_sha256}, got {actual}")

    os.replace(part_path, dest_path)
    meta_path.unlink(missing_ok=True)
    return dest_path


if __name__ == "__main__":
    proxy = os.environ["PROXY_URL"]
    target = os.environ["DOWNLOAD_URL"]
    output = Path(os.environ.get("OUTPUT_FILE", "downloaded_file.bin"))
    checksum = os.environ.get("EXPECTED_SHA256")
    saved = download_with_resume(target, output, proxy, expected_sha256=checksum)
    print(f"Completed: {saved} ({saved.stat().st_size} bytes)")
