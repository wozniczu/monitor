"""
Device Monitor.

System monitorowania urzadzen laboratoryjnych z cyklicznym raportowaniem
przez SSH. W kazdym cyklu agreguje dane z pieciu zrodel:

1. Luksomierz na porcie szeregowym            (pyserial)
2. Modbus RTU                                 (pyserial)
3. Modbus TCP                                 (pymodbus)
4. Temperatura powietrza z Open-Meteo         (requests)
5. Ping hosta docelowego                      (subprocess)

Raporty dopisywane sa jako linie JSON do pliku przez
SSH.

Uruchomienie:

    python monitor.py              # jeden cykl i wyjscie
    python monitor.py --loop       # praca ciagla z interwalem z configu
    python monitor.py --loop -i 30 # praca ciagla, interwal 30 s
"""

import argparse
import json
import logging
import time
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, Optional

from config import MonitorConfig, load_config
from logger_setup import setup_logger
from readers import lux_serial, modbus_rtu, modbus_tcp, network, weather
from reporter import append_report_jsonl


logger = logging.getLogger("monitor")


def collect_report(cfg: MonitorConfig) -> dict[str, Any]:
    """
    Wykonuje jeden cykl pomiarowy ze wszystkich zrodel.

    Kazde zrodlo uruchamiane jest z wlasna obsluga bledow - awaria
    jednego nie przerywa pozostalych. Brakujace dane pojawiaja sie
    w raporcie jako None.

    Args:
        cfg: Pelna konfiguracja aplikacji.

    Returns:
        Slownik raportu gotowy do formatu JSON.
    """
    report: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).astimezone().isoformat(
            timespec="seconds"
        ),
    }

    report["lux_lx"] = _safe(
        "luksomierz",
        lambda: lux_serial.read_one_lux(
            port=cfg.lux_serial.port,
            baudrate=cfg.lux_serial.baudrate,
            timeout=cfg.lux_serial.timeout,
        ),
    )

    report["temperature_2m_c"] = _safe(
        "Open-Meteo",
        lambda: weather.fetch_temperature_2m_c(
            url=cfg.weather.url,
            timeout=cfg.weather.timeout,
        ),
    )

    modbus_rtu_regs = _safe(
        "Modbus RTU",
        lambda: modbus_rtu.read_holding_registers(
            port=cfg.modbus_rtu.port,
            baudrate=cfg.modbus_rtu.baudrate,
            slave_id=cfg.modbus_rtu.slave_id,
            start_addr=cfg.modbus_rtu.start_addr,
            count=cfg.modbus_rtu.count,
            timeout=cfg.modbus_rtu.timeout,
        ),
    )
    report["modbus_rtu"] = {
        "slave_id": cfg.modbus_rtu.slave_id,
        "start_addr": cfg.modbus_rtu.start_addr,
        "holding_registers": modbus_rtu_regs,
    }

    modbus_tcp_regs = _safe(
        "Modbus TCP",
        lambda: modbus_tcp.read_holding_registers_tcp(
            host=cfg.modbus_tcp.host,
            port=cfg.modbus_tcp.port,
            unit_id=cfg.modbus_tcp.unit_id,
            start_addr=cfg.modbus_tcp.start_addr,
            count=cfg.modbus_tcp.count,
            timeout=cfg.modbus_tcp.timeout,
        ),
    )
    report["modbus_tcp"] = {
        "host": cfg.modbus_tcp.host,
        "port": cfg.modbus_tcp.port,
        "unit_id": cfg.modbus_tcp.unit_id,
        "start_addr": cfg.modbus_tcp.start_addr,
        "holding_registers": modbus_tcp_regs,
    }

    if cfg.ssh is not None:
        ping_ok, _rc = _safe(
            "ping",
            lambda: network.ping_host_once(cfg.ssh.host),
            default=(None, -1),
        )
        report["ping_ok"] = ping_ok
    else:
        report["ping_ok"] = None

    return report


