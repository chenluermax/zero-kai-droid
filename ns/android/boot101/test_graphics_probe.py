"""Offline source checks. Pass the pristine source root and Display/run-final/source."""

import importlib.util
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch


def module():
    path = Path(__file__).resolve().with_name("graphics_probe.py")
    spec = importlib.util.spec_from_file_location("graphics_probe", path)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    return probe


PROBE = module()


class GraphicsProbe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not hasattr(cls, "original"):
            raise unittest.SkipTest("requires the two locked source trees")
        cls.edits = PROBE.revised_sources(cls.original)
        cls.files = {name.name: updated.decode() for name, (_, updated) in cls.edits.items()}

    def test_display_unchanged(self):
        self.assertEqual(len(self.edits), 13)
        self.assertEqual(len(PROBE.PREIMAGES), 5)
        self.assertEqual(self.edits, PROBE.revised_sources(self.original))
        for name, (raw, updated) in self.edits.items():
            self.assertEqual(raw, (self.original / name).read_bytes())
            prior = (self.display / name).read_bytes()
            if name.name in PROBE.PREIMAGES:
                self.assertEqual(raw, prior)
                self.assertNotEqual(raw, updated)
            else:
                self.assertEqual(updated, prior)
        self.assertIn("Android capture is disabled", self.files["gfx_vk_shader.c"])
        self.assertIn("#ifndef DM_ANDROID\n    if (ok) capture(obj);", self.files["hle_glslc.c"])

    def test_preimages_fail_closed(self):
        read = Path.read_bytes
        for filename in ["overlay.py", "front_android.c", *PROBE.PREIMAGES]:
            with self.subTest(filename=filename):
                def corrupt(path):
                    return read(path) + (b"!" if path.name == filename else b"")

                with patch.object(Path, "read_bytes", corrupt), self.assertRaisesRegex(ValueError, "drift"):
                    PROBE.revised_sources(self.original)
        with self.assertRaisesRegex(ValueError, "drift"):
            PROBE.revised_sources(self.display)

    def test_no_changed_operations(self):
        prohibited = re.compile(
            r"\b(?:vk[A-Z]\w*|vk_\w*|prog_key|setenv|getenv|pthread_\w+|atomic_\w+|"
            r"fopen|open|write|system|memcpy|malloc|free)\s*\("
        )
        for name, (raw, updated) in self.edits.items():
            if name.name not in PROBE.PREIMAGES:
                continue
            before, after = raw.decode(), updated.decode()
            self.assertEqual(prohibited.findall(before), prohibited.findall(after))
            self.assertEqual(after.count("%p"), before.count("%p"))
            self.assertEqual(after.count("//"), before.count("//"))
            self.assertEqual(after.count("/*"), before.count("/*"))
            self.assertEqual(after.count("DM_"), before.count("DM_"))
            self.assertEqual(after.count("VKRED_ONCE"), before.count("VKRED_ONCE"))
            self.assertEqual(after.count("VKLOG(") - before.count("VKLOG("),
                             after.count('VKLOG("boot101 '))
        for line in (PROBE.BIND + PROBE.ROUTE).splitlines():
            if "VKLOG(" in line:
                self.assertNotRegex(line, r"%p|/|0x|address|offset|path")

    def test_first_skip(self):
        pipeline = self.files["gfx_vk_exec_pipelines.inc"]
        draws = self.files["gfx_vk_exec_draws.inc"]
        self.assertEqual(draws.count("boot101_first_skip();"), 1)
        self.assertIn("if (g_vkst.skip_prog == 1) boot101_first_skip();", draws)
        self.assertIn("boot101_bind.count < 6", pipeline)
        self.assertIn("boot101_bind.requested = (unsigned)bp->stages;", pipeline)
        self.assertIn("boot101_bind.mask = mask;", pipeline)
        self.assertIn("slot < boot101_bind.count", pipeline)
        self.assertIn("boot101_bind.frame != g_tex_frame", pipeline)
        self.assertIn("boot101_bind.observed = 0", pipeline)
        anchors = ["boot101_bind.before =", "S.sh[st] = NULL", "!prog_key(S.prog", "vk_shader_stage(kk)",
                   "boot101_bind.keys[boot101_bind.count] = kk", "boot101_bind.stages[boot101_bind.count++] = st",
                   "if (kk && st < 0)", "S.sh[st] = vk_shader", "S.sh[0] = prev_vs",
                   "boot101_bind.after =", "boot101_bind.observed = 1"]
        offsets = [pipeline.index(anchor) for anchor in anchors]
        self.assertEqual(offsets, sorted(offsets))

    def test_present_scope(self):
        passes = self.files["gfx_vk_exec_passes.inc"]
        present = self.files["gfx_vk_present.c"]
        self.assertEqual(re.findall(r"number == (\d+)", PROBE.ROUTE), ["3", "600", "1800", "2400", "3600"])
        self.assertEqual(present.count("boot101_present(n, im);"), 1)
        self.assertIn("vkimg_t *im = vk_tex(t);\n    extern void boot101_present", present)
        self.assertLess(present.index("boot101_present(n, im);"), present.index("if (!im) { no_img++;"))
        for gate in ("_Thread_local", "previous + 1 != number", "frame != g_tex_frame",
                     "draws != g_vkst.draws", "passes != g_vkst.passes", "S.pass_open",
                     "source->layout != VK_IMAGE_LAYOUT_GENERAL", "index == BOOT101_CAP", "route=unknown",
                     "source->img == color->image", "*color = (boot101_color){.image = image->img}",
                     "boot101_frame.count = boot101_frame.incomplete = 0"):
            self.assertIn(gate, passes)
        self.assertLess(passes.index("g_vkst.passes++;"), passes.index("    boot101_pass();"))
        self.assertIn("image == &g_s0_image", passes)
        self.assertIn("if (P_ca[slot].resolveImageView) boot101_frame.incomplete = 1;", passes)
        self.assertIn("P_ca[slot].loadOp == VK_ATTACHMENT_LOAD_OP_CLEAR", passes)
        self.assertIn("if (r.extent.width && r.extent.height) boot101_note(P_att[0].im, BOOT101_CLEAR);", passes)
        self.assertIn("fb_wrote(P_att[c->index].im); boot101_note(P_att[c->index].im, BOOT101_CLEAR);", passes)
        self.assertEqual(self.files["gfx_vk_exec_copies.inc"].count("boot101_note(im, BOOT101_CLEAR);"), 2)
        draws = self.files["gfx_vk_exec_draws.inc"]
        self.assertLess(draws.index("g_vkst.skip_pipe++"), draws.index("boot101_frame.draws"))
        self.assertIn("!k.raster_discard && S.sh[1]", draws)
        self.assertIn("if (!k.wmask[slot] || !P_ca[slot].imageView) continue;", draws)

    def test_last_event_is_per_image_and_clear_preserves_candidate(self):
        route = self.files["gfx_vk_exec_passes.inc"]
        note = route.split("static boot101_color *boot101_note(", 1)[1].split("static void boot101_pass(", 1)[0]
        self.assertIn("boot101_frame.colors[index].image != image->img", note)
        self.assertIn("if (index == boot101_frame.count) {\n        *color = (boot101_color)", note)
        self.assertIn("color->events |= events;", note)
        self.assertEqual(note.count("color->last ="), 2)
        self.assertIn("if (events & BOOT101_CLEAR) color->last = BOOT101_CLEAR;", note)
        self.assertIn("if (events & BOOT101_WRITE) color->last = BOOT101_WRITE;", note)
        self.assertNotRegex(note, r"color->(mask|vertex|fragment|width|height|scissor_empty)\s*=")
        self.assertIn("if (source && source->img == color->image) matched = *color;", route)
        self.assertIn("matched.last == BOOT101_WRITE", route)
        self.assertIn('matched.last == BOOT101_CLEAR ? "clear" : "unknown"', route)
        self.assertIn('char candidate[160] = "candidate=unknown";', route)
        self.assertIn("if (matched.events & BOOT101_WRITE)", route)
        self.assertEqual(route.count('VKLOG("boot101 present='), 2)
        self.assertIn("last=%s %s", route)

    def test_candidate_reuses_applied_state(self):
        draws = self.files["gfx_vk_exec_draws.inc"]
        anchors = ["k.wmask[i] = S.cfmt[i]", "if (!(outputs & (1u << i)))", "g_vkst.skip_pipe++",
                   "g_vkst.draws++;", "set_dynamic(cb);", "++boot101_frame.draws;",
                   "boot101_note(P_att[slot].im, BOOT101_WRITE)", "color->mask = k.wmask[slot];",
                   "color->scissor_empty = !g_bc.sc.extent.width || !g_bc.sc.extent.height;"]
        offsets = [draws.index(anchor) for anchor in anchors]
        self.assertEqual(offsets, sorted(offsets))
        for field in ("color->vertex = k.key[0]", "color->fragment = k.key[1]",
                      "color->width = S.pass_w", "color->height = S.pass_h",
                      "color->draw == boot101_frame.draws && color->mask != k.wmask[slot]",
                      "if (k.debug_mode & 5u) boot101_frame.incomplete = 1;"):
            self.assertIn(field, draws)
        self.assertNotIn("scissor_rect(", PROBE.DRAW)
        self.assertNotIn("VKLOG(", PROBE.DRAW)
        self.assertNotRegex(PROBE.ROUTE, r"%p|\b(?:vk[A-Z]\w+|getenv|fopen|free|malloc)\(")


if __name__ == "__main__":
    GraphicsProbe.original, GraphicsProbe.display = map(Path, sys.argv[1:])
    unittest.main(argv=sys.argv[:1], verbosity=2)
