import asyncio
import random
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl.functions.messages import SendReactionRequest
from telethon.tl.types import ReactionEmoji
from config import TG_API_ID, TG_API_HASH, TG_STRING_SESSION

tg = (
    TelegramClient(StringSession(TG_STRING_SESSION), TG_API_ID, TG_API_HASH)
    if TG_API_ID and TG_API_HASH and TG_STRING_SESSION
    else None
)


async def ensure_connected() -> bool:
    if tg is None:
        return False
    if not tg.is_connected():
        await tg.connect()
    return await tg.is_user_authorized()


async def get_account_info() -> dict:
    if not await ensure_connected():
        return {"connected": False, "label": "Не підключено"}
    me = await tg.get_me()
    if not me:
        return {"connected": False, "label": "Не підключено"}
    uname = f"@{me.username}" if me.username else (me.first_name or "TG Account")
    return {"connected": True, "label": uname}


async def read_recent_messages(chat_username: str, limit: int = 12) -> list[dict]:
    if not await ensure_connected():
        return []
    entity = await tg.get_entity(chat_username)
    msgs = []
    async for m in tg.iter_messages(entity, limit=limit):
        if m.text and not m.out:
            msgs.append({
                "id": m.id,
                "text": m.text,
                "reply_to_msg_id": m.reply_to_msg_id,
            })
    return list(reversed(msgs))


async def send_chat_message(chat_username: str, text: str, reply_to: int | None = None) -> int | None:
    if not await ensure_connected():
        return None
    entity = await tg.get_entity(chat_username)
    async with tg.action(entity, "typing"):
        await asyncio.sleep(random.uniform(2.5, 6.5))
    sent = await tg.send_message(entity, text, reply_to=reply_to)
    return sent.id


async def send_channel_comment(channel_username: str, post_id: int, text: str) -> int | None:
    if not await ensure_connected():
        return None
    entity = await tg.get_entity(channel_username)
    await asyncio.sleep(random.uniform(3.0, 7.0))
    sent = await tg.send_message(entity, text, comment_to=post_id)
    return sent.id


async def send_subtle_reaction(chat_username: str, msg_id: int):
    if not await ensure_connected():
        return
    try:
        entity = await tg.get_entity(chat_username)
        emoji = random.choice(["👍", "🔥", "👀"])
        await tg(SendReactionRequest(
            peer=entity,
            msg_id=msg_id,
            reaction=[ReactionEmoji(emoticon=emoji)],
        ))
    except Exception:
        pass
