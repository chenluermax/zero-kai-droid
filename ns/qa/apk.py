"""Read-only APK layout checks for the original offline-only S2a package."""

import hashlib
import struct
import zlib
from dataclasses import dataclass

from profile import checked_path, require


LIBRARY = "lib/arm64-v8a/libdmhost.so"
MANIFEST = "AndroidManifest.xml"
EOCD = struct.Struct("<4s4H2IH")
CENTRAL = struct.Struct("<4s6H3I5H2I")
LOCAL = struct.Struct("<4s5H3I2H")
CHUNK_SIZE = 256 * 1024
SIGNING_MAGIC = b"APK Sig Block 42"
SIGNING_IDS = {0x7109871A: "v2", 0xF05368C0: "v3", 0x1B93AD61: "v3.1"}


@dataclass(frozen=True)
class Entry:
    name: str
    offset: int
    metadata: tuple


def read_at(handle, offset, size, name):
    handle.seek(offset)
    data = handle.read(size)
    require(len(data) == size, "zip_truncated", name, f"incomplete range at byte {offset}")
    return data


def central_bounds(handle):
    # The fixed packer's offline package has a single-disk, uncommented classic EOCD.
    size = handle.seek(0, 2)
    require(size >= EOCD.size, "zip_truncated", "EOCD", "missing footer")
    eocd_at = size - EOCD.size
    fields = EOCD.unpack(read_at(handle, eocd_at, EOCD.size, "EOCD"))
    magic, disk, cd_disk, entries_here, entries_total, cd_bytes, cd_at, comment = fields
    require(magic == b"PK\x05\x06" and disk == cd_disk == comment == 0,
            "zip_footer", "EOCD", "expected single-disk classic ZIP footer without a comment")
    require(entries_here == entries_total == 2, "apk_entries", "EOCD", "expected exactly two ZIP entries")
    require(0 < cd_bytes <= 128 * 1024 and cd_at + cd_bytes == eocd_at,
            "zip_central_range", "EOCD", "central directory range does not end at footer")
    return cd_at, cd_bytes


def central_entries(handle, cd_at, cd_bytes):
    data = read_at(handle, cd_at, cd_bytes, "central directory")
    cursor = 0
    entries = []
    expected_names = {name.encode("ascii"): name for name in (MANIFEST, LIBRARY)}
    for index in range(2):
        location = f"central directory entry {index + 1}"
        require(cursor + CENTRAL.size <= len(data), "zip_central_range", location, "truncated central header")
        fields = CENTRAL.unpack_from(data, cursor)
        magic, _, *remaining = fields
        metadata = tuple(remaining[:8])
        name_len, extra_len, comment_len, disk, _, _, offset = remaining[8:]
        require(magic == b"PK\x01\x02" and disk == 0, "zip_central", location, "bad signature or disk number")
        name_at = cursor + CENTRAL.size
        cursor = name_at + name_len + extra_len + comment_len
        require(cursor <= len(data), "zip_central_range", location, "truncated central entry")
        name = expected_names.pop(data[name_at:name_at + name_len], None)
        require(name is not None, "apk_entries", location, "unexpected or repeated entry name")
        entries.append(Entry(name, offset, metadata))
    require(cursor == len(data), "zip_central_range", "central directory", "unaccounted central directory bytes")
    return entries


