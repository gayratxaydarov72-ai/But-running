"""
main.py
Application entrypoint: builds Bot/Dispatcher, registers middleware,
routers and starts long-polling.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, Message, TelegramObject, Update
from aiohttp import web

from config import settings
from database import db
from handlers import router as main_router

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


class BanCheckMiddleware(BaseMiddleware):
    """Blocks any incoming message from a banned user (admin is exempt)."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user and user.id != settings.ADMIN_ID:
            try:
                if await db.is_banned(user.id):
                    if isinstance(event, Message):
                        await event.answer("🚫 Siz botdan foydalanishdan bloklangansiz.")
                    return
            except Exception:
                logger.exception("Ban-check middleware failed, allowing request through")
        return await handler(event, data)


class RegisterUserMiddleware(BaseMiddleware):
    """Ensures every interacting user exists in the DB (auto-registration)."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user and not user.is_bot:
            try:
                await db.add_or_update_user(user.id, user.username, user.full_name)
            except Exception:
                logger.exception("Auto-register middleware failed")
        return await handler(event, data)


async def set_bot_commands(bot: Bot) -> None:
    commands = [
        BotCommand(command="start", description="Botni ishga tushirish"),
        BotCommand(command="stat", description="[Admin] Statistika"),
        BotCommand(command="post", description="[Admin] Broadcast"),
        BotCommand(command="ban", description="[Admin] Foydalanuvchini bloklash"),
        BotCommand(command="unban", description="[Admin] Blokdan chiqarish"),
    ]
    await bot.set_my_commands(commands)


# ---------------------------------------------------------------------- #
# Render.com "Web Service" uchun health-check HTTP server.
#
# Render Web Service tipida deploy qilinganda platforma PORT env
# o'zgaruvchisini beradi va shu portda HTTP so'rovlarga javob berilishini
# talab qiladi — aks holda "no open ports detected" deb servisni to'xtatadi.
# Bot o'zi Telegram bilan long-polling orqali ishlashda davom etadi, bu
# server faqat Render tekshiruvi ("/" va "/health") uchun ko'tariladi.
# ---------------------------------------------------------------------- #
async def _health(_request: web.Request) -> web.Response:
    return web.json_response({"status": "ok", "service": "ai-multimedia-youtube-hub-bot"})


async def start_web_server() -> tuple[web.AppRunner, web.TCPSite]:
    app = web.Application()
    app.router.add_get("/", _health)
    app.router.add_get("/health", _health)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host="0.0.0.0", port=settings.PORT)
    await site.start()
    logger.info("Health-check server 0.0.0.0:%s portida ishga tushdi.", settings.PORT)
    return runner, site


async def main() -> None:
    bot = Bot(
        token=settings.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    # Order matters: register user first, then check ban status.
    dp.update.outer_middleware(RegisterUserMiddleware())
    dp.update.outer_middleware(BanCheckMiddleware())

    dp.include_router(main_router)

    await db.connect()
    await set_bot_commands(bot)

    runner, site = await start_web_server()

    logger.info("Bot ishga tushmoqda...")
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await runner.cleanup()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot to'xtatildi.")
