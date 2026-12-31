"""Small in-memory Turnip fixtures. Never load a real input, invoke the SDK or sign."""

import io
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import turnip_assets as t
import assembly
import font_assets
import font_public
import public_check
from apk import SIGNING_MAGIC
from profile import CheckError
from test_assembly import mock_dump
from test_font_assets import fixture_zip


def pin(data):
    return len(data), t.digest(data)


def mock_pair(raw, *, cert=b"fixture", padding=b"\0", identifier=0x7109871a):
    """Insert a deliberately incomplete v2 envelope with no signature or signing key."""
    def field(data):
        return struct.pack("<I", len(data)) + data

    def record(tag, data):
        return struct.pack("<QI", 4 + len(data), tag) + data

    start, = struct.unpack_from("<I", raw, len(raw) - 6)
    value = field(field(field(field(b"") + field(field(cert)))))
    records = record(identifier, value) + record(0x42726577, padding)
    size = struct.pack("<Q", len(records) + 24)
    block = size + records + size + SIGNING_MAGIC
    return raw[:start] + block + raw[start:-6] + struct.pack("<I", start + len(block)) + raw[-2:]


class TurnipTest(unittest.TestCase):
    def setUp(self):
        elf = b"\x7fELF\x02\x01\x01" + bytes(9) + struct.pack("<HH", 3, 183) + bytes(44)
        self.payload = elf + b"ANativeActivity_onCreate\0" + assembly.DISPLAY_MARKER + assembly.MAIN_ID.encode() + b"\0"
        self.profile = assembly.Profile("org.example.fixture", "Fixture", "1.0.1", 65537)
        self.xml = mock_dump(assembly.manifest_tree(self.profile))
        self.assets = {name: name.encode() for name in t.ASSET_PINS}
        self.data = {name: elf + name.encode() for name in reversed(t.EXTRA_NAMES)}
        self.pins = {name: pin(data) for name, data in self.data.items()}
        self.enterContext(patch.dict(t.ASSET_PINS, {n: pin(b) for n, b in self.assets.items()}))
        self.enterContext(patch.object(t, "MANIFEST_SHA256", t.digest(self.xml)))
        self.enterContext(patch.dict(t.EXTRA_PINS, self.pins))
        self.enterContext(patch.object(public_check, "CERT_SHA", t.digest(b"fixture")))
        self.args = dict(elf_sha256=t.digest(self.payload), tables={}, extras=self.pins)
        self.r1 = self.enterContext(patch.object(t, "profile_from_tables", return_value=self.profile))
        self.raw = self.encode()

    def encode(self, **overrides):
        def build(entries):
            self.entries = entries
            return (fixture_zip(entries),)

        kwargs = dict(manifest_sha256=t.MANIFEST_SHA256, elf_sha256=self.args["elf_sha256"],
                      extras=self.pins, extra_payloads=self.data)
        return t.encode_with_font(self.profile, self.payload, self.assets, mock_dump, build, **(kwargs | overrides))

    def reject(self, code, func, *args, **kwargs):
        with self.assertRaises(CheckError) as error:
            func(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    def test_layout_and_separate_seven_entry_policy(self):
        profile, layout = t.check_unsigned(self.raw, **self.args)
        self.r1.assert_called_once_with(self.args["tables"])
        self.assertEqual(profile, self.profile)
        self.assertEqual(tuple(layout), (*font_assets.FONT_ALIGNMENTS, *t.EXTRA_NAMES))
        self.assertEqual(len(layout), 13)
        for name, row in layout.items():
            self.assertEqual(row["method"], "STORE")
            self.assertEqual(row["data_offset"] % (16384 if name.endswith(".so") else 4), 0)
        self.assertEqual(len(font_assets.FONT_ALIGNMENTS), 7)
        self.assertEqual(font_public.APK_LIMIT, 4 << 20)
        self.reject("candidate_apk_entry", font_public.check_unsigned, self.raw,
                    tables={}, elf_sha256=self.args["elf_sha256"])
        self.reject("candidate_apk_entry", t.check_unsigned, fixture_zip(self.entries[:7]), **self.args)
        # Python ZipFile repeats the local extras centrally. The reviewed build_zip omits those copies.
        with ZipFile(io.BytesIO(self.raw)) as archive:
            overhead = sum(len(info.extra) for info in archive.infolist())
        self.assertEqual(t.planned_size(len(self.xml), len(self.payload), extras=self.pins), len(self.raw) - overhead)

    def test_manifest_and_display(self):
        assembly.check_decoded(self.xml, self.profile)
        attr = b"extractNativeLibs(0x010104ea)="
        changed = self.xml.replace(attr + b"true", attr + b"false")
        self.assertNotEqual(changed, self.xml)
        self.reject("manifest_value", assembly.check_decoded, changed, self.profile)
        self.reject("turnip_input", self.encode, manifest_sha256=t.digest(changed))
        self.reject("turnip_digest", t.check_unsigned,
                    fixture_zip([(t.MANIFEST, changed, 4), *self.entries[1:]]), **self.args)
        self.reject("display_digest", self.encode, elf_sha256="0" * 64)
        self.reject("turnip_digest", t.check_unsigned, self.raw, **(self.args | {"elf_sha256": "0" * 64}))

    def test_input_locks(self):
        name = t.EXTRA_NAMES[0]
        for wrong in ("libother.so", "../" + name, name.upper(), t.LIBRARY):
            self.reject("turnip_names", self.encode, extras=self.pins | {wrong: self.pins[name]})
        self.reject("turnip_names", self.encode, extra_payloads={})
        self.reject("turnip_names", self.encode, extras={})
        for bad in (None, (True, "a" * 64), (64, "X" * 64), ("64", "a" * 64)):
            self.reject("turnip_pin", self.encode, extras=self.pins | {name: bad})
        self.reject("turnip_pin", self.encode, extras=self.pins | {t.DRIVER: (64, "1" * 64)})
        self.reject("turnip_digest", self.encode, extra_payloads=self.data | {name: self.data[name][:-1] + b"!"})
        wrong = self.data[name][:18] + b"\0\0" + self.data[name][20:]
        self.reject("turnip_pin", self.encode, extra_payloads=self.data | {name: wrong},
                    extras=self.pins | {name: pin(wrong)})
        with patch.dict(t.EXTRA_PINS, {name: pin(wrong)}):
            self.reject("turnip_elf", self.encode, extra_payloads=self.data | {name: wrong},
                        extras=self.pins | {name: pin(wrong)})

    def test_archive_rejections(self):
        entries = self.entries
        name, data, align = entries[-1]
        for code, variant in (
            ("candidate_apk_entry", entries[:-1]),
            ("candidate_apk_entry", [*entries[:-1], (name.rsplit("/", 1)[1], data, align)]),
            ("turnip_order", [*entries[:-2], entries[-1], entries[-2]]),
            ("turnip_alignment", [*entries[:-1], (name, data, 4)]),
            ("turnip_size", [*entries[:-1], (name, data[:-1], align)]),
            ("turnip_digest", [*entries[:-1], (name, data[:-1] + b"!", align)]),
            ("turnip_digest", [*entries[:2], (entries[2][0], b"!" + entries[2][1][1:], 4), *entries[3:]]),
        ):
            self.reject(code, t.check_unsigned, fixture_zip(variant), **self.args)
        self.reject("zip_compression", t.check_unsigned, fixture_zip(entries, compressed=name), **self.args)
        self.reject("turnip_crc", t.check_unsigned, self.raw.replace(data, data[:-1] + b"!"), **self.args)
        self.reject("turnip_gap", t.check_unsigned, mock_pair(self.raw), **self.args)

    def test_budgets_and_bounded_read(self):
        self.reject("turnip_size", t.planned_size, len(self.xml), t.UNSIGNED_LIMIT, extras=self.pins)
        self.reject("turnip_size", t.planned_size, t.UNSIGNED_LIMIT, len(self.payload), extras=self.pins)
        with patch.object(t, "UNSIGNED_LIMIT", len(self.raw) - 1):
            self.reject("turnip_size", t.check_unsigned, self.raw, **self.args)
        with patch.object(t, "SIGNING_RESERVE", 8):
            self.reject("turnip_size", t.check_signed_pair, mock_pair(self.raw), self.raw, **self.args)
        with patch.object(t, "checked_path") as path, patch.object(t, "APK_LIMIT", 6):
            path.return_value.open.side_effect = lambda mode: io.BytesIO(b"sample")
            self.assertEqual(t.read_apk("mock", t.digest(b"sample")), b"sample")
            self.reject("public_digest", t.read_apk, "mock", "0" * 64)
            path.return_value.open.side_effect = lambda mode: io.BytesIO(b"sample!")
            self.reject("turnip_size", t.read_apk, "mock", "0" * 64)

    def test_pair_and_sdk_gate(self):
        signed = mock_pair(self.raw)
        result = t.check_signed_pair(signed, self.raw, **self.args)
        self.assertEqual(result["signed_sdk"], "not_run")
        self.assertEqual(result["status"], "signed_structure_checked")
        for code, change in (("turnip_padding", dict(padding=b"!")), ("turnip_v2", dict(identifier=0xf05368c0)),
                             ("public_v2_certificate", dict(cert=b"bad"))):
            self.reject(code, t.check_signed_pair, mock_pair(self.raw, **change), self.raw, **self.args)
        central, = struct.unpack_from("<I", signed, len(signed) - 6)
        for offset in (0, central + 4):
            changed = signed[:offset] + bytes([signed[offset] ^ 1]) + signed[offset + 1:]
            self.reject("turnip_delta", t.check_signed_pair, changed, self.raw, **self.args)
        args = SimpleNamespace(unsigned="mock", signed="mock-pair", unsigned_sha256=t.digest(self.raw),
                               signed_sha256=t.digest(signed))
        with patch.object(t, "sdk_evidence", return_value="mock") as sdk, \
             patch.object(t, "read_apk", side_effect=[self.raw, changed, self.raw, signed]):
            self.reject("turnip_delta", t.verify_public, args, **self.args)
            sdk.assert_not_called()
            self.assertEqual(t.verify_public(args, **self.args)["signed_sdk"], "mock")
            sdk.assert_called_once_with(args, self.profile)
            args.signed_sha256 = args.unsigned_sha256
            self.reject("turnip_unsigned_as_signed", t.verify_public, args, **self.args)


if __name__ == "__main__":
    unittest.main()
