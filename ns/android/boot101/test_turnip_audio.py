"""Verify the Turnip audio overlay and its composition from Facing."""

from hashlib import sha256
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audio_output
import turnip_audio
import turnip_driver


TURNIP = Path(sys.argv.pop(1)).resolve(strict=True)
FACING = Path(sys.argv.pop(1)).resolve(strict=True)
NAME = "front_android.c"
MUTE = b' setenv("DM_AUDIO", "0", 1) ||'
DRIVER = b'        setenv("DM_VK_DRIVER", "libvulkan.ad07xx.so", 1) ||\n'
SAVE = b'        boot101_private_dir(act->internalDataPath, "save", "DM_SAVE") ||\n'


class TurnipAudioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = (TURNIP / NAME).read_bytes()
        cls.facing = (FACING / NAME).read_bytes()

    def test_only_the_forced_mute_is_removed(self):
        tree = {NAME: self.original, "gfx_vk_core.c": b"unrelated"}
        before, mute, after = self.original.partition(MUTE)
        self.assertEqual(mute, MUTE)
        self.assertTrue(after.startswith(b"\n" + DRIVER))
        self.assertEqual(turnip_audio.apply(tree), {NAME: before + after})
        self.assertEqual(tree, {NAME: self.original, "gfx_vk_core.c": b"unrelated"})

    def test_matches_the_composed_facing_edits(self):
        facing_tree = {NAME: self.facing}
        turnip = turnip_driver.apply(facing_tree)[NAME]
        audio = audio_output.apply(facing_tree)[NAME]
        self.assertEqual(turnip, self.original)
        self.assertEqual(self.facing.count(SAVE), 1)
        self.assertEqual(turnip, self.facing.replace(SAVE, DRIVER + SAVE, 1))
        self.assertEqual(audio.count(SAVE), 1)
        composed = audio.replace(SAVE, DRIVER + SAVE, 1)
        self.assertEqual(turnip_audio.apply({NAME: turnip}), {NAME: composed})

    def test_rejects_drift_missing_invalid_type_and_reapplication(self):
        revised = turnip_audio.apply({NAME: self.original})
        drift = self.original.replace(b'libvulkan.ad07xx.so', b'libvulkan.other.so', 1)
        for tree in ({}, {NAME: self.facing}, None, revised,
                     {NAME: bytearray(self.original)}, {NAME: drift}):
            with self.subTest(tree_type=type(tree)), self.assertRaisesRegex(ValueError, "preimage"):
                turnip_audio.apply(tree)

    def test_rejects_invalid_anchors_even_if_pinned(self):
        for source in (self.original + turnip_audio.ANCHOR,
                       self.original.replace(turnip_audio.ANCHOR, b"", 1),
                       self.original + MUTE):
            with self.subTest(size=len(source)), patch.object(turnip_audio, "PREIMAGE", sha256(source).hexdigest()):
                with self.assertRaisesRegex(ValueError, "anchor"):
                    turnip_audio.apply({NAME: source})

    def test_rejects_wrong_postimage_lock(self):
        with patch.object(turnip_audio, "POSTIMAGE", "0" * 64):
            with self.assertRaisesRegex(ValueError, "postimage"):
                turnip_audio.apply({NAME: self.original})


if __name__ == "__main__":
    unittest.main()
