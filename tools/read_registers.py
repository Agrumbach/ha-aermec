"""Liest Holding-Register einer Aermec-Anlage. Nur lesend (Modbus-Funktionscode 3).

Aufruf: python tools/read_registers.py HOST [ERSTES_GERAET] [LETZTES_GERAET]
"""

import socket
import struct
import sys
import time

PORT = 502
UNIT_ID = 1
BASE = 100
BLOCK = 25
PAUSE = 0.3
TIMEOUT = 5


def recv_exact(sock: socket.socket, length: int) -> bytes:
    data = b""
    while len(data) < length:
        chunk = sock.recv(length - len(data))
        if not chunk:
            raise ConnectionError("Verbindung vom Gateway beendet")
        data += chunk
    return data


def read_holding(sock: socket.socket, tid: int, address: int, count: int) -> list[int]:
    sock.sendall(struct.pack(">HHHBBHH", tid, 0, 6, UNIT_ID, 3, address, count))
    rx_tid, _, length, _ = struct.unpack(">HHHB", recv_exact(sock, 7))
    pdu = recv_exact(sock, length - 1)
    if rx_tid != tid:
        raise ValueError(f"Falsche Transaktionsnummer {rx_tid} statt {tid}")
    if pdu[0] & 0x80:
        raise ValueError(f"Modbus-Fehlercode {pdu[1]}")
    return list(struct.unpack(f">{count}H", pdu[2 : 2 + count * 2]))


def main() -> int:
    host = sys.argv[1]
    first = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    last = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    errors = 0
    print("IDU  Adr | " + " ".join(f"{'+' + str(i):>5}" for i in range(BLOCK)))
    with socket.create_connection((host, PORT), timeout=TIMEOUT) as sock:
        for idu in range(first, last + 1):
            address = BASE + BLOCK * (idu - 1)
            started = time.monotonic()
            try:
                values = read_holding(sock, idu, address, BLOCK)
            except ValueError as err:
                errors += 1
                print(f"{idu:>3}  {address} | {err}")
            else:
                ms = (time.monotonic() - started) * 1000
                print(
                    f"{idu:>3}  {address} | "
                    + " ".join(f"{v:>5}" for v in values)
                    + f"  ({ms:.0f} ms)"
                )
            time.sleep(PAUSE)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
