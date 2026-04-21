"""
Konfiguracja loggera dla aplikacji monitor.

Zapewnia spojny format logow dla wszystkich modulow. Poziomy i sciezke pliku mozna sterowac z zewnatrz.
"""

import logging
from pathlib import Path
from typing import Optional


def setup_logger(
    name: str = "monitor",
    log_file: Optional[Path] = None,
    level: int = logging.INFO,
) -> logging.Logger:
    """
    Konfiguruje i zwraca logger.

    Args:
        name: Nazwa loggera.
        log_file: Sciezka do pliku logow. Jesli None, uzywany jest tylko
            handler konsolowy.
        level: Poziom logowania.

    Returns:
        Skonfigurowany obiekt loggera.
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)

    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(level)
    logger.addHandler(console_handler)

    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        file_handler.setLevel(level)
        logger.addHandler(file_handler)

    logger.propagate = False
    return logger
