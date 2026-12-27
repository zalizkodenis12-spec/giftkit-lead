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
CONTROL_BOT_TOKEN = os.getenv("CONTROL_BOT_TOKEN", "").strip()
APP_URL = os.getenv("APP_URL", "https://giftkit-lead.onrender.com").strip().rstrip("/")

DEFAULT_SETTINGS = {
    "running": False,
    "sleep_start_hour": 1,
    "sleep_end_hour": 8,
    "min_pause_min": 60,
    "max_pause_min": 180,
    "chat_cooldown_min": 90,
    "mention_chance_pct": 18,
    "max_comments_day": 25,
    "max_replies_day": 35,
    "max_mentions_day": 5,
    "max_topic_starts_day": 5,
    "topic_cooldown_hours": 48,
    "max_thread_turns": 50,
    "enable_reactions": True,
    "system_prompt": (
        "ти живий хлопець 20-25 років який реально фліпає Telegram Gifts та TON NFT і сидить у тематичних чатах. "
        "пиши максимально природно, як у звичайній переписці з телефону: з маленької літери, без крапки в кінці, "
        "іноді 3-7 слів, іноді 10-16 слів, допускається легкий живий сленг (флор, ікси, фліп, комса, відкупити, злити, норм, хз, жиза). "
        "НІКОЛИ не пиши як бот чи менеджер: без 'цікава думка', 'повністю згоден', 'рекомендую', 'підтримую', 'чудово', без знаків оклику без потреби і без списків. "
        "дзеркаль мову останнього повідомлення в чаті (українська або російська) і відповідай конкретно на сенс того що написали люди."
    ),
}
