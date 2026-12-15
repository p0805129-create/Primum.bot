import asyncio
import logging
import os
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

@dp.message(CommandStart())
async def start_handler(message: types.Message):
    await message.answer(
        "سلام! یک پیام حاوی ایموجی پریمیوم برای من بفرستید تا "
        "آیدی عددی آن‌ها را استخراج کنم."
    )

@dp.message()
async def extract_emoji_ids(message: types.Message):
    if not message.entities:
        return await message.answer("هیچ ایموجی پریمیومی در پیام شما یافت نشد.")

    lines = []
    for entity in message.entities:
        if entity.type == "custom_emoji":
            emoji_id = entity.custom_emoji_id
            fallback = message.text[entity.offset : entity.offset + entity.length]
            line = (
                f'• <tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji> '
                f'=> [{emoji_id}]'
            )
            lines.append(line)

    if lines:
        output = "\n".join(lines)
        await message.answer(output)
    else:
        await message.answer("هیچ ایموجی پریمیومی در پیام شما یافت نشد.")

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
