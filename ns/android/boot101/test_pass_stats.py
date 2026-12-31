"""Check the locked derivation, Android replay syntax, and readback arithmetic."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parent))
import pass_stats


CLANG = "/usr/bin/clang-18"
ANDROID = Path(sys.argv.pop(1)).resolve(strict=True)


def syntax_check(flags, source):
    result = subprocess.run([CLANG, "-fsyntax-only", *flags, "-"], input=source,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise AssertionError(result.stderr.decode())


class PassStatsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = (ANDROID / pass_stats.NAME).read_bytes()
        cls.derived = pass_stats.apply({pass_stats.NAME: cls.original})[pass_stats.NAME]

    def test_frozen_delta(self):
        mapping = {pass_stats.NAME: self.original, "unrelated.c": b"unrelated"}
        self.assertEqual(pass_stats.apply(mapping), {pass_stats.NAME: self.derived})
        self.assertEqual(mapping[pass_stats.NAME], self.original)
        text = self.derived.decode()
        restored = text.replace(pass_stats.HELPERS, "", 1)
        restored = restored.replace("    boot101_pass_stats_present(number);\n", "", 1)
        restored = restored.replace(" boot101_pass_stats_end();", "", 1)
        self.assertEqual(restored.encode(), self.original)
        for payload in (None, self.original.decode(), b"changed" + self.original, self.derived):
            with self.subTest(type=type(payload)), self.assertRaises(ValueError):
                pass_stats.apply({pass_stats.NAME: payload})
        with self.assertRaises(ValueError):
            pass_stats.apply({})
        for anchor in (pass_stats.PRESENT, pass_stats.END):
            repeated = self.original + anchor.encode()
            with self.subTest(anchor=anchor), patch.object(pass_stats, "PREIMAGE", sha256(repeated).hexdigest()):
                with self.assertRaises(ValueError):
                    pass_stats.apply({pass_stats.NAME: repeated})

    def test_compile_time_samples_and_completion(self):
        start = pass_stats.HELPERS.index("enum {")
        end = pass_stats.HELPERS.index("typedef struct {\n    VkBuffer buffer;")
        arithmetic = pass_stats.HELPERS[start:end].replace("static ", "constexpr ")
        checks = r"""
static_assert(VK_FORMAT_R16G16B16A16_UNORM == 91);
static_assert(BOOT101_PASS_POINTS == 16 && BOOT101_PASS_BYTES == 132);
static_assert(BOOT101_PASS_THRESHOLD == 3855);
constexpr bool layout_is_bounded() {
    for (unsigned point = 0; point < BOOT101_PASS_POINTS; ++point) {
        auto region = boot101_pass_region(point);
        if (region.bufferOffset != point * 8 || region.bufferOffset + 8 > BOOT101_PASS_PAYLOAD ||
            region.bufferRowLength || region.bufferImageHeight ||
            region.imageOffset.x != 160 + 320 * (int)(point % 4) ||
            region.imageOffset.y != 90 + 180 * (int)(point / 4) || region.imageOffset.z ||
            region.imageExtent.width != 1 || region.imageExtent.height != 1 || region.imageExtent.depth != 1 ||
            region.imageSubresource.aspectMask != VK_IMAGE_ASPECT_COLOR_BIT ||
            region.imageSubresource.mipLevel || region.imageSubresource.baseArrayLayer ||
            region.imageSubresource.layerCount != 1) return false;
    }
    return true;
}
static_assert(layout_is_bounded());
constexpr void put(uint8_t *bytes, unsigned point, unsigned channel, unsigned value) {
    unsigned offset = point * BOOT101_PASS_TEXEL + channel * 2;
    bytes[offset] = (uint8_t)value;
    bytes[offset + 1] = (uint8_t)(value >> 8);
}
constexpr bool samples() {
    uint8_t bytes[BOOT101_PASS_BYTES]{};
    auto zero = boot101_pass_count(bytes);
    if (zero.rgb_nonzero || zero.rgb_over15 || zero.alpha_nonzero || zero.alpha_over15) return false;
    put(bytes, 0, 0, 1);
    put(bytes, 0, 3, 3855);
    put(bytes, 1, 1, 3855);
    put(bytes, 1, 2, 3856);
    put(bytes, 2, 3, 3856);
    put(bytes, 15, 0, 65535);
    put(bytes, 15, 1, 65535);
    put(bytes, 15, 2, 65535);
    auto counts = boot101_pass_count(bytes);
    if (counts.rgb_nonzero != 3 || counts.rgb_over15 != 2 ||
        counts.alpha_nonzero != 2 || counts.alpha_over15 != 1) return false;
    if (boot101_pass_completion(10, 10, bytes) != BOOT101_PASS_UNPROVEN) return false;
    for (int byte = 0; byte < 4; ++byte) {
        if (boot101_pass_completion(10, 11, bytes) != BOOT101_PASS_UNPROVEN) return false;
        bytes[BOOT101_PASS_PAYLOAD + byte] = 0xa5;
    }
    return boot101_pass_completion(10, 9, bytes) == BOOT101_PASS_PENDING &&
           boot101_pass_completion(10, 10, bytes) == BOOT101_PASS_SAMPLED &&
           boot101_pass_completion(10, 11, bytes) == BOOT101_PASS_SAMPLED;
}
static_assert(samples());
static_assert(boot101_pass_completion(10, 9, nullptr) == BOOT101_PASS_PENDING);
static_assert(boot101_pass_completion(10, 10, nullptr) == BOOT101_PASS_UNPROVEN);
static_assert(boot101_pass_completion(0, 10, nullptr) == BOOT101_PASS_PENDING);
"""
        syntax_check(["-x", "c++", "-std=gnu++20", "-Werror"],
                     ('#include <vulkan/vulkan.h>\n' + arithmetic + checks).encode())


if __name__ == "__main__":
    unittest.main()
