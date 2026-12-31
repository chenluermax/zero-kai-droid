"""Check the 1.0.1 selector and the newly recorded input payloads together."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_map_program as baseline
import wait_layout as delta


class WaitLayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = (baseline.nvn / delta.NAME).read_bytes()
        cls.result = delta.apply({delta.NAME: cls.original})[delta.NAME]

    def test_reversible(self):
        source = self.result
        self.assertEqual(sha256(source).hexdigest(), delta.POSTIMAGE)
        self.assertEqual(source.count(b"boot101 wait-layout"), 1)
        for before, after in reversed(delta.EDITS):
            self.assertEqual(source.count(after), 1)
            source = source.replace(after, before)
        self.assertEqual(source, self.original)

    def test_reject_drift(self):
        for changed in (None, {}, {delta.NAME: self.result}, {delta.NAME: self.original + b" "},
                        {delta.NAME: bytearray(self.original)}):
            with self.assertRaises(ValueError):
                delta.apply(changed)

    def test_selection_with_live_buffers(self):
        start = self.result.index(b"static _Thread_local struct {\n    const NVNcommandBuffer *command;")
        end = self.result.index(b"\n#endif", start)
        draw = self.result.index(b"static void boot101_map_draw(")
        finish = self.result.index(b"\n#endif", draw)
        fixture = (baseline.HEADER + TYPES + self.result[start:end] + b"\n" + delta.BUFFER +
                   self.result[draw:finish] + baseline.CASES.split(b"int main(void)")[0] +
                   b"static void track(NVNcommandBuffer *c, int op) {\n" + delta.TRACK + b"}\n" +
                   SCENARIOS)
        with TemporaryDirectory() as temp:
            binary = Path(temp) / "layout"
            subprocess.run(["clang", "-std=gnu11", "-O2", "-Werror", "-Wformat", "-fsanitize=undefined",
                            "-fsanitize-trap=undefined", "-pthread", "-x", "c", "-", "-o", binary],
                           input=fixture, check=True, timeout=20)
            subprocess.run([binary], check=True, timeout=5)


TYPES = b"""
enum {OP_BIND_VATTR = 1, OP_BIND_VSTREAM, OP_BIND_VBUF};
enum {NVN_FORMAT_RGB32F = 34, NVN_FORMAT_RG32F = 22, NVN_FORMAT_RGBA32F = 46};
typedef struct { uint32_t fmt:8, offset:19, stream:5; } va_st;
typedef struct { uint32_t stride, divisor; } vs_st;
typedef struct { int first, n; uint32_t st[16]; } p_bind_vattr;
typedef struct { int first, n; vs_st st[16]; } p_bind_vstream;
static p_bind_vattr attrs_out;
static p_bind_vstream streams_out;
static unsigned records;
static void *write_record(int op, unsigned count) {
    assert(count == 4 && op == (records ? OP_BIND_VSTREAM : OP_BIND_VATTR));
    records++;
    if (op == OP_BIND_VATTR) return &attrs_out;
    return &streams_out;
}
#define RECN(command, op, type, field, count) ((type *)write_record(op, count))
"""

SCENARIOS = b"""
static void submit(int mode, unsigned verts) {
    static const uintptr_t caller[] = {0x605a4, 0x605ec, 0x60634, 0x6067c};
    static const unsigned stride[] = {12,16,8,12};
    records = 0;
    current.writes = 0;
    start();
    if (mode == 1) track(&current, OP_BIND_VATTR);
    if (mode == 2) track(&current, OP_BIND_VSTREAM);
    if (mode == 3) track(&current, OP_BIND_VBUF);
    if (mode == 4) track(&other, OP_BIND_VATTR);
    for (int slot = 0; slot < 4; ++slot) {
        if (mode == 5 && slot == 3) continue;
        NVNcommandBuffer *command = mode == 6 && slot == 1 ? &other : &current;
        uint64_t address = 4096 + slot * 4096;
        size_t size = (size_t)verts * stride[slot];
        if (mode == 7 && slot == 0) address = 0;
        if (mode == 8 && slot == 1) address += 1;
        if (mode == 9 && slot == 2) address = UINT64_MAX - 3;
        if (mode == 10 && slot == 3) size -= 1;
        if (mode == 11 && slot == 2) size += stride[slot];
        track(command, OP_BIND_VBUF);
        boot101_wait_buffer(command, mode == 12 ? 0 : slot, address, size,
                            origin + caller[slot] + (mode == 13 ? 4 : 0));
    }
    if (mode == 14) track(&current, OP_BIND_VBUF);
    if (mode == 15) track(&current, OP_BIND_VATTR);
    if (mode == 16) start();
    if (mode == 17) boot101_map_bind(&current, &boot101_pool[1].view, 31, origin+0x58d60);
    if (mode == 18) boot101_used = 0;
    draw();
    draw();
    boot101_used = 2;
    assert(current.writes == (mode != 17 && mode != 18));
    if ((mode != 0 && mode != 4) || verts < 4 || verts > INT32_MAX) {
        assert(records == 0);
        return;
    }
    assert(records == 2 && attrs_out.n == 4 && streams_out.n == 4);
    assert(!attrs_out.first && !streams_out.first);
    const unsigned expected_fmt[] = {34,34,22,46}, expected_stream[] = {0,3,2,1};
    for (unsigned loc = 0; loc < 4; ++loc) {
        va_st attr;
        memcpy(&attr, &attrs_out.st[loc], 4);
        assert(attr.fmt == expected_fmt[loc] && attr.stream == expected_stream[loc] && !attr.offset);
        assert(streams_out.st[loc].stride == stride[loc] && !streams_out.st[loc].divisor);
    }
}
int main(void) {
    boot101_pool[1] = (boot101_generation){{1,2,99},
        {{0xe4,0x04,0xf2,0xc9,0x6f,0x5a,0x4d,0xb6},{0x44,0x76,0x0c,0x2d,0x97,0xb3,0xb7,0x72}}};
    boot101_used = 2;
    for (int mode = 0; mode <= 18; ++mode) submit(mode, 4);
    submit(0, 0);
    submit(0, 3);
    submit(0, UINT32_MAX);
    submit(0, 36);
    return 0;
}
"""


if __name__ == "__main__":
    baseline.nvn = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
