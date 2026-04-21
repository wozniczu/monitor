"""
Odczyt jednego pomiaru luksow z luksomierza na porcie szeregowym.

Urzadzenie wysyla ramki binarne: `%%` ... `##` (0x25 0x25 ... 0x23 0x23).
Wartosc luksow znajduje sie jako float little-endian na pozycji 26-29.
"""

import logging
import struct
import time
from typing import Optional

import serial


logger = logging.getLogger(__name__)


FRAME_START = b"\x25\x25"
FRAME_END = b"\x23\x23"
FRAME_MIN_LEN = 32
LUX_OFFSET = 26
BUFFER_LIMIT = 4096
BUFFER_KEEP = 2048


def read_one_lux(port: str, baudrate: int, timeout: float) -> Optional[float]:
    """
    Otwiera port szeregowy i czeka na pierwsza pelna ramke luksomierza.

    Args:
        port: Nazwa portu.
        baudrate: Predkosc transmisji.
        timeout: Maksymalny czas oczekiwania na ramke w sekundach.

    Returns:
        Wartosc w luksach lub None.
    """
    buf = bytearray()
    deadline = time.time() + timeout

    try:
        ser = serial.Serial(
            port=port,
            baudrate=baudrate,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=0.1,
        )
    except serial.SerialException as e:
        logger.error("Luksomierz: blad otwarcia portu %s: %s", port, e)
        return None

    logger.info("Luksomierz: polaczono z %s @ %d baud", port, baudrate)

    try:
        while time.time() < deadline:
            waiting = ser.in_waiting
            if waiting > 0:
                buf += ser.read(waiting)
            else:
                buf += ser.read(1)

            start = buf.find(FRAME_START)
            if start == -1:
                if len(buf) > BUFFER_LIMIT:
                    del buf[:-BUFFER_KEEP]
                continue

            end = buf.find(FRAME_END, start)
            if end == -1:
                continue

            frame = bytes(buf[start : end + len(FRAME_END)])
            del buf[: end + len(FRAME_END)]

            if len(frame) >= FRAME_MIN_LEN:
                lux = struct.unpack("<f", frame[LUX_OFFSET : LUX_OFFSET + 4])[0]
                logger.info("Luksomierz: odczyt %.2f lx", lux)
                return float(lux)
    finally:
        ser.close()

    logger.warning("Luksomierz: timeout - nie odebrano poprawnej ramki")
    return None
