from hashlib import sha256
import json
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

from ns.android.guide import build, pictures


LINK = "https://cdn.trails-game.com/wp-content/uploads/2021/08/zero_m01.png"


def sample_png(width=64, height=48):
    def chunk(kind, payload):
        return (struct.pack(">I", len(payload)) + kind + payload
                + struct.pack(">I", zlib.crc32(kind + payload)))

    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    pixels = bytes(height * (width + 1))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))


class BundleTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.data = sample_png()
        self.record = pictures.inspect(self.data)
        self.picture = self.folder / self.record["sha256"]
        self.picture.write_bytes(self.data)
        self.index = self.folder / "index.json"
        self.index.write_text(json.dumps({LINK: self.record}))
        self.row = {"kind": "image", "text": "配图", "url": LINK}
        self.book = {"schema": 1, "source": pictures.SOURCE,
                     "rows": [["chapter", "旅途"], ["heading", "找路"], self.row, ["body", "走右侧。"]]}

    def test_manifest_preserves_launcher(self):
        profile = build.assembly.Profile("example.local", "试读", "1.0.1", 65537)
        original = build.manifest(profile, False)
        actual = build.manifest(profile, True)
        application = original[2][1]
        application[1].remove((True, "hasCode", False))
        application[1].extend([(True, "hasCode", True), (True, "appComponentFactory", build.FACTORY)])
        self.assertCountEqual(application[1], actual[2][1][1])
        self.assertEqual(application[2], actual[2][1][2])
        self.assertEqual(original[2][0], actual[2][0])
        self.assertEqual(original[1], actual[1])

    def test_references_are_local_ordered_and_deduplicated(self):
        self.book["rows"].append(self.row)
        data, assets = build.pack_book(self.book, self.folder)
        digest = sha256(self.data).hexdigest()
        self.assertEqual(assets, {pictures.PREFIX + digest: self.data})
        self.assertEqual(data[:4], b"ZG02")
        self.assertNotIn(LINK.encode(), data)
        self.assertEqual(data.count(digest.encode()), 2)
        self.assertIn((digest + "\t图 1 · 找路").encode(), data)
        self.assertLess(data.index("走右侧".encode()), data.index("图 2".encode()))
        self.assertIn(pictures.SOURCE.encode(), data)
        self.assertIn(b"CC BY-NC 4.0", data)

    def test_missing_picture_has_caption(self):
        self.index.write_text(json.dumps({LINK: None}))
        data, assets = build.pack_book(self.book, self.folder)
        self.assertFalse(assets)
        self.assertIn("找路（配图暂缺".encode(), data)
        self.assertIn("走右侧".encode(), data)

    def test_reject_unreviewed_sources(self):
        for url in (LINK.replace("https:", "http:"), LINK + "?track=0", LINK + "#x",
                    LINK.replace("cdn.", "other."), LINK.replace("cdn.", "guest@cdn."),
                    LINK.replace("/2021/", "/2021/%2e%2e/"), LINK.replace("zero_", "%2f"),
                    LINK.replace("zero_", "%252f"), LINK.replace("png", "svg"),
                    LINK.replace("zero_", "%0A"), LINK.replace("zero_", "path/")):
            with self.subTest(url=url), self.assertRaises(ValueError):
                pictures.validate_url(url)
        self.assertEqual(pictures.validate_url(LINK), LINK)

    def test_decline_malformed_bytes(self):
        for binary in (b"", b"<html></html>", b"<svg/>", self.data[:-12], sample_png(16),
                       sample_png(8193, 32), bytes(pictures.MAX_FILE + 1)):
            with self.assertRaises((OSError, ValueError, SyntaxError)):
                pictures.inspect(binary)

    def test_index_drift_and_aliases(self):
        for index in ({}, {LINK: dict(self.record, width=72)}, {LINK: {"sha256": "../other"}},
                      {LINK: self.record, LINK + "x": None}):
            self.index.write_text(json.dumps(index))
            with self.assertRaises(ValueError):
                build.pack_book(self.book, self.folder)
        self.index.write_text(json.dumps({LINK: self.record}))
        target = self.picture.rename(self.folder / "renamed")
        self.picture.symlink_to(target)
        with self.assertRaises(ValueError):
            build.pack_book(self.book, self.folder)

    def test_bound_picture_count_and_row_shape(self):
        for rows in ([self.row] * (pictures.MAX_FILES + 1), [["image", "fake"]],
                     [dict(self.row, script="fork")], [["body", "bad\0text"]],
                     [["note", "\U0001f30a" * 2049]], [["unknown", "text"]]):
            with self.assertRaises(ValueError):
                build.pack_book(dict(self.book, rows=[["chapter", "开篇"]] + rows), self.folder)

    def test_image_free_book(self):
        data, assets = build.pack_book(dict(self.book, rows=self.book["rows"][:2]))
        self.assertFalse(assets)
        self.assertEqual(struct.unpack(">I", data[4:8])[0], 2 + len(build.CREDITS))


if __name__ == "__main__":
    unittest.main()
