# ---------------------------------------------------------
# Copyright (C) 2026 krvstek
# 
# DO NOT REMOVE OR ALTER THIS COPYRIGHT HEADER.
# This file is part of uni-apks.
# Canonical source: https://github.com/krvstek/uni-apks
#
# Licensed under the GNU GPLv3. You may modify this file,
# but you MUST keep this original copyright notice intact
# and prominently state any changes made.
# See the AUTHORS file in the root directory for details.
# ---------------------------------------------------------

import os
import random
import re
import threading
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlparse

from curl_cffi import requests
from curl_cffi.requests import Response
from curl_cffi.requests import exceptions as req_exc

from src.core.logger import epr, pr, wpr

_RETRY_DELAYS = (2, 4)
_PARALLEL_MIN_BYTES = 10_000_000
_MAX_ATTEMPTS = len(_RETRY_DELAYS) + 1
_SOLVER_URL = os.getenv("CF_SOLVER_URL", "http://localhost:8000")


class NetworkError(Exception):
    pass

class ResourceNotFoundError(NetworkError):
    """Raised when a remote resource returns HTTP 404."""

def _get_lock[KT](locks: dict[KT, threading.Lock], mu: threading.Lock, key: KT) -> threading.Lock:
    with mu:
        return locks.setdefault(key, threading.Lock())

def _chunks(response: Response) -> Iterable[bytes]:
    # curl_cffi leaves the chunk_size parameter untyped.
    stream: Any = response
    return cast(Iterable[bytes], stream.iter_content())

def _retry_sleep(attempt: int) -> None:
    if attempt <= len(_RETRY_DELAYS):
        time.sleep(_RETRY_DELAYS[attempt - 1] + random.uniform(0, 1))

def _is_challenge(resp: Response) -> bool:
    if resp.status_code == 403:
        return True

    if resp.status_code == 503:
        body = (resp.text or "").lower()
        return "just a moment" in body or "turnstile" in body or "cf-mitigated" in resp.headers
    return False

def _handle_status(resp: Response, url: str, attempt: int) -> bool:
    if resp.status_code == 404:
        raise ResourceNotFoundError(f"Not found (404): {url}")

    if resp.status_code == 403 or resp.status_code >= 500:
        epr(f"HTTP {resp.status_code} for {url}, attempt {attempt}/{_MAX_ATTEMPTS}")
        return True

    if resp.status_code >= 400:
        resp.raise_for_status()
    return False

