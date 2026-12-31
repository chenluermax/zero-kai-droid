"""Seven-entry Boot101 assembly policy for the fixed overlay font."""

import io

from apk import LIBRARY, MANIFEST, digest_stream, local_range
from assembly import ALIGNMENTS, digest, encode
from candidate_package import candidate_entries, digest_text
from profile import checked_path, require


FONT = "assets/font/ui.bin"
ASSET_PINS = {
    FONT: (1269065, "dc68f05c56e3bb725795453a74f753040807dcc04dad7c5b398ccc3fb282a7e6"),
    "assets/font/OFL.txt": (4418, "bc518cf64b8032c07690f33cc270c35c179255a6ac8efa7c165ebae7e8f76a63"),
    "assets/font/LICENSES/ark-pixel/OFL.txt": (4412, "3ab41567e68e3988ba1ef16dd2644eca95ca5648ea12e7d46e6287fc0bbe5aee"),
    "assets/font/LICENSES/cubic-11/OFL.txt": (5364, "2b6e5938e5cffa0b9e183bd05f8c363e174e7ebed1a0556e2855fd1707fa2188"),
    "assets/font/LICENSES/galmuri/LICENSE.txt": (4360, "86a3ee9495f942f0243f18c103da9faca27adb88142613edb8bb852e56c892c1"),
}
FONT_ALIGNMENTS = ALIGNMENTS | dict.fromkeys(ASSET_PINS, 4)


def asset_entries(assets):
    require(assets.keys() == ASSET_PINS.keys(), "font_assets", "assets/font", "expected the font and four licenses")
    entries = []
    for name, (length, expected) in ASSET_PINS.items():
        payload = assets[name]
        require(len(payload) == length and digest(payload) == expected,
                "font_asset_digest", name, "asset differs from the fixed source")
        entries.append((name, payload, FONT_ALIGNMENTS[name]))
    return entries


def read_assets(font_path, license_root):
    """Read only the fixed font and the four named files in the frozen license tree."""
    license_root = checked_path(license_root, directory=True)
    assets = {}
    for name, (length, _expected) in ASSET_PINS.items():
        source = font_path if name == FONT else license_root / name.removeprefix("assets/font/")
        with checked_path(source).open("rb") as stream:
            assets[name] = stream.read(length + 1)
    asset_entries(assets)
    return assets


def check_font_archive(handle, *, manifest_sha256, elf_sha256):
    """Check an unsigned archive against the original two entries and five fixed assets."""
    expected = {MANIFEST: manifest_sha256, LIBRARY: elf_sha256}
    require(all(digest_text(value) for value in expected.values()),
            "font_input_digest", "ZIP", "expected the original manifest and Display SHA-256 digests")
    central, entries = candidate_entries(handle, set(FONT_ALIGNMENTS))
    require(tuple(entries) == tuple(FONT_ALIGNMENTS), "font_entry_order", "ZIP", "unexpected central directory order")
    payload_end = 0
    evidence = {}
    for name, entry in entries.items():
        require(entry.offset == payload_end, "font_entry_order", name, "unexpected local entry order or gap")
        start, payload_end, expected_crc = local_range(handle, entry, central)
        length = payload_end - start
        require(start % FONT_ALIGNMENTS[name] == 0, "font_alignment", name, "unexpected entry alignment")
        if name in ASSET_PINS:
            expected_size, expected_hash = ASSET_PINS[name]
            require(length == expected_size, "font_asset_size", name, "unexpected asset size")
        else:
            expected_hash = expected[name]
        handle.seek(start)
        actual, crc = digest_stream(handle, length)
        require(crc == expected_crc, "font_entry_crc", name, "payload CRC differs")
        require(actual == expected_hash, "font_entry_digest", name, "payload SHA-256 differs")
        evidence[name] = {"sha256": actual, "bytes": length, "data_offset": start, "method": "STORE"}
    require(payload_end == central, "font_entry_gap", "ZIP", "unaccounted bytes before the central directory")
    return evidence


def encode_with_font(profile, payload, assets, axml, build_zip, *, manifest_sha256, elf_sha256):
    """Add the five locked assets to the existing unsigned encoder in memory."""
    extras = asset_entries(assets)

    def with_assets(entries):
        return build_zip([*entries, *extras])

    result = encode(profile, payload, axml, with_assets)
    check_font_archive(io.BytesIO(result), manifest_sha256=manifest_sha256, elf_sha256=elf_sha256)
    return result
