import asyncio
import logging
import os
import re
from typing import List

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command, CommandStart

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger("EmojiBot")

TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable is missing!")

# بدون ParseMode پیش‌فرض تا هیچ خطای HTML رخ ندهد
bot = Bot(token=TOKEN)
dp = Dispatcher()

# الگوی لینک پک ایموجی
PACK_LINK_RE = re.compile(r"(?:https?://)?t\.me/addemoji/([a-zA-Z0-9_+%-]+)")


def utf16_slice(text: str, offset: int, length: int) -> str:
    """برش متن بر اساس UTF-16 (استاندارد آفست تلگرام)"""
    try:
        raw = text.encode("utf-16-le")
        start = offset * 2
        end = (offset + length) * 2
        res = raw[start:end].decode("utf-16-le", errors="ignore").strip()
        return res or "✨"
    except Exception:
        return "✨"


def chunk_list(lines: List[str], max_lines: int = 40) -> List[str]:
    return [lines[i:i + max_lines] for i in range(0, len(lines), max_lines)] or [[]]


async def send_parts(message: types.Message, items: List[tuple[str, str]], title: str = ""):
    """ارسال لیست به صورت بخش‌بندی شده مثل Part 1/2 و Part 2/2"""
    lines = [f"• {emoji} => [{emoji_id}]" for emoji_id, emoji in items]
    chunks = chunk_list(lines, max_lines=40)
    total = len(chunks)

    for idx, chunk in enumerate(chunks, start=1):
        body = "\n".join(chunk)
        header = ""
        if title:
            header += f"{title}\n"
        header += f"Part {idx}/{total}\n\n"
        await message.answer(header + body)


@dp.message(CommandStart())
async def start_handler(message: types.Message):
    logger.info(">>> /start from %s", message.from_user.id if message.from_user else None)
    await message.answer(
        "سلام! 👋\n\n"
        "لینک پک ایموجی پریمیوم را بفرستید:\n"
        "https://t.me/addemoji/BloodyHeart_by_emsetbot\n\n"
        "یا یک پیام حاوی ایموجی پریمیوم را فوروارد/ارسال کنید.\n"
        "(نیازی به اکانت پریمیوم نیست ✅)"
    )


@dp.message(Command("help"))
async def help_handler(message: types.Message):
    await start_handler(message)


@dp.message()
async def handle_all(message: types.Message):
    logger.info(
        ">>> UPDATE | user=%s | text=%r | caption=%r | entities=%d | sticker=%s",
        message.from_user.id if message.from_user else None,
        message.text,
        message.caption,
        len(message.entities or []),
        bool(message.sticker),
    )

    try:
        # ۱. اگر خود پیام استیکر/ایموجی پریمیوم باشد
        if message.sticker and getattr(message.sticker, "custom_emoji_id", None):
            eid = message.sticker.custom_emoji_id
            fallback = message.sticker.emoji or "✨"
            await send_parts(message, [(eid, fallback)], title="ایموجی پریمیوم:")
            return

        # ۲. اگر لینک پک در متن یا کپشن باشد
        source = message.text or message.caption or ""
        match = PACK_LINK_RE.search(source)
        if match:
            await process_pack(message, match.group(1))
            return

        # ۳. استخراج ایموجی‌های پریمیوم داخل متن پیام
        entities = message.entities or []
        custom_entities = [
            e for e in entities
            if str(getattr(e, "type", "")) == "custom_emoji"
        ]

        if custom_entities and (message.text or message.caption):
            base_text = message.text or message.caption
            items: List[tuple[str, str]] = []
            for ent in custom_entities:
                eid = getattr(ent, "custom_emoji_id", None)
                if eid:
                    fallback = utf16_slice(base_text, ent.offset, ent.length)
                    items.append((eid, fallback))

            if items:
                await send_parts(message, items, title="ایموجی‌های پریمیوم:")
                return

        await message.answer(
            "❌ ایموجی پریمیوم یا لینک معتبر t.me/addemoji/... پیدا نشد.\n"
            "لطفاً لینک پک را بفرستید."
        )

    except Exception as exc:
        logger.exception("Handler error: %s", exc)
        await message.answer(f"⚠️ خطا:\n{exc}")


async def process_pack(message: types.Message, pack_name: str):
    if pack_name.startswith("+") or "%2B" in pack_name.upper():
        await message.answer(
            "⚠️ لینک‌های خصوصی (+...) با API ربات قابل خواندن نیستند.\n"
            "لطفاً لینک عمومی پک را بفرستید."
        )
        return

    try:
        sticker_set = await bot.get_sticker_set(name=pack_name)
    except Exception as exc:
        logger.exception("get_sticker_set failed for %s", pack_name)
        await message.answer(f"❌ خطا در دریافت پک {pack_name}:\n{exc}")
        return

    stype = getattr(sticker_set, "sticker_type", None)
    stype_val = getattr(stype, "value", stype)
    if str(stype_val) != "custom_emoji":
        await message.answer("⚠️ این لینک مربوط به پک ایموجی پریمیوم نیست.")
        return

    items: List[tuple[str, str]] = []
    for st in sticker_set.stickers:
        eid = getattr(st, "custom_emoji_id", None)
        if eid:
            items.append((eid, getattr(st, "emoji", None) or "✨"))

    if not items:
        await message.answer("ایموجی پریمیومی در این پک پیدا نشد.")
        return

    await send_parts(message, items, title=f"پک: {sticker_set.title}")


async def main():
    logger.info(">>> BOT STARTING...")
    try:
        await bot.delete_webhook(drop_pending_updates=False)
    except Exception as e:
        logger.warning("delete_webhook warning: %s", e)

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
