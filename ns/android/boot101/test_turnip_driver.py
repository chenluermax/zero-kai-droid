"""Verify the Turnip startup overlay against frozen Facing bytes."""

from hashlib import sha256
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import turnip_driver


ANDROID = Path(sys.argv.pop(1)).resolve(strict=True)


class TurnipDriverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = (ANDROID / "front_android.c").read_bytes()

    def test_exactly_one_startup_assignment_with_audio_still_muted(self):
        tree = {"front_android.c": self.original, "gfx_vk_core.c": b"unrelated"}
        result = turnip_driver.apply(tree)
        save = b'        boot101_private_dir(act->internalDataPath, "save", "DM_SAVE") ||\n'
        assignment = b'        setenv("DM_VK_DRIVER", "libvulkan.ad07xx.so", 1) ||\n'
        before, marker, after = self.original.partition(save)
        self.assertEqual(marker, save)
        self.assertTrue(before.endswith(b'setenv("DM_AUDIO", "0", 1) ||\n'))
        self.assertEqual(result, {"front_android.c": before + assignment + save + after})
        self.assertEqual(tree, {"front_android.c": self.original, "gfx_vk_core.c": b"unrelated"})

    def test_rejects_drift_missing_invalid_type_and_reapplication(self):
        revised = turnip_driver.apply({"front_android.c": self.original})
        drift = self.original.replace(b'"zh-Hant"', b'"zh-Hans"', 1)
        for tree in ({}, {"other.c": self.original}, None, revised,
                     {"front_android.c": bytearray(self.original)}, {"front_android.c": drift}):
            with self.subTest(tree_type=type(tree)), self.assertRaisesRegex(ValueError, "preimage"):
                turnip_driver.apply(tree)

    def test_rejects_invalid_anchors_even_if_pinned(self):
        for source in (self.original + turnip_driver.ANCHOR,
                       self.original.replace(turnip_driver.ANCHOR, b"", 1),
                       self.original + turnip_driver.DRIVER):
            with self.subTest(size=len(source)), patch.object(turnip_driver, "PREIMAGE", sha256(source).hexdigest()):
                with self.assertRaisesRegex(ValueError, "anchor"):
                    turnip_driver.apply({"front_android.c": source})

    def test_rejects_wrong_postimage_lock(self):
        with patch.object(turnip_driver, "POSTIMAGE", "0" * 64):
            with self.assertRaisesRegex(ValueError, "postimage"):
                turnip_driver.apply({"front_android.c": self.original})


if __name__ == "__main__":
    unittest.main()
