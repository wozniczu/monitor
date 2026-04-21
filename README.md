# Device Monitor

Aplikacja cyklicznie pobiera dane z kilku niezależnych źródeł
(urządzenia laboratoryjne + API + sieć), składa je w jeden raport
i wysyła go przez SSH/SFTP jako linię JSON do zdalnego pliku
`reports.jsonl`.

## Źródła danych

| Źródło                        | Wartość w raporcie   | Sposób pobrania                              |
|-------------------------------|----------------------|----------------------------------------------|
| Luksomierz L-100              | `lux_lx`             | port szeregowy, `pyserial` (ramka wlasna)    |
| Urządzenie Modbus RTU         | `modbus_rtu`         | port szeregowy, `pyserial`                   |
| Urządzenie Modbus TCP         | `modbus_tcp`         | TCP, `pymodbus`                              |
| Open-Meteo API                | `temperature_2m_c`   | HTTPS, `requests`                            |
| Host SSH                      | `ping_ok`            | ICMP, `subprocess` (systemowy `ping`)        |

## Konfiguracja (zmienne środowiskowe / `monitor.env`)

Dane wrażliwe pobierane są wyłącznie ze zmiennych środowiskowych albo z pliku
`monitor.env` w katalogu projektu (plik nie nadpisuje już istniejących
zmiennych środowiskowych).

| Zmienna              | Wymagana | Opis                                                                   |
|----------------------|:--------:|------------------------------------------------------------------------|
| `MONITOR_SSH_HOST`   | tak      | Adres IP / nazwa hosta                                                 |
| `SSH_USER`           | tak      | Nazwa użytkownika SSH                                                  |
| `SSH_KEY_PATH`       | tak      | Pełna ścieżka do klucza prywatnego                                     |
| `SSH_KEY_PASSPHRASE` | nie      | Hasło klucza prywatnego (puste, jeśli klucz go nie ma)                 |

Przykładowy `monitor.env`:

```
MONITOR_SSH_HOST=192.168.1.50
SSH_USER=monitor
SSH_KEY_PATH=C:\Users\admin\.ssh\id_ed25519
SSH_KEY_PASSPHRASE=
```

Pozostałe parametry (porty COM, adres serwera Modbus TCP, współrzędne
dla Open-Meteo, interwał pętli, ścieżka zdalnego `reports.jsonl`)
ustawia się w `config.py`.

## Uruchomienie

```bash
pip install -r requirements.txt

python monitor.py              # jeden cykl i wyjście
python monitor.py --loop       # praca ciągła
python monitor.py --loop -i 30 # interwał 30 s
```

## Format `reports.jsonl`

```json
{"timestamp":"2026-04-21T09:25:52+02:00","lux_lx":217.6999969482422,"temperature_2m_c":9.3,"modbus_rtu":{"slave_id":1,"start_addr":0,"holding_registers":[10,20,30,40]},"modbus_tcp":{"host":"127.0.0.1","port":502,"unit_id":1,"start_addr":0,"holding_registers":[25684,25684,25684,25684]},"ping_ok":true}
```