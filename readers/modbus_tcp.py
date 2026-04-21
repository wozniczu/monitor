"""
Klient Modbus TCP oparty na pymodbus.
"""

import logging
from typing import List, Optional

from pymodbus.client import ModbusTcpClient
from pymodbus.exceptions import ConnectionException, ModbusException


logger = logging.getLogger(__name__)


def read_holding_registers_tcp(
    host: str,
    port: int,
    unit_id: int,
    start_addr: int,
    count: int,
    timeout: float = 3.0,
) -> Optional[List[int]]:
    """
    Odczytuje rejestry holding z urzadzenia Modbus TCP.

    Args:
        host: Adres IP lub nazwa hosta slave.
        port: Port TCP (standardowo 502).
        unit_id: Identyfikator slave (unit / device id).
        start_addr: Adres startowy rejestru.
        count: Liczba rejestrow do odczytu.
        timeout: Maksymalny czas oczekiwania na odpowiedz [s].

    Returns:
        Lista wartosci rejestrow lub None.
    """
    client = ModbusTcpClient(host=host, port=port, timeout=timeout)

    try:
        if not client.connect():
            logger.warning("Modbus TCP: nie udalo sie polaczyc z %s:%d", host, port)
            return None

        logger.debug(
            "Modbus TCP: polaczono %s:%d, odczyt addr=%d count=%d device_id=%d",
            host,
            port,
            start_addr,
            count,
            unit_id,
        )

        response = client.read_holding_registers(
            address=start_addr, count=count, device_id=unit_id
        )

        if response.isError():
            logger.error("Modbus TCP: slave zwrocil blad: %s", response)
            return None

        registers = list(response.registers)
        logger.info(
            "Modbus TCP: %s:%d odczytano %d rejestrow: %s",
            host,
            port,
            count,
            registers,
        )
        return registers

    except ConnectionException as e:
        logger.error("Modbus TCP: blad polaczenia %s:%d: %s", host, port, e)
        return None
    except ModbusException as e:
        logger.error("Modbus TCP: blad protokolu: %s", e)
        return None
    except Exception as e:
        logger.error("Modbus TCP: nieoczekiwany blad: %s", e, exc_info=True)
        return None
    finally:
        client.close()
