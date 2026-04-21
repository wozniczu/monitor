"""
Diagnostyka sieci - pojedynczy ping do hosta docelowego.
"""

import logging
import platform
import subprocess
from typing import Tuple


logger = logging.getLogger(__name__)


def ping_host_once(host: str, wait_sec: int = 3) -> Tuple[bool, int]:
    """
    Wysyla jeden pakiet do podanego hosta.

    Uzywa systemowego polecenia ping - dziala na Windows i Linux.

    Args:
        host: Adres hosta.
        wait_sec: Maksymalny czas oczekiwania na odpowiedz w sekundach.

    Returns:
        Tuple (czy_odpowiedz, kod_wyjscia_procesu). Kod -1 oznacza ze procesu nie udalo sie uruchomic lub przekroczyl timeout.
    """
    if platform.system().lower() == "windows":
        cmd = ["ping", "-n", "1", "-w", str(wait_sec * 1000), host]
    else:
        cmd = ["ping", "-c", "1", "-W", str(wait_sec), host]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=wait_sec + 5,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        logger.error("Ping %s nieudany: %s", host, e)
        return False, -1

    ok = result.returncode == 0
    if ok:
        logger.info("Ping %s: OK", host)
    else:
        logger.warning("Ping %s: brak odpowiedzi (rc=%d)", host, result.returncode)
    return ok, result.returncode
