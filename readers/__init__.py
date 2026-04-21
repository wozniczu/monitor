"""
Pakiet z funkcjami odczytu danych z roznych zrodel.

Zawiera osobne moduly dla kazdego zrodla danych:
- lux_serial  - luksomierz na porcie szeregowym (pyserial)
- modbus_rtu  - rejestry Modbus RTU (pyserial)
- modbus_tcp  - rejestry Modbus TCP (pymodbus)
- weather     - temperatura z API Open-Meteo (requests)
- network     - ping hosta docelowego (subprocess)
"""
