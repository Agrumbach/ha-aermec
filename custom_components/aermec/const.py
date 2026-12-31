"""Konstanten der Aermec-Integration.

Adressen und Werte nach "MVAGW Communication protocol V2.0" (5389957_02).
"""

DOMAIN = "aermec"

CONF_UNIT_ID = "unit_id"
CONF_IDU_COUNT = "idu_count"

DEFAULT_PORT = 502
DEFAULT_UNIT_ID = 1
DEFAULT_SCAN_INTERVAL = 15
MAX_IDU_COUNT = 255

# Holding-Register: Innengerät n (ab 1) belegt 25 Wörter ab 100 + 25 * (n - 1).
IDU_BASE_ADDRESS = 100
IDU_BLOCK_SIZE = 25
OFFSET_POWER = 2
OFFSET_MODE = 3
OFFSET_TARGET_TEMP = 4
OFFSET_FAN = 5
OFFSET_CURRENT_TEMP = 16
OUTDOOR_TEMP_ADDRESS = 6507

# Coils: Innengerät n belegt 64 Bits ab 408 + 64 * (n - 1).
IDU_PRESENT_COIL = 120
IDU_COIL_BASE = 408
IDU_COIL_SIZE = 64
OUTDOOR_COIL_BASE = 16800
OUTDOOR_COIL_COUNT = 37
OFFSET_COMM_ERROR = 1
OFFSET_COMPRESSOR = 34

POWER_ON = 0xAA
POWER_OFF = 0x55

MODE_COOL = 1
MODE_FAN_ONLY = 3
MODE_HEAT = 4

FAN_STOPPED = 1

TEMP_SCALE = 10
MIN_TEMP = 16
MAX_TEMP = 30

# Störungsbits relativ zum ersten Bit des Geräts, Klartext in translations/.
IDU_ERRORS = {
    0: "general_error",
    1: "gateway_communication",
    2: "unit_protection",
    3: "fan_protection",
    4: "water_full",
    5: "overcurrent",
    6: "freeze_protection",
    7: "mode_conflict",
    8: "circuit_board",
    9: "temperature_sensor",
    10: "ambient_sensor",
    11: "inlet_pipe_sensor",
    12: "outlet_pipe_sensor",
    13: "humidity_sensor",
    14: "project_number_conflict",
    15: "no_master",
    16: "unit_quantity",
}
OUTDOOR_ERRORS = {
    0: "general_error",
    1: "gateway_communication",
    2: "four_way_valve",
    3: "pressure_ratio",
    4: "high_pressure",
    5: "high_pressure_2",
    6: "high_discharge_temp",
    7: "overcurrent",
    8: "system_communication",
    9: "outdoor_sensor",
    10: "discharge_sensor_loose",
    11: "high_pressure_sensor",
    12: "low_pressure_sensor",
    13: "discharge_sensor",
    14: "capacity_mismatch",
    15: "defrost_sensor",
    16: "subcooler_sensor",
    17: "separator_sensor",
    18: "fan_board",
    19: "compressor_board",
    20: "compressor_operation",
    21: "compressor_voltage",
    22: "fan_operation",
    23: "fan_voltage",
    24: "module_1",
    25: "module_2",
    26: "module_3",
    27: "module_4",
    28: "high_pressure_too_low",
    29: "low_discharge_temp",
    30: "pressure_sensor",
    31: "other_error",
    35: "unrecoverable",
    36: "recoverable",
}


def idu_base_address(idu: int) -> int:
    """Startadresse des Registerblocks von Innengerät idu (ab 1)."""
    return IDU_BASE_ADDRESS + IDU_BLOCK_SIZE * (idu - 1)
