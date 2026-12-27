"""Draws wmm/wmm.ico, the icon of the shortcuts and of the setup, with the same code as the icon next to the clock:

    python tools/make_icon.py"""
from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from wmm.agent import tray  # noqa: E402

SMALL, LARGE = (16, 20, 24, 32, 40, 48, 64), 256


def png(size: int) -> bytes:
    """The large size is a PNG inside the icon: as a bitmap it would weigh 260 KB."""
    pixel = tray.picture(size)[40:40 + size * size * 4]
    righe = []
    for j in range(size - 1, -1, -1):  # the bitmap starts from the bottom, in blue-green-red order
        riga = pixel[j * size * 4:(j + 1) * size * 4]
        righe.append(b"\x00" + b"".join(bytes((riga[i + 2], riga[i + 1], riga[i], riga[i + 3])) for i in range(0, len(riga), 4)))

    def pezzo(tipo: bytes, dati: bytes) -> bytes:
        return struct.pack(">I", len(dati)) + tipo + dati + struct.pack(">I", zlib.crc32(tipo + dati))
    return b"\x89PNG\r\n\x1a\n" + pezzo(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) + pezzo(b"IDAT", zlib.compress(b"".join(righe), 9)) + pezzo(b"IEND", b"")


def icon() -> bytes:
    disegni = [(s, tray.picture(s)) for s in SMALL] + [(LARGE, png(LARGE))]
    testa, posto = struct.pack("<HHH", 0, 1, len(disegni)), 6 + 16 * len(disegni)
    for lato, dati in disegni:
        testa += struct.pack("<BBBBHHII", lato % 256, lato % 256, 0, 0, 1, 32, len(dati), posto)
        posto += len(dati)
    return testa + b"".join(d for _, d in disegni)


if __name__ == "__main__":
    (ROOT / "wmm" / "wmm.ico").write_bytes(icon())
    print(ROOT / "wmm" / "wmm.ico")
