"""Offline replay checks. Pass run-displayfix01/source/nxnative/dm/android as argv[1]."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import menu_bind as delta


def section(text, start, end):
    pos = text.index(start)
    return text[pos:text.index(end, pos)]


class MenuBindTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = {name: (android / name).read_bytes() for name in delta.PREIMAGES}
        cls.output = delta.apply(cls.tree)

    def test_only_two_files(self):
        tree = {**self.tree, "other": b"untouched"}
        before = tree.copy()
        self.assertEqual(delta.apply(tree), self.output)
        self.assertEqual(tree, before)
        self.assertEqual(set(self.output), {delta.PASSES, delta.PIPELINES})
        for name, data in self.output.items():
            self.assertEqual(sha256(data).hexdigest(), delta.POSTIMAGES[name])
            for old, new in reversed(delta.EDITS[name]):
                self.assertEqual(data.count(new), 1)
                data = data.replace(new, old, 1)
            self.assertEqual(data, self.tree[name])
        self.assertNotIn("%p", delta.MENU)
        for call in ("prog_key(", "vk_shader(", "vk_shader_stage(", "shader_dump(", "vk_shader_missing("):
            self.assertNotIn(call, delta.MENU)

    def test_guards(self):
        for tree in (None, {}, self.output):
            with self.assertRaisesRegex(ValueError, "preimage"):
                delta.apply(tree)
        for name, data in self.tree.items():
            for wrong in (None, bytearray(data), data[:-1], self.output[name]):
                with self.assertRaisesRegex(ValueError, "preimage"):
                    delta.apply({**self.tree, name: wrong})
            for old, _ in delta.EDITS[name]:
                for wrong in (data + old, data.replace(old, b"", 1)):
                    with patch.dict(delta.PREIMAGES, {name: sha256(wrong).hexdigest()}):
                        with self.assertRaisesRegex(ValueError, "anchor"):
                            delta.apply({**self.tree, name: wrong})
            with patch.dict(delta.POSTIMAGES, {name: "0" * 64}):
                with self.assertRaisesRegex(ValueError, "postimage"):
                    delta.apply(self.tree)

    def test_binding_and_window(self):
        passes = self.output[delta.PASSES].decode()
        pipes = self.output[delta.PIPELINES].decode()
        draws = (android / "gfx_vk_exec_draws.inc").read_text()
        src = STUBS + section(passes, "static int boot101_skip_window(", "static void boot101_value_report(")
        src += section(pipes, "static uint64_t key64(", "// DM_NVN_SHDUMP")
        src += section(pipes, "static _Thread_local struct {", "typedef struct {")
        src += "static int draw(void) {\n" + section(draws, "    if (!S.sh[0]) { g_vkst.skip_prog++", "    if (g_x_nogs")
        src += "    return 1;\n}\n" + CASES
        with TemporaryDirectory() as tmp:
            exe = Path(tmp) / "bind"
            subprocess.run(["clang", "-std=gnu11", "-O2", "-Werror", "-Wformat", "-fsanitize=undefined",
                            "-fsanitize-trap=undefined", "-x", "c", "-", "-o", exe], input=src, text=True, check=True)
            subprocess.run([exe], check=True)


STUBS = r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef struct { unsigned count; uint8_t keys[6]; } prog_t;
typedef struct { const prog_t *prog; int stages; } p_bind_program;
typedef struct { uint64_t key; } vkshader_t;
static struct { const prog_t *prog; vkshader_t *sh[6]; int prog_ok; } S;
static struct { uint64_t skip_prog; } g_vkst;
static uint64_t g_tex_frame;
static struct { uint64_t previous, frame; } boot101_frame;
static struct {
    uint64_t skipped;
    unsigned seen;
    struct { unsigned valid, program, requested, mask, count, stages, missing, zero; } skips[4];
} boot101_values;
static unsigned lines, keys_read, stages_read, shaders_read;
static char line[768];
#define VKLOG(...) do { int n = snprintf(line, sizeof line, __VA_ARGS__); \
    assert(n > 0 && n < (int)sizeof line); ++lines; } while (0)
#define VKRED_ONCE(...) ((void)0)
static int prog_key(const prog_t *p, unsigned i, uint8_t k[8]) {
    ++keys_read;
    if (i >= p->count) return 0;
    memset(k, 0, 8); k[7] = p->keys[i]; return 1;
}
int vk_shader_stage(uint64_t k) {
    ++stages_read;
    return k == 8 ? -1 : k == 9 ? 0 : (int)k - 1;
}
static vkshader_t *vk_shader(uint64_t k, int st) {
    static vkshader_t objects[6];
    ++shaders_read;
    if (k == 9) return NULL;
    objects[st].key = k;
    return &objects[st];
}
void vk_shader_missing(uint64_t k) { assert(k == 8); }
static void shader_dump(const prog_t *p, unsigned i, uint64_t k) { assert(k == 8); }
"""

