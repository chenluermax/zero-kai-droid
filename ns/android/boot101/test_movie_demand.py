"""Verify the locked movie derivative and run its extracted C paths under Clang."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import movie_demand


def section(source, start, stop):
    return source[source.index(start):source.index(stop, source.index(start) + len(start))]


def function(source, start):
    return section(source, start, "\n}\n") + "\n}\n"


HEADER = r"""
#define _GNU_SOURCE
#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define QMAX 16
#define MD_NIN 4
#define MD_NOUT 64
#define MDJ_CLOSE 1
#define MDJ_QUIT 2
#define die(...) abort()
#define LOG(...) ((void)0)
#define MD_TRACE(...) ((void)0)
typedef void AMediaCodec;
typedef void *AudioConverterRef;
typedef uint32_t UInt32;
typedef int AudioStreamPacketDescription;
typedef int vpx_codec_ctx_t;
typedef void stb_vorbis;
typedef struct mavc mavc;
"""

AVC_STUBS = r"""
static int drain(mavc *a, int64_t timeout) { (void)a; (void)timeout; return 0; }
static void finish(mavc *a) { a->eos_sent = 1; }
"""

HOST_STUBS = r"""
static void mavc_drop(mavc *a) { (void)a; }
static void md_defer_drop(mdec_t *d) { (void)d; }
static void md_pump(mdec_t *d) { (void)d; }
static void md_job(mdec_t *d, int job) { (void)d; assert(job == MDJ_CLOSE || job == MDJ_QUIT); }
static void AudioConverterDispose(AudioConverterRef a) { (void)a; }
static uint64_t now_ns(void) { static _Atomic uint64_t t; return atomic_fetch_add(&t, 100); }
static void md_format(mdec_t *d, void *md) { (void)d; (void)md; }
static void cross(pthread_barrier_t *barrier) {
    int n = pthread_barrier_wait(barrier);
    assert(!n || n == PTHREAD_BARRIER_SERIAL_THREAD);
}
static pthread_barrier_t writing, finish_write;
static int block, write_count;
static uint8_t byte_written;
static int nvn_host_write_texture(void *tex, const void *src, int w, int h, size_t row, int *tw, int *th) {
    assert(tex && w == 1920 && h == 1080 && row == 7680 && !tw && !th);
    if (block) { cross(&writing); cross(&finish_write); }
    byte_written = *(const uint8_t *)src;
    write_count++;
    return 0x25;
}
"""

DRIVER = r"""
static void *finish_worker(void *arg) { (void)arg; return NULL; }
static int md_get_out(mdec_t *d, int i, void *buf) { return md_write_owned(d, i, buf, 1920, 1080); }

static void pixels(uint8_t *p, int w, int h, unsigned level) {
    size_t y = (size_t)w * h;
    memset(p, level, y);
    memset(p + y, 128, (size_t)((w + 1) & ~1) * ((h + 1) / 2));
}

static uint8_t *queue_one(mavc *a, int pw, int ph, int standard, int full, int pts) {
    size_t len = (size_t)pw * ph + (size_t)((pw + 1) & ~1) * ((ph + 1) / 2);
    uint8_t *p = malloc(len);
    assert(p && a->nq < QMAX);
    pixels(p, pw, ph, 16);
    for (size_t i = 0; i < len; i++) p[i] = (uint8_t)(i * 29 + (i >> 5));
    a->q[a->nq++] = (__typeof__(a->q[0])){p, pw, ph, standard, full, pts};
    return p;
}

static void matrix(void) {
    const size_t bytes = 1920u * 1080u * 4u;
    uint8_t *expected = malloc(bytes), *actual = malloc(bytes);
    assert(expected && actual);
    const int standards[] = {1, 2, 4, 6};
    const int shapes[][2] = {{1920, 1080}, {1919, 1079}, {1933, 1081}};
    for (int shape = 0; shape < 3; shape++) {
        int pw = shapes[shape][0], ph = shapes[shape][1];
        for (int i = 0; i < 4; i++) for (int full = 0; full < 2; full++) {
            mavc a = {.rgba = 1};
            uint8_t *original = queue_one(&a, pw, ph, standards[i], full, 101);
            queue_one(&a, pw, ph, standards[i], full, 202);
            prior_rgba(original, original + (size_t)pw * ph, pw, ph, expected, 1920, 1080, standards[i], full);
            int64_t pts = 0;
            uint8_t *owned = NULL;
            int nv12 = -1;
            assert(mavc_take_rgba_owned(&a, 1, &pts, &owned, &nv12));
            assert(pts == 101 && a.eos_sent && a.nq == 1);
            if (!shape && !i && !full) {
                assert(nv12 == 1 && owned == original);
                mavc_convert_1080p(owned, actual);
                assert(!memcmp(expected, actual, bytes));
            } else {
                assert(nv12 == 0 && !memcmp(expected, owned, bytes));
            }
            free(owned);
            assert(mavc_take(&a, 0, actual, 1920, 1080, &pts));
            assert(pts == 202 && !memcmp(expected, actual, bytes));
            assert(!mavc_take(&a, 0, actual, 1920, 1080, &pts));
        }
    }
    free(expected);
    free(actual);
    puts("24 matrix/range/shape comparisons, queue order and EOS");
}

