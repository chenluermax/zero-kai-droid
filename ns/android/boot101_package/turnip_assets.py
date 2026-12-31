"""Opt-in Boot101 Turnip R8 archive policy. No signing or device operations."""

import io
import struct

from public_check import pinned, sdk_evidence, v2_certificate
from apk import CENTRAL, EOCD, LIBRARY, LOCAL, MANIFEST, digest_stream, local_range, signing_block
from assembly import LIBRARY_LIMIT, check_display, digest, encode, profile_from_tables
from candidate_package import candidate_entries, digest_text
from font_assets import ASSET_PINS, FONT_ALIGNMENTS, asset_entries
from font_public import MANIFEST_SHA256
from profile import checked_path, require


LIB_DIR = LIBRARY.rsplit("/", 1)[0] + "/"
DRIVER = LIB_DIR + "libvulkan.ad07xx.so"
DRIVER_PIN = (17159433, "fdd378520022f88b0363dd1f77f6989332730271712621523075fe4eb4de2a09")
# TurnipLoader/run-01 and TurnipR8. A caller cannot substitute its own build and matching pins.
EXTRA_PINS = {
    LIB_DIR + "libadrenotools.so": (1384536, "1c98b061a23a1c7d769fec07118e56da05e93acc6481fabc718ef9cb70fde876"),
    LIB_DIR + "libhook_impl.so": (487048, "73c5dfdaaa03c2d766cbc858cf8042cf2560b6cfc2730db71b45085cfed8aa63"),
    LIB_DIR + "libmain_hook.so": (5576, "25d694bb1d4ced141825b238d9d860d349b8ea44bfc55c6952501c01bfa21529"),
    LIB_DIR + "libfile_redirect_hook.so": (5248, "2effb686e85b025d2cb6c2e5a0b29656b2ee9628e99495bf6f2ca9ddd56ec242"),
    LIB_DIR + "libgsl_alloc_hook.so": (5720, "b1549ad698ccfa7eae2586f30a385f1d13e9f033cbcc1513e3c47f200c89e068"),
    DRIVER: DRIVER_PIN,
}
EXTRA_NAMES = tuple(EXTRA_PINS)
TURNIP_ALIGNMENTS = FONT_ALIGNMENTS | dict.fromkeys(EXTRA_NAMES, 16384)
APK_LIMIT = 32 << 20
SIGNING_RESERVE = 64 << 10
UNSIGNED_LIMIT = APK_LIMIT - SIGNING_RESERVE


def extra_pins(extras):
    """Snapshot independently accepted {archive_name: (bytes, sha256)} pins."""
    require(isinstance(extras, dict) and extras.keys() == set(EXTRA_NAMES),
            "turnip_names", "extras", "expected exactly the five loader libraries and R8")
    pins = {}
    for name in EXTRA_NAMES:
        pin = extras[name]
        require(isinstance(pin, (list, tuple)) and len(pin) == 2
                and type(pin[0]) is int and digest_text(pin[1]),
                "turnip_pin", name, "expected byte count and lowercase SHA-256")
        length, sha = pin
        require((length, sha) == EXTRA_PINS[name], "turnip_pin", name, "library lock differs from run-01 or R8")
        pins[name] = (length, sha)
    return pins


def _check_elf(header, name):
    require(header.startswith(b"\x7fELF\x02\x01\x01") and struct.unpack_from("<HH", header, 16) == (3, 183),
            "turnip_elf", name, "expected little-endian AArch64 ELF64 ET_DYN")


def planned_size(manifest_bytes, display_bytes, *, extras):
    """Exact unsigned size for the reviewed build_zip (local padding only)."""
    require(type(display_bytes) is int and 64 <= display_bytes <= LIBRARY_LIMIT,
            "turnip_size", LIBRARY, "invalid Display size")
    sizes = {MANIFEST: manifest_bytes, LIBRARY: display_bytes}
    sizes.update({name: pin[0] for name, pin in (ASSET_PINS | extra_pins(extras)).items()})
    cursor, directory = 0, EOCD.size
    for name, alignment in TURNIP_ALIGNMENTS.items():
        require(type(sizes[name]) is int and sizes[name] > 0, "turnip_size", name, "invalid length")
        cursor += LOCAL.size + len(name)
        padding = -cursor % alignment
        cursor += padding + (alignment if 0 < padding < 4 else 0) + sizes[name]
        directory += CENTRAL.size + len(name)
    require(cursor + directory <= UNSIGNED_LIMIT, "turnip_size", "ZIP", "insufficient signing reserve")
    return cursor + directory


