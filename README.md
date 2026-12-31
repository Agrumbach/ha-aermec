# Aermec VRF for Home Assistant

Custom integration for Aermec VRF systems that are connected through an Aermec
MVAGW gateway over Modbus TCP. It polls the gateway locally and needs no cloud
and no YAML.

This is an independent project. It is not affiliated with or endorsed by Aermec.

## Status

| Function | Real system | Simulated system |
|---|---|---|
| Reading all values | tested | tested |
| Power, target temperature | tested | tested |
| Fan setting | auto, low and high tested | tested |
| Changing the operating mode | heat and fan only tested, cool not tested yet | tested |
| Error messages | no error has occurred yet | tested |

The real system has 19 indoor units and one outdoor system, running Home
Assistant 2026.12.4. Older versions of Home Assistant are not supported. Only
the first outdoor system of a gateway is read.

## Entities

For each indoor unit:

| Entity | Content |
|---|---|
| Climate | Off, heat, cool, fan only, target temperature 16–30 °C, room temperature, fan setting, current action |
| Power | Switches the unit on and off |
| Current temperature | Measured room temperature |
| Target temperature | Temperature the unit is set to |
| Fan | Actual fan speed |
| Status | Raw value, 170 = on, 85 = off, disabled by default |
| Problem | On if there is an error or the unit is offline, details in the `errors` attribute |

For the system: outdoor temperature, compressor, outdoor unit problem and the
connection to the gateway.

The interface is available in English and German. In templates and automations
the `errors` attribute contains fixed keys such as `water_full`, independent of
the language.

## Installation

### HACS

1. HACS → menu → Custom repositories.
2. Add `https://github.com/Agrumbach/ha-aermec` with the type Integration.
3. Download Aermec VRF and restart Home Assistant.

### Manual

Copy `custom_components/aermec` to `/config/custom_components/aermec` and
restart Home Assistant.

## Setup

Settings → Devices & services → Add integration → Aermec VRF.

| Field | Value |
|---|---|
| Host | Address of the gateway or of a Modbus proxy |
| Port | Usually 502 |
| Modbus device address | Usually 1 |
| Number of indoor units | Units connected to the gateway |
| Polling interval | 15 seconds by default |

If other devices talk to the gateway as well, put a Modbus proxy in between.

## Good to know

- **Fan setting:** The gateway only reports the actual fan speed, not the
  setting. The climate entity therefore shows the setting last chosen in Home
  Assistant. Changes made on the wall controller do not appear there.
- **Operating mode:** The system ignores a mode that conflicts with the master
  indoor unit. Home Assistant then returns to the previous value after a few
  seconds. An accepted change can take up to about 15 seconds. Until then, Home
  Assistant may briefly show the previous mode again.
- **Target temperature in fan only mode:** The unit may report a different target
  temperature. The previous one returns when you switch back to heating.
- **Dry and auto** are displayed but cannot be selected.
- **Troubleshooting:** Settings → Devices & services → Aermec VRF → Download
  diagnostics contains all raw values. The host is removed.

## Registers

Source: Aermec document 5389957_02, "MVAGW Communication protocol V2.0". The
gateway supports the function codes 1, 3, 15 and 16.

Holding registers, indoor unit `n` starts at `100 + 25 * (n - 1)`:

| Offset | Content |
|---|---|
| +2 | Power: 170 = on, 85 = off |
| +3 | Mode: 1 cool, 2 dry, 3 fan, 4 heat; write 5 = auto; read 5/6 = auto cooling/heating |
| +4 | Target temperature × 10 |
| +5 | Write: 1 auto, 2 to 6 low to high, 7 turbo. Read: 1 stopped, 2 to 8 super low to super high, 9 to 11 quiet |
| +16 | Room temperature × 10 |

Register 6507 holds the outdoor temperature × 10.

| Coil | Content |
|---|---|
| `120 + (n - 1)` | Indoor unit n present |
| `408 + 64 * (n - 1)` to `+16` | Errors of indoor unit n |
| 16800 to 16831, 16835, 16836 | Errors of the outdoor unit |
| 16834 | Compressor running |

## Development

`tests/fake_gateway.py` simulates a system with 19 indoor units and can be
started on its own. `tools/read_registers.py` prints the registers of a real
system without writing anything. The tests need the package
`pytest-homeassistant` from the Home Assistant Core repository.

## License

[MIT](LICENSE)
