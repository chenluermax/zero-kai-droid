"""Offline checks against run-menu01/source/nxnative/dm/gfx/nvn."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_program as delta


class MapProgramTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = (nvn / delta.NAME).read_bytes()
        cls.result = delta.apply({delta.NAME: cls.original})[delta.NAME]

    def test_single_recorder(self):
        inputs = {delta.NAME: self.original, "other": b"unchanged"}
        before = inputs.copy()
        self.assertEqual(delta.apply(inputs), {delta.NAME: self.result})
        self.assertEqual(inputs, before)
        self.assertEqual(sha256(self.result).hexdigest(), delta.POSTIMAGE)
        source = self.result
        for old, new in reversed(delta.EDITS):
            self.assertEqual(source.count(new), 1)
            source = source.replace(new, old)
        self.assertEqual(source, self.original)
        self.assertEqual(self.result.count(b"boot101 map-program"), 1)

    def test_reject_other_sources(self):
        for invalid in [None, {}, {delta.NAME: self.result}, {delta.NAME: self.original + b" "},
                        {delta.NAME: bytearray(self.original)}]:
            with self.assertRaises(ValueError):
                delta.apply(invalid)

    def test_reset_and_selection(self):
        fixture = HEADER + delta.RESET + delta.RESTORE + CASES
        with TemporaryDirectory() as temp:
            binary = Path(temp) / "map"
            subprocess.run(["clang", "-std=gnu11", "-O2", "-Werror", "-Wformat", "-fsanitize=undefined",
                            "-fsanitize-trap=undefined", "-pthread", "-x", "c", "-", "-o", binary],
                           input=fixture, check=True, timeout=20)
            subprocess.run([binary], check=True, timeout=5)


HEADER = b"""
#include <stdint.h>
#include <pthread.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define __ANDROID__ 1
#define NVN_SHADER_STAGE_VERTEX_BIT 1
#define NVN_SHADER_STAGE_FRAGMENT_BIT 2
#define NVN_DRAW_PRIMITIVE_TRIANGLES 4
#define NVN_INDEX_TYPE_UNSIGNED_INT 2
typedef int NVNdrawPrimitive, NVNindexType;
typedef uint64_t NVNbufferAddress;
typedef struct { unsigned magic, nstage; uint64_t serial; } prog_t;
typedef struct { prog_t view; uint8_t keys[6][8]; } boot101_generation;
typedef struct { const prog_t *prog; int stages; } p_bind_program;
typedef struct { unsigned recording, writes; p_bind_program last; } NVNcommandBuffer;
typedef struct { const char *name, *build_id; uint8_t *base; } module_t;
static module_t g_mod[] = {{"main","ecdeeba2661303b11b0d3e246c86c994",(uint8_t *)0x100000}};
static const int g_nmod = 1;
static pthread_mutex_t g_pk_mu = PTHREAD_MUTEX_INITIALIZER;
static boot101_generation boot101_pool[2];
static unsigned boot101_used;
#define CB(command) (command)
#define REC(command, opcode, payload) ((command)->writes++, &(command)->last)
#define LOG(...) ((void)snprintf(NULL, 0, __VA_ARGS__))
#define dm_nvn_frame_count() 0
"""

CASES = b"""
static const unsigned site[] = {0x529e0,0x529f4,0x52a08,0x52a1c,0x52a30,0x52a44};
static const unsigned mask[] = {0,1,8,9,16,17};
static const uintptr_t origin = 0x100000;
static NVNcommandBuffer current = {1}, other = {1};
static void sequence(int wrong_site, int wrong_mask, int other_buffer, int program) {
    for (int step = 0; step < 6; ++step)
        boot101_map_bind(step == other_buffer ? &other : &current,
                         step == program ? &boot101_pool[1].view : NULL,
                         mask[step] ^ (step == wrong_mask), origin + site[step] + 4 * (step == wrong_site));
}
static void start(void) {
    sequence(-1, -1, -1, -1);
}
static void draw(void) {
    boot101_map_draw(&current, 4, 2, 6, 64, 0, origin + 0x606d0);
}
static void *draw_thread(void *unused) {
    draw();
    return NULL;
}
int main(void) {
    boot101_pool[1] = (boot101_generation){{1,2,99},
        {{0xe4,0x04,0xf2,0xc9,0x6f,0x5a,0x4d,0xb6},{0x44,0x76,0x0c,0x2d,0x97,0xb3,0xb7,0x72}}};
    start(); draw();
    assert(!current.writes);
    boot101_used = 2;
    boot101_pool[1].keys[0][4] ^= 1;
    start(); draw();
    boot101_pool[1].keys[0][4] ^= 1;
    boot101_pool[1].keys[1][7] ^= 1;
    start(); draw();
    boot101_pool[1].keys[1][7] ^= 1;
    boot101_pool[1].view.nstage = 3;
    start(); draw();
    boot101_pool[1].view.nstage = 2;
    const char *build = g_mod[0].build_id;
    g_mod[0].build_id = "different";
    start(); draw();
    g_mod[0].build_id = build;
    g_mod[0].name = "sdk";
    start(); draw();
    g_mod[0].name = "main";
    current.recording = 0;
    start(); draw();
    current.recording = 1;
    for (int bad = 0; bad < 6; ++bad) {
        sequence(bad, -1, -1, -1); draw();
        sequence(-1, bad, -1, -1); draw();
        sequence(-1, -1, bad, -1); draw();
        sequence(-1, -1, -1, bad); draw();
    }
    start(); boot101_map_bind(&current, NULL, 0x11, origin+0x52a44); draw();
    start(); boot101_map_bind(&current, &boot101_pool[1].view, 31, origin+0x58d60); draw();
    start(); boot101_map_draw(&current, 4, 2, 6, 64, 0, origin+0x63988); draw();
    start(); boot101_map_draw(&current, 4, 2, 6, 64, 0, origin+0x5bda4);
    start(); boot101_map_draw(&current, 5, 2, 6, 64, 0, origin+0x606d0);
    start(); boot101_map_draw(&current, 4, 1, 6, 64, 0, origin+0x606d0);
    start(); boot101_map_draw(&current, 4, 2, 4, 64, 0, origin+0x606d0);
    start(); boot101_map_draw(&current, 4, 2, 0, 64, 0, origin+0x606d0);
    start(); boot101_map_draw(&current, 4, 2, 6, UINT64_MAX-3, 0, origin+0x606d0);
    start(); boot101_map_draw(&current, 4, 2, 6, 64, 1, origin+0x606d0);
    start(); boot101_map_draw(&other, 4, 2, 6, 64, 0, origin+0x606d0);
    assert(!current.writes && !other.writes);
    start();
    pthread_t child;
    assert(!pthread_create(&child, NULL, draw_thread, NULL));
    assert(!pthread_join(child, NULL) && !current.writes);
    for (int ordinal = 0; ordinal < 134; ++ordinal) draw();
    assert(current.writes == 1 && current.last.stages == 3 && current.last.prog == &boot101_pool[1].view);
    uint8_t temp[8];
    memcpy(temp, boot101_pool[1].keys[0], 8);
    memcpy(boot101_pool[1].keys[0], boot101_pool[1].keys[1], 8);
    memcpy(boot101_pool[1].keys[1], temp, 8);
    start(); boot101_map_draw(&current, 4, 2, 54, 64, 0, origin+0x606d0);
    assert(current.writes == 2);
    return 0;
}
"""


if __name__ == "__main__":
    nvn = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