static md_owned_picture *new_picture(int y) {
    md_owned_picture *pic = malloc(sizeof *pic);
    assert(pic);
    atomic_init(&pic->refs, 1);
    pic->pixels = malloc(1920u * 1080u * 3u / 2u);
    assert(pic->pixels);
    pixels(pic->pixels, 1920, 1080, y);
    pic->nv12 = 1;
    return pic;
}

static void attach(mdec_t *d, int slot, int y, int acquired) {
    d->job_picture = new_picture(y);
    atomic_fetch_add(&d->deferred, 1);
    pthread_mutex_lock(&d->mu);
    assert(!d->out[slot].used);
    md_picture_publish(d, slot);
    d->out[slot].used = d->out[slot].pic = 1;
    d->out[slot].acquired = acquired;
    pthread_mutex_unlock(&d->mu);
}

static void *one_get(void *self) {
    assert(md_get(self, 0, self, NULL) == 1);
    return NULL;
}

static void *one_free(void *self) {
    md_free(self);
    return NULL;
}

static void lifecycle(void) {
    mdec_t *d = calloc(1, sizeof *d);
    assert(d);
    assert(!pthread_mutex_init(&d->mu, NULL) && !pthread_mutex_init(&d->dmu, NULL));
    assert(!pthread_mutex_init(&d->wmu, NULL) && !pthread_mutex_init(&d->demand_mu, NULL));
    assert(!pthread_cond_init(&d->wcv, NULL));
    assert(!pthread_create(&d->wk, NULL, finish_worker, NULL));
    atomic_init(&d->rgba_spare, NULL);
    d->demand = 1;
    d->nout = 16;
    d->w = 1920;
    d->h = 1080;
    void *self[2] = {NULL, d};

    attach(d, 0, 16, 1);
    assert(!h_movie_RelOut(self, 0));
    assert(atomic_load(&d->unread) == 1 && atomic_load(&d->converted) == 0);
    attach(d, 0, 235, 1);
    md_reset(d, 0);
    assert(!d->out[0].used && d->out[0].pic);
    assert(md_get(self, 0, self, NULL) == 1 && byte_written == 255);
    assert(md_get(self, 0, self, NULL) == 1 && byte_written == 255);
    assert(atomic_load(&d->converted) == 1 && write_count == 2);
    uint8_t *recycled = d->out[0].owned->pixels;
    assert(!atomic_load(&d->rgba_spare));
    attach(d, 0, 16, 0);
    assert(atomic_load(&d->rgba_spare) == recycled);
    assert(h_movie_RelOut(self, 0) == 0x100b && d->out[0].owned);
    md_reset(d, 1);
    assert(!d->out[0].owned && atomic_load(&d->unread) == 2);
    assert(md_get(self, 0, self, NULL) == 0 && write_count == 2);

    attach(d, 0, 16, 1);
    block = 1;
    pthread_t getter;
    assert(!pthread_barrier_init(&writing, NULL, 2));
    assert(!pthread_barrier_init(&finish_write, NULL, 2));
    assert(!pthread_create(&getter, NULL, one_get, self));
    cross(&writing);
    assert(d->out[0].owned->pixels == recycled);
    assert(!h_movie_RelOut(self, 0));
    assert(!atomic_load(&d->rgba_spare));
    attach(d, 0, 235, 1);
    cross(&finish_write);
    assert(!pthread_join(getter, NULL));
    assert(byte_written == 0);
    assert(atomic_load(&d->rgba_spare) == recycled);
    block = 0;
    assert(md_get(self, 0, self, NULL) == 1 && byte_written == 255);
    assert(d->out[0].owned->pixels == recycled);
    attach(d, 1, 16, 1);
    assert(md_get(self, 1, self, NULL) == 1 && byte_written == 0);
    assert(d->out[1].owned->pixels != recycled && *recycled == 255);
    assert(md_get(self, 0, self, NULL) == 1 && byte_written == 255);
    uint8_t *second = d->out[1].owned->pixels;
    assert(!h_movie_RelOut(self, 1));
    assert(atomic_load(&d->rgba_spare) == second);

    block = 1;
    pthread_t closer;
    assert(!pthread_create(&getter, NULL, one_get, self));
    cross(&writing);
    md_reset(d, 1);
    assert(!pthread_create(&closer, NULL, one_free, self));
    for (;;) {
        pthread_mutex_lock(&md_entry_mu);
        int closing = !self[1];
        pthread_mutex_unlock(&md_entry_mu);
        if (closing) break;
        sched_yield();
    }
    assert(md_get(self, 0, self, NULL) == 0x1000);
    cross(&finish_write);
    assert(!pthread_join(getter, NULL));
    assert(!pthread_join(closer, NULL));
    assert(byte_written == 255 && write_count == 7);
    pthread_barrier_destroy(&writing);
    pthread_barrier_destroy(&finish_write);
    puts("unread release, retained Flush, repeat Get, bounded reuse, simultaneous slots and concurrent destruction");
}

