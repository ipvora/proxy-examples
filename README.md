# ipvora proxy examples

Runnable HTTP / HTTPS / SOCKS5 examples for residential proxies. Values are placeholders only (`user:pass@host:port`). Replace them before running. Do not commit real credentials.

Primary docs: [GitHub Pages](https://ipvora.github.io/) · [ipvora.com](https://www.ipvora.com) · [GitBook](https://ipvora.gitbook.io/ipvora-docs)

This repository is maintained by the ipvora docs team. License: MIT.

## Quick start

```bash
# Set a single proxy URL (placeholder form)
export PROXY_URL="http://user:pass@host:port"
# SOCKS5 example:
# export PROXY_URL="socks5h://user:pass@host:port"

python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python python/requests_http.py
python python/requests_socks5.py
python python/httpx_socks5h.py
python python/curl_cffi_example.py
python python/static_ip_check.py
python python/sticky_checkout.py
# Selenium needs a local Chrome/Chromium install:
# python python/selenium_http_proxy.py
# Playwright needs a Chromium install: playwright install chromium
# python python/playwright_http_proxy.py

bash curl/examples.sh
bash curl/http_vs_socks.sh
```

### Environment variable

| Variable   | Description |
|------------|-------------|
| `PROXY_URL` | Full proxy URL, e.g. `http://user:pass@host:port` or `socks5h://user:pass@host:port` |

Special characters in username/password must be URL-encoded.

## Layout

```
python/requests_http.py            # requests over HTTP proxy
python/requests_socks5.py          # requests over SOCKS5h (needs PySocks)
python/httpx_socks5h.py            # httpx over SOCKS5h (needs httpx[socks])
python/curl_cffi_example.py        # curl_cffi HTTP proxy
python/static_ip_check.py          # same egress IP across repeated requests
python/sticky_checkout.py          # one session across checkout-style steps
python/selenium_http_proxy.py      # Selenium + Chrome HTTP proxy
python/playwright_http_proxy.py    # Playwright + Chromium HTTP proxy
python/playwright_geo_qa.py        # per-region localization QA (PROXY_URL_VN / _JP / _US)
python/responsible_public_crawl.py # robots.txt + rate limit + PII filter (PROXY_URL)
python/playwright_leak_check.py    # DNS/WebRTC/IPv6 leak check (PROXY_URL)
python/proxy_healthcheck.py        # CI proxy health check (PROXY_URL, EXPECTED_COUNTRY)
python/traffic_meter.py            # Measure and cap proxy traffic (PROXY_URL, MAX_BYTES_*)
python/session_cookie_jar.py       # Keep cookies and verify exit IP in a sticky session (PROXY_URL)
python/exit_country_check.py       # Verify exit IP country before a geo market request (PROXY_URL, EXPECTED_COUNTRY)
python/parallel_workers.py         # Limit concurrent workers, one client per worker (PROXY_URL, MAX_CONCURRENCY)
python/proxy_env_report.py         # Report proxy env vars as urllib sees them, password redacted (no network)
python/proxy_list_normalize.py     # Parse mixed proxy list formats into proxy URLs, password redacted (no network; PROXY_LIST_FILE or PROXY_LIST)
python/proxy_retry_budget.py       # Classify proxy errors and retry with budget/backoff (password never logged)
python/proxy_timeout_budget.py     # Split connect/read timeouts + job deadline through a proxy (no password logging)
python/proxy_conditional_cache.py  # Conditional re-checks (ETag / If-None-Match, Last-Modified) with a local cache keyed by URL + exit country (no password logging)
python/proxy_redirect_trace.py     # Trace HTTP redirects hop-by-hop through a proxy with loop and host guards
python/proxy_split_routing.py      # Route selected domains through a proxy; send local and other hosts direct
python/proxy_connection_pool.py    # Compare pooled keep-alive vs fresh connections over a proxy (requests/httpx)
python/proxy_tls_connect_debug.py  # Diagnose HTTPS CONNECT, TLS, and CA errors through a proxy (password redacted)
python/proxy_range_resume_download.py # Stream large downloads with HTTP Range resume and optional SHA-256 check
curl/examples.sh                   # curl HTTP and SOCKS5 checks
curl/http_vs_socks.sh              # same URL over HTTP, socks5, and socks5h
curl/curl_check_validators.sh      # Show ETag / Last-Modified / Vary / Cache-Control of a public page through a proxy
curl/curl_conditional_etag.sh      # Re-request with saved ETag via --etag-save / --etag-compare
curl/curl_trace_redirects.sh       # Trace HTTP redirects through a proxy without printing credentials
curl/curl_noproxy_examples.sh      # Show NO_PROXY and --noproxy rules for curl
curl/curl_keepalive_examples.sh    # Compare keep-alive reuse vs a fresh proxy tunnel
curl/curl_tls_connect_debug.sh     # Show HTTP CONNECT and TLS handshake details with Proxy-Authorization redacted
curl/curl_range_resume_examples.sh # Inspect range headers and resume a download with curl -C -
```

## Notes

- Chrome does not support SOCKS5 username/password authentication well. Prefer an HTTP proxy with Selenium, or a local relay that adds auth.
- Chromium (Playwright) does not support SOCKS5 username/password authentication. Use an HTTP proxy, or a local relay.
- `socks5://` resolves DNS on the client. `socks5h://` sends the hostname to the proxy. Prefer `socks5h` when the site uses GeoDNS.
- Residential connections can be slower than datacenter; use explicit timeouts and retries.
- For sticky sessions, country targeting, and product details, see the docs links above.

## Related guides (Vietnamese)

- [Dùng residential proxy trong Python: rotating hay sticky session? (ví dụ với requests, httpx và Playwright)](https://viblo.asia/p/dung-residential-proxy-trong-python-rotating-hay-sticky-session-vi-du-voi-requests-httpx-va-playwright-7Z4DEWAoJnX)
- [Proxy dân cư tĩnh (ISP): khi nào nên thuê IP cố định thay vì xoay?](https://dev.to/ipvora/proxy-dan-cu-tinh-isp-khi-nao-nen-thue-ip-co-dinh-thay-vi-xoay-1jp6)
- [SOCKS5 hay HTTP/HTTPS proxy: chọn giao thức nào cho scraper, bot kiểm thử và công cụ dòng lệnh?](https://haiwaihuiguo.substack.com/p/socks5-hay-httphttps-proxy-chon-giao)
- [Kiểm thử bản địa hoá và xác minh quảng cáo theo khu vực bằng Playwright + proxy dân cư](https://ipvora.substack.com/p/kiem-thu-ban-ia-hoa-va-xac-minh-quang) — code: `python/playwright_geo_qa.py`
- [Thu thập dữ liệu công khai có trách nhiệm: từ Nghị định 13/2023 đến Luật Bảo vệ dữ liệu cá nhân 2025](https://viblo.asia/p/thu-thap-du-lieu-cong-khai-co-trach-nhiem-tu-nghi-dinh-132023-den-luat-bao-ve-du-lieu-ca-nhan-2025-OXLA01GrJGr) — code: `python/responsible_public_crawl.py`
- [Kiểm tra rò rỉ DNS, WebRTC và IPv6 khi chạy Playwright qua proxy dân cư](https://viblo.asia/p/kiem-tra-ro-ri-dns-webrtc-va-ipv6-khi-chay-playwright-qua-proxy-dan-cu-gdJzvAqkJz5) — code: `python/playwright_leak_check.py`
- [Kiểm tra sức khỏe proxy dân cư trước khi đưa vào CI: IP exit, quốc gia, mã lỗi 407/429/502 và timeout](https://ipvora.mataroa.blog/blog/kiem-tra-suc-khoe-proxy-dan-cu-truoc-khi-ua-vao-ci-ip-exit-quoc-gia-ma-loi-407429502-va-timeout/) — code: `python/proxy_healthcheck.py`
- [Đo và kiểm soát dung lượng khi dùng proxy dân cư tính phí theo GB](https://viblo.asia/p/do-va-kiem-soat-dung-luong-khi-dung-proxy-dan-cu-tinh-phi-theo-gb-18J2ew5E4YK) — code: `python/traffic_meter.py`
- [Giữ cookie và phiên làm việc khi IP xoay: cookie jar, sticky session 1–120 phút, và khi nào cần IP tĩnh](https://dev.to/ipvora/giu-cookie-va-phien-lam-viec-khi-ip-xoay-cookie-jar-sticky-session-1-120-phut-va-khi-nao-can-ip-58lp) — code: `python/session_cookie_jar.py`
- [Chọn quốc gia IP thoát khi nghiên cứu thị trường: Việt Nam, Mỹ, Nhật Bản và châu Âu](https://viblo.asia/p/chon-quoc-gia-ip-thoat-khi-nghien-cuu-thi-truong-viet-nam-my-nhat-ban-va-chau-au-K9Vy8rNXLQR) — code: `python/exit_country_check.py`
- [Kiểm soát số kết nối song song khi dùng proxy dân cư: semaphore, một sticky session cho mỗi worker](https://dev.to/ipvora/kiem-soat-so-ket-noi-song-song-khi-dung-proxy-dan-cu-semaphore-mot-sticky-session-cho-moi-worker-2i98) — code: `python/parallel_workers.py`
- [Cấu hình proxy bằng biến môi trường: vì sao `http_proxy` viết thường và `HTTP_PROXY` viết hoa không giống nhau giữa curl và Python](https://ipvora.substack.com/p/cau-hinh-proxy-bang-bien-moi-truong) — code: `python/proxy_env_report.py`
- [Đọc và chuẩn hóa danh sách proxy an toàn: từ `ip:port:user:pass` sang URL proxy, không làm lộ mật khẩu](https://dev.to/ipvora/doc-va-chuan-hoa-danh-sach-proxy-an-toan-tu-ipportuserpass-sang-url-proxy-khong-lam-lo-mat-be1) — code: `python/proxy_list_normalize.py`
- [Phân loại lỗi và retry có ngân sách khi đi qua proxy dân cư (httpx)](https://ipvora.substack.com/p/phan-loai-loi-va-retry-co-ngan-sach) — code: `python/proxy_retry_budget.py`
- [Tách timeout kết nối và timeout đọc khi đi qua proxy dân cư: connect, read, và deadline tổng](https://ipvora.hashnode.dev/t-ch-timeout-k-t-n-i-v-timeout-c-khi-i-qua-proxy-d-n-c-connect-read-v-deadline-t-ng) — code: `python/proxy_timeout_budget.py`
- [Yêu cầu HTTP có điều kiện qua proxy dân cư: ETag, If-Modified-Since, 304 và cache cục bộ theo quốc gia IP thoát](https://ipvora.hashnode.dev/y-u-c-u-http-c-i-u-ki-n-qua-proxy-d-n-c-etag-if-modified-since-304-v-cache-c-c-b-theo-qu-c-gia-ip-tho-t) — code: `python/proxy_conditional_cache.py`, `curl/curl_check_validators.sh`, `curl/curl_conditional_etag.sh`
- [Xử lý chuyển hướng HTTP (301/302/307/308) và geo-redirect qua proxy dân cư: theo dõi từng bước và chặn vòng lặp](https://ipvora.mataroa.blog/blog/xu-ly-chuyen-huong-http-301302307308-va-geo-redirect-qua-proxy-dan-cu-theo-doi-tung-buoc-va-chan-vong-lap/) — code: `python/proxy_redirect_trace.py`, `curl/curl_trace_redirects.sh`
- [Định tuyến chọn lọc (split-routing) và quy tắc NO_PROXY khi dùng proxy dân cư trong curl và Python](https://ipvora.substack.com/p/inh-tuyen-chon-loc-split-routing) — code: `python/proxy_split_routing.py`, `curl/curl_noproxy_examples.sh`
- [Quản lý connection pool và HTTP keep-alive khi dùng proxy dân cư trong Python (requests và httpx)](https://ipvora.substack.com/p/quan-ly-connection-pool-va-http-keep) — code: `python/proxy_connection_pool.py`, `curl/curl_keepalive_examples.sh`
- [Gỡ lỗi đường hầm HTTPS (HTTP CONNECT), lỗi TLS/SSL và chứng chỉ CA khi đi qua proxy dân cư trong Python và curl](https://ipvora.substack.com/p/go-loi-uong-ham-https-http-connect) — code: `python/proxy_tls_connect_debug.py`, `curl/curl_tls_connect_debug.sh`
- [Tải tệp lớn, HTTP Range (206) và nối tiếp tải dở (resume) qua proxy dân cư trong Python và curl](https://ipvora.substack.com/p/tai-tep-lon-http-range-206-va-noi) — code: `python/proxy_range_resume_download.py`, `curl/curl_range_resume_examples.sh`

---

**Tiếng Việt (ngắn):** Repo ví dụ proxy HTTP/HTTPS/SOCKS5 cho ipvora. Chỉ dùng placeholder; đặt `PROXY_URL` rồi chạy script. Tài liệu: https://ipvora.github.io/ · https://www.ipvora.com · https://ipvora.gitbook.io/ipvora-docs. Do đội ngũ tài liệu ipvora duy trì. MIT.
