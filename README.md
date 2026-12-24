# Instagram AI Agent

A Python starter for generating Instagram content ideas, reviewing supplied
analytics, classifying/drafting DM replies, and planning a weekly calendar with
Gemini. Account context is loaded from `config.json`; the model key is loaded
from the environment.

This starter generates drafts only. It does not publish posts, send DMs, or
scrape Instagram. The optional Graph API helper is read-only and uses Meta's
official API.

## Setup

Requires Python 3.10 or newer. The starter uses only the Python standard
library, so no package installation is needed.

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
```

Create a `.env` file in the project root and set `GEMINI_API_KEY`. Optionally
set `GEMINI_MODEL`, `IG_ACCESS_TOKEN`, and `IG_GRAPH_API_VERSION`. Edit
`config.json` for the account. Never commit `.env` or put access tokens in
`config.json`.

## Run

```bash
python main.py content
python main.py analytics --data '{"reach": 1200, "watch_time_seconds": 8400, "saves": 35, "shares": 18, "follows": 12}'
python main.py dm --data 'Is your team open to a paid partnership?'
python main.py calendar
```

The result is JSON printed to stdout. Analytics are based only on the metrics
you supply; missing metrics are not inferred. DM mode classifies a message and
drafts a reply but never sends it.

## Run checks

```bash
python -m unittest discover -s tests -v
```

## Optional Instagram insights

`tools/ig_graph_api.py` contains a small read-only client for media insights.
Configure `IG_ACCESS_TOKEN` and `IG_GRAPH_API_VERSION` in `.env` and use a
Meta-approved access token with the required permissions. API availability and
metric names depend on the account type and the current Meta API version.

The starter intentionally does not scrape trending audio/hashtags: use
Instagram's in-app trend surfaces or an authorized data provider instead.

## Telegram bot

Create a bot with Telegram's `@BotFather`, then configure these environment
variables on your host:

- `TELEGRAM_BOT_TOKEN`: token from BotFather.
- `GEMINI_API_KEY`: key for Gemini content generation.
- `TELEGRAM_ALLOWED_USER_IDS`: comma-separated Telegram numeric user IDs.
- `GEMINI_MODEL`: optional model override; defaults to `gemini-2.5-flash`.

Start the bot and send it `/id` in a private chat. Add the returned ID to
`TELEGRAM_ALLOWED_USER_IDS` in the host dashboard and restart the worker. AI
commands are denied until at least one allowed user ID is configured. `/id` and
`/help` remain available for setup.

Commands:

```text
/content
/analytics {"reach": 1200, "saves": 30, "shares": 12}
/dm Is your team open to a paid partnership?
/calendar
```

The bot uses Telegram long polling and only accepts commands in private chats.
It drafts content and replies; it never posts to Instagram or sends Instagram
DMs. Run exactly one bot worker per token.

## Hosting

The `Procfile` defines a Heroku-compatible worker process. Add the environment
variables above as config vars in the host dashboard, deploy the project, and
scale the `worker` process to one instance. Do not run the bot as a web dyno.

`render.yaml` defines a Render background worker; deploy it as a Blueprint and
fill in the secret values when prompted. Railway and similar platforms can use
the same `Procfile` start command. Never commit bot tokens or API keys.

## Project layout

```text
.python-version
.gitignore
Procfile
config.json
main.py
prompts/master_prompt.md
render.yaml
requirements.txt
telegram_bot.py
tests/test_main.py
tools/ig_graph_api.py
```
