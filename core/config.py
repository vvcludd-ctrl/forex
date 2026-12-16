from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CONFIG_PATH = os.getenv("RFS_CONFIG", os.path.join(_BASE_DIR, "config.json"))
_EXAMPLE_PATH = os.path.join(_BASE_DIR, "config.example.json")


def _read_config() -> dict:
    if not os.path.exists(_CONFIG_PATH) and os.path.exists(_EXAMPLE_PATH):
        try:
            with open(_EXAMPLE_PATH, "r", encoding="utf-8") as src, open(_CONFIG_PATH, "w", encoding="utf-8") as dst:
                dst.write(src.read())
        except OSError:
            pass
    path = _CONFIG_PATH if os.path.exists(_CONFIG_PATH) else _EXAMPLE_PATH
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


_raw = _read_config()


def _as_list(value) -> tuple[str, ...]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return ()
    return tuple(str(v).strip() for v in value if str(v).strip())


def _get(path: str, default=None):
    node = _raw
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


@dataclass(frozen=True)
class Settings:
    bot_token: str = field(default_factory=lambda: str(_get("bot_token", "")).strip())
    admin_ids: tuple[int, ...] = field(
        default_factory=lambda: tuple(int(x) for x in _get("admin_ids", []) if str(x).strip().isdigit())
    )

    deepseek_keys: tuple[str, ...] = field(
        default_factory=lambda: _as_list(_get("deepseek.api_keys", []))
    )
    deepseek_base_url: str = field(
        default_factory=lambda: str(_get("deepseek.base_url", "https://api.deepseek.com"))
    )
    deepseek_model: str = field(
        default_factory=lambda: str(_get("deepseek.model", "deepseek-chat"))
    )

    twelvedata_keys: tuple[str, ...] = field(
        default_factory=lambda: _as_list(_get("twelvedata.api_keys", []))
    )
    twelvedata_rpm_per_key: int = field(
        default_factory=lambda: int(_get("twelvedata.rpm_per_key", 8))
    )

    cryptopanic_token: str = field(default_factory=lambda: str(_get("optional_keys.cryptopanic", "")))
    finnhub_key: str = field(default_factory=lambda: str(_get("optional_keys.finnhub", "")))
    gnews_key: str = field(default_factory=lambda: str(_get("optional_keys.gnews", "")))
    newsapi_key: str = field(default_factory=lambda: str(_get("optional_keys.newsapi", "")))

    default_lang: str = field(default_factory=lambda: str(_get("behavior.default_lang", "id")))
    alert_interval: int = field(default_factory=lambda: int(_get("behavior.alert_interval", 60)))
    scan_cache_ttl: int = field(default_factory=lambda: int(_get("behavior.scan_cache_ttl", 300)))
    news_cache_ttl: int = field(default_factory=lambda: int(_get("behavior.news_cache_ttl", 600)))
    http_proxy: str = field(default_factory=lambda: str(_get("http_proxy", "")))

    config_path: str = field(default_factory=lambda: _CONFIG_PATH)


settings = Settings()


def reload_settings() -> Settings:
    global _raw, settings
    _raw = _read_config()
    settings = Settings()
    return settings


def config_exists() -> bool:
    return os.path.exists(_CONFIG_PATH)


def save_config(data: dict) -> None:
    path = _CONFIG_PATH
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)


def current_raw() -> dict:
    return _raw


def update_key_section(section: str, key_name: str, value) -> None:
    global _raw
    node = _raw.setdefault(section, {})
    if not isinstance(node, dict):
        node = {}
        _raw[section] = node
    node[key_name] = value
    save_config(_raw)
