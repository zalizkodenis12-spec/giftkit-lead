import asyncio
import datetime
import random
import time
from telethon.errors import FloodWaitError, ChatWriteForbiddenError, UserBannedInChannelError
from database import get_conn, get_settings, get_recent_outgoing, add_log, get_today_stats
from security import sanitize_error
from agent.llm import generate_text
from agent.tg_client import (
    read_recent_messages,
    send_chat_message,
    send_channel_comment,
    send_subtle_reaction,
    ensure_connected,
)


class HumanScheduler:
    def __init__(self):
        self.status_text = "Paused"
        self.next_run_ts = 0
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self._session_lock = asyncio.Lock()

    def start(self):
        if self._task and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop())

    def stop(self):
        self._stop_event.set()
        self.status_text = "Paused"

    def _in_sleep_window(self, settings: dict) -> bool:
        h = datetime.datetime.now().hour
        s, e = int(settings["sleep_start_hour"]), int(settings["sleep_end_hour"])
        if s < e:
            return s <= h < e
        return h >= s or h < e

    async def _process_active_threads(self, settings: dict):
        now = int(time.time())
        with get_conn() as conn:
            threads = conn.execute(
                "SELECT * FROM threads WHERE active = 1 ORDER BY updated_ts DESC LIMIT 10"
            ).fetchall()

        for th in threads:
            if self._stop_event.is_set():
                break
            if now - th["updated_ts"] > 43200 or th["turns_used"] >= th["max_turns"]:
                with get_conn() as conn:
                    conn.execute("UPDATE threads SET active = 0 WHERE id = ?", (th["id"],))
                continue

            stats = get_today_stats()
            if stats["replies"] >= int(settings["max_replies_day"]):
                break

            try:
                recent = await read_recent_messages(th["chat_username"], limit=15)
                reply_msg = next(
                    (m for m in recent if m["reply_to_msg_id"] == th["last_msg_id"]),
                    None,
                )
                if not reply_msg:
                    continue

                allow_mention = (
                    stats["mentions"] < int(settings["max_mentions_day"])
                    and random.randint(1, 100) <= int(settings["mention_chance_pct"])
                )
                ctx = (
                    f"твоя минула репліка: {th['bot_last_reply']}\n"
                    f"співрозмовник відповів: {reply_msg['text']}"
                )
                out, mentioned = await generate_text(
                    mode="thread",
                    context_text=ctx,
                    system_prompt=settings["system_prompt"],
                    recent_outgoing=get_recent_outgoing(20),
                    allow_bot_mention=allow_mention,
                )
                if out:
                    sent_id = await send_chat_message(th["chat_username"], out, reply_to=reply_msg["id"])
                    if sent_id:
                        add_log(th["chat_username"], "thread", reply_msg["text"], out, mentioned)
                        new_turns = th["turns_used"] + 1
                        active = 1 if new_turns < th["max_turns"] else 0
                        with get_conn() as conn:
                            conn.execute(
                                """UPDATE threads
                                   SET last_msg_id = ?, last_msg_text = ?, bot_last_reply = ?,
                                       turns_used = ?, active = ?, updated_ts = ?
                                   WHERE id = ?""",
                                (sent_id, reply_msg["text"], out, new_turns, active, int(time.time()), th["id"]),
                            )
                        if settings.get("enable_reactions") and random.random() < 0.45:
                            await send_subtle_reaction(th["chat_username"], reply_msg["id"])
                        await asyncio.sleep(random.uniform(25, 65))
            except FloodWaitError as e:
                wait_s = min(int(e.seconds) + 10, 900)
                self.status_text = f"FloodWait ({wait_s}s)"
                add_log(th["chat_username"], "floodwait", f"Pause {wait_s}s", "", False)
                await asyncio.sleep(wait_s)
                break
            except Exception as e:
                add_log(th["chat_username"], "error", sanitize_error(e), "", False)

    async def run_single_session(self):
        if self._session_lock.locked():
            return

        async with self._session_lock:
            settings = get_settings()
            if not await ensure_connected():
                self.status_text = "TG не підключено (перевір TG_STRING_SESSION)"
                return

            self.status_text = "Online (активні діалоги)"
            await self._process_active_threads(settings)

            now = int(time.time())
            chat_cd = int(settings["chat_cooldown_min"]) * 60
            with get_conn() as conn:
                total_enabled = conn.execute("SELECT COUNT(*) FROM chats WHERE enabled = 1").fetchone()[0]
                sources = conn.execute(
                    "SELECT * FROM chats WHERE enabled = 1 AND last_used_ts < ?",
                    (now - chat_cd,),
                ).fetchall()

            if total_enabled == 0:
                self.status_text = "Додай чати в Джерела"
                return
            if not sources:
                self.status_text = "Cooldown (чати опрацьовані)"
                return

            roll = random.random()
            if roll < 0.45:
                batch_size = min(len(sources), random.randint(2, 4))
                label = "Short"
            elif roll < 0.85:
                batch_size = min(len(sources), random.randint(7, 12))
                label = "Medium"
            else:
                batch_size = min(len(sources), random.randint(15, 20))
                label = "Deep"

            chosen = random.sample(list(sources), batch_size)
            self.status_text = f"Online ({label}, {batch_size})"

            for src in chosen:
                if self._stop_event.is_set():
                    break

                username = src["username"]
                kind = src["kind"]
                stats = get_today_stats()

                if kind == "channel" and stats["comments"] >= int(settings["max_comments_day"]):
                    continue
                if kind == "chat" and stats["replies"] >= int(settings["max_replies_day"]):
                    continue

                try:
                    recent_msgs = await read_recent_messages(username, limit=12)
                    if not recent_msgs:
                        continue

                    context_text = "\n".join(m["text"] for m in recent_msgs[-6:])
                    recent_out = get_recent_outgoing(20)

                    allow_mention = (
                        kind == "chat"
                        and stats["mentions"] < int(settings["max_mentions_day"])
                        and random.randint(1, 100) <= int(settings["mention_chance_pct"])
                    )

                    do_topic = (
                        kind == "chat"
                        and stats["topics"] < int(settings["max_topic_starts_day"])
                        and random.random() < 0.25
                    )

                    sent_ok = False
                    if do_topic:
                        cooldown = int(settings["topic_cooldown_hours"]) * 3600
                        cutoff = int(time.time()) - cooldown
                        with get_conn() as conn:
                            topic = conn.execute(
                                "SELECT * FROM topics WHERE enabled = 1 AND last_used_ts < ? ORDER BY RANDOM() LIMIT 1",
                                (cutoff,),
                            ).fetchone()
                        if topic:
                            out, mentioned = await generate_text(
                                mode="topic",
                                context_text=context_text,
                                system_prompt=settings["system_prompt"],
                                recent_outgoing=recent_out,
                                allow_bot_mention=allow_mention,
                                topic_hint=topic["title"],
                            )
                            if out:
                                msg_id = await send_chat_message(username, out)
                                if msg_id:
                                    sent_ok = True
                                    add_log(username, "topic", topic["title"], out, mentioned)
                                    with get_conn() as conn:
                                        conn.execute(
                                            "UPDATE topics SET last_used_ts = ? WHERE id = ?",
                                            (int(time.time()), topic["id"]),
                                        )
                                        conn.execute(
                                            """INSERT INTO threads (chat_username, root_msg_id, last_msg_id, last_msg_text, bot_last_reply, turns_used, max_turns, active, updated_ts)
                                               VALUES (?, ?, ?, ?, ?, 1, ?, 1, ?)""",
                                            (username, msg_id, msg_id, topic["title"], out, int(settings["max_thread_turns"]), int(time.time())),
                                        )
                    else:
                        mode = "comment" if kind == "channel" else "reply"
                        target = recent_msgs[-1]
                        out, mentioned = await generate_text(
                            mode=mode,
                            context_text=context_text,
                            system_prompt=settings["system_prompt"],
                            recent_outgoing=recent_out,
                            allow_bot_mention=allow_mention if kind == "chat" else False,
                        )
                        if out:
                            if kind == "channel":
                                msg_id = await send_channel_comment(username, target["id"], out)
                            else:
                                msg_id = await send_chat_message(username, out, reply_to=target["id"])

                            if msg_id:
                                sent_ok = True
                                add_log(username, mode, target["text"], out, mentioned)
                                if kind == "chat":
                                    with get_conn() as conn:
                                        conn.execute(
                                            """INSERT INTO threads (chat_username, root_msg_id, last_msg_id, last_msg_text, bot_last_reply, turns_used, max_turns, active, updated_ts)
                                               VALUES (?, ?, ?, ?, ?, 1, ?, 1, ?)""",
                                            (username, msg_id, msg_id, target["text"], out, int(settings["max_thread_turns"]), int(time.time())),
                                        )

                        if settings.get("enable_reactions") and random.random() < 0.35:
                            await send_subtle_reaction(username, target["id"])

                    if sent_ok:
                        with get_conn() as conn:
                            conn.execute(
                                "UPDATE chats SET last_used_ts = ? WHERE id = ?",
                                (int(time.time()), src["id"]),
                            )

                    await asyncio.sleep(random.uniform(35, 115))

                except FloodWaitError as e:
                    wait_s = min(int(e.seconds) + 15, 1200)
                    self.status_text = f"FloodWait ({wait_s}s)"
                    add_log(username, "floodwait", f"Telegram limit: pause {wait_s}s", "", False)
                    await asyncio.sleep(wait_s)
                    break
                except (ChatWriteForbiddenError, UserBannedInChannelError):
                    with get_conn() as conn:
                        conn.execute("UPDATE chats SET enabled = 0 WHERE id = ?", (src["id"],))
                    add_log(username, "disabled", "Немає прав писати (авто-вимкнено)", "", False)
                except Exception as e:
                    add_log(username, "error", sanitize_error(e), "", False)

            self.status_text = "Idle"

    async def _loop(self):
        while not self._stop_event.is_set():
            settings = get_settings()
            if not settings["running"]:
                self.status_text = "Paused"
                await asyncio.sleep(5)
                continue

            if self._in_sleep_window(settings):
                self.status_text = "Sleeping (ніч)"
                await asyncio.sleep(300)
                continue

            await self.run_single_session()
            lo, hi = sorted([max(1, int(settings["min_pause_min"])), max(1, int(settings["max_pause_min"]))])
            wait_min = random.randint(lo, hi)
            self.next_run_ts = int(time.time()) + wait_min * 60
            self.status_text = f"Resting ({wait_min} хв)"
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=wait_min * 60)
            except asyncio.TimeoutError:
                pass


scheduler = HumanScheduler()