int main(void) {
    matrix();
    lifecycle();
}
"""


class MovieDemandTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = {
            "hle_movie.c": (source_root / "host/hle_movie.c").read_bytes(),
            "movie_avc.c": (source_root / "android/movie_avc.c").read_bytes(),
        }
        cls.after = movie_demand.apply(cls.original)

    def test_exact_two_outputs_and_no_input_mutation(self):
        tree = self.original | {"hle_movie_avc.h": b"unrelated"}
        before = tree.copy()
        self.assertEqual(movie_demand.apply(tree), self.after)
        self.assertEqual(tree, before)
        for name, source in self.after.items():
            self.assertEqual(sha256(source).hexdigest(), movie_demand.POSTIMAGES[name])
            self.assertNotEqual(source, self.original[name])

    def test_rejects_invalid_preimages_and_reapplication(self):
        for tree in (None, {}, self.after,
                     self.original | {"hle_movie.c": bytearray(self.original["hle_movie.c"])},
                     self.original | {"movie_avc.c": self.original["movie_avc.c"] + b"\n"}):
            with self.subTest(tree_type=type(tree)), self.assertRaisesRegex(ValueError, "preimage"):
                movie_demand.apply(tree)

    def test_rejects_wrong_after_or_duplicate_anchor_even_with_valid_input_lock(self):
        locks = movie_demand.POSTIMAGES | {"hle_movie.c": "0" * 64}
        with patch.object(movie_demand, "POSTIMAGES", locks), self.assertRaisesRegex(ValueError, "postimage"):
            movie_demand.apply(self.original)
        name = "movie_avc.c"
        anchor = movie_demand.EDITS[name][0][0].encode()
        bad = self.original | {name: self.original[name] + anchor}
        locks = movie_demand.PREIMAGES | {name: sha256(bad[name]).hexdigest()}
        with patch.object(movie_demand, "PREIMAGES", locks), self.assertRaisesRegex(ValueError, "anchor"):
            movie_demand.apply(bad)

    def test_c_lifecycle_and_matrix(self):
        host, avc = (self.after[name].decode() for name in ("hle_movie.c", "movie_avc.c"))
        prior = function(self.original["movie_avc.c"].decode(), "static void nv12_rgba(")
        prior = prior.replace("nv12_rgba(", "prior_rgba(", 1)
        release = function(host, "h_movie_RelOut, void **self, int i) {").split(") ", 1)[1]
        harness = (
            HEADER + section(avc, "struct mavc {", "typedef struct { uint8_t data")
            + AVC_STUBS + prior + avc[avc.index("static void nv12_rgba("):]
            + section(host, "typedef struct {\n    _Atomic unsigned refs;", "\nstatic struct {")
            + HOST_STUBS + section(host, "static mdec_t *md_of(", "// An EventType")
            + function(host, "static void md_reset(") + function(host, "static void md_free(")
            + function(host, "static int md_write_owned(")
            + "static int md_get_out(mdec_t *, int, void *);\n"
            + function(host, "static int md_get(")
            + "static int h_movie_RelOut(void **self, int i) " + release
            + DRIVER
        ).replace("#if defined(__ANDROID__) && defined(__aarch64__)", "#if 1")
        with TemporaryDirectory() as directory:
            obj = Path(directory) / "life.o"
            exe = Path(directory) / "life"
            subprocess.run(["clang", "-O1", "-g", "-fsanitize=address,undefined", "-pthread",
                            "-x", "c", "-", "-c", "-o", obj], input=harness.encode(), check=True)
            subprocess.run(["gcc", "-fsanitize=address,undefined", "-no-pie", "-pthread", obj, "-o", exe], check=True)
            subprocess.run([exe], check=True, timeout=30)


if __name__ == "__main__":
    source_root = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