CASES = r"""
static const prog_t vs = {1,{1}}, fs = {1,{2}}, cs = {1,{6}}, zero = {1,{0}},
    none = {0}, failed = {1,{9}}, unknowns = {6,{0,2,3,6,8,8}};
static void bind(const prog_t *p, int mask) {
    p_bind_program input = {p,mask};
    bind_program(&input);
    assert(S.prog == p && S.prog_ok == (S.sh[0] || S.sh[5]));
}
static void present(uint64_t ticket) {
    boot101_menu_present(ticket);
    if (ticket == 605) boot101_skip_report();
    boot101_frame.previous = ticket;
    boot101_frame.frame = ++g_tex_frame;
}
static void skip(const char *reason) {
    unsigned before = lines, k = keys_read, s = stages_read, v = shaders_read;
    assert(!draw());
    assert(lines == before + 1 && strstr(line, reason));
    assert(keys_read == k && stages_read == s && shaders_read == v);
}
static void fresh(void) {
    memset(&boot101_menu_budget, 0, sizeof boot101_menu_budget);
    memset(&boot101_menu, 0, sizeof boot101_menu);
    memset(&S, 0, sizeof S);
    lines = 0;
    g_vkst.skip_prog = 51843;
    present(1200);
}
static void reset(void) {
    fresh();
    for (unsigned t = 1201; t <= 3600; ++t) present(t);
    assert(lines == 4 && strstr(line,"window=6 start=3001 end=3600 route=observed"));
    lines = 0;
}
int main(void) {
    bind(NULL, 17);
    skip("first-skip bind=observed program=0");
    present(604);
    boot101_values.skipped = g_vkst.skip_prog;
    bind(&fs, 0);
    for (int i = 0; i < 7; ++i) assert(!draw());
    present(605);
    assert(lines == 6 && boot101_values.seen == 4 && strstr(line,"ticket=605 skip=4 bind=observed"));
    assert(strstr(line,"slots=1 stages=0x2 unmapped=0 zero=0"));
    present(1199);
    bind(NULL, 1);
    assert(!draw() && lines == 6);
    reset();
    skip("reason=no_bind bind=0 frame_binds=0");
    assert(strstr(line,"ticket=3601 skip=1") && strstr(line,"slots=0"));
    bind(NULL, 0);
    skip("reason=explicit_null");
    assert(strstr(line,"program=0 live=0 requested=0 mask=0x3f"));
    bind(&vs, 0x42);
    skip("reason=masked");
    assert(strstr(line,"mask=0x2 slots=1 stages=0x1"));
    bind(&unknowns, 0);
    skip("reason=unmapped");
    assert(strstr(line,"slots=6 stages=0x26 zero=1 unmapped=2 unmapped_key=0000000000000008"));
    bind(&none, 1); skip("reason=no_record");
    bind(&zero, 1); skip("reason=zero_key");
    bind(&failed, 1); skip("reason=vs_null");
    assert(strstr(line,"vs_key=0000000000000009"));
    bind(&fs, 0);
    keys_read = stages_read = shaders_read = 0;
    bind(&vs, 1); assert(draw());
    bind(&fs, 0); assert(draw() && S.sh[0]->key == 1 && S.sh[1]->key == 2);
    assert(keys_read == 4 && stages_read == 2 && shaders_read == 2);
    bind(&cs, 0);
    skip("reason=no_vs");
    assert(strstr(line,"before=0000000000000001 after=0000000000000000 last=0000000000000001"));
    assert(strstr(line,"last_ticket=3601 cleared=1 clear_ticket=3601 clear_bind=10"));
    assert(strstr(line,"clear_program=1 clear_mask=0x3f clear_slots=1 clear_missed=0 clear_vs=0"));
    bind(&fs, 2); assert(!draw() && boot101_menu.cleared == 2);
    bind(&fs, 0); assert(!draw() && boot101_menu.cleared == 3);
    bind(&vs, 1); assert(draw());
    S.sh[0] = NULL;
    skip("reason=lost");
    assert(strstr(line,"after=0000000000000001") && strstr(line,"cleared=0"));
    present(3601);
    assert(!draw() && boot101_menu.counts[MENU_LOST] == 2);
    bind(&vs, 1); assert(draw());
    bind(NULL, 1);
    present(3602);
    assert(!draw() && boot101_menu.counts[MENU_NO_BIND] == 2);
    for (unsigned t = 3603; t < 4200; ++t) present(t);
    bind(NULL, 1);
    while (g_vkst.skip_prog < 117489) assert(!draw());
    assert(lines == 9);
    present(4200);
    assert(lines == 10 && strstr(line,"window=7 start=3601 end=4200 route=observed binds=16 skips=65646"));
    assert(strstr(line,"no_bind=2") && strstr(line,"masked=2 unmapped=1 no_record=1 zero_key=1"));
    assert(strstr(line,"vs_null=1 no_vs=2 lost=2"));
    assert(boot101_menu.ticket == 4201 && !boot101_menu.skips && !boot101_menu.binds);
    skip("window=8 ticket=4201 skip=1 reason=no_bind bind=0 frame_binds=0");
    assert(strstr(line,"last=0000000000000000 last_ticket=0 cleared=0 clear_ticket=0 clear_bind=0"));
    assert(boot101_menu.skips == 1 && !boot101_menu.cleared);
    reset();
    for (unsigned t = 3601; t <= 4200; ++t) present(t);
    assert(lines == 1 && strstr(line,"route=observed binds=0 skips=0"));
    reset();
    bind(&vs, 1); bind(NULL, 1); bind(&fs, 2);
    skip("reason=masked");
    assert(strstr(line,"cleared=1 clear_ticket=3601 clear_bind=2 clear_program=0 clear_mask=0x1"));
    reset();
    bind(&fs, 2); S.prog = &vs; skip("reason=lost");
    reset();
    bind(&vs, 1); S.sh[0] = NULL; bind(&fs, 2); skip("reason=lost");
    reset();
    bind(&fs, 2); present(3601); skip("reason=no_bind");
    assert(strstr(line,"program=0 live=1") && strstr(line,"slots=0"));
    reset();
    ++g_tex_frame; bind(NULL, 1); assert(!draw() && !lines);
    present(3601); present(4200);
    assert(lines == 1 && strstr(line,"route=unknown"));
    reset();
    ++g_vkst.skip_prog; assert(!draw() && !lines && boot101_menu.bad);
    reset();
    bind(NULL, 1); ++boot101_bind.frame; assert(!draw() && !lines && boot101_menu.bad);
    reset();
    bind(&vs, 1); boot101_bind.count = 7; S.sh[0] = NULL;
    assert(!draw() && !lines && boot101_menu.bad);
    reset();
    present(3602); present(4200);
    assert(lines == 1 && strstr(line,"route=unknown"));
    for (unsigned t = 4201; t <= 4800; ++t) present(t);
    assert(lines == 2 && strstr(line,"window=8 start=4201 end=4800 route=observed binds=0 skips=0"));

    // First of each reason in every window. Only three windows may log each reason.
    fresh();
    for (unsigned w = 3; w <= 36; ++w) {
        unsigned first = (w - 1) * 600 + 1;
        assert(boot101_menu.ticket == first && !boot101_menu.frame_binds);
        assert(!boot101_menu.last && !boot101_menu.clear_ticket && !boot101_menu.skips);
        unsigned n = lines;
        assert(!draw());
        bind(NULL,1); assert(!draw());
        bind(&vs,2); assert(!draw());
        bind(&unknowns,0); assert(!draw());
        bind(&none,0); assert(!draw());
        bind(&zero,0); assert(!draw());
        bind(&failed,0); assert(!draw());
        bind(&fs,0); assert(!draw());
        bind(&vs,1); S.sh[0] = NULL; assert(!draw());
        assert(lines == n + ((w == 3 || w == 7 || w == 8) ? 9 : 0));
        for (unsigned i = 0; i < MENU_REASONS; ++i) assert(boot101_menu.counts[i] == 1);
        for (unsigned t = first; t < w * 600; ++t) present(t);
        bind(NULL,1); assert(!draw());
        n = lines;
        present(w * 600);
        assert(lines == n + 1 && strstr(line,"route=observed binds=9 skips=10"));
        assert(strstr(line,"no_bind=1 explicit_null=2 masked=1 unmapped=1 no_record=1 zero_key=1"));
        assert(strstr(line,"vs_null=1 no_vs=1 lost=1"));
    }
    assert(lines == 61 && strstr(line,"window=36 start=21001 end=21600"));
    for (unsigned i = 0; i < MENU_REASONS; ++i) assert(boot101_menu_budget.samples[i] == 3);
    present(21600); bind(NULL,1); assert(!draw()); present(21601);
    assert(lines == 61 && !boot101_menu.ticket && !boot101_menu.skips);
    return 0;
}
"""


if __name__ == "__main__":
    android = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
