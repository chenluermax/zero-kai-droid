"""Offline checks against run-wait02. Clang only parses and constant-evaluates."""

from hashlib import sha256
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import load_history as history
from test_load_texture import PINS, check, declarations, locked, span


PRE = "83da8c2bd08c361aecd36ffd1ec262c7101f4f327c37a19fe7146f9267f82797"
POST = "4d496c31711d9cf941b2e123f74c8827efa29a38bba9e7ab63e3e00a07eda849"


class LoadHistory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (cls.directory / history.NAME).read_bytes()
        cls.final = history.apply({history.NAME: cls.raw})[history.NAME]
        cls.source = cls.final.decode()
        data = {Path(path).name: locked(cls.directory / path, digest) for path, digest in PINS.items()
                if Path(path).name in ("nvn.h", "nvn_obj.h", "nvn_tex.h", "gfx_vk.h")}
        cls.types = declarations(data) + "\nenum {\n" + "\n".join(data["nvn.h"].splitlines()[620:626]) + """
    VK_IMAGE_LAYOUT_UNDEFINED=0, VK_IMAGE_VIEW_TYPE_2D=1, VQ_ZC_FLUSH=2
};
"""
        cls.state = span(cls.source, "enum { LS_BYTES", "static _Thread_local boot101_sample_state")
        cls.ledger = span(cls.source, "enum { BOOT101_HISTORY_CAP", "static int cpu_content_tex(")

    def test_scope(self):
        self.assertEqual(sha256(self.raw).hexdigest(), PRE)
        self.assertEqual(sha256(self.final).hexdigest(), POST)
        tree = {history.NAME: self.raw, "other": b"untouched"}
        self.assertEqual(history.apply(tree), {history.NAME: self.final})
        self.assertEqual(tree, {history.NAME: self.raw, "other": b"untouched"})
        for bad in (None, {}, {history.NAME: bytearray(self.raw)}, {history.NAME: self.final},
                    {history.NAME: self.raw + b"\n"}):
            with self.assertRaises(ValueError):
                history.apply(bad)
        restored = self.final
        for before, after in reversed(history.EDITS):
            self.assertEqual(restored.count(after), 1)
            restored = restored.replace(after, before, 1)
        self.assertEqual(restored, self.raw)

    def test_lock_and_ownership(self):
        body = span(self.source, "static vkimg_t *vk_tex_(const tex_t *t) {", "return im;\n}")
        markers = ("pthread_mutex_lock(&g_img_mu)", "texture_storage_lookup(", "if (!im) {",
                   "if (keyed) unused = boot101_claim(", "load_claim = boot101_remember(",
                   "evict_overlaps(", "im = img_new(", "pthread_mutex_unlock(&g_img_mu)",
                   "int first = !__atomic_exchange_n", "cpu_content_tex(t, f, unused && !im->gpu_w, im)",
                   "s->claim = load_claim", "s->fresh = boot101_history_candidate(t) ? first && !s->existing",
                   "boot101_load_observe(t, im, f, first, boot101_load_existing, unused,")
        self.assertEqual(sorted(body.index(marker) for marker in markers), [body.index(marker) for marker in markers])
        self.assertEqual(self.source.count("boot101_remember("), 2)
        self.assertEqual(self.source.count("boot101_history_count = "), 2)
        self.assertNotIn("boot101_intervals", self.source.split("static uint64_t boot101_seen")[1])
        for start, end in (("static uint64_t boot101_seen", "static int cpu_content_tex"),
                           ("static const char *boot101_load_mapping", "static unsigned boot101_load_quota"),
                           ("static size_t pkg_upload_(vkimg_t *im, const tex_t *t, const vkfmt_t *f, "
                            "int track_writes, const uint64_t *since) {", "// A stand-in's image"),
                           ("static int cpu_content_tex(const tex_t *t, const vkfmt_t *f, int unused, const vkimg_t *im) {",
                            "static VkComponentSwizzle swz_comp")):
            self.assertEqual(span(self.raw.decode(), start, end), span(self.source, start, end))
        self.assertEqual(self.source.count("boot101_sample_check(t, im, f, 1)"), 4)
        self.assertIn('if (!boot101_history_current(s->claim)) return "history";', self.source)
        self.assertIn('t->stencil || !boot101_load_identity(t)) return "description";', self.source)

    def test_c_fragments(self):
        guard = span(self.source, "static const char *boot101_sample_check(const tex_t *t,", "// The original first lookup")
        record = span(self.source, "        if (keyed) unused = boot101_claim", "        if (keyed) evict_overlaps")
        snapshot = span(self.source, "        s->existing = boot101_load_existing", "        s->empty = content")
        check(self.types + self.state + """
#include <pthread.h>
static pthread_mutex_t g_img_mu = PTHREAD_MUTEX_INITIALIZER;
uint64_t boot101_sampling, g_tex_gen, g_samp_gen;
int boot101_sample_current;
boot101_sample_state boot101_sample;
uint32_t vk_pool_gen(void), nvn_tex_level_gobs(const nvn_texdesc *,unsigned);
int vk_sub_open(void), packaged_tex(const tex_t *), vk_quirk(int);
int boot101_load_target(const tex_t *,const vkimg_t *,const vkfmt_t *);
const char *boot101_load_mapping(const tex_t *,const vkimg_t *,const char **);
int nvn_deswizzle_geom(const nvn_texdesc *,unsigned,unsigned,uint32_t *,uint32_t *,uint32_t *,
                      uint64_t *,unsigned *,unsigned *,uint32_t *);
const vkpool_t *boot101_load_pool(uint64_t,uint64_t);
int mtl_addr(uint64_t,uint64_t,void **,uint64_t *);
const void *nvn_dirty_span(const void *,size_t);
int nvn_dirty_since_span(const void *,const void *,size_t,uint64_t);
""" + self.ledger + guard + """
_Static_assert(sizeof boot101_intervals <= 524288, "fixed storage");
_Static_assert(sizeof(boot101_sample_state) <= 128, "bounded TLS");
void site(const tex_t *t, int keyed, int first, int boot101_load_existing, boot101_sample_state *s) {
    unsigned load_claim = 0;
    int unused = 0;
""" + record + snapshot + "}\n")

    def test_thumbnail_geometry(self):
        nvn = locked(self.directory / "../gfx/nvn/nvn_tex.c",
                     "28b741604af272cbcf254a2a7003b313fa2686ebe5c40d02b524bfebd707b430")
        deswizzle = locked(self.directory / "../gfx/tex/nvn_deswizzle.c",
                           "88389bdf8f7b93db6f21fc4d092e6a7df1331b830246293459abff04b8e7c2f1")
        functions = (span(nvn, "typedef struct { uint8_t bpb", "int nvn_tex_sparse_tiles(")
                     + span(nvn, "void nvn_tex_level_tiles(", "int nvn_tbuf_rows(")
                     + span(deswizzle, "int nvn_deswizzle_geom(", "static int move("))
        functions = functions.replace("static const ", "const ").replace("b8 ? 8 : 16", "uint8_t(b8 ? 8 : 16)")
        functions = re.sub(r"^(?:static )?(fmt_t|void|int|uint32_t|uint64_t|unsigned) (\w+\()",
                           r"constexpr \1 \2", functions, flags=re.MULTILINE)
        check(self.types + self.state + functions + """
constexpr bool geometry(int samples) {
    nvn_texdesc desc{1,41,4,1,228,128,1,1,0,0};
    desc.samples=samples;
    nvn_texlayout layout{};
    nvn_tex_layout(&desc,&layout);
    uint32_t pitch,rows,slices,bpb;
    uint64_t base;
    unsigned tile,depth;
    return layout.size==LS_BYTES && layout.layer_size==LS_BYTES && layout.layers==1 && layout.align==512 &&
           !nvn_deswizzle_geom(&desc,0,0,&pitch,&rows,&slices,&base,&tile,&depth,&bpb) &&
           base==0 && pitch==LS_PITCH && rows==128 && slices==1 && bpb==8 && tile==4 && depth==0 &&
           nvn_tex_level_gobs(&desc,0)==29;
}
static_assert(geometry(0) && geometry(1));
""", True)

    def test_intervals(self):
        ledger = self.ledger.replace("static unsigned boot101_remember", "constexpr unsigned boot101_remember")
        ledger = ledger.replace("static int boot101_", "constexpr int boot101_").replace("static ", "")
        ledger = ledger.replace("BOOT101_HISTORY_CAP = 32768", "BOOT101_HISTORY_CAP = 4")
        snapshot = span(self.source, "        s->existing = boot101_load_existing", "        s->empty = content")
        check(self.types + self.state + """
struct Trial {
    uint64_t boot101_sampling=9;
    bool locked=false, g_img_mu=false;
    constexpr int pthread_mutex_lock(bool *) { if (locked) return 1; locked=true; return 0; }
    constexpr int pthread_mutex_unlock(bool *) { if (!locked) throw 1; locked=false; return 0; }
""" + ledger + """
    constexpr int fresh(const tex_t *t, int first, int boot101_load_existing, int unused, unsigned load_claim) {
        boot101_sample_state state{};
        auto *s=&state;
""" + snapshot + """
        return state.fresh;
    }
};
constexpr uintptr_t base=0x100000200ULL;
constexpr bool collision(uintptr_t prior, uint64_t size, bool allow) {
    Trial state{};
    if (!state.boot101_claim(prior,size) || state.boot101_claim(base,LS_BYTES)) return false;
    if (state.boot101_remember(prior,size,0)) return false;
    unsigned claim=state.boot101_remember(base,LS_BYTES,1);
    if (bool(claim)!=allow || state.boot101_history_current(claim)!=allow || state.locked) return false;
    if (state.boot101_remember(base,LS_BYTES,1) || state.boot101_history_current(claim)) return false;
    return !state.boot101_remember(prior,size,1);
}
static_assert(collision(base-512,512,true));
static_assert(collision(base+LS_BYTES,512,true));
static_assert(collision(base-(1ULL<<32),512,true));
static_assert(collision(base-512,513,false));
static_assert(collision(base+LS_BYTES-1,512,false));
static_assert(collision(base+10,1,false));
static_assert(collision(base-1,LS_BYTES+2,false));
static_assert(collision(base,LS_BYTES,false));
static_assert([]{
    Trial state{};
    state.boot101_remember(0xfffffe00ULL,1024,0);
    return !state.boot101_remember(0x100000100ULL,512,1) &&
           !state.boot101_remember(0x100000200ULL,256,1) &&
           state.boot101_remember(0x100000300ULL,512,1)==4;
}());
static_assert([]{
    Trial state{};
    state.boot101_remember(base,10,0);
    state.boot101_remember(base+9,12,0);
    if (state.boot101_remember(base+20,1,1)) return false;
    unsigned claim=state.boot101_remember(base+21,1,1);
    if (claim!=4 || !state.boot101_history_current(claim)) return false;
    return !state.boot101_remember(base+22,1,1) && !state.boot101_remember(base+23,1,1) &&
           !state.boot101_history_current(claim) && state.boot101_intervals[0].begin==base;
}());
constexpr bool invalid(uintptr_t start, uint64_t bytes) {
    Trial state{};
    unsigned claim=state.boot101_remember(base,8,1);
    return !state.boot101_remember(start,bytes,0) && !state.boot101_history_current(claim) &&
           !state.boot101_remember(base+8,8,1) && state.boot101_claim(base+8,8);
}
static_assert(invalid(0,1) && invalid(base,0) && invalid(UINTPTR_MAX-3,4) && invalid(1,UINT64_MAX));
static_assert([]{
    Trial state{};
    unsigned claim=state.boot101_remember(UINTPTR_MAX-8,8,1);
    if (!state.boot101_history_current(claim)) return false;
    state.locked=true;
    return !state.boot101_history_current(claim);
}());
static_assert([]{
    Trial state{};
    pool_t pool{};
    tex_t texture{};
    texture.pool=&pool;
    texture.serial=9;
    texture.d.format=NVN_FORMAT_RGBA16F;
    texture.d.width=228; texture.d.height=128;
    texture.d.flags=NVN_TEXTURE_FLAGS_IMAGE; texture.L.size=LS_BYTES;
    if (!state.boot101_history_candidate(&texture) || !state.boot101_load_identity(&texture)) return false;
    if (!state.fresh(&texture,1,0,0,1) || state.fresh(&texture,1,1,0,1) ||
        state.fresh(&texture,0,0,0,1) || state.fresh(&texture,1,0,1,0)) return false;
    texture.set_swz=1;
    for (unsigned packed=0;packed<4096;++packed) {
        texture.swz=packed;
        if (state.boot101_load_identity(&texture)!=(packed==0xb1a)) return false;
    }
    texture.swz=0x1b1a;
    if (state.boot101_load_identity(&texture)) return false;
    state.boot101_sampling=0;
    if (state.boot101_history_candidate(&texture)) return false;
    state.boot101_sampling=9;
    texture.d.width=229;
    if (state.boot101_history_candidate(&texture)) return false;
    texture.d.width=228; texture.d.height=127;
    if (state.boot101_history_candidate(&texture)) return false;
    texture.d.height=128; texture.d.format=42;
    if (state.boot101_history_candidate(&texture) || state.fresh(&texture,1,0,0,1) ||
        !state.fresh(&texture,1,0,1,0)) return false;
    texture.d.format=NVN_FORMAT_RGBA16F; texture.d.flags=0;
    if (state.boot101_history_candidate(&texture)) return false;
    texture.d.flags=NVN_TEXTURE_FLAGS_IMAGE; texture.L.size--;
    return !state.boot101_history_candidate(&texture);
}());
""", True)


if __name__ == "__main__":
    LoadHistory.directory = Path(sys.argv.pop(1)).resolve()
    unittest.main(verbosity=2)