def check_turnip_archive(handle, *, manifest_sha256, elf_sha256, extras):
    """Check all thirteen local and central entries, retaining the original seven first."""
    require(0 < handle.seek(0, 2) <= UNSIGNED_LIMIT, "turnip_size", "ZIP", "unsigned budget exceeded")
    require(manifest_sha256 == MANIFEST_SHA256 and digest_text(elf_sha256),
            "turnip_input", "ZIP", "expected the fixed extractNativeLibs=true manifest and Display digest")
    pins = {MANIFEST: (None, MANIFEST_SHA256), LIBRARY: (None, elf_sha256)} | ASSET_PINS | extra_pins(extras)
    central, entries = candidate_entries(handle, set(TURNIP_ALIGNMENTS))
    require(tuple(entries) == tuple(TURNIP_ALIGNMENTS), "turnip_order", "ZIP", "unexpected central order")
    end = 0
    layout = {}
    for name, entry in entries.items():
        require(entry.offset == end, "turnip_order", name, "unexpected local order or gap")
        start, end, expected_crc = local_range(handle, entry, central)
        length = end - start
        size, expected = pins[name]
        require(start % TURNIP_ALIGNMENTS[name] == 0, "turnip_alignment", name, "unexpected data alignment")
        require(size is None or length == size, "turnip_size", name, "unexpected entry size")
        handle.seek(start)
        if name in EXTRA_NAMES:
            _check_elf(handle.read(64), name)
            handle.seek(start)
        actual, crc = digest_stream(handle, length)
        require(crc == expected_crc, "turnip_crc", name, "payload CRC differs")
        require(actual == expected, "turnip_digest", name, "payload SHA-256 differs")
        layout[name] = {"sha256": actual, "bytes": length, "data_offset": start, "method": "STORE"}
    require(end == central, "turnip_gap", "ZIP", "unaccounted bytes before central directory")
    return layout


def encode_with_font(profile, payload, assets, axml, build_zip, *, manifest_sha256, elf_sha256,
                     extras, extra_payloads):
    """Supply the independent locks in extras and the six corresponding byte strings separately."""
    pins = extra_pins(extras)
    require(extra_payloads.keys() == pins.keys(), "turnip_names", "payloads", "expected six locked inputs")
    check_display(payload, elf_sha256)
    additions = asset_entries(assets)
    for name, (length, expected) in pins.items():
        data = extra_payloads[name]
        require(type(data) is bytes and len(data) == length and digest(data) == expected,
                "turnip_digest", name, "library differs from its lock")
        _check_elf(data, name)
        additions.append((name, data, TURNIP_ALIGNMENTS[name]))

    def with_assets(entries):
        xml = entries[0][1]
        require(digest(xml) == manifest_sha256 == MANIFEST_SHA256,
                "turnip_input", MANIFEST, "manifest differs from the original")
        planned_size(len(xml), len(payload), extras=pins)
        return build_zip([*entries, *additions])

    raw = encode(profile, payload, axml, with_assets)
    check_turnip_archive(io.BytesIO(raw), manifest_sha256=manifest_sha256, elf_sha256=elf_sha256, extras=pins)
    return raw


def check_unsigned(raw, *, elf_sha256, tables, extras):
    layout = check_turnip_archive(io.BytesIO(raw), manifest_sha256=MANIFEST_SHA256,
                                  elf_sha256=elf_sha256, extras=extras)
    profile = profile_from_tables(tables)
    native = layout[LIBRARY]
    start = native["data_offset"]
    check_display(raw[start:start + native["bytes"]], elf_sha256)
    return profile, layout


def check_signed_pair(signed, unsigned, *, elf_sha256, tables, extras):
    """Check the public byte delta and certificate structure only. SDK verification is separate."""
    profile, layout = check_unsigned(unsigned, elf_sha256=elf_sha256, tables=tables, extras=extras)
    require(0 < len(signed) <= APK_LIMIT and 0 < len(signed) - len(unsigned) <= SIGNING_RESERVE,
            "turnip_size", "signed APK", "unexpected signed size or signing block budget")
    handle = io.BytesIO(signed)
    central, _ = candidate_entries(handle, set(TURNIP_ALIGNMENTS))
    start = layout[DRIVER]["data_offset"] + layout[DRIVER]["bytes"]
    require(central > start and memoryview(signed)[:start] == memoryview(unsigned)[:start]
            and signed[central:-6] == unsigned[start:-6] and signed[-2:] == unsigned[-2:],
            "turnip_delta", "APK", "expected only the signing block and the EOCD directory offset to change")
    block = signing_block(handle, start, central)
    records = block["record_value_bytes"]
    require("0x7109871a" in records and records.keys() <= {"0x7109871a", "0x42726577"},
            "turnip_v2", "APK", "expected v2 and optional internal padding")
    cursor = start + 8
    for identifier, length in records.items():
        value = signed[cursor + 12:cursor + 12 + length]
        if identifier == "0x7109871a":
            v2_certificate(value)
        else:
            require(not any(value), "turnip_padding", "APK", "expected zero-valued internal padding")
        cursor += 12 + length
    return {"status": "signed_structure_checked", "signed_sdk": "not_run",
            "profile": profile.__dict__, "layout": layout, "signing_block": block}


def read_apk(path, expected):
    with checked_path(path).open("rb") as stream:
        raw = stream.read(APK_LIMIT + 1)
    require(0 < len(raw) <= APK_LIMIT, "turnip_size", path, "APK exceeds the bounded read")
    return pinned(raw, expected, path)


def verify_public(args, *, elf_sha256, tables, extras):
    require(args.signed_sha256 != args.unsigned_sha256, "turnip_unsigned_as_signed",
            args.signed, "signed and unsigned digests must differ")
    unsigned = read_apk(args.unsigned, args.unsigned_sha256)
    signed = read_apk(args.signed, args.signed_sha256)
    evidence = check_signed_pair(signed, unsigned, elf_sha256=elf_sha256, tables=tables, extras=extras)
    signature = sdk_evidence(args, profile_from_tables(tables))
    return evidence | {"status": "signed_public_checked", "signed_sdk": signature,
                       "unsigned_sha256": args.unsigned_sha256, "signed_sha256": args.signed_sha256}
