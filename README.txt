GiftKit Agent v3 — Деплой у Telegram Mini App (GitHub + Vercel + Render.com)

ЧОМУ 2 ПАПКИ (frontend + backend):
- Vercel — це serverless, він не може крутити Telethon 24/7 у фоні.
- Тому frontend/ деплоїться на Vercel (відкривається як Telegram Mini App прямо в ТГ).
- А backend/ деплоїться на Render.com (або будь-який VPS), де 24/7 крутиться Telethon + ШІ.

ПОКРОКОВИЙ ДЕПЛОЙ:

1. ЗГЕНЕРУЙ TG_STRING_SESSION (1 раз локально на ПК):
   - pip install telethon
   - python backend/generate_string_session.py
   - Скопіюй виданий рядок (це твоя сесія без файлів .session — на GitHub нічого не потрапить).

2. ЗАЛИЙ НА GITHUB:
   - Створи ПРИВАТНИЙ репозиторій на GitHub і запуш туди папку giftkit-agent-v3.
   - Усі секрети (.env, .db, .session) вже в .gitignore.

3. ЗАДЕПЛОЙ FRONTEND НА VERCEL (Mini App):
   - У Vercel -> Add New Project -> вибери цей GitHub-репозиторій.
   - Root Directory вкажи: frontend
   - Натисни Deploy -> отримаєш URL виду https://your-app.vercel.app

4. ЗАДЕПЛОЙ BACKEND НА RENDER.COM:
   - У Render -> New Web Service -> підключи той самий GitHub-репозиторій.
   - Root Directory вкажи: backend
   - Build Command: pip install -r requirements.txt
   - Start Command: uvicorn main:app --host 0.0.0.0 --port $PORT
   - У вкладці Environment додай змінні з backend/.env.example:
     ADMIN_PASSWORD, ALLOWED_ORIGIN (твій URL з Vercel!), SESSION_SECRET,
     TG_API_ID, TG_API_HASH, TG_STRING_SESSION, LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, BOT_USERNAME=@GiftKit_app

5. ПІДКЛЮЧИ ЯК TELEGRAM MINI APP:
   - Зайди в @BotFather -> /mybots -> вибери свого адмін-бота (або створи окремого приватного бота для себе) -> Bot Settings -> Menu Button -> Configure menu button -> встав URL з Vercel.
   - Відкриваєш Mini App прямо в Telegram, вводиш URL бекенду з Render + свій пароль і керуєш усім з телефону!
