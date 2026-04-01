from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .runtime import get_app_data_dir


LOGGER = logging.getLogger(__name__)
DEFAULT_AI_CONFIG = {
    "apiKey": "",
    "model": "deepseek-chat",
    "baseUrl": "https://api.deepseek.com",
}


def get_ai_config_path() -> Path:
    return get_app_data_dir() / "ai-config.json"


def normalize_ai_config(payload: dict[str, Any] | None = None) -> dict[str, str]:
    payload = payload or {}
    return {
        "apiKey": str(payload.get("apiKey") or payload.get("api_key") or "").strip(),
        "model": str(payload.get("model") or DEFAULT_AI_CONFIG["model"]).strip(),
        "baseUrl": str(
            payload.get("baseUrl")
            or payload.get("base_url")
            or DEFAULT_AI_CONFIG["baseUrl"]
        ).strip(),
    }


def load_ai_config() -> dict[str, str]:
    config_path = get_ai_config_path()
    if not config_path.exists():
        return DEFAULT_AI_CONFIG.copy()

    try:
        content = json.loads(config_path.read_text(encoding="utf-8"))
    except Exception:
        LOGGER.exception("Failed to load AI config from %s", config_path)
        return DEFAULT_AI_CONFIG.copy()

    if not isinstance(content, dict):
        return DEFAULT_AI_CONFIG.copy()
    return normalize_ai_config(content)


def save_ai_config(payload: dict[str, Any] | None = None) -> dict[str, str]:
    normalized = normalize_ai_config(payload)
    config_path = get_ai_config_path()
    config_path.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return normalized


def has_saved_ai_config() -> bool:
    config = load_ai_config()
    return bool(config.get("apiKey"))
