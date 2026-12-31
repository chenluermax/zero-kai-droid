"""Exercise the old and new UI predicates with the original replay fixture."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dock_facing
import facing_trial
import test_facing_trial as baseline
import test_vertex_values as vertex
import ui_facing


CLIPPED = "S.sc_set=1; S.sc={0,1,1280,719}"
EXTRA = [
    CLIPPED, "S.sc_set=1; S.sc={-2,-4,20,20}", "d.count=12", "d.count=96",
    "d.count=12; S.sc_set=1; S.sc={1,1,2,2}",
    "d.count=12; d.ibuf=UINT64_MAX-51",
]
REJECT = [
    "d.count=-6", "d.count=0", "d.count=13", "d.count=12; d.ibuf=UINT64_MAX-47",
    "S.sc_set=1; S.sc={1280,0,5,5}", "S.sc_set=1; S.sc={1,1,0,2}",
    "d.count=12; k.st=1", "d.count=96; k.key[1]++", "d.count=12; k.cull=0",
    "d.count=12; S.vp[0][2]=1279",
]


def compile_cases(draws, accepted, rejected):
    passes = (directory / "gfx_vk_exec_passes.inc").read_text()
    pipes = (directory / "gfx_vk_exec_pipelines.inc").read_text().splitlines()
    objects = (directory / "../gfx/nvn/nvn_obj.h").read_text().splitlines()
    enums = (directory / "../gfx/nvn/include/nvn.h").read_text().splitlines()
    declarations = vertex.declarations(directory) + "\n".join([
        *pipes[101:112], objects[109].split("FITS")[0], objects[134], "enum {",
        *(enums[index - 1] for index in (726, 744, 947, 950, 951, 970, 1037, 1063)), "};", "",
    ])
    state = vertex.STATE.replace("int prim_restart", """
        float vp[16][4], dnear, dfar;
        uint8_t vp_sw[16][4];
        uint32_t pass_w, pass_h;
        p_scissor sc;
        poly_st poly;
        int sc_set, prim_restart""") + "int g_no_cull,g_front_ovr,g_lower_left,g_flipy;\n"
    pair = passes[passes.index("static int boot101_target_pair"):passes.index("static int boot101_skip_window")]
    clip = passes[passes.index("static VkRect2D scissor_rect"):passes.index("// A clear of some channels only")]
    gate = draws[draws.index("static int boot101_facing_indices"):draws.index("static int prepare_draw(")]
    rule, = (line for line in draws.splitlines() if line.startswith("    k.front = "))
    cases = "\n".join(f"case {index}: {case}; break;" for index, case in enumerate(accepted + rejected))
    trial = baseline.SETUP.replace("CASES", cases).replace("RULE", rule).replace("SELECT", facing_trial.SELECT)
    checks = "".join(f"static_assert(Replay{{}}.trial({index},{int(index < len(accepted))}));\n"
                     for index in range(len(accepted + rejected)))
    vertex.clang("#include <initializer_list>\n" + declarations
                 + "VkFormat vertex_format(int,int,int);\n" + vertex.MODEL
                 + state.replace("uint32_t vattr", "va_st vattr")
                 + (pair + clip + gate).replace("static ", "constexpr ")
                 + vertex.CASES.split("\n};")[0] + trial + "\n};\n" + checks, cpp=True)
    if ui_facing.REPORT.decode() in draws:
        vertex.clang(declarations + state + vertex.C_API + pair + clip + gate + """
            extern uint64_t g_tex_frame;
            void report(pkey k, const p_draw_idx *facing_idx, int indexed, VkBuffer *xvb, VkRect2D value_clip) {
        """ + rule + "\n" + facing_trial.SELECT + ui_facing.REPORT.decode() + "}\n")


class UiFacingTest(unittest.TestCase):
    def test_before(self):
        compile_cases(docked.decode(), baseline.HITS, baseline.MISSES + EXTRA[1:] + REJECT)

    def test_after(self):
        failures = [case for case in baseline.MISSES if case != CLIPPED]
        dock = "S.pass_w=1920; S.pass_h=1080; S.vp[0][2]=1920; S.vp[0][3]=1080; "
        hits = baseline.HITS + EXTRA + [dock + case for case in EXTRA]
        compile_cases(revised.decode(), hits, failures + REJECT)

    def test_locked_delta(self):
        restored = revised.replace(ui_facing.REPORT, b"")
        for original, updated in ui_facing.EDITS:
            restored = restored.replace(updated, original)
        self.assertEqual(restored, docked)
        for value in (None, source, revised, docked + b" ", bytearray(docked)):
            with self.assertRaises(ValueError):
                ui_facing.apply({ui_facing.NAME: value})


if __name__ == "__main__":
    directory = Path(sys.argv.pop(1))
    name = ui_facing.NAME
    source = (directory / name).read_bytes()
    docked = dock_facing.apply({name: source})[name]
    revised = ui_facing.apply({name: docked})[name]
    unittest.main()
