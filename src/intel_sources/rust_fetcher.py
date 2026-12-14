"""Rust-accelerated concurrent batch HTTP fetcher with automatic Python fallback.

Invokes the compiled ``rust/intel-fetch`` binary when present for fast parallel
network I/O, and transparently falls back to ``httpx`` + ``GuardedAsyncTransport``
if the binary is missing or exits non-zero. Both paths enforce global-IP SSRF
guards on every URL.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence
from urllib.parse import urlparse

import httpx

from .public_http import GuardedAsyncTransport, _default_resolver, _is_global_ip

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class BatchFetchResult:
    url: str
    final_url: str
    ok: bool
    status: int
    body: str
    bytes: int
    elapsed_ms: int
    error: str | None
    engine: str


def find_rust_binary() -> Path | None:
    """Return path to the compiled intel-fetch binary if available."""
    env_override = os.environ.get("ELILAIN_RUST_FETCHER", "").strip()
    if env_override:
        p = Path(env_override)
        return p if p.is_file() else None
    exe = "intel-fetch.exe" if os.name == "nt" else "intel-fetch"
    for candidate in (
        _REPO_ROOT / "rust" / "intel-fetch" / "target" / "release" / exe,
        _REPO_ROOT / "rust" / "intel-fetch" / "target" / "debug" / exe,
        _REPO_ROOT / "bin" / exe,
    ):
        if candidate.is_file():
            return candidate
    return None


def is_safe_public_url(raw_url: str, *, allow_loopback: bool = False) -> tuple[bool, str | None]:
    """Quick pre-flight URL scheme/credential check before dispatch."""
    try:
        parsed = urlparse(raw_url.strip())
    except ValueError as exc:
        return False, f"SECURITY-BLOCK invalid_url: {exc}"
    if parsed.scheme not in ("http", "https"):
        return False, f"SECURITY-BLOCK disallowed_scheme: {parsed.scheme}"
    if not parsed.hostname:
        return False, "SECURITY-BLOCK missing_host"
    if parsed.username or parsed.password:
        return False, "SECURITY-BLOCK embedded_credentials"
    # Fast literal-IP guard before DNS
    host = parsed.hostname
    if not allow_loopback:
        try:
            import ipaddress
            ipaddress.ip_address(host)
            if not _is_global_ip(host):
                return False, f"SECURITY-BLOCK non_global_ip: {host}"
        except ValueError:
            pass
    return True, None


def _run_rust_batch(
    binary: Path,
    urls: Sequence[str],
    *,
    timeout_s: float,
    max_bytes: int,
    max_concurrency: int,
    allow_loopback: bool,
) -> list[BatchFetchResult] | None:
    payload = json.dumps({
        "urls": list(urls),
        "timeout_ms": max(500, int(timeout_s * 1000)),
        "max_bytes": max_bytes,
        "max_concurrency": max(1, min(24, max_concurrency)),
        "allow_loopback_for_tests": allow_loopback,
    })
    try:
        proc = subprocess.run(
            [str(binary)],
            input=payload,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(10.0, timeout_s * 2.5 + 5.0),
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("Rust fetcher exec failed (%s); falling back to Python", exc)
        return None

    if proc.returncode != 0:
        logger.warning("Rust fetcher exited %s; falling back to Python", proc.returncode)
        return None

    try:
        raw_items = json.loads(proc.stdout)
        if not isinstance(raw_items, list) or len(raw_items) != len(urls):
            return None
        return [
            BatchFetchResult(
                url=str(item["url"]),
                final_url=str(item.get("final_url", item["url"])),
                ok=bool(item.get("ok", False)),
                status=int(item.get("status", 0)),
                body=str(item.get("body", "")),
                bytes=int(item.get("bytes", 0)),
                elapsed_ms=int(item.get("elapsed_ms", 0)),
                error=item.get("error"),
                engine="rust",
            )
            for item in raw_items
        ]
    except (ValueError, KeyError, TypeError) as exc:
        logger.warning("Rust fetcher returned malformed JSON (%s); falling back to Python", exc)
        return None


async def _fetch_one_python(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    url: str,
    *,
    max_bytes: int,
    allow_loopback: bool,
) -> BatchFetchResult:
    safe, err = is_safe_public_url(url, allow_loopback=allow_loopback)
    if not safe:
        return BatchFetchResult(url, url, False, 0, "", 0, 0, err, "python")

    t0 = time.monotonic()
    async with sem:
        try:
            async with client.stream("GET", url, follow_redirects=False) as resp:
                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        return BatchFetchResult(
                            url, str(resp.url), False, resp.status_code, "", total,
                            int((time.monotonic() - t0) * 1000), "response_too_large", "python",
                        )
                    chunks.append(chunk)
                raw = b"".join(chunks)
                ok = 200 <= resp.status_code < 300
                return BatchFetchResult(
                    url, str(resp.url), ok, resp.status_code,
                    raw.decode("utf-8", errors="replace"), len(raw),
                    int((time.monotonic() - t0) * 1000),
                    None if ok else f"http_status_{resp.status_code}",
                    "python",
                )
        except Exception as exc:
            return BatchFetchResult(
                url, url, False, 0, "", 0,
                int((time.monotonic() - t0) * 1000), str(exc), "python",
            )


async def _run_python_batch(
    urls: Sequence[str],
    *,
    timeout_s: float,
    max_bytes: int,
    max_concurrency: int,
    allow_loopback: bool,
) -> list[BatchFetchResult]:
    sem = asyncio.Semaphore(max(1, min(24, max_concurrency)))
    transport = None if allow_loopback else GuardedAsyncTransport(resolver=_default_resolver)
    async with httpx.AsyncClient(
        transport=transport,
        timeout=timeout_s,
        trust_env=False,
        headers={"User-Agent": "EliLain-Intel-Fetch/0.1"},
    ) as client:
        tasks = [
            _fetch_one_python(client, sem, u, max_bytes=max_bytes, allow_loopback=allow_loopback)
            for u in urls
        ]
        return list(await asyncio.gather(*tasks))


def fetch_batch_urls(
    urls: Iterable[str],
    *,
    timeout_s: float = 8.0,
    max_bytes: int = 2_000_000,
    max_concurrency: int = 8,
    prefer_rust: bool = True,
    allow_loopback_for_tests: bool = False,
) -> list[BatchFetchResult]:
    """Fetch a batch of public URLs concurrently using Rust when available, else Python."""
    url_list = list(urls)
    if not url_list:
        return []

    if prefer_rust:
        binary = find_rust_binary()
        if binary is not None:
            rust_res = _run_rust_batch(
                binary,
                url_list,
                timeout_s=timeout_s,
                max_bytes=max_bytes,
                max_concurrency=max_concurrency,
                allow_loopback=allow_loopback_for_tests,
            )
            if rust_res is not None:
                return rust_res

    return asyncio.run(
        _run_python_batch(
            url_list,
            timeout_s=timeout_s,
            max_bytes=max_bytes,
            max_concurrency=max_concurrency,
            allow_loopback=allow_loopback_for_tests,
        )
    )
