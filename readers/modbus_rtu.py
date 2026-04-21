"""
Klient Modbus RTU oparty na pyserial.

"""

import logging
import time
from typing import List, Optional

import serial


logger = logging.getLogger(__name__)


FUNCTION_READ_HOLDING = 0x03
FUNCTION_ERROR_MASK = 0x80
REQUEST_LEN = 8
RESPONSE_HEADER_LEN = 3
CRC_LEN = 2
ERROR_RESPONSE_LEN = 5


class ModbusRtuError(Exception):
    """Blad komunikacji lub protokolu Modbus RTU."""


def crc16_modbus(data: bytes) -> int:
    """
    Oblicza CRC16 w wersji Modbus.

    Args:
        data: Bajty do policzenia sumy kontrolnej.

    Returns:
        16-bitowa wartosc CRC.
    """
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc & 0xFFFF


def build_read_holding_request(
    slave_id: int, start_addr: int, count: int
) -> bytes:
    """
    Buduje ramke zadania Read Holding Registers (funkcja 0x03).

    Args:
        slave_id: Identyfikator slave (1-247).
        start_addr: Adres startowy rejestru (0-65535).
        count: Liczba rejestrow do odczytu (1-125).

    Returns:
        Gotowa ramka bajtowa.

    Raises:
        ValueError: Gdy parametry sa poza dopuszczalnym zakresem.
    """
    if not 1 <= slave_id <= 247:
        raise ValueError(f"Nieprawidlowy slave_id: {slave_id}")
    if not 0 <= start_addr <= 0xFFFF:
        raise ValueError(f"Nieprawidlowy start_addr: {start_addr}")
    if not 1 <= count <= 125:
        raise ValueError(f"Nieprawidlowa liczba rejestrow: {count}")

    payload = bytes(
        [
            slave_id,
            FUNCTION_READ_HOLDING,
            (start_addr >> 8) & 0xFF,
            start_addr & 0xFF,
            (count >> 8) & 0xFF,
            count & 0xFF,
        ]
    )
    crc = crc16_modbus(payload)
    return payload + bytes([crc & 0xFF, (crc >> 8) & 0xFF])


def parse_read_holding_response(
    response: bytes, expected_slave: int, expected_count: int
) -> List[int]:
    """
    Parsuje odpowiedz Read Holding Registers i waliduje jej poprawnosc.

    Args:
        response: Cala ramka odpowiedzi.
        expected_slave: Oczekiwany slave_id.
        expected_count: Oczekiwana liczba rejestrow.

    Returns:
        Lista wartosci rejestrow.

    Raises:
        ModbusRtuError: Gdy ramka jest niepoprawna.
    """
    if len(response) < ERROR_RESPONSE_LEN:
        raise ModbusRtuError(
            f"Za krotka ramka ({len(response)} B, wymagane minimum {ERROR_RESPONSE_LEN})"
        )

    slave = response[0]
    function = response[1]

    if slave != expected_slave:
        raise ModbusRtuError(
            f"Niezgodny slave_id: oczekiwano {expected_slave}, otrzymano {slave}"
        )

    if function & FUNCTION_ERROR_MASK:
        if len(response) != ERROR_RESPONSE_LEN:
            raise ModbusRtuError(
                f"Nieprawidlowa dlugosc ramki bledu: {len(response)}"
            )
        _validate_crc(response)
        exception_code = response[2]
        raise ModbusRtuError(
            f"Slave zwrocil blad funkcji 0x{function:02x}, kod 0x{exception_code:02x}"
        )

    if function != FUNCTION_READ_HOLDING:
        raise ModbusRtuError(
            f"Nieoczekiwany kod funkcji: 0x{function:02x}"
        )

    byte_count = response[2]
    expected_bytes = expected_count * 2
    if byte_count != expected_bytes:
        raise ModbusRtuError(
            f"Niezgodny byte_count: oczekiwano {expected_bytes}, otrzymano {byte_count}"
        )

    expected_total = RESPONSE_HEADER_LEN + byte_count + CRC_LEN
    if len(response) != expected_total:
        raise ModbusRtuError(
            f"Niezgodna dlugosc ramki: oczekiwano {expected_total}, otrzymano {len(response)}"
        )

    _validate_crc(response)

    registers: List[int] = []
    data_start = RESPONSE_HEADER_LEN
    for i in range(expected_count):
        hi = response[data_start + i * 2]
        lo = response[data_start + i * 2 + 1]
        registers.append((hi << 8) | lo)
    return registers


def _validate_crc(frame: bytes) -> None:
    """
    Weryfikuje CRC16 na koncu ramki Modbus RTU.

    Raises:
        ModbusRtuError: Gdy CRC nie zgadza sie.
    """
    body = frame[:-CRC_LEN]
    crc_received = frame[-CRC_LEN] | (frame[-CRC_LEN + 1] << 8)
    crc_calc = crc16_modbus(body)
    if crc_received != crc_calc:
        raise ModbusRtuError(
            f"Niepoprawne CRC: otrzymano 0x{crc_received:04x}, "
            f"policzone 0x{crc_calc:04x}"
        )


def read_holding_registers(
    port: str,
    baudrate: int,
    slave_id: int,
    start_addr: int,
    count: int,
    timeout: float,
) -> Optional[List[int]]:
    """
    Wysyla zadanie Read Holding Registers i zwraca odczytane rejestry.

    Args:
        port: Nazwa portu szeregowego.
        baudrate: Predkosc transmisji.
        slave_id: Identyfikator slave (1-247).
        start_addr: Adres startowy rejestru.
        count: Liczba rejestrow do odczytu.
        timeout: Calkowity czas oczekiwania na pelna ramke [s].

    Returns:
        Lista wartosci rejestrow lub None.
    """
    try:
        request = build_read_holding_request(slave_id, start_addr, count)
    except ValueError as e:
        logger.error("Modbus RTU: nieprawidlowe parametry zadania: %s", e)
        return None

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
        logger.error("Modbus RTU: blad otwarcia portu %s: %s", port, e)
        return None

    expected_len = RESPONSE_HEADER_LEN + count * 2 + CRC_LEN
    deadline = time.time() + timeout
    buf = bytearray()

    try:
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        ser.write(request)
        ser.flush()
        logger.debug(
            "Modbus RTU: wyslano zadanie slave=%d addr=%d count=%d (%s)",
            slave_id,
            start_addr,
            count,
            request.hex(),
        )

        while time.time() < deadline and len(buf) < expected_len:
            chunk = ser.read(expected_len - len(buf))
            if chunk:
                buf += chunk
            else:
                if len(buf) >= ERROR_RESPONSE_LEN and (buf[1] & FUNCTION_ERROR_MASK):
                    break

        if not buf:
            logger.warning(
                "Modbus RTU: brak odpowiedzi od slave %d na porcie %s", slave_id, port
            )
            return None

        registers = parse_read_holding_response(bytes(buf), slave_id, count)
        logger.info(
            "Modbus RTU: slave=%d odczytano %d rejestrow: %s",
            slave_id,
            count,
            registers,
        )
        return registers

    except ModbusRtuError as e:
        logger.error("Modbus RTU: blad protokolu: %s (ramka: %s)", e, bytes(buf).hex())
        return None
    except serial.SerialException as e:
        logger.error("Modbus RTU: blad transmisji: %s", e)
        return None
    finally:
        ser.close()