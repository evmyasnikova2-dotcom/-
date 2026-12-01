import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any

import aiohttp
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("1780245313:98NNAvvZhaJ6VC2bd3CU_f529xOkMUm63MD", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or "0")
API_BASE = os.getenv("API_BASE", "https://nyxgram.new.tg").rstrip("/")
POLL_SECONDS = max(10, int(os.getenv("POLL_SECONDS", "30")))
STATE_FILE = Path(os.getenv("STATE_FILE", "data/gifts_state.json"))

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(message)s",
)
log = logging.getLogger("nyxgiftwatcher")

if not TOKEN:
    raise SystemExit("Set NYXGRAM_BOT_TOKEN in .env first.")
if ADMIN_ID <= 0:
    raise SystemExit("Set ADMIN_ID in .env (your NyxGram numeric user ID).")

API_ROOT = f"{API_BASE}/bot{TOKEN}"


class NyxAPI:
    def __init__(self, session: aiohttp.ClientSession):
        self.session = session

    async def call(self, method: str, payload: dict | None = None) -> Any:
        url = f"{API_ROOT}/{method}"
        async with self.session.post(url, json=payload or {}) as response:
            data = await response.json(content_type=None)
            if response.status >= 400 or not data.get("ok"):
                raise RuntimeError(f"{method}: HTTP {response.status} / {data}")
            return data.get("result")

    async def send(self, chat_id: int, text: str) -> None:
        await self.call("sendMessage", {"chat_id": chat_id, "text": text})

    async def gifts(self) -> list[dict]:
        result = await self.call("getAvailableGifts")
        if isinstance(result, dict):
            gifts = result.get("gifts", [])
        elif isinstance(result, list):
            gifts = result
        else:
            gifts = []
        return gifts if isinstance(gifts, list) else []


def gift_key(gift: dict) -> str:
    # Prefer stable identifiers, falling back to a compact JSON representation.
    for field in ("id", "gift_id", "name", "sticker", "star_count"):
        value = gift.get(field)
        if value is not None:
            return str(value)
    return json.dumps(gift, sort_keys=True, ensure_ascii=False)


def gift_title(gift: dict) -> str:
    title = gift.get("title") or gift.get("name") or gift.get("id") or gift.get("gift_id")
    if title is None:
        title = "Gift"
    details = []
    for field, label in (("star_count", "⭐"), ("price", "price"), ("total_count", "supply")):
        value = gift.get(field)
        if value is not None:
            details.append(f"{label}: {value}")
    return str(title) + (f" ({', '.join(details)})" if details else "")


def load_state() -> set[str]:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return set(data.get("gift_keys", []))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return set()


def save_state(keys: set[str]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(
        json.dumps({"gift_keys": sorted(keys)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


async def handle_updates(api: NyxAPI, session: aiohttp.ClientSession) -> None:
    offset = 0
    while True:
        try:
            updates = await api.call(
                "getUpdates",
                {"offset": offset, "timeout": 25, "allowed_updates": ["message"]},
            )
            for update in updates or []:
                offset = max(offset, int(update.get("update_id", 0)) + 1)
                message = update.get("message") or {}
                chat = message.get("chat") or {}
                sender = message.get("from") or {}
                chat_id = chat.get("id")
                user_id = sender.get("id")
                text = (message.get("text") or "").strip()

                if text.startswith("/id"):
                    if chat_id:
                        await api.send(chat_id, f"Твой NyxGram ID: {user_id}")
                    continue

                if user_id != ADMIN_ID or chat_id != ADMIN_ID:
                    if chat_id:
                        try:
                            await api.send(chat_id, "Этот бот настроен для личного использования. Узнать свой ID: /id")
                        except Exception:
                            pass
                    continue

                if text.startswith("/start") or text.startswith("/help"):
                    await api.send(
                        ADMIN_ID,
                        "🎁 NyxGiftWatcher запущен.\n\n"
                        "/status — состояние мониторинга\n"
                        "/check — проверить подарки прямо сейчас\n"
                        "/help — помощь\n\n"
                        "Бот только уведомляет о новых подарках; никаких покупок не делает.",
                    )
                elif text.startswith("/status"):
                    await api.send(
                        ADMIN_ID,
                        f"🟢 Мониторинг активен.\nИнтервал: {POLL_SECONDS} сек.\n"
                        f"API: {API_BASE}",
                    )
                elif text.startswith("/check"):
                    try:
                        gifts = await api.gifts()
                        await api.send(ADMIN_ID, f"🎁 Сейчас API вернул подарков: {len(gifts)}.")
                    except Exception as exc:
                        await api.send(ADMIN_ID, f"⚠️ Проверка не удалась: {exc}")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("Update polling error: %s", exc)
            await asyncio.sleep(3)


async def watch_gifts(api: NyxAPI) -> None:
    known = load_state()
    initialized = bool(known)

    while True:
        try:
            gifts = await api.gifts()
            current = {gift_key(g) for g in gifts if isinstance(g, dict)}

            # First run stores baseline instead of sending a flood of alerts.
            if not initialized:
                save_state(current)
                known = current
                initialized = True
                log.info("Initial baseline saved: %d gifts", len(current))
            else:
                new_keys = current - known
                if new_keys:
                    new_gifts = [g for g in gifts if isinstance(g, dict) and gift_key(g) in new_keys]
                    lines = ["🆕 Обнаружены новые подарки NyxGram:", ""]
                    lines.extend(f"• {gift_title(g)}" for g in new_gifts[:30])
                    if len(new_gifts) > 30:
                        lines.append(f"…и ещё {len(new_gifts) - 30}")
                    lines.append("")
                    lines.append(f"Всего новых: {len(new_gifts)}")
                    await api.send(ADMIN_ID, "\n".join(lines))
                    log.info("New gifts detected: %d", len(new_gifts))

                # Keep state aligned in case gifts disappear and later return.
                known = current
                save_state(known)

        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("Gift watcher failed: %s", exc)

        await asyncio.sleep(POLL_SECONDS)


async def main() -> None:
    timeout = aiohttp.ClientTimeout(total=40)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        api = NyxAPI(session)
        me = await api.call("getMe")
        log.info("Started as @%s", me.get("username", "bot"))
        await api.send(ADMIN_ID, "🟢 NyxGiftWatcher запущен. Начальная база подарков будет сохранена.")
        tasks = [
            asyncio.create_task(handle_updates(api, session)),
            asyncio.create_task(watch_gifts(api)),
        ]
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Stopped.")
