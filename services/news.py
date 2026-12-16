from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from core.cache import cache
from core.config import settings
from core.http import fetch_json, fetch_text

log = logging.getLogger("news")

FEEDS = [
    ("ForexLive", "https://www.forexlive.com/feed/news"),
    ("FXStreet", "https://www.fxstreet.com/rss/news"),
    ("Investing", "https://www.investing.com/rss/news_1.rss"),
    ("DailyFX", "https://www.dailyfx.com/feeds/market-news"),
    ("Reuters Business", "https://feeds.reuters.com/reuters/businessNews"),
]


@dataclass
class NewsItem:
    title: str
    link: str
    source: str
    published: str
    summary: str = ""


async def _rss(url: str, source: str) -> list[NewsItem]:
    xml = await fetch_text(url)
    if not xml:
        return []
    try:
        root = ET.fromstring(xml.encode("utf-8", errors="ignore"))
    except ET.ParseError:
        return []
    items: list[NewsItem] = []
    for el in root.iter("item"):
        title = (el.findtext("title") or "").strip()
        link = (el.findtext("link") or "").strip()
        pub = (el.findtext("pubDate") or "").strip()
        desc = re.sub(r"<[^>]+>", "", el.findtext("description") or "").strip()
        if title and link:
            items.append(NewsItem(title, link, source, pub, desc[:300]))
    return items[:15]


async def _gnews(query: str) -> list[NewsItem]:
    if not settings.gnews_key:
        return []
    data = await fetch_json(
        "https://gnews.io/api/v4/search",
        params={"q": query, "lang": "en", "max": 10, "apikey": settings.gnews_key, "topic": "business"},
    )
    if not data:
        return []
    out = []
    for a in data.get("articles", []):
        out.append(
            NewsItem(
                title=a.get("title", ""),
                link=a.get("url", ""),
                source=(a.get("source") or {}).get("name", "GNews"),
                published=a.get("publishedAt", ""),
                summary=(a.get("description") or "")[:300],
            )
        )
    return out


async def get_news(limit: int = 15) -> list[NewsItem]:
    async def factory():
        import asyncio

        results = await asyncio.gather(*[_rss(url, src) for src, url in FEEDS], return_exceptions=True)
        items: list[NewsItem] = []
        for r in results:
            if isinstance(r, list):
                items.extend(r)
        if len(items) < 5:
            extra = await _gnews("forex OR currency OR central bank")
            items.extend(extra)
        # de-dupe by title
        seen: set[str] = set()
        unique: list[NewsItem] = []
        for it in items:
            key = it.title.lower()[:60]
            if key in seen:
                continue
            seen.add(key)
            unique.append(it)
        return unique[:limit]

    return await cache.get_or_set("news:all", settings.news_cache_ttl, factory) or []


async def get_news_for(symbol: str, limit: int = 8) -> list[NewsItem]:
    from core.pairs import quote_currency

    cur = quote_currency(symbol)
    base = symbol[:3]
    terms = {cur, base, "forex", "central bank", "dollar" if "USD" in symbol else ""}
    terms.discard("")

    async def factory():
        all_news = await get_news(limit=60)
        relevant = [n for n in all_news if any(term.lower() in n.title.lower() for term in terms)]
        return (relevant or all_news)[:limit]

    return await cache.get_or_set(f"news:{symbol}", settings.news_cache_ttl, factory) or []
