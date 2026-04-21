"""
Pobieranie aktualnej temperatury powietrza z API Open-Meteo.
"""

import logging
from typing import Optional

import requests


logger = logging.getLogger(__name__)


def fetch_temperature_2m_c(url: str, timeout: float = 10.0) -> Optional[float]:
    """
    Pobiera temperature 2 m z API Open-Meteo.

    Args:
        url: Pelen URL zapytania.
        timeout: Maksymalny czas oczekiwania na odpowiedz w sekundach.

    Returns:
        Temperature w stopniach Celsjusza lub None.
    """
    try:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        data = response.json()
    except requests.exceptions.Timeout:
        logger.warning("Open-Meteo: przekroczono czas polaczenia")
        return None
    except requests.exceptions.ConnectionError:
        logger.warning("Open-Meteo: brak polaczenia")
        return None
    except requests.exceptions.HTTPError as e:
        logger.error("Open-Meteo: blad HTTP: %s", e)
        return None
    except ValueError as e:
        logger.error("Open-Meteo: niepoprawna odpowiedz JSON: %s", e)
        return None

    current = data.get("current") or {}
    value = current.get("temperature_2m")
    if value is None:
        logger.warning("Open-Meteo: brak pola current.temperature_2m w odpowiedzi")
        return None

    try:
        t = float(value)
    except (TypeError, ValueError):
        logger.error("Open-Meteo: wartosc temperatury: %r", value)
        return None

    logger.info("Open-Meteo: %.1f stC (%s)", t, current.get("time", "?"))
    return t
