import random
from openai import AsyncOpenAI
from config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_FALLBACK_MODEL, BOT_USERNAME

PERSONAS = [
    "ультра-коротко і розслаблено (3-7 слів, як з телефону на ходу)",
    "допитливий трейдер, ставиш просте живе зустрічне питання",
    "спокійний практик, згадуєш флор, об'єм або комісію по-свійськи",
    "на легкому вайбі, підтримуєш або злегка скептично коментуєш думку",
    "як знайомий з чату, ділишся коротким спостереженням з власного досвіду",
]

BANNED_PHRASES = [
    "цікава думка",
    "интересная мысль",
    "повністю згоден",
    "полностью согласен",
    "рекомендую звернути увагу",
    "рекомендую обратить внимание",
    "корисний інструмент",
    "полезный инструмент",
    "чудове питання",
    "отличный вопрос",
    "як штучний інтелект",
    "как искусственный интеллект",
    "бажаю успіхів",
    "удачи в торгах",
]

client = AsyncOpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL, timeout=25.0) if LLM_API_KEY else None


async def _call_model(model: str, system_msg: str, user_msg: str) -> str:
    resp = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.92,
        max_tokens=90,
    )
    return (resp.choices[0].message.content or "").strip()


async def generate_text(
    mode: str,
    context_text: str,
    system_prompt: str,
    recent_outgoing: list[str],
    allow_bot_mention: bool = False,
    topic_hint: str = "",
) -> tuple[str, bool]:
    if client is None:
        return "", False

    persona = random.choice(PERSONAS)
    anti_repeat = "\n".join(f"- {t}" for t in recent_outgoing[:15]) or "немає"

    mention_rule = (
        f"якщо це прямо доречно по темі (питають про ціну, флор, ріст, комісію або де чекнути), "
        f"нативно згадай {BOT_USERNAME} (або 'гіфткіт') без рекламного тону."
        if allow_bot_mention
        else f"категорично НЕ згадуй {BOT_USERNAME}, гіфткіт, жодного бота, додатка чи лінка."
    )

    if mode == "topic":
        task = f"придумай один максимально природний вкид теми в чат на основі ідеї: '{topic_hint}'. задай коротке питання учасникам."
    elif mode == "comment":
        task = "напиши короткий живий комент під цим постом у каналі без жодної реклами і посилань."
    elif mode == "thread":
        task = "продовж діалог і відповідай конкретно на останню репліку співрозмовника."
    else:
        task = "відповідай у діалог як звичайний учасник чату, коротко і по ділу."

    full_prompt = (
        f"{system_prompt}\n"
        f"настрій на це повідомлення: {persona}.\n"
        f"завдання: {task}\n"
        f"{mention_rule}\n"
        f"заборонені фрази: {', '.join(BANNED_PHRASES)}.\n"
        f"не повторюй ці конструкції та слова (anti-repeat):\n{anti_repeat}\n"
        "поверни ТІЛЬКИ готовий текст повідомлення, без лапок, без префіксів, без емодзі."
    )

    user_msg = context_text or "почни коротку розмову"

    try:
        raw = await _call_model(LLM_MODEL, full_prompt, user_msg)
    except Exception:
        if LLM_FALLBACK_MODEL and LLM_FALLBACK_MODEL != LLM_MODEL:
            raw = await _call_model(LLM_FALLBACK_MODEL, full_prompt, user_msg)
        else:
            raise

    text = raw.strip().strip('"').strip("'").replace("\n", " ").strip()
    if text.endswith("."):
        text = text[:-1]

    lower = text.lower()
    mentioned = (
        (BOT_USERNAME.lower() in lower)
        or ("гіфткіт" in lower)
        or ("гифткит" in lower)
        or ("giftkit" in lower)
    )
    if mentioned and not allow_bot_mention:
        return "", False

    return text, mentioned
