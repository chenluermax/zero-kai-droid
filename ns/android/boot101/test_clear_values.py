"""Offline source checks for run-values02. Clang reads stdin and emits no objects."""

from hashlib import sha256
import importlib.util
from pathlib import Path
import re
import subprocess
import sys
import unittest


def load_values():
    path = Path(__file__).resolve().with_name("clear_values.py")
    spec = importlib.util.spec_from_file_location("clear_values", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VALUES = load_values()
POST = "9f68af9fff6d2ef3600a6b4e95321d2f6183aa8da82d136009829870a5ff4e72"
PASSES = "d3a1307da43f43754d2f87dd01fa25497acb546e0f680599796f2c6025e50609"


def section(text, start, stop):
    begin = text.index(start)
    return text[begin:text.index(stop, begin)]


def check(source, language, standard):
    result = subprocess.run(
        ["clang", "-fsyntax-only", "-fno-modules", "-Werror", "-Wformat", "-x", language, standard, "-"],
        input=source, text=True, capture_output=True, timeout=8,
    )
    if result.returncode:
        raise AssertionError(result.stderr)


TYPES = r"""
#include <vulkan/vulkan.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define VKLOG(...) fprintf(stderr, __VA_ARGS__)
#define VKRED_ONCE(code, ...) ((void)0)
typedef struct { struct { unsigned format; } d; } tex_t;
typedef struct { unsigned set_format, format, set_levels, base_level, set_layers, min_layer; } view_t;
typedef struct {
    VkImage img;
    VkFormat fmt;
    unsigned aspect, layers, samples, w, h, gpu_w;
} vkimg_t;
vkimg_t g_s0_image;
typedef struct { unsigned is_int, compressed; VkFormat vk; } vkfmt_t;
struct { unsigned has_dynrender; } V;
struct { unsigned pass_open; VkPipeline bound_pipe; } S;
struct { VkPipelineLayout pl; } g_mc;
struct { uint64_t draws, passes; } g_vkst;
uint64_t g_tex_frame;
unsigned vk_view_layers, g_bc_stale;
VkFormat vk_view_fmt;
const vkfmt_t *vk_fmt(unsigned);
VkImageView vk_tex_view(const tex_t *, const view_t *, unsigned, int, int, vkimg_t **);
VkPipeline tcm_pipeline(VkFormat, unsigned, int);
void vk_end_pass(void);
vkimg_t *vk_tex(const tex_t *);
VkCommandBuffer vk_cmd(void);
void vk_tex_prepare(VkCommandBuffer, vkimg_t *);
void vk_img_barrier_all(VkCommandBuffer);
"""


class ClearValues(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (cls.directory / VALUES.COPIES).read_bytes()
        cls.passes = (cls.directory / "gfx_vk_exec_passes.inc").read_bytes()
        if sha256(cls.passes).hexdigest() != PASSES:
            raise ValueError("wrong replay frame definitions")
        cls.passes = cls.passes.decode()
        cls.output = VALUES.apply({VALUES.COPIES: cls.source})[VALUES.COPIES].decode()

    def test_scope(self):
        tree = {VALUES.COPIES: self.source, "unrelated": b"keep"}
        before = tree.copy()
        delta = VALUES.apply(tree)
        self.assertEqual(tree, before)
        self.assertEqual(set(delta), {VALUES.COPIES})
        self.assertEqual(sha256(delta[VALUES.COPIES]).hexdigest(), POST)
        for invalid in ({}, {VALUES.COPIES: bytearray(self.source)}, {VALUES.COPIES: self.source + b" "}, delta):
            with self.assertRaises(ValueError):
                VALUES.apply(invalid)

    def test_original_operations(self):
        restored = self.output.replace(VALUES.OBSERVE, "")
        restored = re.sub(r"\s*boot101_clear_value\([^;]+;", "", restored)
        restored = restored.replace("{ return 1; }", "return 1;").replace("{ return; }", "return;")
        original = self.source.decode().replace("{ return 1; }", "return 1;").replace("{ return; }", "return;")
        self.assertEqual(restored, original)
        self.assertNotRegex(VALUES.OBSERVE, r"%p|%llx|vkCmd|vk_tex|boot101_note|getenv|command->tex")
        self.assertEqual(VALUES.OBSERVE.count("VKLOG("), 2)

    def test_branches(self):
        masked = section(self.output, VALUES.MASKED, "enum { CF_MIRROR_X")
        clear = self.output[self.output.index("static void clear_tex("):]
        self.assertLess(masked.index('"masked_empty"'), masked.index("vkCmdDraw("))
        self.assertLess(masked.index("boot101_note(im"), masked.index('"masked_draw"'))
        self.assertIn('boot101_clear_value(c, im, &l, 1, "masked_draw")', masked)
        self.assertLess(clear.index('"no_image"'), clear.index("vk_tex_prepare"))
        self.assertLess(clear.index("tex_clear_masked("), clear.index('"masked_skip"'))
        self.assertLess(clear.index('"layer_skip"'), clear.index("VKRED_ONCE(178"))
        self.assertLess(clear.index("boot101_note(im"), clear.index('"whole_color"'))
        self.assertLess(clear.index("vkCmdClearDepthStencilImage"), clear.index('"depth_stencil"'))
        self.assertIn("if (command->is_uint)", VALUES.OBSERVE)
        self.assertIn("boot101_finite(command->c.f[3])", VALUES.OBSERVE)
        self.assertIn("!boot101_frame.incomplete", VALUES.OBSERVE)
        self.assertIn("boot101_frame.passes >= boot101_values.passes", VALUES.OBSERVE)
        self.assertIn("boot101_frame.draws >= boot101_values.draws", VALUES.OBSERVE)

    def test_c_replay_fragments(self):
        nvn = self.directory.parent / "gfx/nvn"
        self.assertEqual(sha256((nvn / "include/nvn.h").read_bytes()).hexdigest(),
                         "b01289f873f0885a0f644d199266d4071ae38dac752a42ae0b07585d42231735")
        self.assertEqual(sha256((nvn / "nvn_obj.h").read_bytes()).hexdigest(),
                         "d4df3f175954265b95b5583abd2bfde86ca3dca200b16bf658d625501155e639")
        header = (nvn / "include/nvn.h").read_text()
        region = section(header, "typedef struct {\n    int xoffset;", "} NVNcopyRegion;") + "} NVNcopyRegion;\n"
        record = next(line for line in (nvn / "nvn_obj.h").read_text().splitlines() if line.endswith("} p_clear_tex;"))
        frame = section(self.passes, "enum { BOOT101_TARGET", "static unsigned boot101_value_draw(")
        alpha = section(self.passes, "extern uint64_t g_tex_gen;", "static int boot101_alpha_format")
        note = section(self.passes, "static boot101_color *boot101_note(", "static void boot101_pass(")
        layers = section(self.output, "static VkImageSubresourceLayers sub_of(", "static int copy_span_bytes")
        masked = section(self.output, "static unsigned boot101_clear_sequence(", "enum { CF_MIRROR_X")
        clear = self.output[self.output.index("static void clear_tex("):]
        check(TYPES + region + record + "\n" + frame + alpha + note + layers + masked + clear, "c", "-std=gnu11")

    def test_ticket_and_image_ids(self):
        ticket = section(self.passes, "static uint64_t boot101_value_ticket(", "static unsigned boot101_value_draw(")
        lookup = section(self.output, "static unsigned boot101_clear_image(", "static void boot101_clear_value(")
        sequence = section(self.output, "static unsigned boot101_clear_sequence(", "static unsigned boot101_clear_image(")
        sequence = sequence.replace("static unsigned counts[2];", "")
        sequence = sequence.replace("__atomic_load_n(counter, __ATOMIC_RELAXED)", "*counter")
        sequence = sequence.replace("__atomic_compare_exchange_n(counter, &seen, seen + 1, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED)", "(*counter = seen + 1)")
        cases = r"""
using uint64_t = unsigned long long;
struct vkimg_t { unsigned img; };
struct boot101_color { unsigned image; };
enum { BOOT101_CAP = 32, BOOT101_VALUE_LIMIT = 24 };
struct Replay {
    struct { bool active; uint64_t previous, frame; } boot101_frame;
    uint64_t g_tex_frame;
    unsigned counts[2];
    vkimg_t g_s0_image;
    FUNCTIONS
};
constexpr bool verify() {
    Replay replay = {{true, 1799, 11}, 11, {}, {17}};
    if (replay.boot101_value_ticket() != 1800) return false;
    replay.boot101_frame.previous = 2099;
    if (replay.boot101_value_ticket() != 2100) return false;
    replay.boot101_frame.frame = 12;
    if (replay.boot101_value_ticket()) return false;
    replay.boot101_frame.frame = 11;
    replay.boot101_frame.active = false;
    if (replay.boot101_value_ticket()) return false;
    replay.boot101_frame.active = true;
    replay.boot101_frame.previous = 599;
    if (replay.boot101_value_ticket()) return false;
    for (unsigned index = 1; index <= 25; ++index)
        if (replay.boot101_clear_sequence(1800) != index) return false;
    if (replay.boot101_clear_sequence(1800) || replay.boot101_clear_sequence(2100) != 1) return false;
    boot101_color colors[32] = {{17}, {23}};
    vkimg_t first{17}, second{23}, missing{9}, empty{};
    return replay.boot101_clear_image(&first, colors, 2) == 1 &&
           replay.boot101_clear_image(&second, colors, 2) == 2 &&
           !replay.boot101_clear_image(&second, colors, 1) &&
           !replay.boot101_clear_image(&missing, colors, 2) &&
           !replay.boot101_clear_image(&replay.g_s0_image, colors, 2) &&
           !replay.boot101_clear_image(&empty, colors, 3) &&
           !replay.boot101_clear_image(&first, colors, 33) &&
           !replay.boot101_clear_image(nullptr, colors, 2);
}
static_assert(verify());
"""
        functions = (ticket + lookup + sequence).replace("static ", "constexpr ")
        check(cases.replace("FUNCTIONS", functions), "c++", "-std=gnu++20")


if __name__ == "__main__":
    ClearValues.directory = Path(sys.argv.pop(1)).resolve()
    unittest.main(verbosity=2)
