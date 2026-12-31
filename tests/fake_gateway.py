"""Simuliertes Modbus-Gateway mit den Registern der 19 Innengeräte.

Eigenständig startbar: python tests/fake_gateway.py [PORT]
"""

from __future__ import annotations

import asyncio
import struct
import sys

# Gerät: (Status, Betriebsart, Solltemperatur, Drehzahl, Ist-Temperatur)
UNITS = {
    1: (170, 4, 21, 1, 22),
    2: (170, 4, 21, 3, 21),
    3: (170, 3, 23, 5, 27),
    4: (85, 4, 22, 1, 21),
    5: (170, 4, 21, 1, 22),
    6: (170, 4, 21, 3, 21),
    7: (170, 4, 20, 1, 21),
    8: (170, 4, 21, 1, 22),
    9: (85, 4, 16, 1, 14),
    10: (85, 4, 22, 1, 21),
    11: (170, 4, 23, 5, 23),
    12: (170, 4, 20, 1, 21),
    13: (170, 4, 21, 1, 22),
    14: (85, 4, 18, 1, 19),
    15: (85, 3, 24, 1, 20),
    16: (170, 4, 20, 1, 21),
    17: (85, 3, 17, 1, 20),
    18: (170, 4, 17, 1, 21),
    19: (170, 4, 21, 1, 22),
}


class FakeGateway:
    """Beantwortet wie das echte Gateway nur die Funktionscodes 1, 3 und 16."""

    def __init__(self) -> None:
        self.registers = dict.fromkeys(range(8240), 0)
        for n, (power, mode, target, fan, current) in UNITS.items():
            base = 100 + 25 * (n - 1)
            self.registers |= {
                base + 2: power,
                base + 3: mode,
                base + 4: target * 10,
                base + 5: fan,
                base + 16: current * 10,
            }
        self.registers[6507] = 60
        self.coils = {88, 425, 16834} | {119 + n for n in UNITS}
        self.writes: list[tuple[int, int]] = []
        self.silent = False
        self.error: int | None = None
        self.reads = 0
        self.connections = 0
        self.port = 0
        self._server: asyncio.Server | None = None
        self._writers: set[asyncio.StreamWriter] = set()

    async def start(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self._server = await asyncio.start_server(self._serve, host, port)
        self.port = self._server.sockets[0].getsockname()[1]

    def drop_connections(self) -> None:
        for writer in self._writers:
            writer.close()

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            self.drop_connections()
            await self._server.wait_closed()
            self._server = None

    async def _serve(self, reader, writer) -> None:
        self.connections += 1
        self._writers.add(writer)
        try:
            while True:
                tid, _, length, unit = struct.unpack(
                    ">HHHB", await reader.readexactly(7)
                )
                response = self._handle(await reader.readexactly(length - 1))
                if response is not None:
                    writer.write(
                        struct.pack(">HHHB", tid, 0, len(response) + 1, unit) + response
                    )
                    await writer.drain()
        except (EOFError, OSError):
            pass
        finally:
            self._writers.discard(writer)
            writer.close()

    def _handle(self, pdu: bytes) -> bytes | None:
        code, address, count = struct.unpack(">BHH", pdu[:5])
        if self.silent:
            return None
        if self.error is not None:
            return bytes([code | 0x80, self.error])
        if code == 1 and count <= 2000:
            self.reads += 1
            data = bytearray((count + 7) // 8)
            for i in range(count):
                if address + i in self.coils:
                    data[i // 8] |= 1 << i % 8
            return bytes([1, len(data)]) + data
        if code == 3 and count <= 127:
            self.reads += 1
            words = (self.registers[a] for a in range(address, address + count))
            return bytes([3, count * 2]) + b"".join(
                struct.pack(">H", word) for word in words
            )
        if code == 16:
            for i in range(count):
                (word,) = struct.unpack(">H", pdu[6 + 2 * i : 8 + 2 * i])
                self.write(address + i, word)
            return pdu[:5]
        return bytes([code | 0x80, 3 if code in (1, 3) else 1])

    def write(self, address: int, value: int) -> None:
        self.writes.append((address, value))
        # Unter der Lüfteradresse liest man die Drehzahl, nicht die Vorgabe.
        is_fan = address < 6500 and (address - 100) % 25 == 5
        self.registers[address] = value + 1 if is_fan and value > 1 else value


async def _main() -> None:
    gateway = FakeGateway()
    await gateway.start("0.0.0.0", int(sys.argv[1]) if len(sys.argv) > 1 else 5020)
    print(f"Gateway läuft auf Port {gateway.port}", flush=True)
    seen = 0
    while True:
        await asyncio.sleep(0.2)
        for address, value in gateway.writes[seen:]:
            print(f"SCHREIBEN Register {address} = {value}", flush=True)
        seen = len(gateway.writes)


if __name__ == "__main__":
    asyncio.run(_main())
