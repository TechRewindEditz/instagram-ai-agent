"""Minimal read-only client for Instagram Graph API media insights."""

import os
import json
from urllib.parse import quote
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class InstagramGraphAPIError(RuntimeError):
    """Raised when Graph API credentials or a request are invalid."""


def _load_env() -> None:
    env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
    if not os.path.isfile(env_path):
        return
    with open(env_path, encoding="utf-8") as env_file:
        for line in env_file:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
                value = value[1:-1]
            if key:
                os.environ.setdefault(key, value)


def get_media_insights(media_id: str, metrics: list[str]) -> dict:
    """Fetch insights for one media item; does not create or modify content."""
    _load_env()
    token = os.getenv("IG_ACCESS_TOKEN")
    version = os.getenv("IG_GRAPH_API_VERSION")
    if not token:
        raise InstagramGraphAPIError("IG_ACCESS_TOKEN is not configured.")
    if not version:
        raise InstagramGraphAPIError("IG_GRAPH_API_VERSION is not configured.")
    if not media_id or not metrics:
        raise ValueError("media_id and at least one metric are required.")

    url = (
        f"https://graph.facebook.com/{quote(version, safe='')}/"
        f"{quote(media_id, safe='')}/insights"
    )
    from urllib.parse import urlencode

    url = f"{url}?{urlencode({'metric': ','.join(metrics)})}"
    request = Request(
        url,
        headers={"Authorization": f"Bearer {token}"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise InstagramGraphAPIError(
            f"Graph API request failed ({exc.code}): {detail}"
        ) from exc
    except URLError as exc:
        raise InstagramGraphAPIError(
            f"Could not reach Graph API: {exc.reason}"
        ) from exc
    except json.JSONDecodeError as exc:
        raise InstagramGraphAPIError("Graph API returned invalid JSON.") from exc
    if not isinstance(payload, dict) or "data" not in payload:
        raise InstagramGraphAPIError("Graph API returned an unexpected response.")
    return payload
