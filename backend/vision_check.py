"""Manual, offline Vision check with an in-memory bitmap. No personal files."""
import struct
import zlib

from offercheck.ingestion import recognize


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def synthetic_png():
    letters = {"T": [31,4,4,4,4,4,4], "E": [31,16,16,30,16,16,31], "S": [15,16,16,14,1,1,30]}
    rows = []
    for y in range(-4, 11):
        bits = "".join((f"{letters[c][y]:05b}" if 0 <= y < 7 else "00000") + "00" for c in "TEST")
        pixels = bytes(0 if b == "1" else 255 for b in "0000" + bits + "0000" for _ in range(10))
        rows.extend([b"\0" + pixels] * 10)
    header = struct.pack(">IIBBBBB", 360, 150, 8, 0, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))


if __name__ == "__main__":
    try:
        print("Vision recognized TEST:", recognize(synthetic_png()).upper() == "TEST")
    except Exception as error:
        print("Vision unavailable", getattr(error, "returncode", None))
