import asyncio
import html
import logging
import os
import re
from typing import List, Tuple

from aiogram import Bot, Dispatcher, types
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import MessageEntityType, ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart

# ---------- تنظیمات لاگ ----------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("EmojiBot")

# ---------- خواندن توکن ----------
TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not TOKEN:
    raise RuntimeError("BOT_TOKEN در Environment Variables تنظیم نشده است!")

# اگر خواستی روزی با اکانت پریمیوم تگ <tg-emoji> بفرستد، مقدار این متغیر را true کن
USE_TG_EMOJI = os.getenv("USE_TG_EMOJI", "false").lower() == "true"

# بدون ParseMode پیش‌فرض تا خطای HTML رخ ندهد
bot = Bot(
    token=TOKEN,
    default=DefaultBotProperties(parse_mode=None),
)
dp = Dispatcher()

# ---------- الگوی لینک پک ایموجی ----------
PACK_LINK_RE = re.compile(
    r"(?:https?://)?(?:t\.me|telegram\.me)/addemoji/([A-Za-z0-9_+%-]+)"
)


def utf16_slice(text: str, offset: int, length: int) -> str:
    """برش دقیق متن بر اساس UTF-16 (استاندارد آفست تلگرام)"""
    try:
        raw = text.encode("utf-16-le")
        start = offset * 2
        end = (offset + length) * 2
        res = raw[start:end].decode("utf-16-le", errors="ignore").strip()
        return res or "✨"
    except Exception:
        return "✨"


def chunk_items(items: List[str], max_lines: int = 35, max_chars: int = 3500) -> List[List[str]]:
    """تقسیم لیست به بخش‌های کوچک برای فرستادن در چند پیام"""
    chunks: List[List[str]] = []
    current: List[str] = []
    current_len = 0

    for line in items:
        if len(current) >= max_lines or (current_len + len(line) + 1) > max_chars:
            if current:
                chunks.append(current)
                current = []
                current_len = 0
        current.append(line)
        current_len += len(line) + 1

    if current:
        chunks.append(current)

    return chunks or [[""]]


def make_html_lines(items: List[Tuple[str, str]]) -> List[str]:
    """ساخت خروجی با تگ tg-emoji (برای وقتی که پریمیوم داریم)"""
    return [
        f'• <tg-emoji emoji-id="{eid}">{html.escape(emoji)}</tg-emoji> => [{eid}]'
        for eid, emoji in items
    ]


def make_plain_lines(items: List[Tuple[str, str]]) -> List[str]:
    """ساخت خروجی ساده بدون نیاز به پریمیوم"""
    return [f"• {emoji} => [{eid}]" for eid, emoji in items]


async def send_chunked(
    message: types.Message,
    items: List[Tuple[str, str]],
    title: str = "",
):
    """ارسال ایموجی‌ها به صورت بخش‌بندی‌شده؛ در صورت خطای HTML خودکار ساده می‌فرستد"""
    plain_lines = make_plain_lines(items)
    html_lines = make_html_lines(items) if USE_TG_EMOJI else plain_lines

    chunks_plain = chunk_items(plain_lines)
    chunks_to_send = chunk_items(html_lines)
    total = len(chunks_to_send)

    for idx in range(total):
        part_no = idx + 1

        # ۱. تلاش برای ارسال HTML (اگر USE_TG_EMOJI فعال باشد)
        if USE_TG_EMOJI:
            header_html = f"<b>{html.escape(title)}</b>\n" if title else ""
            header_html += f"<i>Part {part_no}/{total}</i>\n\n"
            body_html = header_html + "\n".join(chunks_to_send[idx])

            try:
                await message.answer(body_html, parse_mode=ParseMode.HTML)
                await asyncio.sleep(0.3)
                continue
            except TelegramBadRequest as exc:
                logger.warning("ارسال HTML ناموفق بود (%s)، حالت ساده ارسال می‌شود", exc)
            except Exception as exc:
                logger.exception("خطای غیرمنتظره در ارسال HTML: %s", exc)

        # ۲. ارسال ساده (پیش‌فرض بدون پریمیوم)
        header_plain = f"{title}\n" if title else ""
        header_plain += f"Part {part_no}/{total}\n\n"
        body_plain = header_plain + "\n".join(chunks_plain[idx])

        try:
            await message.answer(body_plain)
        except Exception as exc:
            logger.exception("خطا در ارسال بخش %s: %s", part_no, exc)
            await message.answer(f"خطا در ارسال بخش {part_no}/{total}: {exc}")

        await asyncio.sleep(0.3)


# ---------- هندلرها ----------

@dp.message(CommandStart())
async def start_handler(message: types.Message):
    logger.info(">>> /start از کاربر %s", message.from_user.id if message.from_user else None)
    await message.answer(
        "سلام! 👋\n\n"
        "برای گرفتن آیدی عددی ایموجی‌های پریمیوم، یکی از این دو کار را انجام بده:\n\n"
        "۱) لینک پک ایموجی را بفرست:\n"
        "https://t.me/addemoji/BloodyHeart_by_emsetbot\n\n"
        "۲) یا یک پیام حاوی ایموجی پریمیوم را برای من فوروارد/ارسال کن.\n\n"
        "برای تست اتصال هم می‌توانی /ping بفرستی ✅"
    )


