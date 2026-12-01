from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    bot_token: str
    data_dir: Path
    log_level: str


def load_settings(config_path: Path = Path("/app/config.ini")) -> Settings:
    config = configparser.ConfigParser()
    loaded_files = config.read(config_path, encoding="utf-8")
    if not loaded_files:
        raise RuntimeError(f"Konfigurationsdatei nicht gefunden: {config_path}")
    if not config.has_section("telegram") or not config.has_option("telegram", "bot_token"):
        raise RuntimeError("In config.ini fehlt [telegram] bot_token.")

    token = config.get("telegram", "bot_token").strip()
    if not token or token == "INSERT_YOUR_TELEGRAM_BOT_TOKEN":
        raise RuntimeError("Bitte den Telegram-Bot-Token in config.ini eintragen.")

    data_dir = Path(config.get("system", "data_dir", fallback="/app/data"))
    if not data_dir.is_absolute():
        data_dir = config_path.parent / data_dir
    log_level = config.get("system", "log_level", fallback="INFO").upper()
    if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise RuntimeError("Ungültiger log_level in config.ini.")
    return Settings(token, data_dir, log_level)
