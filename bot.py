import asyncio
import gc
import html
import logging
import os
import re
from typing import Any, Dict, List, Tuple

import aiohttp

logging.basicConfig(level=logging.WARNING, format="%(asctime)s | %(levelname)s | %(message)s")

TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not TOKEN:
    raise RuntimeError("BOT_TOKEN تنظیم نشده است!")

API = f"https://api.telegram.org/bot{TOKEN}"
USE_TG_EMOJI = os.getenv("USE_TG_EMOJI", "false").lower() == "true"
PACK_LINK_RE = re.compile(r"(?:https?://)?(?:t\.me|telegram\.me)/addemoji/([A-Za-z0-9_+%-]+)")


def utf16_slice(text: str, offset: int, length: int) -> str:
    try:
        raw = text.encode("utf-16-le")
        res = raw[offset * 2:(offset + length) * 2].decode("utf-16-le", errors="ignore").strip()
        return res or "✨"
    except Exception:
        return "✨"


def chunk_list(lines: List[str], max_lines: int = 30, max_chars: int = 3200) -> List[List[str]]:
    chunks, cur, cur_len = [], [], 0
    for line in lines:
        if len(cur) >= max_lines or (cur_len + len(line) + 1) > max_chars:
            if cur:
                chunks.append(cur)
                cur, cur_len = [], 0
        cur.append(line)
        cur_len += len(line) + 1
    if cur:
        chunks.append(cur)
    return chunks or [[""]]


async def api_call(session: aiohttp.ClientSession, method: str, data: Dict[str, Any] = None) -> Dict[str, Any]:
    async with session.post(f"{API}/{method}", json=data or {}) as resp:
        return await resp.json()


async def send_text(session: aiohttp.ClientSession, chat_id: int, text: str, parse_mode: str = None):
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    res = await api_call(session, "sendMessage", payload)
    return res


async def send_chunked(session: aiohttp.ClientSession, chat_id: int, items: List[Tuple[str, str]], title: str = ""):
    plain_lines = [f"• {emoji} => [{eid}]" for eid, emoji in items]
    plain_chunks = chunk_list(plain_lines)

    if USE_TG_EMOJI:
        html_lines = [
            f'• <tg-emoji emoji-id="{eid}">{html.escape(emoji)}</tg-emoji> => [{eid}]'
            for eid, emoji in items
        ]
        html_chunks = chunk_list(html_lines)
    else:
        html_chunks = None

    total = len(plain_chunks)

    for i in range(total):
        part = i + 1
        sent = False

        if html_chunks is not None:
            header_h = (f"<b>{html.escape(title)}</b>\n" if title else "") + f"<i>Part {part}/{total}</i>\n\n"
            res = await send_text(session, chat_id, header_h + "\n".join(html_chunks[i]), "HTML")
            if res.get("ok"):
                sent = True

        if not sent:
            header_p = (f"{title}\n" if title else "") + f"Part {part}/{total}\n\n"
            await send_text(session, chat_id, header_p + "\n".join(plain_chunks[i]))

        await asyncio.sleep(0.25)

    gc.collect()


async def process_pack(session: aiohttp.ClientSession, chat_id: int, pack_name: str):
    if pack_name.startswith("+") or "%2b" in pack_name.lower():
        await send_text(session, chat_id, "⚠️ لینک‌های خصوصی (+...) قابل خواندن نیستند.")
        return

    res = await api_call(session, "getStickerSet", {"name": pack_name})
    if not res.get("ok"):
        await send_text(session, chat_id, f"❌ خطا در دریافت پک:\n{res.get('description')}")
        return

    result = res.get("result", {})
    if result.get("sticker_type") != "custom_emoji":
        await send_text(session, chat_id, "⚠️ این پک ایموجی پریمیوم نیست.")
        return

    items: List[Tuple[str, str]] = []
    for st in result.get("stickers", []):
        eid = st.get("custom_emoji_id")
        if eid:
            items.append((eid, st.get("emoji") or "✨"))

    title = f"پک: {result.get('title')} (@{result.get('name')})"
    del res, result
    gc.collect()

    if not items:
        await send_text(session, chat_id, "ایموجی پریمیومی پیدا نشد.")
        return

    await send_chunked(session, chat_id, items, title)
    del items
    gc.collect()


async def handle_update(session: aiohttp.ClientSession, update: Dict[str, Any]):
    msg = update.get("message")
    if not msg:
        return
    chat_id = msg["chat"]["id"]
    text = msg.get("text") or msg.get("caption") or ""

    # /start /help /ping
    if text.startswith("/start") or text.startswith("/help"):
        await send_text(
            session, chat_id,
            "سلام! 👋\n\n"
            "لینک پک ایموجی پریمیوم را بفرست:\n"
            "https://t.me/addemoji/BloodyHeart_by_emsetbot\n\n"
            "یا پیام/ایموجی پریمیوم بفرست.\nتست اتصال: /ping"
        )
        return
    if text.startswith("/ping"):
        await send_text(session, chat_id, "pong ✅ ربات فعال است.")
        return

    # ایموجی پریمیوم به صورت sticker
    sticker = msg.get("sticker")
    if sticker and sticker.get("custom_emoji_id"):
        await send_chunked(session, chat_id, [(sticker["custom_emoji_id"], sticker.get("emoji") or "✨")], "ایموجی پریمیوم:")
        return

    # لینک پک
    m = PACK_LINK_RE.search(text)
    if m:
        await process_pack(session, chat_id, m.group(1))
        return

    # ایموجی پریمیوم داخل متن
    entities = msg.get("entities") or msg.get("caption_entities") or []
    custom_entities = [e for e in entities if e.get("type") == "custom_emoji"]
    if custom_entities and text:
        items = []
        for e in custom_entities:
            eid = e.get("custom_emoji_id")
            if eid:
                items.append((eid, utf16_slice(text, e.get("offset", 0), e.get("length", 0))))
        if items:
            await send_chunked(session, chat_id, items, "ایموجی‌های پریمیوم:")
            del items
            gc.collect()
            return

    await send_text(session, chat_id, "❌ ایموجی پریمیوم یا لینک معتبر t.me/addemoji/... پیدا نشد.")


async def main():
    offset = 0
    timeout = aiohttp.ClientTimeout(total=40)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            await api_call(session, "deleteWebhook", {"drop_pending_updates": True})
        except Exception:
            pass

        while True:
            try:
                res = await api_call(session, "getUpdates", {
                    "offset": offset,
                    "timeout": 25,
                    "limit": 20,
                    "allowed_updates": ["message"],
                })
                if res.get("ok"):
                    for upd in res.get("result", []):
                        offset = upd["update_id"] + 1
                        try:
                            await handle_update(session, upd)
                        except Exception as exc:
                            logging.warning("Update error: %s", exc)
                        finally:
                            del upd
                    gc.collect()
                else:
                    await asyncio.sleep(3)
            except Exception as exc:
                logging.warning("Polling error: %s", exc)
                await asyncio.sleep(3)


if __name__ == "__main__":
    asyncio.run(main())
