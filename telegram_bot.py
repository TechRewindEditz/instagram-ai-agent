"""Telegram long-polling worker for the Instagram strategy assistant."""

import json
import os
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import main as agent


class TelegramAPIError(RuntimeError):
    """Raised when Telegram returns an API or transport error."""


HELP_TEXT = (
    "Instagram AI assistant commands:\n"
    "/content - Generate a Reel idea\n"
    "/analytics <JSON> - Review metrics you provide\n"
    "/dm <message> - Classify a DM and draft a reply\n"
    "/calendar - Create a seven-day content plan\n"
    "/id - Show your Telegram user ID"
)


class TelegramBot:
    def __init__(self, token: str, allowed_user_ids: set[int]) -> None:
        self.api_url = f"https://api.telegram.org/bot{token}"
        self.allowed_user_ids = allowed_user_ids
        self.offset: int | None = None

    def api(self, method: str, payload: dict) -> object:
        request = Request(
            f"{self.api_url}/{method}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=40) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            raise TelegramAPIError(f"Telegram API returned HTTP {exc.code}.") from exc
        except URLError as exc:
            raise TelegramAPIError(f"Could not reach Telegram API: {exc.reason}") from exc
        except json.JSONDecodeError as exc:
            raise TelegramAPIError("Telegram API returned invalid JSON.") from exc
        if not isinstance(result, dict) or not result.get("ok"):
            description = result.get("description", "unknown Telegram API error")
            raise TelegramAPIError(f"Telegram API error: {description}")
        return result.get("result")

    def send_message(self, chat_id: int, text: str) -> None:
        for start in range(0, len(text), 3900):
            self.api(
                "sendMessage",
                {"chat_id": chat_id, "text": text[start : start + 3900]},
            )

    def handle_update(self, update: dict) -> None:
        message = update.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("text"), str):
            return

        chat = message.get("chat", {})
        sender = message.get("from", {})
        chat_id = chat.get("id")
        user_id = sender.get("id")
        if not isinstance(chat_id, int) or not isinstance(user_id, int):
            return
        if chat.get("type") != "private":
            self.send_message(chat_id, "For privacy, please use this bot in a private chat.")
            return

        parts = message["text"].strip().split(maxsplit=1)
        command = parts[0].split("@", 1)[0].lower() if parts else ""
        argument = parts[1].strip() if len(parts) > 1 else ""
        if command in {"/start", "/id"}:
            self.send_message(
                chat_id,
                f"Your Telegram user ID is {user_id}.\n"
                "Add this ID to TELEGRAM_ALLOWED_USER_IDS on your hosting platform, "
                "then restart the bot to enable AI commands.\n\n"
                f"{HELP_TEXT}",
            )
            return
        if command == "/help":
            self.send_message(chat_id, HELP_TEXT)
            return
        if user_id not in self.allowed_user_ids:
            self.send_message(
                chat_id,
                "This account is not authorized to use AI commands. "
                "Ask the bot owner to add your Telegram user ID to "
                "TELEGRAM_ALLOWED_USER_IDS.",
            )
            return

        task_by_command = {
            "/content": "content",
            "/analytics": "analytics",
            "/dm": "dm",
            "/calendar": "calendar",
        }
        task = task_by_command.get(command)
        if task is None:
            self.send_message(chat_id, HELP_TEXT)
            return
        if task in {"analytics", "dm"} and not argument:
            usage = (
                '/analytics {"reach": 1200, "saves": 30, "shares": 12}'
                if task == "analytics"
                else "/dm Is your team open to a paid partnership?"
            )
            self.send_message(chat_id, f"Please include input. Example:\n{usage}")
            return
        if task == "analytics":
            try:
                metrics = json.loads(argument)
            except json.JSONDecodeError:
                self.send_message(chat_id, "Analytics input must be valid JSON.")
                return
            if not isinstance(metrics, dict):
                self.send_message(chat_id, "Analytics input must be a JSON object.")
                return
            argument = json.dumps(metrics, ensure_ascii=False)

        try:
            result = agent.generate(task, argument or None)
        except (OSError, ValueError, RuntimeError) as exc:
            self.send_message(chat_id, f"Could not complete the request: {exc}")
            return
        self.send_message(
            chat_id,
            json.dumps(result, ensure_ascii=False, indent=2),
        )

    def run(self) -> None:
        delay = 1
        while True:
            try:
                updates = self.api(
                    "getUpdates",
                    {
                        "offset": self.offset,
                        "timeout": 30,
                        "allowed_updates": ["message"],
                    },
                )
            except TelegramAPIError as exc:
                print(f"Telegram polling failed: {exc}", file=sys.stderr)
                time.sleep(delay)
                delay = min(delay * 2, 30)
                continue

            delay = 1
            if not isinstance(updates, list):
                raise TelegramAPIError("Telegram returned an invalid updates list.")
            for update in updates:
                if not isinstance(update, dict):
                    continue
                update_id = update.get("update_id")
                if isinstance(update_id, int):
                    self.offset = update_id + 1
                try:
                    self.handle_update(update)
                except TelegramAPIError as exc:
                    print(f"Could not process Telegram update: {exc}", file=sys.stderr)


def parse_allowed_user_ids(value: str) -> set[int]:
    if not value.strip():
        return set()
    try:
        user_ids = {int(item.strip()) for item in value.split(",") if item.strip()}
    except ValueError as exc:
        raise ValueError("TELEGRAM_ALLOWED_USER_IDS must be comma-separated integers.") from exc
    if not user_ids or any(user_id <= 0 for user_id in user_ids):
        raise ValueError("TELEGRAM_ALLOWED_USER_IDS must contain positive user IDs.")
    return user_ids


def main() -> int:
    agent.load_env()
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        print("Error: TELEGRAM_BOT_TOKEN is not configured.", file=sys.stderr)
        return 1
    try:
        allowed_user_ids = parse_allowed_user_ids(
            os.getenv("TELEGRAM_ALLOWED_USER_IDS", "")
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if not allowed_user_ids:
        print(
            "No authorized users configured. Send /id to the bot, then set "
            "TELEGRAM_ALLOWED_USER_IDS in the host environment.",
            file=sys.stderr,
        )
    try:
        TelegramBot(token, allowed_user_ids).run()
    except KeyboardInterrupt:
        return 0
    except TelegramAPIError as exc:
        print(f"Bot stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
