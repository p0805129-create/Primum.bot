import asyncio
import logging
import os
import re
from typing import List

from aiogram import Bot, Dispatcher, types
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO)

TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("BOT_TOKEN is not set in environment variables")

bot = Bot(
    token=TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)
dp = Dispatcher()

# الگوی تشخیص لینک پک ایموجی
EMOJI_PACK_PATTERN = re.compile(r"https?://t\.me/addemoji/([a-zA-Z0-9_]+)")


@dp.message(CommandStart())
async def start_handler(message: types.Message):
    await message.answer(
        "سلام! 👋\n"
        "دو راه برای استخراج آیدی ایموجی‌های پریمیوم وجود دارد:\n"
        "1️⃣ یک پیام حاوی ایموجی پریمیوم بفرستید.\n"
        "2️⃣ لینک یک پک ایموجی (مثل `https://t.me/addemoji/...`) را ارسال کنید."
    )


@dp.message()
async def handle_message(message: types.Message):
    # ۱. بررسی وجود لینک پک ایموجی در متن پیام
    if message.text:
        match = EMOJI_PACK_PATTERN.search(message.text)
        if match:
            pack_name = match.group(1)
            await process_emoji_pack(message, pack_name)
            return

    # ۲. در غیر این صورت، بررسی ایموجی‌های پریمیوم داخل خود پیام
    if message.entities:
        await extract_from_entities(message)
    else:
        await message.answer("هیچ ایموجی پریمیومی یا لینک پک معتبری پیدا نشد.")


async def extract_from_entities(message: types.Message):
    """استخراج آیدی ایموجی‌های پریمیوم از موجودیت‌های یک پیام"""
    lines = []
    for entity in message.entities:
        if entity.type == "custom_emoji":
            emoji_id = entity.custom_emoji_id
            fallback = message.text[entity.offset : entity.offset + entity.length]
            lines.append(
                f'• <tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji> => [{emoji_id}]'
            )

    if lines:
        await send_chunked_list(message, lines, title="ایموجی‌های پریمیوم یافت شده:")
    else:
        await message.answer("هیچ ایموجی پریمیومی در پیام شما یافت نشد.")


async def process_emoji_pack(message: types.Message, pack_name: str):
    """دریافت اطلاعات یک پک ایموجی و استخراج آیدی تمام ایموجی‌ها"""
    try:
        sticker_set = await bot.get_sticker_set(name=pack_name)
    except Exception as e:
        await message.answer(f"❌ خطا در دریافت اطلاعات پک `{pack_name}`:\n`{e}`")
        return

    # اطمینان از اینکه پک از نوع ایموجی پریمیوم است
    if getattr(sticker_set, "sticker_type", None) != "custom_emoji":
        await message.answer("⚠️ این لینک مربوط به یک پک ایموجی پریمیوم نیست.")
        return

    lines = []
    for sticker in sticker_set.stickers:
        emoji_id = sticker.custom_emoji_id
        fallback = sticker.emoji or "💠"  # اگر ایموجی جایگزین موجود نبود
        if emoji_id:
            lines.append(
                f'• <tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji> => [{emoji_id}]'
            )

    if not lines:
        await message.answer("هیچ ایموجی پریمیومی در این پک یافت نشد.")
        return

    await send_chunked_list(
        message,
        lines,
        title=f"پک: <b>{sticker_set.title}</b>",
    )


async def send_chunked_list(
    message: types.Message,
    lines: List[str],
    title: str = "",
    max_lines_per_chunk: int = 35,
):
    """ارسال لیست خطوط به صورت بخش‌بندی شده برای جلوگیری از محدودیت طول پیام تلگرام"""
    chunks = [
        lines[i : i + max_lines_per_chunk]
        for i in range(0, len(lines), max_lines_per_chunk)
    ]
    total_parts = len(chunks)

    for index, chunk in enumerate(chunks, start=1):
        body = "\n".join(chunk)
        header = ""
        if title:
            header += f"{title}\n"
        header += f"<i>Part {index}/{total_parts}</i>\n\n"
        await message.answer(header + body)


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
