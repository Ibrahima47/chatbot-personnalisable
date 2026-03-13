"""Configuration du logging pour le service chatbot."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from app.config import get_settings


def configure_logging() -> logging.Logger:
    """Initialise le logger principal."""
    settings = get_settings()
    logger = logging.getLogger("seninfra.chatbot")
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO if not settings.DEBUG else logging.DEBUG)

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    log_dir = Path("./logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_dir / "chatbot.log")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    logger.debug("Logger chatbot initialisé.")
    return logger
