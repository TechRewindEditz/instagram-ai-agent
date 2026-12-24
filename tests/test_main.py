import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import main
import telegram_bot
from tools import ig_graph_api


class MainTests(unittest.TestCase):
    def test_load_prompt_renders_config(self):
        prompt = main.load_prompt()
        self.assertIn("@example_creator", prompt)
        self.assertNotIn("{{", prompt)

    def test_generate_returns_json_object(self):
        payload = {
            "candidates": [
                {"content": {"parts": [{"text": '{"idea":"A short demo"}'}]}}
            ]
        }

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return None

            def read(self):
                return json.dumps(payload).encode("utf-8")

        with (
            patch("main.load_env"),
            patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}),
            patch("main.urlopen", return_value=FakeResponse()) as open_url,
        ):
            result = main.generate("content", None)
        request = open_url.call_args.args[0]
        self.assertEqual(request.get_header("X-goog-api-key"), "test-key")
        self.assertEqual(result, {"idea": "A short demo"})

    def test_generate_requires_api_key(self):
        with (
            patch("main.load_env"),
            patch.dict(os.environ, {}, clear=True),
            self.assertRaisesRegex(RuntimeError, "GEMINI_API_KEY"),
        ):
            main.generate("content", None)

    def test_generate_rejects_non_json_model_output(self):
        payload = {
            "candidates": [{"content": {"parts": [{"text": "not json"}]}}]
        }

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return None

            def read(self):
                return json.dumps(payload).encode("utf-8")

        with (
            patch("main.load_env"),
            patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}),
            patch("main.urlopen", return_value=FakeResponse()),
            self.assertRaisesRegex(RuntimeError, "not valid JSON"),
        ):
            main.generate("content", None)

    def test_config_must_be_a_json_object(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config.json").write_text("[]", encoding="utf-8")
            (root / "prompts").mkdir()
            (root / "prompts" / "master_prompt.md").write_text("", encoding="utf-8")
            with patch.object(main, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "JSON object"):
                    main.load_prompt()

    def test_graph_api_helper_reads_insights(self):
        payload = {"data": [{"name": "reach", "values": [{"value": 25}]}]}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return None

            def read(self):
                return json.dumps(payload).encode("utf-8")

        with (
            patch.object(ig_graph_api, "_load_env"),
            patch.dict(
                os.environ,
                {
                    "IG_ACCESS_TOKEN": "test-token",
                    "IG_GRAPH_API_VERSION": "v22.0",
                },
            ),
            patch("tools.ig_graph_api.urlopen", return_value=FakeResponse()) as open_url,
        ):
            result = ig_graph_api.get_media_insights("123456", ["reach"])
        request = open_url.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer test-token")
        self.assertIn("/123456/insights?metric=reach", request.full_url)
        self.assertEqual(result, payload)

    def test_parse_allowed_user_ids(self):
        self.assertEqual(
            telegram_bot.parse_allowed_user_ids("123, 456"),
            {123, 456},
        )
        with self.assertRaisesRegex(ValueError, "comma-separated integers"):
            telegram_bot.parse_allowed_user_ids("not-an-id")

    def test_telegram_rejects_ai_command_for_unlisted_user(self):
        bot = telegram_bot.TelegramBot("test-token", set())
        update = {
            "message": {
                "chat": {"id": 5, "type": "private"},
                "from": {"id": 123},
                "text": "/content",
            }
        }
        with (
            patch.object(bot, "send_message") as send_message,
            patch.object(telegram_bot.agent, "generate") as generate,
        ):
            bot.handle_update(update)
        send_message.assert_called_once()
        self.assertIn("not authorized", send_message.call_args.args[1])
        generate.assert_not_called()

    def test_telegram_routes_authorized_dm_to_generator(self):
        bot = telegram_bot.TelegramBot("test-token", {123})
        update = {
            "message": {
                "chat": {"id": 5, "type": "private"},
                "from": {"id": 123},
                "text": "/dm Brand partnership inquiry",
            }
        }
        with (
            patch.object(
                telegram_bot.agent,
                "generate",
                return_value={"classification": "Brand_Deal"},
            ) as generate,
            patch.object(bot, "send_message") as send_message,
        ):
            bot.handle_update(update)
        generate.assert_called_once_with("dm", "Brand partnership inquiry")
        self.assertIn("Brand_Deal", send_message.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
