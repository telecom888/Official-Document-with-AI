from __future__ import annotations

import ctypes
import io
import logging
import os
import sys
from pathlib import Path


APP_NAME = "GovPage"


def configure_stdio() -> None:
    os.environ["PYTHONIOENCODING"] = "utf-8"
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is None:
            continue
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
            continue
        except Exception:
            pass

        buffer = getattr(stream, "buffer", None)
        if buffer is not None:
            setattr(
                sys,
                stream_name,
                io.TextIOWrapper(buffer, encoding="utf-8", errors="replace"),
            )


def get_app_data_dir() -> Path:
    if sys.platform == "win32":
        base_dir = os.getenv("LOCALAPPDATA") or os.getenv("APPDATA")
        root = Path(base_dir) if base_dir else (Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.getenv("XDG_CONFIG_HOME") or (Path.home() / ".config"))

    app_dir = root / APP_NAME
    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir


def get_log_file_path() -> Path:
    return get_app_data_dir() / "govpage.log"


def setup_logging() -> Path:
    configure_stdio()

    log_path = get_log_file_path()
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    resolved_log_path = log_path.resolve()
    for handler in root_logger.handlers:
        if isinstance(handler, logging.FileHandler):
            existing = Path(getattr(handler, "baseFilename", "")).resolve()
            if existing == resolved_log_path:
                return log_path

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    root_logger.addHandler(file_handler)
    return log_path


def show_error_dialog(message: str, title: str = APP_NAME) -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.MessageBoxW(None, message, title, 0x10)
    except Exception:
        logging.getLogger(__name__).exception("Failed to show error dialog")
