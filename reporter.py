"""
Wysylka raportow na zdalny host przez SSH/SFTP.

Uwierzytelnianie odbywa sie wylacznie kluczem prywatnym (bez hasla
konta). Obslugiwane sa klucze Ed25519, RSA i ECDSA. Raporty doklejane
sa w formacie JSONL (jedna linia JSON = jeden cykl pomiarowy).
"""

import json
import logging
import posixpath
from datetime import datetime
from pathlib import Path
from typing import Optional

import paramiko

from config import SshConfig


logger = logging.getLogger(__name__)


_KEY_LOADERS = (
    paramiko.Ed25519Key,
    paramiko.RSAKey,
    paramiko.ECDSAKey,
)


def load_ssh_key(path: Path, passphrase: Optional[str] = None) -> paramiko.PKey:
    """
    Wczytuje klucz prywatny SSH, probujac kolejnych typow kluczy.

    Args:
        path: Sciezka do pliku klucza prywatnego.
        passphrase: Haslo do klucza (None jesli klucz bez hasla).

    Returns:
        Obiekt klucza gotowy do przekazania do paramiko.SSHClient.connect.

    Raises:
        FileNotFoundError: Gdy plik klucza nie istnieje.
        ValueError: Gdy formatu klucza nie rozpoznano zadnym z obslugiwanych
            loaderow (Ed25519, RSA, ECDSA).
    """
    if not path.is_file():
        raise FileNotFoundError(f"Nie znaleziono klucza SSH: {path}")

    last_err: Optional[Exception] = None
    for loader in _KEY_LOADERS:
        try:
            key = loader.from_private_key_file(str(path), password=passphrase)
            logger.debug("SSH: wczytano klucz typu %s", loader.__name__)
            return key
        except paramiko.SSHException as e:
            last_err = e
            continue

    raise ValueError(
        f"Nie udalo sie wczytac klucza {path} zadnym ze znanych loaderow "
        f"(Ed25519/RSA/ECDSA). Ostatni blad: {last_err}"
    )


def _ensure_remote_directory(sftp: paramiko.SFTPClient, remote_path: str) -> None:
    """
    Tworzy katalog nadrzedny dla remote_path, jesli nie istnieje.

    Args:
        sftp: Otwarta sesja SFTP.
        remote_path: Docelowa sciezka pliku.
    """
    directory = posixpath.dirname(remote_path)
    if not directory or directory in ("/", "."):
        return
    try:
        sftp.stat(directory)
    except FileNotFoundError:
        logger.info("SSH: tworze zdalny katalog %s", directory)
        try:
            sftp.mkdir(directory)
        except OSError as e:
            logger.warning(
                "SSH: nie udalo sie utworzyc katalogu %s: %s "
                "(kontynuuje - moze brak uprawnien, plik i tak zostanie sprobowany)",
                directory,
                e,
            )


def _open_ssh_client(cfg: SshConfig) -> paramiko.SSHClient:
    """
    Otwiera polaczenie SSH z uwierzytelnieniem kluczem.

    Raises:
        paramiko.AuthenticationException: Blad autoryzacji.
        paramiko.SSHException: Inny blad SSH (np. timeout handshake'u).
        OSError: Blad sieciowy.
    """
    key = load_ssh_key(cfg.key_path, cfg.key_passphrase)

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        hostname=cfg.host,
        port=cfg.port,
        username=cfg.user,
        pkey=key,
        timeout=cfg.connect_timeout,
        look_for_keys=False,
        allow_agent=False,
    )
    return client


def append_report_jsonl(cfg: SshConfig, report: dict) -> bool:
    """
    Dokleja jeden raport jako linie JSON do zdalnego pliku JSONL.

    Po zapisie dopisuje wpis do dziennika cfg.remote_log (uzyteczne do
    szybkiej weryfikacji, czy pipeline dziala).

    Args:
        cfg: Konfiguracja SSH.
        report: Slownik raportu (zostanie zserializowany do JSON).

    Returns:
        True przy sukcesie, False przy dowolnym bledzie (polaczenie,
        autoryzacja, I/O). Funkcja nie rzuca wyjatkow do gory.
    """
    line = json.dumps(report, ensure_ascii=False, default=str) + "\n"
    payload = line.encode("utf-8")

    try:
        client = _open_ssh_client(cfg)
    except paramiko.AuthenticationException:
        logger.error("SSH: blad autoryzacji kluczem dla %s@%s", cfg.user, cfg.host)
        return False
    except (paramiko.SSHException, OSError) as e:
        logger.error("SSH: blad polaczenia z %s:%d: %s", cfg.host, cfg.port, e)
        return False
    except (FileNotFoundError, ValueError) as e:
        logger.error("SSH: blad wczytania klucza: %s", e)
        return False

    try:
        logger.debug("SSH: polaczono z %s@%s:%d", cfg.user, cfg.host, cfg.port)
        sftp = client.open_sftp()
        try:
            _ensure_remote_directory(sftp, cfg.remote_path)
            # Tryb 'a' na SFTP to append - nie nadpisujemy istniejacych linii
            with sftp.open(cfg.remote_path, "a") as f:
                f.write(payload)
            logger.info(
                "SSH: dopisano %d B do %s (%d linii JSONL)",
                len(payload),
                cfg.remote_path,
                1,
            )
        finally:
            sftp.close()

        timestamp = datetime.now().isoformat(timespec="seconds")
        log_entry = (
            f"[{timestamp}] raport dopisany do {cfg.remote_path}\n"
        )
        _, stdout, _ = client.exec_command(
            f"printf %s {_shell_quote(log_entry)} >> {_shell_quote(cfg.remote_log)}"
        )
        stdout.channel.recv_exit_status()
        return True

    except (paramiko.SSHException, OSError) as e:
        logger.error("SSH: blad zapisu raportu: %s", e)
        return False
    finally:
        client.close()


def _shell_quote(value: str) -> str:
    """
    Prosty quoting dla stringow przekazywanych do zdalnego shellu.

    Uzywamy apostrofow (pojedynczych cudzyslowow) - w ten sposob shell
    nie interpretuje zadnych znakow specjalnych, a jedyny problem to
    sam apostrof w tresci.
    """
    return "'" + value.replace("'", "'\\''") + "'"
