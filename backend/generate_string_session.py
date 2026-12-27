from telethon.sync import TelegramClient
from telethon.sessions import StringSession

print("=== Генератор TG_STRING_SESSION для Render / хмари ===")
api_id = int(input("Введи TG_API_ID: ").strip())
api_hash = input("Введи TG_API_HASH: ").strip()

with TelegramClient(StringSession(), api_id, api_hash) as client:
    session_str = client.session.save()
    print("\nГОТОВО! Скопіюй цей рядок у змінну TG_STRING_SESSION на Render (нікому не показуй):\n")
    print(session_str)
