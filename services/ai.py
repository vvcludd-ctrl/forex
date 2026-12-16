from __future__ import annotations

import logging

from core.config import settings
from core.http import post_json
from core.keypool import KeyPool

log = logging.getLogger("ai")

ai_pool = KeyPool(list(settings.deepseek_keys), rpm_per_key=30)

SYSTEM_PROMPT = (
    "You are Rex, an elite forex market analyst. You reason like a professional "
    "institutional trader: macro-first, then technical confluence, then sentiment "
    "and positioning. You are concise, precise, and honest about uncertainty. "
    "You never promise guaranteed profits and you always frame output as analysis, "
    "not financial advice. Respond in the requested language."
)


async def chat(messages: list[dict], *, temperature: float = 0.4, max_tokens: int = 900) -> str | None:
    if not ai_pool:
        return None
    st = await ai_pool.acquire()
    if st is None:
        return None
    payload = {
        "model": settings.deepseek_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    data = await post_json(
        f"{settings.deepseek_base_url.rstrip('/')}/chat/completions",
        json_body=payload,
        headers={"Authorization": f"Bearer {st.key}", "Content-Type": "application/json"},
    )
    if not data:
        await ai_pool.penalize(st, 60)
        return None
    try:
        await ai_pool.reward(st)
        return data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError):
        await ai_pool.penalize(st, 30)
        return None


async def analyze_pair(brief: str, lang: str = "id") -> str | None:
    lang_name = "Bahasa Indonesia" if lang == "id" else "English"
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Here is a structured multi-factor analysis of a forex pair:\n\n{brief}\n\n"
                f"Write a sharp trading verdict in {lang_name}. Structure:\n"
                "1) Bias (Bullish/Bearish/Neutral) + one-line reason\n"
                "2) 3 bullet points of strongest confluence\n"
                "3) Key risk / invalidation level\n"
                "4) Suggested entry zone, stop, take-profit (use the ATR and levels given)\n"
                "Keep it under 200 words. Add 'bukan financial advice' at the end."
            ),
        },
    ]
    return await chat(messages, temperature=0.3, max_tokens=700)


async def free_ask(question: str, lang: str = "id") -> str | None:
    lang_name = "Bahasa Indonesia" if lang == "id" else "English"
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"{question}\n\n(Answer in {lang_name}. Be concrete and concise, max 250 words.)",
        },
    ]
    return await chat(messages, temperature=0.5, max_tokens=800)


def is_configured() -> bool:
    return ai_pool.size > 0
