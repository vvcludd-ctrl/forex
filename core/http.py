from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

from core.config import settings

log = logging.getLogger("http")

_session: aiohttp.ClientSession | None = None
_headers = {"User-Agent": "RexForexScanner/1.0 (+https://t.me)"}


async def get_session() -> aiohttp.ClientSession:
    global _session
    if _session is None or _session.closed:
        timeout = aiohttp.ClientTimeout(total=20)
        _session = aiohttp.ClientSession(headers=_headers, timeout=timeout)
    return _session


async def close_session() -> None:
    global _session
    if _session and not _session.closed:
        await _session.close()
    _session = None


async def fetch_json(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    retries: int = 2,
    timeout: int = 20,
) -> Any | None:
    session = await get_session()
    for attempt in range(retries + 1):
        try:
            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                if resp.status == 200:
                    return await resp.json(content_type=None)
                if resp.status in (429, 500, 502, 503, 504) and attempt < retries:
                    await asyncio.sleep(0.6 * (attempt + 1))
                    continue
                log.warning("GET %s -> %s", url, resp.status)
                return None
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            if attempt < retries:
                await asyncio.sleep(0.6 * (attempt + 1))
                continue
            log.warning("GET %s failed: %s", url, exc)
            return None
    return None


async def fetch_text(url: str, *, retries: int = 2, timeout: int = 20) -> str | None:
    session = await get_session()
    for attempt in range(retries + 1):
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                if resp.status == 200:
                    return await resp.text()
                if resp.status in (429, 500, 502, 503, 504) and attempt < retries:
                    await asyncio.sleep(0.6 * (attempt + 1))
                    continue
                return None
        except (aiohttp.ClientError, asyncio.TimeoutError):
            if attempt < retries:
                await asyncio.sleep(0.6 * (attempt + 1))
                continue
            return None
    return None


async def post_json(
    url: str,
    *,
    json_body: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout: int = 60,
) -> Any | None:
    session = await get_session()
    try:
        async with session.post(
            url, json=json_body, headers=headers, timeout=aiohttp.ClientTimeout(total=timeout)
        ) as resp:
            if resp.status == 200:
                return await resp.json(content_type=None)
            log.warning("POST %s -> %s", url, resp.status)
            return None
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        log.warning("POST %s failed: %s", url, exc)
        return None