@dp.message(Command("help"))
async def help_handler(message: types.Message):
    await start_handler(message)


@dp.message(Command("ping"))
async def ping_handler(message: types.Message):
    logger.info(">>> /ping دریافت شد")
    await message.answer("pong ✅ ربات فعال است و پیام‌ها را می‌گیرد.")


@dp.message()
async def handle_all_messages(message: types.Message):
    logger.info(
        ">>> پیام جدید | user=%s | text=%r | caption=%r | entities=%d | sticker=%s",
        message.from_user.id if message.from_user else None,
        message.text,
        message.caption,
        len(message.entities or []),
        bool(message.sticker),
    )

    try:
        # ۱. اگر پیام خودش یک ایموجی/استیکر پریمیوم باشد
        if message.sticker and getattr(message.sticker, "custom_emoji_id", None):
            eid = message.sticker.custom_emoji_id
            fallback = message.sticker.emoji or "✨"
            await send_chunked(message, [(eid, fallback)], title="ایموجی پریمیوم:")
            return

        # ۲. بررسی لینک پک در متن یا کپشن
        source_text = message.text or message.caption or ""
        match = PACK_LINK_RE.search(source_text)
        if match:
            pack_name = match.group(1)
            await process_pack(message, pack_name)
            return

        # ۳. بررسی ایموجی‌های پریمیوم داخل متن پیام یا کپشن
        entities = message.entities or message.caption_entities or []
        custom_entities = [
            e for e in entities
            if e.type == MessageEntityType.CUSTOM_EMOJI or str(e.type) == "custom_emoji"
        ]

        if custom_entities and (message.text or message.caption):
            base_text = message.text or message.caption
            items: List[Tuple[str, str]] = []
            for ent in custom_entities:
                eid = getattr(ent, "custom_emoji_id", None)
                if eid:
                    fallback = utf16_slice(base_text, ent.offset, ent.length)
                    items.append((eid, fallback))

            if items:
                await send_chunked(message, items, title="ایموجی‌های پریمیوم:")
                return

        await message.answer(
            "❌ ایموجی پریمیوم یا لینک معتبر t.me/addemoji/... پیدا نشد.\n"
            "لطفاً لینک یک پک ایموجی را بفرست یا یک ایموجی پریمیوم ارسال کن."
        )

    except Exception as exc:
        logger.exception("خطای هندلر: %s", exc)
        await message.answer(f"⚠️ خطای داخلی ربات:\n{exc}")


async def process_pack(message: types.Message, pack_name: str):
    # لینک‌های دعوت خصوصی (+...) با API ربات قابل خواندن نیستند
    if pack_name.startswith("+") or "%2b" in pack_name.lower():
        await message.answer(
            "⚠️ لینک‌های خصوصی (+...) را نمی‌توان با API ربات خواند.\n"
            "لطفاً لینک عمومی پک (بدون +) را بفرست یا یک ایموجی از آن را ارسال کن."
        )
        return

    logger.info(">>> تلاش برای دریافت پک: %s", pack_name)

    try:
        sticker_set = await bot.get_sticker_set(name=pack_name)
    except Exception as exc:
        logger.exception("خطا در get_sticker_set برای %s", pack_name)
        await message.answer(
            f"❌ خطا در دریافت پک «{pack_name}»:\n{exc}\n\n"
            "مطمئن شو لینک عمومی و درست است."
        )
        return

    # بررسی نوع پک
    stype = getattr(sticker_set, "sticker_type", None)
    stype_val = getattr(stype, "value", stype)
    if "custom_emoji" not in str(stype_val):
        await message.answer("⚠️ این پک مربوط به ایموجی پریمیوم (custom_emoji) نیست.")
        return

    items: List[Tuple[str, str]] = []
    for st in sticker_set.stickers:
        eid = getattr(st, "custom_emoji_id", None)
        if eid:
            fallback = getattr(st, "emoji", None) or "✨"
            items.append((eid, fallback))

    if not items:
        await message.answer("هیچ ایموجی پریمیومی در این پک پیدا نشد.")
        return

    title = f"پک: {sticker_set.title} (@{sticker_set.name})"
    await send_chunked(message, items, title=title)


# ---------- اجرای اصلی ----------

async def main():
    logger.info("=== BOT STARTING ===")
    logger.info("Bot Token loaded: %s...%s", TOKEN[:6], TOKEN[-4:])
    logger.info("USE_TG_EMOJI = %s", USE_TG_EMOJI)

    # حذف وبهوک قبلی برای جلوگیری از تداخل
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("Webhook با موفقیت حذف شد.")
    except Exception as exc:
        logger.warning("هشدار در حذف وبهوک: %s", exc)

    # بررسی اطلاعات ربات
    try:
        me = await bot.get_me()
        logger.info("Logged in as @%s (id=%s)", me.username, me.id)
    except Exception as exc:
        logger.exception("خطا در get_me: %s", exc)
        raise

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
