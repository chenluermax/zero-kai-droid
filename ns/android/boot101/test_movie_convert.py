"""Run with the frozen run-voice01 Android source directory as the first argument."""

from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import movie_convert


class MovieConvertTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = movie_source.read_bytes()
        cls.revised = movie_convert.apply({movie_convert.NAME: cls.original})

    def test_only_conversion_selection_and_comment_change(self):
        tree = {movie_convert.NAME: self.original, "front_android.c": b"unrelated"}
        self.assertEqual(movie_convert.apply(tree), self.revised)
        self.assertEqual(set(self.revised), {movie_convert.NAME})
        self.assertEqual(tree, {movie_convert.NAME: self.original, "front_android.c": b"unrelated"})
        restored = self.revised[movie_convert.NAME].replace(
            movie_convert.REVISED_SELECTION, movie_convert.SELECTION, 1
        ).replace(movie_convert.REVISED_VECTOR_COMMENT, movie_convert.VECTOR_COMMENT, 1)
        self.assertEqual(restored, self.original)
        start = b"        if (fast) for (; x + 16 <= cw;"
        self.assertEqual(self.revised[movie_convert.NAME].split(start)[1], self.original.split(start)[1])

    def test_rejects_missing_invalid_drift_and_reapplication(self):
        for tree in (None, {}, {movie_convert.NAME: bytearray(self.original)},
                     {movie_convert.NAME: self.original + b"\n"}, self.revised):
            with self.subTest(tree_type=type(tree)), self.assertRaisesRegex(ValueError, "preimage"):
                movie_convert.apply(tree)

    def test_rejects_missing_and_duplicate_anchors_even_if_pinned(self):
        for anchor in (movie_convert.SELECTION, movie_convert.VECTOR_COMMENT):
            for source in (self.original + anchor, self.original.replace(anchor, b"", 1)):
                with patch.object(movie_convert, "PREIMAGE", sha256(source).hexdigest()):
                    with self.assertRaisesRegex(ValueError, "anchors"):
                        movie_convert.apply({movie_convert.NAME: source})

    def test_rejects_wrong_postimage_lock(self):
        with patch.object(movie_convert, "POSTIMAGE", "0" * 64):
            with self.assertRaisesRegex(ValueError, "postimage"):
                movie_convert.apply({movie_convert.NAME: self.original})

    def test_environment_override_and_each_picture_boundary(self):
        source = self.revised[movie_convert.NAME]
        _, marker, tail = source.partition(b"#ifdef __aarch64__\n    enum { FAST_UNCHECKED")
        self.assertTrue(marker)
        selection = (marker + tail).split(b"    const int16x8_t k16", 1)[0]
        harness = b"""#include <stdlib.h>
#include <string.h>
static int use_neon(int pw, int ph, int w, int h, int standard, int full) {
""" + selection + b"""    return fast;
#else
    return 0;
#endif
}

int main(int argc, char **argv) {
    if (argc != 3) return 10;
    int matched = atoi(argv[1]), other = atoi(argv[2]);
    if (use_neon(1919, 1080, 1920, 1080, 1, 0) != other) return 1;
    if (setenv("DM_MOVIE_FAST", "1", 1)) return 2;
    if (use_neon(1920, 1080, 1920, 1080, 1, 0) != matched) return 3;
    if (use_neon(1920, 1079, 1920, 1080, 1, 0) != other) return 4;
    if (use_neon(1920, 1080, 1919, 1080, 1, 0) != other) return 5;
    if (use_neon(1920, 1080, 1920, 1079, 1, 0) != other) return 6;
    if (use_neon(1920, 1080, 1920, 1080, 4, 0) != other) return 7;
    if (use_neon(1920, 1080, 1920, 1080, 1, 1) != other) return 8;
    if (use_neon(1920, 1080, 1920, 1080, 1, 0) != matched) return 9;
    return 0;
}
"""
        with TemporaryDirectory() as directory:
            program = Path(directory) / "selection"
            for arch in ("-D__aarch64__", "-U__aarch64__"):
                subprocess.run(["cc", arch, "-x", "c", "-", "-o", program],
                               input=harness, check=True)
                for value, expected in ((None, ("1", "0")), ("1", ("1", "1")),
                                        ("0", ("0", "0")), ("", ("0", "0")),
                                        ("01", ("0", "0")), ("true", ("0", "0"))):
                    with self.subTest(arch=arch, value=value):
                        env = os.environ.copy()
                        env.pop("DM_MOVIE_FAST", None)
                        if value is not None:
                            env["DM_MOVIE_FAST"] = value
                        args = expected if arch == "-D__aarch64__" else ("0", "0")
                        subprocess.run([program, *args], env=env, check=True)


if __name__ == "__main__":
    movie_source = Path(sys.argv.pop(1)).resolve(strict=True) / movie_convert.NAME
    unittest.main()
