import os
import secrets
from dotenv import load_dotenv

load_dotenv()

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "ChangeMe_StrongPass_2026!")
ALLOWED_ORIGIN = os.getenv("ALLOWED_ORIGIN", "*")
SESSION_SECRET = os.getenv("SESSION_SECRET", "") or secrets.token_hex(32)

TG_API_ID = int(os.getenv("TG_API_ID", "0"))
TG_API_HASH = os.getenv("TG_API_HASH", "")
TG_STRING_SESSION = os.getenv("TG_STRING_SESSION", "").strip()

LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
LLM_FALLBACK_MODEL = os.getenv("LLM_FALLBACK_MODEL", "gemini-flash-lite-latest")

BOT_USERNAME = os.getenv("BOT_USERNAME", "@GiftKit_app")

DEFAULT_SETTINGS = {
    "running": False,
    "sleep_start_hour": 1,
    "sleep_end_hour": 8,
    "min_pause_min": 60,
    "max_pause_min": 180,
    "chat_cooldown_min": 90,
    "mention_chance_pct": 18,
    "max_comments_day": 25,
    "max_replies_day": 25,
    "max_mentions_day": 5,
    "max_topic_starts_day": 5,
    "topic_cooldown_hours": 48,
    "max_thread_turns": 4,
    "enable_reactions": True,
    "system_prompt": (
        "ти звичайний хлопець який торгує і фліпає Telegram Gifts та TON NFT. "
        "пиши максимально живо, з маленької літери, без крапки в кінці, коротко (5-18 слів). "
        "ніякої канцелярщини, ніяких фраз типу 'цікава думка', 'повністю згоден', 'рекомендую'. "
        "підлаштовуйся під мову чату (українська або російська) і відповідай строго по суті контексту."
    ),
}
