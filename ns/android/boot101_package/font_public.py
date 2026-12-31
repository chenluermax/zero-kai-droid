"""Read-only public verification for the seven-entry Boot101 package."""

import io

from public_check import APK_LIMIT, read_apk, sdk_evidence, v2_certificate

from apk import LIBRARY, signing_block
from assembly import check_display, profile_from_tables
from candidate_package import candidate_entries
from font_assets import FONT_ALIGNMENTS, check_font_archive
from profile import require


MANIFEST_SHA256 = "ef605508afff7e68efbf6e4ea7a02c4891890d6ff3f85ea120f35bcbab084fa1"


def check_unsigned(raw, *, elf_sha256, tables):
    """Bind the seven entries to the original manifest, Display ELF and R1 tables."""
    require(0 < len(raw) <= APK_LIMIT, "font_public_size", "unsigned APK", "APK exceeds the bounded read")
    layout = check_font_archive(io.BytesIO(raw), manifest_sha256=MANIFEST_SHA256, elf_sha256=elf_sha256)
    profile = profile_from_tables(tables)
    native = layout[LIBRARY]
    start = native["data_offset"]
    check_display(raw[start:start + native["bytes"]], elf_sha256)
    return profile, layout


def check_signed_pair(signed, unsigned, *, elf_sha256, tables):
    """Verify the public byte delta and certificate structure without the SDK."""
    profile, layout = check_unsigned(unsigned, elf_sha256=elf_sha256, tables=tables)
    require(0 < len(signed) <= APK_LIMIT, "font_public_size", "signed APK", "APK exceeds the bounded read")
    handle = io.BytesIO(signed)
    central, _entries = candidate_entries(handle, set(FONT_ALIGNMENTS))
    last = layout[next(reversed(FONT_ALIGNMENTS))]
    start = last["data_offset"] + last["bytes"]
    require(central > start and signed[:start] == unsigned[:start]
            and signed[central:-6] == unsigned[start:-6] and signed[-2:] == unsigned[-2:],
            "font_public_delta", "APK", "expected only a signing block and an updated EOCD directory offset")
    block = signing_block(handle, start, central)
    records = block["record_value_bytes"]
    require("0x7109871a" in records and records.keys() <= {"0x7109871a", "0x42726577"},
            "font_public_v2", "APK", "expected v2 and optional internal alignment padding")
    cursor = start + 8
    for identifier, length in records.items():
        value = signed[cursor + 12:cursor + 12 + length]
        if identifier == "0x7109871a":
            v2_certificate(value)
        else:
            require(not any(value), "font_public_padding", "APK", "expected zero-valued internal padding")
        cursor += 12 + length
    return {"status": "signed_structure_checked", "signed_sdk": "not_run",
            "profile": profile.__dict__, "layout": layout, "signing_block": block}


def verify_public(args, *, elf_sha256, tables):
    """For a future public check, verify the pinned bytes before collecting SDK receipts."""
    require(args.signed_sha256 != args.unsigned_sha256, "font_public_unsigned_as_signed",
            args.signed, "signed and unsigned digests must differ")
    unsigned = read_apk(args.unsigned, args.unsigned_sha256)
    signed = read_apk(args.signed, args.signed_sha256)
    evidence = check_signed_pair(signed, unsigned, elf_sha256=elf_sha256, tables=tables)
    signature = sdk_evidence(args, profile_from_tables(tables))
    return evidence | {"status": "signed_public_checked", "signed_sdk": signature,
                       "unsigned_sha256": args.unsigned_sha256, "signed_sha256": args.signed_sha256}
