"""Run with the DisplayTrace source/nxnative/dm/android directory as argument."""

import hashlib
import importlib.util
from pathlib import Path
import re
import sys
import unittest


def load_probe():
    path = Path(__file__).resolve().with_name("draw_inputs.py")
    spec = importlib.util.spec_from_file_location("draw_inputs", path)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    return probe


PROBE = load_probe()
EXPECTED = {
    "gfx_vk_exec_descriptors.inc": "8aee308ad4287c1c794bd1bcac11e5ae89a015cfcbb9e5db0b6f060324f8024b",
    "gfx_vk_exec_draws.inc": "aa8c825a2247bf651019428dacaf848923b4e4d6d279d44e78c605e439bad228",
    "gfx_vk_exec_passes.inc": "401e4e273ff74df6fd49692fbb8638d98f63e81f5265d21770f445c265f0da1a",
}


class OutputBounds(unittest.TestCase):
    def test_worst_case(self):
        pattern = "".join(re.findall(r'"([^"]+)"', PROBE.REPORT.split("snprintf(")[1]))
        self.assertEqual(re.findall(r"(\w+)=%[su]", pattern), [
            "tex0", "tex_reason", "vs_cb0", "fs_cb1", "blend", "src", "dst", "op",
            "fmt", "mip", "layer", "layers", "dt", "df", "cull", "stencil",
        ])
        maximum = pattern % (("unknown", "unregistered", "unknown", "unknown") + (4294967295,) * 12)
        capacity = int(re.search(r"details\[(\d+)]", PROBE.REPORT)[1])
        self.assertLess(len(maximum.encode()), capacity)
        self.assertIn("length > 0 && (size_t)length < sizeof details", PROBE.REPORT)
        self.assertIn('"inputs=unknown"', PROBE.REPORT)


class LockedSources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not hasattr(cls, "directory"):
            raise unittest.SkipTest("supply the locked Android directory")
        cls.original = {name: (cls.directory / name).read_bytes() for name in EXPECTED}
        cls.result = PROBE.apply(cls.original.copy())
        cls.descriptors = cls.result["gfx_vk_exec_descriptors.inc"].decode()
        cls.draws = cls.result["gfx_vk_exec_draws.inc"].decode()
        cls.passes = cls.result["gfx_vk_exec_passes.inc"].decode()

    def test_exact_delta(self):
        supplied = {**self.original, "gfx_vk_present.c": b"separate change"}
        saved = supplied.copy()
        self.assertEqual(PROBE.apply(supplied), self.result)
        self.assertEqual(supplied, saved)
        self.assertEqual({name: hashlib.sha256(data).hexdigest() for name, data in self.result.items()}, EXPECTED)
        with self.assertRaises(ValueError):
            PROBE.apply(self.result)

    def test_reject_missing_and_drift(self):
        for name in EXPECTED:
            supplied = self.original.copy()
            del supplied[name]
            with self.assertRaisesRegex(ValueError, name):
                PROBE.apply(supplied)
            supplied[name] = self.original[name] + b"\n"
            with self.assertRaisesRegex(ValueError, name):
                PROBE.apply(supplied)

    def test_no_new_rendering_or_resolution(self):
        calls = re.compile(rb"\b(?:vk\w+|samp_for|tex_desc_for|cbuf_desc|cbd_fill|stage_set|mem_handle|VKLOG|LOG|getenv)\s*\(")
        for name in EXPECTED:
            self.assertEqual(calls.findall(self.original[name]), calls.findall(self.result[name]))
        for snippet in (PROBE.OBSERVE, PROBE.EVIDENCE, PROBE.CAPTURE, PROBE.CONSTANT, PROBE.TEXTURE, PROBE.REPORT):
            self.assertNotRegex(snippet, r"(%p|->addr|->mem\b|S\.tex\[|S\.ubo\[|vk\w+\(|\bmemcpy\()")

    def test_evidence_covers_reuse(self):
        source = self.descriptors
        for identity in ("epoch == g_set_epoch", "stage == stage", "key == shader->key",
                         "layout == shader->dsl", "set == set", "memo == boot101_used[stage]"):
            self.assertIn("entry->" + identity, source)
        sequence = ["boot101_zero = VK_NULL_HANDLE", "cbd_fill(st, s, cbd)", "rmemo_take(st, s, dofs",
                    "boot101_used[st] = g_smemo[st]", "return g_smemo[st]->set", "boot101_binding boot101_entry",
                    "set = g_setc[k].set", "vkUpdateDescriptorSets(", "boot101_entry.memo = memo ?",
                    "boot101_history[boot101_next++ % 32]", "return set;"]
        offsets = [source.index(anchor) for anchor in sequence]
        self.assertEqual(offsets, sorted(offsets))
        self.assertIn("age <= 32", source)
        self.assertIn("boot101_entry.epoch == g_set_epoch", source)

    def test_fallback_and_texture_slot(self):
        source = self.descriptors
        self.assertIn("vk_zero_buffer(), 0, 65536}; boot101_zero = bi->buffer;", source)
        self.assertIn('bi[nw].buffer == boot101_zero ? "zero" : "bound"', source)
        self.assertIn("b->reg == st", source)
        self.assertIn("b->binding == st + 1", source)
        self.assertLess(source.index("ii->imageView = vk_dummy_view"), source.index("boot101_dummy = ii->imageView"))
        self.assertIn('!tid ? "zero_id" : g_var_now == 3 ? "unknown" : !t ? "unregistered" : "no_view"', source)
        self.assertIn("b->binding == 1 && b->reg == 0 && b->samp == RS_TEX && cnt == 1", source)
        self.assertIn('boot101_entry.texture = fallback ? "dummy" : "real"', source)
        self.assertIn('boot101_entry.reason = fallback ? boot101_reason : "na"', source)

    def test_last_bound_draw(self):
        source = self.draws
        self.assertLess(source.index("unsigned boot101_empty ="), source.index("vkCmdBindDescriptorSets(cb,"))
        self.assertIn("color->scissor_empty = boot101_empty;", source)
        self.assertLess(source.index("g_bc.lay = layout;"), source.index("color->inputs = (boot101_inputs){0}"))
        self.assertLess(source.index("color->draw != boot101_frame.draws"), source.index("color->draw = boot101_frame.draws"))
        for stage in (0, 1):
            self.assertIn(f"g_bc.sets[{stage}] == sets[{stage}]", source)
            self.assertIn(f"boot101_lookup(S.sh[{stage}], {stage}, sets[{stage}])", source)
        for field in ("fmt", "lv", "ly", "layers"):
            self.assertIn(f"P_att[slot].{field};", PROBE.OBSERVE)
        for field in ("dt", "df", "cull", "st"):
            self.assertIn(f"= k.{field};", PROBE.OBSERVE)
        self.assertIn("matched.last == BOOT101_WRITE && snapshot->valid", self.passes)
        self.assertIn("last, candidate, inputs);", self.passes)
        self.assertIn("source->img == color->image", self.passes)
        self.assertIn("number == 1800", self.passes)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: test_draw_inputs.py <DisplayTrace source/nxnative/dm/android>")
    LockedSources.directory = Path(sys.argv.pop())
    unittest.main(verbosity=2)
