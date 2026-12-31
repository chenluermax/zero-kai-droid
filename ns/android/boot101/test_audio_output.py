"""Check the Facing front end derivation without building or playing audio."""

from hashlib import sha256
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audio_output


ANDROID = Path(sys.argv.pop(1)).resolve(strict=True)


class AudioOutputTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = (ANDROID / "front_android.c").read_bytes()

    def test_only_the_fixed_mute_is_removed(self):
        original = {"front_android.c": self.original, "unrelated.c": b"untouched"}
        result = audio_output.apply(original)
        old = b' setenv("DM_AUDIO", "0", 1) ||'
        before, mute, after = self.original.partition(old)
        self.assertEqual(mute, old)
        self.assertEqual(result, {"front_android.c": before + after})
        self.assertEqual(original, {"front_android.c": self.original, "unrelated.c": b"untouched"})
        self.assertEqual(len(result["front_android.c"]), 155639)

    def test_rejects_drift_missing_and_reapplication(self):
        revised = audio_output.apply({"front_android.c": self.original})
        drift = self.original.replace(b'"zh-Hant"', b'"zh-Hans"', 1)
        for tree in ({}, {"other.c": self.original}, None, revised,
                     {"front_android.c": bytearray(self.original)}, {"front_android.c": drift}):
            with self.subTest(tree_type=type(tree)), self.assertRaisesRegex(ValueError, "preimage"):
                audio_output.apply(tree)

    def test_rejects_duplicate_and_missing_anchors_even_if_pinned(self):
        for source in (self.original + audio_output.ANCHOR,
                       self.original.replace(audio_output.ANCHOR, b"", 1),
                       self.original + audio_output.FORCED_MUTE):
            with self.subTest(size=len(source)), patch.object(audio_output, "PREIMAGE", sha256(source).hexdigest()):
                with self.assertRaisesRegex(ValueError, "anchor"):
                    audio_output.apply({"front_android.c": source})

    def test_rejects_wrong_postimage_lock(self):
        with patch.object(audio_output, "POSTIMAGE", "0" * 64):
            with self.assertRaisesRegex(ValueError, "postimage"):
                audio_output.apply({"front_android.c": self.original})


if __name__ == "__main__":
    unittest.main()