def local_range(handle, item, cd_at):
    name = item.name
    offset = item.offset
    require(0 <= offset <= cd_at - LOCAL.size, "zip_local_range", name, "local header outside entry area")
    header = LOCAL.unpack(read_at(handle, offset, LOCAL.size, name))
    magic, _, flags, method, _, _, crc, packed, unpacked, name_len, extra_len = header
    require(magic == b"PK\x03\x04", "zip_local_magic", name, f"bad signature at byte {offset}")
    require(flags == item.metadata[1] == 0, "zip_flags", name, "unexpected flags or local/central mismatch")
    require(method == item.metadata[2] == 0, "zip_compression", name,
            "expected STORED in both local and central headers")
    require(header[1:9] == item.metadata and packed == unpacked > 0,
            "zip_local_mismatch", name, "metadata differs between local and central headers or length is invalid")
    data_at = offset + LOCAL.size + name_len + extra_len
    end = data_at + packed
    require(offset + LOCAL.size < data_at <= end <= cd_at, "zip_local_range", name,
            "name, extra field or payload crosses central directory")
    require(read_at(handle, offset + LOCAL.size, name_len, name) == name.encode("ascii"),
            "zip_local_mismatch", name, "local filename differs from central directory")
    if name == LIBRARY:
        require(data_at % 16384 == 0, "apk_alignment", name, f"data offset {data_at} is not 16 KiB aligned")
    return data_at, end, crc


def digest_stream(handle, size=None):
    digest = hashlib.sha256()
    crc = 0
    while size is None or size > 0:
        chunk = handle.read(CHUNK_SIZE if size is None else min(CHUNK_SIZE, size))
        if not chunk:
            require(size is None, "zip_truncated", "payload", "short read")
            break
        digest.update(chunk)
        crc = zlib.crc32(chunk, crc)
        if size is not None:
            size -= len(chunk)
    return digest.hexdigest(), crc


def signing_block(handle, start, cd_at):
    location = "APK Signing Block"
    require(cd_at - start >= 32, "apk_signing_block", location, "missing block before central directory")
    footer, magic = struct.unpack("<Q16s", read_at(handle, cd_at - 24, 24, location))
    leading, = struct.unpack("<Q", read_at(handle, start, 8, location))
    require(magic == SIGNING_MAGIC and leading == footer == cd_at - start - 8,
            "apk_signing_block", location, "block is not bounded by entry data and central directory")
    cursor, limit = start + 8, cd_at - 24
    ids = {}
    while cursor < limit:
        require(limit - cursor >= 12, "apk_signing_pair", location, "truncated signing record header")
        size, identifier = struct.unpack("<QI", read_at(handle, cursor, 12, location))
        require(4 <= size <= limit - cursor - 8 and identifier not in ids,
                "apk_signing_pair", location, "invalid record size or duplicate ID")
        ids[identifier] = size - 4
        cursor += size + 8
    return {"offset": start, "bytes": cd_at - start,
            "record_value_bytes": {hex(key): value for key, value in ids.items()},
            "schemes_present": {version: key in ids for key, version in SIGNING_IDS.items()}}


def inspect_zip(handle):
    cd_at, cd_bytes = central_bounds(handle)
    items = central_entries(handle, cd_at, cd_bytes)
    end = 0
    names = {}
    for item in sorted(items, key=lambda entry: entry.offset):
        require(item.offset == end, "zip_entry_layout", item.name, "local entries must start at zero and be contiguous")
        data_at, end, expected_crc = local_range(handle, item, cd_at)
        handle.seek(data_at)
        digest, crc = digest_stream(handle, end - data_at)
        require(crc == expected_crc, "zip_crc", item.name, "CRC mismatch in stored payload")
        names[item.name] = {"data_offset": data_at, "bytes": end - data_at, "sha256": digest, "method": "STORE"}
    return names, signing_block(handle, end, cd_at)


def check_layout(apk_path, elf_path):
    apk_path = checked_path(apk_path)
    elf_path = checked_path(elf_path)
    with apk_path.open("rb") as handle:
        names, signing = inspect_zip(handle)
        handle.seek(0)
        apk_sha256, _ = digest_stream(handle)
    with elf_path.open("rb") as handle:
        elf_sha256, _ = digest_stream(handle)
    require(names[LIBRARY]["sha256"] == elf_sha256, "apk_elf_digest", LIBRARY,
            "stored library does not match build output")
    return {"apk_sha256": apk_sha256, "entries": names, "signing_block": signing,
            "signature": "not_run", "manifest": "not_run"}
