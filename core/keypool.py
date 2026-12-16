from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field


@dataclass
class _KeyState:
    key: str
    calls: int = 0
    errors: int = 0
    cooldown_until: float = 0.0
    window_start: float = field(default_factory=time.monotonic)
    window_calls: int = 0


class KeyPool:
    """Round-robin key pool with per-key rate limiting and automatic cooldown.

    When a request returns 429 / auth error, the offending key is put on
    cooldown so the next request uses a healthy key. This is what lets us
    plug in many free keys and keep throughput high without burning any one.
    """

    def __init__(self, keys: list[str] | tuple[str, ...], rpm_per_key: int = 8):
        self._keys = [_KeyState(k) for k in keys]
        self._rpm = max(1, rpm_per_key)
        self._lock = asyncio.Lock()
        self._idx = 0

    @property
    def size(self) -> int:
        return len(self._keys)

    def __bool__(self) -> bool:
        return bool(self._keys)

    async def acquire(self) -> _KeyState | None:
        async with self._lock:
            if not self._keys:
                return None
            now = time.monotonic()
            n = len(self._keys)
            for offset in range(n):
                st = self._keys[(self._idx + offset) % n]
                if st.cooldown_until > now:
                    continue
                if now - st.window_start >= 60:
                    st.window_start = now
                    st.window_calls = 0
                if st.window_calls < self._rpm:
                    st.window_calls += 1
                    st.calls += 1
                    self._idx = (self._idx + offset + 1) % n
                    return st
            # All keys throttled: wait until the earliest becomes available.
            wait = min(
                max(0.0, st.cooldown_until - now)
                if st.cooldown_until > now
                else max(0.0, 60 - (now - st.window_start))
                for st in self._keys
            )
        await asyncio.sleep(min(wait, 60))
        return await self.acquire()

    async def penalize(self, st: _KeyState, seconds: float = 60.0) -> None:
        async with self._lock:
            st.errors += 1
            st.cooldown_until = max(st.cooldown_until, time.monotonic() + seconds)

    async def reward(self, st: _KeyState) -> None:
        async with self._lock:
            st.errors = 0
            st.cooldown_until = 0.0

    def stats(self) -> list[dict]:
        now = time.monotonic()
        return [
            {
                "key": f"{st.key[:6]}…{st.key[-4:]}" if len(st.key) > 12 else "***",
                "calls": st.calls,
                "errors": st.errors,
                "available": st.cooldown_until <= now,
            }
            for st in self._keys
        ]

    async def set_keys(self, keys: list[str] | tuple[str, ...]) -> None:
        async with self._lock:
            self._keys = [_KeyState(k) for k in keys if k]
            self._idx = 0

    def add_key(self, key: str) -> None:
        key = key.strip()
        if key and all(st.key != key for st in self._keys):
            self._keys.append(_KeyState(key))
