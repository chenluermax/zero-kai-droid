"""Exercise the exact viewport predicates from both frozen and revised replay."""

from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dock_facing


def predicate(source):
    start = source.index(b"static int boot101_facing_view(void)")
    end = source.index(b"\n}", start) + 2
    return source[start:end]


HARNESS = """
#include <assert.h>
#include <stdint.h>
typedef struct {
    struct { int x, y; } offset;
    struct { uint32_t width, height; } extent;
} VkRect2D;
static struct {
    uint32_t pass_w, pass_h;
    float vp[1][4], dnear, dfar;
    uint8_t vp_sw[1][4];
} S;
static int g_lower_left, g_flipy;
static VkRect2D rect;
static VkRect2D scissor_rect(void) { return rect; }
ORIGINAL
REVISED
static void setup(unsigned width, unsigned height) {
    S.pass_w = width;
    S.pass_h = height;
    S.dfar = 1;
    S.vp[0][2] = width;
    S.vp[0][3] = height;
    rect = (VkRect2D){{0, 0}, {width, height}};
}
static void exercise(unsigned width, unsigned height) {
    setup(width, height);
    assert(original_view() == (width == 1280));
    assert(boot101_facing_view());
    rect.extent.width--;
    assert(!boot101_facing_view());
    rect.extent.width++;
    rect.offset.y = 1;
    assert(!boot101_facing_view());
    rect.offset.y = 0;
    S.vp[0][2]--;
    assert(!boot101_facing_view());
    S.vp[0][2] = width;
    S.dnear = 0.1f;
    assert(!boot101_facing_view());
    S.dnear = 0;
    S.vp[0][2] = S.vp[0][3] = 0;
    assert(boot101_facing_view());
    g_flipy = 1;
    assert(!boot101_facing_view());
    S.vp_sw[0][1] = 1;
    assert(boot101_facing_view());
    S.vp_sw[0][1] = g_flipy = 0;
}
int main(void) {
    exercise(1280, 720);
    exercise(1920, 1080);
    rect.extent = (typeof(rect.extent)){1280, 720};
    assert(!boot101_facing_view());
    setup(1920, 1080);
    S.vp[0][2] = 1280; S.vp[0][3] = 720;
    assert(!boot101_facing_view());
    exercise(1280, 720);
    setup(1920, 720);
    assert(!boot101_facing_view());
    setup(1280, 1080);
    assert(!boot101_facing_view());
    setup(640, 360);
    assert(!boot101_facing_view());
    return 0;
}
"""


class DockFacingTest(unittest.TestCase):
    def test_scope(self):
        output = dock_facing.apply({dock_facing.NAME: source, "untouched": b"other"})
        self.assertEqual(set(output), {dock_facing.NAME})
        revised = output[dock_facing.NAME]
        self.assertEqual(source.replace(predicate(source), predicate(revised)), revised)
        with self.assertRaises(ValueError):
            dock_facing.apply(output)

    def test_reject_invalid_source(self):
        for tree in (None, {}, {dock_facing.NAME: "text"}, {dock_facing.NAME: source + b" "}):
            with self.assertRaises(ValueError):
                dock_facing.apply(tree)

    def test_full_view(self):
        import tempfile

        revised = dock_facing.apply({dock_facing.NAME: source})[dock_facing.NAME]
        original = predicate(source).decode().replace("boot101_facing_view", "original_view")
        program = HARNESS.replace("ORIGINAL", original).replace("REVISED", predicate(revised).decode())
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / "test_view"
            subprocess.run(["clang", "-std=gnu11", "-Wall", "-Werror", "-x", "c", "-",
                            "-o", binary], input=program, text=True, check=True)
            subprocess.run([binary], check=True)


if __name__ == "__main__":
    source = (Path(sys.argv.pop(1)) / dock_facing.NAME).read_bytes()
    unittest.main()
