"""Schlanker Modbus-TCP-Client.

Bewusst ohne pymodbus: Home Assistant legt dessen Version für die eigene
Modbus-Integration fest, eine zweite Vorgabe würde damit kollidieren.
"""

from __future__ import annotations

import asyncio
import contextlib
import struct

FC_READ_COILS = 1
FC_READ_HOLDING = 3
FC_WRITE_MULTIPLE = 16


class ModbusError(Exception):
    """Basisklasse aller Modbus-Fehler."""


class ModbusConnectionError(ModbusError):
    """Gateway nicht erreichbar oder Verbindung abgebrochen."""


class ModbusTimeoutError(ModbusConnectionError):
    """Keine Antwort innerhalb der Wartezeit."""


class ModbusResponseError(ModbusError):
    """Das Gateway hat mit einem Modbus-Fehlercode geantwortet."""

    def __init__(self, code: int) -> None:
        """Fehlercode merken."""
        super().__init__(f"Modbus exception code {code}")
        self.code = code


class ModbusTcpClient:
    """Modbus-TCP-Client mit einer dauerhaften, bei Bedarf erneuerten Verbindung."""

    def __init__(self, host: str, port: int, unit_id: int, timeout: float = 10) -> None:
        """Verbindungsdaten merken, die Verbindung entsteht bei der ersten Anfrage."""
        self._host = host
        self._port = port
        self._unit_id = unit_id
        self._timeout = timeout
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._transaction_id = 0
        self._lock = asyncio.Lock()

    async def read_holding(self, address: int, count: int) -> list[int]:
        """Holding-Register lesen."""
        pdu = await self._request(struct.pack(">BHH", FC_READ_HOLDING, address, count))
        if len(pdu) != 2 + count * 2 or pdu[1] != count * 2:
            raise ModbusError(f"Unexpected response length for register {address}")
        return list(struct.unpack(f">{count}H", pdu[2:]))

    async def read_coils(self, address: int, count: int) -> list[bool]:
        """Coils lesen."""
        size = (count + 7) // 8
        pdu = await self._request(struct.pack(">BHH", FC_READ_COILS, address, count))
        if len(pdu) != 2 + size or pdu[1] != size:
            raise ModbusError(f"Unexpected response length for coil {address}")
        return [bool(pdu[2 + i // 8] >> i % 8 & 1) for i in range(count)]

    async def write_register(self, address: int, value: int) -> None:
        """Ein Register schreiben, das Gateway kennt dafür nur Funktionscode 16."""
        request = struct.pack(">BHHBH", FC_WRITE_MULTIPLE, address, 1, 2, value)
        if await self._request(request) != request[:5]:
            raise ModbusError(f"Write to register {address} not confirmed")

    async def close(self) -> None:
        """Verbindung schließen."""
        async with self._lock:
            await self._disconnect()

    async def _request(self, pdu: bytes) -> bytes:
        async with self._lock:
            reused = self._writer is not None
            try:
                return await self._exchange(pdu)
            except ModbusTimeoutError:
                raise
            except ModbusConnectionError:
                # Das Gateway darf eine ruhende Verbindung schließen. Alle
                # Anfragen sind wiederholbar, daher einmal neu verbinden.
                if not reused:
                    raise
                return await self._exchange(pdu)

    async def _exchange(self, pdu: bytes) -> bytes:
        done = False
        try:
            async with asyncio.timeout(self._timeout):
                if self._writer is None:
                    self._reader, self._writer = await asyncio.open_connection(
                        self._host, self._port
                    )
                response = await self._send_and_receive(pdu)
            done = True
        except TimeoutError as err:
            raise ModbusTimeoutError(
                f"No response from {self._host}:{self._port}"
            ) from err
        except (OSError, EOFError) as err:
            raise ModbusConnectionError(
                f"Connection to {self._host}:{self._port} failed: {err}"
            ) from err
        finally:
            # Auch bei Abbruch: Eine verspätete Antwort darf nicht bei der
            # nächsten Anfrage landen.
            if not done:
                await self._disconnect()

        if response[0] == pdu[0] | 0x80 and len(response) == 2:
            raise ModbusResponseError(response[1])
        if response[0] != pdu[0]:
            raise ModbusError(f"Unexpected function code {response[0]}")
        return response

    async def _send_and_receive(self, pdu: bytes) -> bytes:
        assert self._reader is not None and self._writer is not None
        self._transaction_id = self._transaction_id % 0xFFFF + 1
        self._writer.write(
            struct.pack(">HHHB", self._transaction_id, 0, len(pdu) + 1, self._unit_id)
            + pdu
        )
        await self._writer.drain()
        while True:
            header = await self._reader.readexactly(7)
            transaction_id, protocol, length, _ = struct.unpack(">HHHB", header)
            if protocol != 0 or not 3 <= length <= 254:
                raise ModbusConnectionError("Invalid Modbus response")
            response = await self._reader.readexactly(length - 1)
            if transaction_id == self._transaction_id:
                return response

    async def _disconnect(self) -> None:
        writer, self._reader, self._writer = self._writer, None, None
        if writer is not None:
            writer.close()
            with contextlib.suppress(OSError, TimeoutError):
                async with asyncio.timeout(1):
                    await writer.wait_closed()