def _safe(source_name: str, fn, default=None):
    """
    Uruchamia funkcje pomiarowa z izolacja bledow.

    Args:
        source_name: Nazwa zrodla - uzywana w logach diagnostycznych.
        fn: Funkcja bezargumentowa wykonujaca odczyt.
        default: Wartosc zwracana przy wyjatku.

    Returns:
        Wynik fn() lub default w razie dowolnego wyjatku.
    """
    try:
        return fn()
    except Exception as e:  # noqa: BLE001 - celowo szeroki catch
        logger.error("Blad zrodla '%s': %s", source_name, e, exc_info=True)
        return default


def send_report(cfg: MonitorConfig, report: dict[str, Any]) -> bool:
    """
    Wysyla raport na zdalny host. Jesli SSH nie jest skonfigurowane,
    zwraca False i informuje o tym w logu.
    """
    if cfg.ssh is None:
        logger.warning(
            "Pomijam wysylke raportu - brak konfiguracji SSH (zmiennych "
            "MONITOR_SSH_HOST / SSH_USER / SSH_KEY_PATH)"
        )
        return False
    return append_report_jsonl(cfg.ssh, report)


def run_once(cfg: MonitorConfig) -> dict[str, Any]:
    """
    Wykonuje pojedynczy cykl: zbiera dane, loguje raport, wysyla przez SSH.

    Returns:
        Zbudowany raport.
    """
    logger.info("=== Start cyklu pomiarowego ===")
    report = collect_report(cfg)
    logger.info(
        "Raport:\n%s", json.dumps(report, indent=2, ensure_ascii=False, default=str)
    )
    if send_report(cfg, report):
        logger.info("Raport wyslany pomyslnie")
    return report


def run_loop(cfg: MonitorConfig) -> None:
    """
    Pracuje w petli ciaglej az do przerwania (Ctrl+C).

    Interwal odmierzany jest od poczatku cyklu do poczatku nastepnego,
    a sleep kompensuje czas wykonania cyklu.
    """
    interval = cfg.interval_seconds
    logger.info("Start petli monitorowania, interwal=%d s", interval)
    try:
        while True:
            t0 = time.monotonic()
            run_once(cfg)
            elapsed = time.monotonic() - t0
            sleep_for = max(0.0, interval - elapsed)
            logger.info(
                "Cykl zakonczony (%.2fs). Nastepny za %.2fs.", elapsed, sleep_for
            )
            time.sleep(sleep_for)
    except KeyboardInterrupt:
        logger.info("Zatrzymano przez uzytkownika (Ctrl+C)")


def _parse_args() -> argparse.Namespace:
    """Parsuje argumenty wiersza polecen."""
    parser = argparse.ArgumentParser(
        description="Device Monitor - cykliczne raportowanie danych z urzadzen."
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Uruchamia tryb petli ciaglej (domyslnie: jeden cykl).",
    )
    parser.add_argument(
        "-i",
        "--interval",
        type=int,
        default=None,
        help="Interwal cyklu w sekundach (nadpisuje wartosc z konfiguracji).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Wiecej szczegolow w logach.",
    )
    return parser.parse_args()


def main() -> int:
    """Punkt wejsciowy aplikacji."""
    args = _parse_args()

    cfg, missing_ssh = load_config()
    if args.interval is not None:
        cfg = replace(cfg, interval_seconds=args.interval)

    level = logging.DEBUG if args.verbose else logging.INFO
    setup_logger("monitor", cfg.log_file, level=level)

    for mod_name in (
        "readers.lux_serial",
        "readers.weather",
        "readers.network",
        "readers.modbus_rtu",
        "readers.modbus_tcp",
        "reporter",
    ):
        setup_logger(mod_name, cfg.log_file, level=level)

    if missing_ssh:
        logger.warning(
            "Brak zmiennych SSH: %s - raporty NIE beda wysylane. "
            "Ustaw je w monitor.env lub jako zmienne srodowiskowe.",
            ", ".join(missing_ssh),
        )

    if args.loop:
        run_loop(cfg)
    else:
        run_once(cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())