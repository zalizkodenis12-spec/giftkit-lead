import datetime
import json
import sqlite3
import time
from pathlib import Path
from config import DEFAULT_SETTINGS

DB_PATH = Path("giftkit_agent.db")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=10000;")
    return conn


def init_db():
    with get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            CREATE TABLE IF NOT EXISTS chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                kind TEXT DEFAULT 'chat',
                enabled INTEGER DEFAULT 1,
                last_used_ts INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS topics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                category TEXT DEFAULT 'evergreen',
                enabled INTEGER DEFAULT 1,
                last_used_ts INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS threads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_username TEXT,
                root_msg_id INTEGER,
                last_msg_id INTEGER,
                last_msg_text TEXT,
                bot_last_reply TEXT,
                turns_used INTEGER DEFAULT 1,
                max_turns INTEGER DEFAULT 4,
                active INTEGER DEFAULT 1,
                updated_ts INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts INTEGER,
                chat_username TEXT,
                kind TEXT,
                incoming_text TEXT,
                outgoing_text TEXT,
                mentioned_bot INTEGER DEFAULT 0
            );
        """)
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (k, json.dumps(v, ensure_ascii=False)),
            )

        count = conn.execute("SELECT COUNT(*) FROM topics").fetchone()[0]
        if count == 0:
            starter_topics = [
                ("ріст конкретної моделі по флору — це норм вхід чи вже пізно", "dynamic"),
                ("просадка по популярних колекціях — хтось підбирає дно чи чекаєте нижче", "dynamic"),
                ("різниця цін між маркетами — реально виходить переганяти чи комісія з'їдає", "dynamic"),
                ("рідкісні фони та візерунки — є сенс переплачувати чи потім довго висить", "dynamic"),
                ("як ви рахуєте чистий плюс з урахуванням усіх комісій", "evergreen"),
                ("що краще щас — короткий фліп на 10% чи тримати пару сильних моделей", "evergreen"),
                ("у які колекції взагалі дивитесь якби щас докидали бюджет", "evergreen"),
                ("найпереоціненіша колекція на вашу думку", "evergreen"),
            ]
            conn.executemany(
                "INSERT INTO topics (title, category) VALUES (?, ?)", starter_topics
            )


def get_settings() -> dict:
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    data = dict(DEFAULT_SETTINGS)
    for r in rows:
        data[r["key"]] = json.loads(r["value"])
    return data


def update_settings(patch: dict):
    allowed_keys = set(DEFAULT_SETTINGS.keys())
    with get_conn() as conn:
        for k, v in patch.items():
            if k not in allowed_keys:
                continue
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (k, json.dumps(v, ensure_ascii=False)),
            )


def get_recent_outgoing(limit: int = 20) -> list[str]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT outgoing_text FROM logs WHERE outgoing_text != '' ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [r["outgoing_text"] for r in rows]


def add_log(chat_username: str, kind: str, incoming: str, outgoing: str, mentioned: bool):
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO logs (ts, chat_username, kind, incoming_text, outgoing_text, mentioned_bot)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (int(time.time()), chat_username, kind, incoming[:400], outgoing[:400], int(mentioned)),
        )


def _local_day_start_ts() -> int:
    now = datetime.datetime.now()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return int(midnight.timestamp())


def get_today_stats() -> dict:
    start_ts = _local_day_start_ts()
    with get_conn() as conn:
        comments = conn.execute(
            "SELECT COUNT(*) FROM logs WHERE kind = 'comment' AND ts >= ?", (start_ts,)
        ).fetchone()[0]
        replies = conn.execute(
            "SELECT COUNT(*) FROM logs WHERE kind IN ('reply', 'thread') AND ts >= ?", (start_ts,)
        ).fetchone()[0]
        topics = conn.execute(
            "SELECT COUNT(*) FROM logs WHERE kind = 'topic' AND ts >= ?", (start_ts,)
        ).fetchone()[0]
        mentions = conn.execute(
            "SELECT COUNT(*) FROM logs WHERE mentioned_bot = 1 AND ts >= ?", (start_ts,)
        ).fetchone()[0]
    return {"comments": comments, "replies": replies, "topics": topics, "mentions": mentions}
