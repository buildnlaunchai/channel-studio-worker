"""Download a file from the Hub's storage (r2.dev) or another public link, the way Cloudflare accepts.

Cloudflare in front of r2.dev answers Python's default User-Agent ("Python-urllib/3.x") with 403 Forbidden, so every
download sends a browser-like User-Agent, tries again on a passing error (403, 429, 5xx, a dropped connection) and,
last, falls back to curl. 5 Dec 2026: a Render failed because the computer's finished chunks could not be fetched
(HTTP 403 twice); set_maker.py had already met the same 403 on 3 Dec.

    from fetch_url import open_url, download_to
    with open_url(url) as r: data = r.read()
    download_to(url, "out/chunk.mp4")
"""
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request

UA = "Mozilla/5.0 (compatible; SnowyStudio-worker/1.0)"
RETRY_CODES = {403, 408, 425, 429, 500, 502, 503, 504}


def request(url, method="GET", headers=None):
    h = {"User-Agent": UA, "Accept": "*/*"}
    h.update(headers or {})
    return urllib.request.Request(url, method=method, headers=h)


def open_url(url, timeout=120, method="GET", headers=None):
    """urllib.request.urlopen with the User-Agent Cloudflare accepts."""
    return urllib.request.urlopen(request(url, method, headers), timeout=timeout)


def _passing(e):
    if isinstance(e, urllib.error.HTTPError):
        return e.code in RETRY_CODES
    return isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError, OSError))


def _curl(url, path, timeout):
    curl = shutil.which("curl")
    if not curl:
        return False
    r = subprocess.run([curl, "-sSfL", "--retry", "2", "--max-time", str(int(timeout)), "-A", UA, "-o", path, url],
                       capture_output=True, text=True)
    return r.returncode == 0 and os.path.exists(path) and os.path.getsize(path) > 0


def download_to(url, path, timeout=600, tries=3, sleep_fn=time.sleep, opener=None, curl_fn=None):
    """url -> path (written as path.part, then renamed). Raises the last error when every way failed."""
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    part = path + ".part"
    opener = opener or (lambda u, t: open_url(u, timeout=t))
    last = None
    for i in range(tries):
        try:
            with opener(url, timeout) as r, open(part, "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
            if os.path.getsize(part) > 0:
                os.replace(part, path)
                return path
            last = RuntimeError(f"{url}: the file came back empty")
        except Exception as e:  # noqa: BLE001 - tried again below, then curl
            last = e
            if not _passing(e):
                break
        if i < tries - 1:
            sleep_fn(2 * (i + 1))
    if (curl_fn or _curl)(url, part, timeout):
        os.replace(part, path)
        return path
    if os.path.exists(part):
        os.remove(part)
    raise last if last else RuntimeError(f"{url}: could not be downloaded")
