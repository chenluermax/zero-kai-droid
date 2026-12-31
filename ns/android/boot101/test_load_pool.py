"""Check the read-only lookup against the Map vkpool_t declaration."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import load_pool


HEADER = b"""
#include <assert.h>
#include <pthread.h>
#include <stdint.h>
#include <string.h>
typedef uint64_t VkBuffer, VkDeviceMemory;
"""
POOLS = b"""
static vkpool_t g_pool[3];
static int g_npool;
static pthread_rwlock_t g_pool_mu = PTHREAD_RWLOCK_INITIALIZER;
"""
CASES = b"""
static const vkpool_t *lookup(uint64_t address, uint64_t length) {
    vkpool_t before[3];
    memcpy(before, g_pool, sizeof before);
    const vkpool_t *result = boot101_load_pool(address, length);
    assert(!memcmp(before, g_pool, sizeof before));
    assert(!pthread_rwlock_trywrlock(&g_pool_mu));
    assert(!pthread_rwlock_unlock(&g_pool_mu));
    return result;
}

int main(void) {
    vkpool_t first = {.lo = 4096, .hi = 8192, .base = 2048, .end = 12288, .buf = 17,
                      .boff = 256, .serial = 9, .zero_copy = 1, .flags = 34, .used = 1};
    assert(!lookup(4096, 4096));
    g_pool[0] = first;
    g_npool = 1;
    const vkpool_t *hit = lookup(4096, 4096);
    assert(hit && hit != &g_pool[0] && hit->lo == 4096 && hit->hi == 8192);
    assert(hit->base == 2048 && hit->end == 12288 && hit->boff == 256 && hit->buf == 17);
    assert(hit->serial == 9 && hit->zero_copy && hit->flags == 34);
    g_pool[0].serial++;
    assert(hit->serial == 9);
    assert(lookup(8191, 1)->serial == 10);
    assert(!lookup(0, 1) && !lookup(4096, 0) && !lookup(UINT64_MAX, 1));
    assert(!lookup(4095, 2) && !lookup(8191, 2) && !lookup(8192, 1));
    g_npool = 2;
    g_pool[1] = (vkpool_t){.lo = 8192, .hi = 12288, .base = 2048, .end = 12288, .buf = 18, .serial = 11};
    assert(lookup(4096,4096)->buf == 17 && lookup(8192,1)->buf == 18);
    assert(!lookup(4096,4097));
    g_pool[1] = first;
    assert(!lookup(4096,4096));
    g_pool[1].lo = 5000;
    g_pool[1].hi = 5100;
    assert(!lookup(4096,4096) && !lookup(5000,1));
    assert(lookup(4096,904) && lookup(5100,1));
    g_pool[0] = g_pool[1];
    g_pool[1] = first;
    assert(!lookup(4096,4096) && !lookup(5000,1));
    g_npool = 1;
    g_pool[0] = first;
    for (int state = 1; state <= 2; ++state) {
        g_pool[0].lazy = state;
        assert(!lookup(4096,1));
    }
    g_pool[0] = first; g_pool[0].serial = 0; assert(!lookup(4096,1));
    g_pool[0] = first; g_pool[0].buf = 0; assert(!lookup(4096,1));
    g_pool[0] = first; g_pool[0].boff = UINT64_MAX; assert(!lookup(4096,1));
    g_pool[0] = first; g_pool[0].base = 4097; assert(!lookup(4096,1));
    g_pool[0] = first; g_pool[0].end = 8191; assert(!lookup(4096,1));
    g_pool[0] = first;
    g_pool[0].has_inner = 1;
    g_pool[0].shadow = (uint8_t *)g_pool;
    g_pool[0].baseline = (uint8_t *)&first;
    g_pool[0].left = 16;
    g_pool[0].noncoherent = 1;
    hit = lookup(4096,1);
    assert(hit && hit->has_inner && hit->shadow && hit->noncoherent && hit->baseline && hit->left == 16);
    return 0;
}
"""


class LoadPool(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = (directory / load_pool.NAME).read_bytes()
        cls.result = load_pool.apply({load_pool.NAME: cls.original})[load_pool.NAME]

    def test_scope(self):
        self.assertEqual(self.result.count(load_pool.LOOKUP), 1)
        self.assertEqual(self.result.replace(load_pool.LOOKUP, b""), self.original)
        self.assertEqual(sha256(self.result).hexdigest(), load_pool.POSTIMAGE)
        for forbidden in (b"pool_back(", b"pool_find(", b"vk_pool_of(", b"VKLOG(", b"LOG("):
            self.assertNotIn(forbidden, load_pool.LOOKUP)

    def test_reject(self):
        for tree in (None, {}, {load_pool.NAME: self.result}, {load_pool.NAME: bytearray(self.original)}):
            with self.assertRaises(ValueError):
                load_pool.apply(tree)
        for payload in (b"", load_pool.ANCHOR * 2):
            with patch.object(load_pool, "PREIMAGE", sha256(payload).hexdigest()):
                with self.assertRaisesRegex(ValueError, "ambiguous"):
                    load_pool.apply({load_pool.NAME: payload})
        with patch.object(load_pool, "POSTIMAGE", ""):
            with self.assertRaisesRegex(ValueError, "postimage"):
                load_pool.apply({load_pool.NAME: self.original})

    def test_real_pool_fields(self):
        header = (directory / "gfx_vk.h").read_bytes()
        decl, = (line.split(b"} vkpool_t;")[0] + b"} vkpool_t;\n"
                 for line in header.splitlines() if b"} vkpool_t;" in line)
        with TemporaryDirectory() as folder:
            binary = Path(folder) / "bounds"
            subprocess.run(["clang", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-pthread", "-O2",
                            "-fsanitize=undefined", "-fsanitize-trap=undefined", "-x", "c", "-", "-o", binary],
                           input=HEADER + decl + POOLS + load_pool.LOOKUP + CASES, check=True, timeout=15)
            subprocess.run([binary], check=True, timeout=5)

if __name__ == "__main__":
    directory = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
