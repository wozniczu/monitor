"""
Konfiguracja aplikacji monitor.

Zawiera klasy opisujace konfiguracje kazdego komponentu oraz funkcje
pomocnicze do wczytywania z pliku monitor.env. Dane wrazliwe
(adres hosta, uzytkownik, sciezka do klucza SSH, haslo klucza) pochodza
wylacznie ze zmiennych srodowiskowych lub pliku monitor.env - nigdy nie
sa zapisywane w kodzie zrodlowym.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


_ENV_SECRET_KEYS = frozenset(
    {
        "MONITOR_SSH_HOST",
        "SSH_USER",
        "SSH_KEY_PATH",
        "SSH_KEY_PASSPHRASE",
    }
)


@dataclass(frozen=True)
class SerialConfig:
    """Konfiguracja portu szeregowego."""

    port: str
    baudrate: int = 9600
    timeout: float = 2.0


@dataclass(frozen=True)
class ModbusRtuConfig:
    """Konfiguracja klienta Modbus RTU (pyserial)."""

    port: str
    baudrate: int = 9600
    slave_id: int = 1
    start_addr: int = 0
    count: int = 4
    timeout: float = 2.0


@dataclass(frozen=True)
class ModbusTcpConfig:
    """Konfiguracja klienta Modbus TCP (pymodbus)."""

    host: str = "127.0.0.1"
    port: int = 502
    unit_id: int = 1
    start_addr: int = 0
    count: int = 4
    timeout: float = 3.0


@dataclass(frozen=True)
class WeatherConfig:
    """Konfiguracja zapytan do API Open-Meteo."""

    latitude: str = "52.23"
    longitude: str = "21.01"
    timeout: float = 10.0

    @property
    def url(self) -> str:
        """Zwraca pelen URL zapytania o biezaca temperature_2m."""
        return (
            f"https://api.open-meteo.com/v1/forecast"
            f"?latitude={self.latitude}&longitude={self.longitude}"
            f"&current=temperature_2m"
        )


@dataclass(frozen=True)
class SshConfig:
    """Konfiguracja polaczenia SSH."""

    host: str
    user: str
    key_path: Path
    key_passphrase: Optional[str] = None
    port: int = 22
    remote_path: str = "reports/reports.jsonl"
    remote_log: str = "monitor.log"
    connect_timeout: float = 5.0


@dataclass(frozen=True)
class MonitorConfig:
    """Konfiguracja calej aplikacji monitor."""

    interval_seconds: int = 60
    log_file: Path = field(default_factory=lambda: Path("monitor.log"))
    lux_serial: SerialConfig = field(
        default_factory=lambda: SerialConfig(port="COM5", baudrate=9600, timeout=5.0)
    )
    modbus_rtu: ModbusRtuConfig = field(
        default_factory=lambda: ModbusRtuConfig(port="COM6")
    )
    modbus_tcp: ModbusTcpConfig = field(default_factory=ModbusTcpConfig)
    weather: WeatherConfig = field(default_factory=WeatherConfig)
    ssh: Optional[SshConfig] = None


def load_optional_monitor_env(base_dir: Optional[Path] = None) -> None:
    """
    Wczytuje zmienne z pliku monitor.env do os.environ.

    Nie nadpisuje zmiennych juz ustawionych w srodowisku. Format pliku:
    KEY=wartosc.

    Args:
        base_dir: Katalog, w ktorym znajduje sie plik monitor.env.
            Domyslnie katalog tego modulu.
    """
    base = base_dir or Path(__file__).resolve().parent
    path = base / "monitor.env"
    if not path.is_file():
        return

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key in _ENV_SECRET_KEYS and key not in os.environ:
            os.environ[key] = val


def load_ssh_config_from_env() -> tuple[Optional[SshConfig], list[str]]:
    """
    Buduje SshConfig na podstawie zmiennych srodowiskowych.

    Wymagane zmienne: MONITOR_SSH_HOST, SSH_USER, SSH_KEY_PATH.
    Opcjonalne: SSH_KEY_PASSPHRASE.

    Returns:
        Tuple (konfiguracja SSH lub None, lista brakujacych zmiennych).
        Jesli brakuje jakichkolwiek wymaganych zmiennych, pierwszy element
        tuple to None.
    """
    host = (os.getenv("MONITOR_SSH_HOST") or "").strip()
    user = (os.getenv("SSH_USER") or "").strip()
    key_path_raw = (os.getenv("SSH_KEY_PATH") or "").strip()
    passphrase = os.getenv("SSH_KEY_PASSPHRASE") or None

    missing: list[str] = []
    if not host:
        missing.append("MONITOR_SSH_HOST")
    if not user:
        missing.append("SSH_USER")
    if not key_path_raw:
        missing.append("SSH_KEY_PATH")

    if missing:
        return None, missing

    return (
        SshConfig(
            host=host,
            user=user,
            key_path=Path(key_path_raw),
            key_passphrase=passphrase,
        ),
        [],
    )


def load_config() -> tuple[MonitorConfig, list[str]]:
    """
    Wczytuje pelna konfiguracje aplikacji.

    Najpierw dociaga klucze z pliku monitor.env, potem buduje
    wszystkie dataclasses z domyslnymi wartosciami.

    Returns:
        Tuple (konfiguracja, lista brakujacych zmiennych SSH).
        Jesli lista nie jest pusta, SSH bedzie wylaczone w cyklu.
    """
    load_optional_monitor_env()
    ssh_cfg, missing = load_ssh_config_from_env()
    return MonitorConfig(ssh=ssh_cfg), missing
