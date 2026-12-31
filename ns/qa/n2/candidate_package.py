"""ZIP directory checks shared by the font and driver packaging policies."""

import hashlib

from apk import CENTRAL, EOCD, Entry, read_at
from profile import SHA256, require


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def digest_text(value):
    return type(value) is str and SHA256.fullmatch(value) is not None


def candidate_entries(handle, expected):
    size = handle.seek(0, 2)
    require(size >= EOCD.size, "zip_truncated", "EOCD", "missing footer")
    at = size - EOCD.size
    magic, disk, cd_disk, disk_count, count, cd_size, cd_at, comment = EOCD.unpack(
        read_at(handle, at, EOCD.size, "EOCD"))
    require(magic == b"PK\x05\x06" and disk == cd_disk == comment == 0,
            "zip_footer", "EOCD", "expected one-disk classic ZIP without a comment")
    require(disk_count == count and 0 < cd_size <= 128 * 1024 and cd_at + cd_size == at
            and count * CENTRAL.size <= cd_size,
            "zip_central_range", "EOCD", "invalid central directory range or entry count")
    data = read_at(handle, cd_at, cd_size, "central directory")
    cursor, seen = 0, {}
    names = {name.encode("ascii"): name for name in expected}
    for index in range(count):
        location = f"central directory[{index}]"
        require(cursor + CENTRAL.size <= len(data), "zip_central_range", location, "truncated entry header")
        magic, _, *fields = CENTRAL.unpack_from(data, cursor)
        name_length, extra_length, comment_length, disk, _, _, offset = fields[8:]
        name_at = cursor + CENTRAL.size
        cursor = name_at + name_length + extra_length + comment_length
        require(magic == b"PK\x01\x02" and disk == 0 and cursor <= len(data),
                "zip_central", location, "invalid central record or entry range")
        raw = data[name_at:name_at + name_length]
        name = names.get(raw)
        require(name is not None and name not in seen, "candidate_apk_entry", location,
                f"unexpected or duplicate entry {raw[:80]!r}")
        seen[name] = Entry(name, offset, tuple(fields[:8]))
    require(cursor == len(data), "zip_central_range", "central directory", "unaccounted central bytes")
    require(seen.keys() == expected, "candidate_apk_entry", "central directory",
            "missing required entry: " + ", ".join(sorted(expected - seen.keys())))
    return cd_at, seen
