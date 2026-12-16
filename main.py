from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from bot import admin, handlers, tasks
from core import db
from core.config import settings
from core.http import close_session

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
log = logging.getLogger("main")


async def alert_loop(bot: Bot) -> None:
    while True:
        try:
            await tasks.check_alerts(bot)
        except Exception as exc:
            log.warning("alert loop error: %s", exc)
        await asyncio.sleep(max(30, settings.alert_interval))


async def signal_loop() -> None:
    # Record high-confidence scanner signals every 4h, evaluate matured ones hourly.
    record_counter = 0
    while True:
        try:
            await tasks.evaluate_signals()
        except Exception as exc:
            log.warning("signal eval error: %s", exc)
        record_counter += 1
        if record_counter % 4 == 0:
            try:
                await tasks.record_scan_signals()
            except Exception as exc:
                log.warning("signal record error: %s", exc)
        await asyncio.sleep(3600)


async def main() -> None:
    if not settings.bot_token or settings.bot_token.startswith("PASTE_"):
        raise SystemExit(
            "Bot token is not set. Edit config.json and set 'bot_token' "
            "(copy config.example.json to config.json if it does not exist)."
        )

    db.init_db()
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(admin.router)
    dp.include_router(handlers.router)

    alert_task = asyncio.create_task(alert_loop(bot))
    signal_task = asyncio.create_task(signal_loop())
    log.info("Rex Forex Scanner starting… TD keys=%d, DeepSeek keys=%d",
             len(settings.twelvedata_keys), len(settings.deepseek_keys))
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        alert_task.cancel()
        signal_task.cancel()
        await close_session()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