class NetworkManager:
    def __init__(self, download_parts: int = 4, *, use_solver: bool = True) -> None:
        self._use_solver = use_solver
        self.download_parts = download_parts
        self.session = requests.Session(impersonate="chrome150")
        token = os.getenv("PAT_TOKEN") or os.getenv("GITHUB_TOKEN")
        self._gh_headers: dict[str, str] = {"Authorization": f"token {token}"} if token else {}
        self._domain_locks: dict[str, threading.Lock] = {}
        self._domain_mu = threading.Lock()
        self._dest_locks: dict[Path, threading.Lock] = {}
        self._dest_mu = threading.Lock()
        self._solver_mu = threading.Lock()

    def _reset_session(self) -> None:
        self.session.close()
        self.session = requests.Session(impersonate="chrome150")

    @property
    def gh_headers(self) -> dict[str, str]:
        return self._gh_headers

    def _solve_challenge(self, url: str) -> bool:
        with self._solver_mu:
            try:
                resp = requests.get(f"{_SOLVER_URL}/cookies", params={"url": url}, timeout=30)
                if resp.status_code == 500:
                    category = "Unknown solver error"
                    try:
                        payload = cast(dict[str, object], resp.json())
                    except ValueError:
                        category = "Invalid JSON response"
                    else:
                        detail = payload.get("detail") if isinstance(payload, dict) else None
                        if detail == "Failed to bypass Cloudflare protection":
                            category = "Challenge unresolved"
                        elif detail == "Internal server error":
                            category = "Internal server error"
                    epr(f"Challenge solver returned HTTP 500 ({category}) for {urlparse(url).hostname}")
                    return False
                if resp.status_code != 200:
                    epr(f"Challenge solver returned HTTP {resp.status_code} for {url}")
                    return False

                data = cast(dict[str, Any], resp.json())
                cookies = data.get("cookies", {})
                user_agent = data.get("user_agent")
                usable_cookies: dict[str, str] = {}
                if isinstance(cookies, dict):
                    for k, v in cast(dict[str, str], cookies).items():
                        if k and isinstance(v, str) and v:
                            usable_cookies[k] = v
                elif isinstance(cookies, list):
                    for item in cast(list[object], cookies):
                        if not isinstance(item, dict):
                            continue
                        cookie = cast(dict[str, object], item)
                        name, value = cookie.get("name"), cookie.get("value")
                        if isinstance(name, str) and name and isinstance(value, str) and value:
                            usable_cookies[name] = value

                if not usable_cookies:
                    epr(f"Challenge solver returned no usable cookies for {url}")
                    return False
                for name, value in usable_cookies.items():
                    self.session.cookies.set(name, value)
                if isinstance(user_agent, str) and user_agent:
                    self.session.headers["User-Agent"] = user_agent
                return True
            except Exception as exc:
                epr(f"Challenge solver error for {url}: {exc}")
                return False

    def _retry_challenge(self, url: str, attempt: int) -> None:
        if not self._use_solver:
            raise NetworkError(f"JS challenge detected for {url}")
        if attempt == _MAX_ATTEMPTS:
            epr(f"JS challenge persists for {url} after {attempt} attempts")
            return

        epr(f"JS challenge detected for {url} ({attempt}/{_MAX_ATTEMPTS})")
        if self._solve_challenge(url):
            wpr(f"Challenge solver returned cookies for {url}. Retrying request.")
        _retry_sleep(attempt)

    def get(self, url: str, headers: dict[str, str] | None = None) -> str:
        netloc = urlparse(url).netloc
        last_exc: Exception | None = None
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            try:
                with _get_lock(self._domain_locks, self._domain_mu, netloc):
                    time.sleep(0.5)
                    resp = self.session.get(url, timeout=(5, 30), allow_redirects=True, headers=headers, verify=True)

                if _is_challenge(resp):
                    self._retry_challenge(url, attempt)
                    continue

                if _handle_status(resp, url, attempt):
                    _retry_sleep(attempt)
                    continue

                return resp.text
            except req_exc.RequestException as exc:
                last_exc = exc
                epr(f"Request error for {url}, attempt {attempt}/{_MAX_ATTEMPTS}: {exc}")
                _retry_sleep(attempt)
        raise NetworkError(f"Request failed after {_MAX_ATTEMPTS} attempts: {url}") from last_exc

    def _download_parts(self, url: str, tmp: Path, headers: dict[str, str], parts: int, total: int) -> None:
        size = (total + parts - 1) // parts

        def fetch(start: int) -> None:
            end = min(start + size, total) - 1
            request_headers = headers | {"Range": f"bytes={start}-{end}"}
            with closing(self.session.get(url, headers=request_headers, stream=True, timeout=(5, 300), allow_redirects=True, verify=True)) as resp:
                expected = f"bytes {start}-{end}/{total}"
                if resp.status_code != 206 or resp.headers.get("Content-Range") != expected or resp.headers.get("Content-Encoding", "identity") != "identity":
                    raise NetworkError("Server returned an unexpected byte range")
                with tmp.open("r+b") as output:
                    output.seek(start)
                    for chunk in _chunks(resp):
                        if output.tell() + len(chunk) > end + 1:
                            raise NetworkError("Oversized download range")
                        output.write(chunk)
                    if output.tell() != end + 1:
                        raise NetworkError("Incomplete download range")

        with tmp.open("wb") as output:
            output.truncate(total)
        name = tmp.name.removeprefix("tmp.")
        pr(f"{name} | Parallel download | {parts} parts | {total / 1_000_000:.2f} MB")
        with ThreadPoolExecutor(max_workers=parts) as pool:
            jobs = {pool.submit(fetch, start): i for i, start in enumerate(range(0, total, size), 1)}
            for done, job in enumerate(as_completed(jobs), 1):
                job.result()
                pr(f"{name} | Part {jobs[job]} received | {done}/{len(jobs)} complete")

    def download(self, url: str, dest: Path, headers: dict[str, str] | None = None, *, parts: int | None = None) -> None:
        parts = self.download_parts if parts is None else parts
        if dest.exists():
            return

        with _get_lock(self._dest_locks, self._dest_mu, dest):
            if dest.exists():
                return

            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(f"tmp.{dest.name}")
            tmp.unlink(missing_ok=True)
            netloc = urlparse(url).netloc
            last_exc: Exception | None = None
            # A failed range probe must not consume a normal download attempt.
            for attempt in range(0 if parts > 1 else 1, _MAX_ATTEMPTS + 1):
                resp: Response | None = None
                try:
                    request_headers = headers
                    if parts > 1:
                        request_headers = (headers or {}) | {"Range": "bytes=0-0", "Accept-Encoding": "identity"}
                    with _get_lock(self._domain_locks, self._domain_mu, netloc):
                        time.sleep(0.5)
                        resp = self.session.get(url, timeout=(5, 300), stream=True, allow_redirects=True, headers=request_headers, verify=True)

                    if parts > 1 and resp.status_code != 200:
                        match = re.fullmatch(r"bytes 0-0/([1-9]\d*)", resp.headers.get("Content-Range", ""))
                        etag = resp.headers.get("ETag")
                        # Reuse the resolved CDN URL without forwarding custom headers across hosts.
                        part_url = url if headers else resp.url
                        partial = resp.status_code == 206
                        resp.close()
                        resp = None
                        if partial and match and int(match[1]) >= _PARALLEL_MIN_BYTES:
                            part_headers = (headers or {}) | {"Accept-Encoding": "identity"}
                            if etag and not etag.startswith("W/"):
                                part_headers["If-Range"] = etag
                            self._download_parts(part_url, tmp, part_headers, parts, int(match[1]))
                            tmp.replace(dest)
                            pr(f"{dest.name} | Parallel download complete")
                            return
                        reason = f"below {_PARALLEL_MIN_BYTES / 1_000_000:g} MB" if partial and match else "range probe unsuccessful"
                        pr(f"{dest.name} | Using one stream ({reason})")
                        parts = 1
                        continue

                    if _is_challenge(resp):
                        self._retry_challenge(url, attempt)
                        continue

                    if _handle_status(resp, url, attempt):
                        _retry_sleep(attempt)
                        continue

                    if resp.status_code != 200:
                        raise NetworkError(f"Expected a complete download, got HTTP {resp.status_code}")
                    reason = " (server ignored byte range)" if parts > 1 else ""
                    pr(f"{dest.name} | Single-stream download{reason}")
                    with tmp.open("wb") as fh:
                        for chunk in _chunks(resp):
                            fh.write(chunk)
                    tmp.replace(dest)
                    pr(f"{dest.name} | Single-stream download complete")
                    return
                except (req_exc.RequestException, NetworkError) as exc:
                    if isinstance(exc, ResourceNotFoundError):
                        raise
                    tmp.unlink(missing_ok=True)
                    last_exc = exc
                    if parts > 1:
                        parts = 1
                        wpr(f"{dest.name} | Parallel download failed, retrying with a single stream")
                        continue
                    epr(f"Download error for {url}, attempt {attempt}/{_MAX_ATTEMPTS}: {exc}")
                    _retry_sleep(attempt)
                finally:
                    if resp is not None:
                        resp.close()
            raise NetworkError(f"Download failed after {_MAX_ATTEMPTS} attempts: {url}") from last_exc

    def __enter__(self) -> "NetworkManager":
        return self

    def __exit__(self, *_: object) -> None:
        self.session.close()
