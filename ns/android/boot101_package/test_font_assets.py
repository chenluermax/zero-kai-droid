"""Synthetic ZIP fixture with explicit data alignment."""

import io
import struct
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo


def fixture_zip(entries, compressed=None):
    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        for name, payload, alignment in entries:
            info = ZipInfo(name)
            gap = -(stream.tell() + 30 + len(name.encode("ascii"))) % alignment
            while 0 < gap < 4:
                gap += alignment
            if gap:
                info.extra = struct.pack("<HH", 0xd935, gap - 4) + bytes(gap - 4)
            archive.writestr(info, payload, compress_type=ZIP_DEFLATED if name == compressed else ZIP_STORED)
    return stream.getvalue()
