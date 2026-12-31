"""In-memory OnePad delta and Clang frontend checks. Pass the locked android directory."""

from hashlib import sha256
from pathlib import Path
import re
import resource
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import texture_values as layer


EXPECTED = {
    layer.DESCRIPTORS: "6285f8522289e14d881dce33bcab195fcc1ace7e30e8a8d716f64773dd4d5256",
    layer.TEXTURES: "09bd598418fc9089a5f5e63546609a1236acb22c6cc90db7b64338a590e2f486",
}


def check(code, cpp=False):
    flags = ["-x", "c++", "-std=gnu++20"] if cpp else ["-x", "c", "-std=gnu11"]
    result = subprocess.run(["/usr/bin/clang", *flags, "-Wformat", "-Werror", "-fsyntax-only", "-"],
                            input=code, text=True, capture_output=True, timeout=12)
    if result.returncode:
        raise AssertionError(result.stderr[:1800])


def between(source, start, end):
    index = source.index(start)
    return source[index:source.index(end, index)]


DEFS = """
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
typedef uint64_t VkImageView, VkDescriptorSet, VkDescriptorSetLayout;
typedef struct { uint64_t key; VkDescriptorSetLayout dsl; int stage, set; } vkshader_t;
typedef struct { unsigned w,h,d,layers,levels,fmt,packaged,gpu_w,pkg_sparse,samples; uint64_t wseq,pool; int nvn_format,novl; } vkimg_t;
#define MAGIC(a,b,c,d) 1
typedef struct { unsigned magic, flags; } pool_t;
typedef struct { struct { unsigned flags,format,width,height,target,stride; } d; uint64_t serial; int has_pkg_data,has_layout;
                 struct { uint64_t size; unsigned tileH,tileD; } L; const pool_t *pool; uintptr_t mem; } tex_t;
typedef struct { unsigned compressed,dec,depth,stencil; } vkfmt_t;
typedef struct { vkshader_t *s; uint64_t epoch,bind,tex,samp,set; uint32_t pool; } set_memo_t;
enum { TVC=4096, NVN_TEXTURE_TARGET_2D=1, NVN_TEXTURE_FLAGS_SPARSE=32, NVN_FORMAT_RGBA8=37, NVN_FORMAT_RGBA8_SRGB=56,
       NVN_FORMAT_BGRA8=154 };
"""


class CompileTime(unittest.TestCase):
    def test_staging_guard(self):
        check(DEFS + """
struct Stage {
    struct { const char *status; } observation{};
    vkimg_t image{};
    tex_t texture{};
    bool boot101_seed=true,boot101_span=true,nonempty=true;
    unsigned w=64, pitch=256, slab=16384, boot101_pool_gen=1, boot101_stamp=1;
    int refused=0;
    constexpr bool mem_any(const uint8_t *,size_t) { return nonempty; }
    constexpr bool vk_ubd_overlaps(uintptr_t,size_t) { return refused==1; }
    constexpr bool vk_gpu_pending(uintptr_t,size_t) { return refused==2; }
    constexpr uint32_t vk_pool_gen() { return refused==3 ? 2 : 1; }
    constexpr bool nvn_dirty_since_span(bool,uintptr_t,size_t,unsigned) { return refused==4; }
    constexpr void free(void *) {}
    constexpr int copy_allowed() {
        uint8_t byte=0;
        auto dst=&byte; auto t=&texture; auto im=&image; auto boot101_cpu=&observation;
        void *copy=nullptr;
        texture.L.size=16384;
""" + layer.BEFORE_COPY + """
        return 1;
    }
};
static_assert(Stage{}.copy_allowed());
static_assert([]{ Stage a; a.boot101_seed=false; a.nonempty=false; return a.copy_allowed(); }());
""" + "".join("static_assert([]{Stage a; a." + case + "; return !a.copy_allowed();}());\n" for case in (
            "nonempty=false", "pitch--", "slab--", "boot101_span=false", "image.gpu_w=1", "image.wseq=1",
            "image.novl=1", "image.pkg_sparse=1", "refused=1", "refused=2", "refused=3", "refused=4",
        )), cpp=True)

    def test_view_hit(self):
        check(DEFS + layer.TYPES.split("static _Thread_local")[0] + """
#define __atomic_load_n(addr, order) (*(addr))
struct Hit {
    uint64_t g_set_epoch=1,g_tex_gen=2;
    int tid=3,ck=0;
    struct { VkImageView imageView; } ii[1]={{4}};
    struct { uint64_t gen; } g_tvc[1]={{2}};
    boot101_image_info boot101_views[1]={{.epoch=1,.gen=2,.view=4,.tid=3,.width=512,.counts=64}};
    constexpr bool known() {
        boot101_resolution snapshot{};
        auto boot101_collect=&snapshot;
""" + layer.HIT + """
        return snapshot.hit && snapshot.image.width==512 && snapshot.image.counts==64;
    }
};
static_assert(Hit{}.known());
""" + "".join("static_assert([]{Hit h; h." + case + "; return !h.known();}());\n" for case in (
            "g_set_epoch++", "g_tex_gen++", "g_tvc[0].gen++", "tid++", "ii[0].imageView++",
            "boot101_views[0].view=h.ii[0].imageView=0",
        )), cpp=True)

    def test_grid_and_layout(self):
        grid = layer.UPLOAD[layer.UPLOAD.index("static unsigned boot101_rgba"):].replace("static unsigned", "constexpr unsigned")
        check(DEFS + grid + """
constexpr uint8_t pixels[16] = {0,0,0,0, 1,0,0,128, 0,0,0,255, 0,0,2,255};
static_assert(boot101_rgba(pixels, 16, 8, 2, 2, 1) == (4 | 2<<7 | 3<<14 | 2<<21 | 1<<28));
static_assert(boot101_rgba(pixels, 4, 4, 1, 1, 0) == 1);
static_assert(!boot101_rgba(pixels, 15, 8, 2, 2, 0));
static_assert(!boot101_rgba(pixels, 16, 7, 2, 2, 0));
static_assert(!boot101_rgba(pixels, 0, 0, 0, 1, 0));
static_assert(!boot101_rgba(pixels, 65540, 65540, 16385, 1, 0));
static_assert(!boot101_rgba(nullptr, 16, 8, 2, 2, 0));
constexpr unsigned grid16() {
    uint8_t buf[16*16*4] = {};
    for (int i=0; i<16*16; ++i) {
        buf[i*4] = (i%2 && (i/16)%2);
        buf[i*4+3] = i==255 ? 255 : 0;
    }
    return boot101_rgba(buf,sizeof(buf),64,16,16,0);
}
static_assert(grid16() == (64 | 64<<7 | 1<<14 | 1<<21));
struct Upload {
    struct { unsigned counts; } observation{};
    tex_t texture{{0,37,2,2,1}};
    vkimg_t image{.layers=1,.samples=1};
    vkfmt_t format{};
    unsigned lv=0, ly=0, since=0, bw=1,bh=1,bpb=4,w=2,h=2,z=1;
    constexpr unsigned sample() {
        auto im=&image; auto t=&texture; auto f=&format; auto boot101_cpu=&observation;
        auto dst=pixels; unsigned slab=16,pitch=8,track_writes=0;
""" + layer.SAMPLE + """
        return observation.counts;
    }
};
static_assert(Upload{}.sample() != 0);
static_assert([]{Upload a; a.texture.d.format=154; return a.sample()==(4 | 2<<7 | 3<<14 | 2<<21);}());
""" + "".join("static_assert([]{Upload a; a." + case + "; return !a.sample();}());\n" for case in (
            "image.gpu_w=1", "image.wseq=1", "image.pkg_sparse=1", "image.layers=2", "image.samples=2",
            "format.compressed=1", "format.dec=1", "format.depth=1", "format.stencil=1",
            "texture.d.flags=32", "texture.d.format=38", "texture.d.format=153", "texture.d.format=156",
            "texture.d.target=2", "lv=1", "ly=1",
            "since=1", "z=2", "bpb=8", "bw=4", "bh=4", "texture.d.width=3", "texture.d.height=3",
        )), cpp=True)

    def test_ticket_and_memo(self):
        bit = between(layer.REPORT, "static unsigned boot101_texture_bit", "static int boot101_texture_current")
        valid = between(layer.REPORT, "static int boot101_texture_current", "static void boot101_value_texture")
        check(DEFS + layer.TYPES.split("static _Thread_local")[0] + """
typedef struct { uint64_t epoch, set; const void *memo; const char *texture, *reason; boot101_resolution resolution; } boot101_binding;
#define __atomic_load_n(addr, order) (*(addr))
""" + bit.replace("static unsigned", "constexpr unsigned") + """
constexpr bool windows() {
    for (unsigned t=1800; t<=2100; t+=300) {
        unsigned seen=0;
        for (unsigned d=0; d<=25; ++d) {
            unsigned b=boot101_texture_bit(t,d);
            if (d==0 || d==25) { if (b) return false; continue; }
            if (!b || (seen & b)) return false;
            seen |= b;
            if (!(seen & boot101_texture_bit(t,d))) return false;
        }
        if (seen != 0xffffff) return false;
    }
    return !boot101_texture_bit(1799,1) && !boot101_texture_bit(1801,1) &&
           !boot101_texture_bit(2099,1) && !boot101_texture_bit(2101,1) && !boot101_texture_bit(2100,~0u);
}
static_assert(windows());
struct Trial {
    uint64_t g_set_epoch=1,g_tex_gen=2,g_samp_gen=3,g_bind_gen[2]={0,4};
    uint32_t pool=5;
    constexpr uint32_t vk_pool_gen() { return pool; }
    vkshader_t s{};
    struct { vkshader_t *sh[2]; } S{{nullptr,&s}};
    set_memo_t m{&s,1,4,2,3,6,5};
    const void *boot101_used[2]={nullptr,&m};
    set_memo_t *g_smemo[2]={nullptr,&m};
    int boot101_reused=1;
    boot101_binding f{1,6,&m,"real","na",{.tex=2,.samp=3,.pools=5,.observed=1}};
""" + valid.replace("static int", "constexpr int") + """
    constexpr bool ok() { return boot101_texture_current(&f); }
};
static_assert(Trial{}.ok());
static_assert([]{Trial a; a.f.memo=a.boot101_used[1]=nullptr; a.boot101_reused=0; return a.ok();}());
""" + "".join("static_assert([]{Trial a; a." + case + "; return !a.ok();}());\n" for case in (
            "g_set_epoch++", "g_tex_gen++", "g_samp_gen++", "pool++", "g_bind_gen[1]++",
            "f.resolution.observed=-1", "f.texture=nullptr", "f.reason=nullptr", "boot101_used[1]=nullptr",
            "g_smemo[1]=nullptr", "m.s=nullptr", "m.epoch++", "m.set++", "m.samp++", "m.tex++", "m.pool++",
            "f.memo=a.boot101_used[1]=nullptr",
        )), cpp=True)


class Delta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not hasattr(cls, "directory"):
            raise unittest.SkipTest("supply run-onepad01 Android directory")
        cls.tree = {name: (cls.directory / name).read_bytes() for name in EXPECTED}
        cls.result = layer.apply(cls.tree.copy())
        cls.desc = cls.result[layer.DESCRIPTORS].decode()
        cls.tex = cls.result[layer.TEXTURES].decode()

    def test_seed_and_baseline(self):
        pins = {
            "android/gfx_vk.h": "4593353263331176fe16e70f24daa91f18c729e69706a087f42180cf5c45ad57",
            "gfx/nvn/nvn_tex.c": "28b741604af272cbcf254a2a7003b313fa2686ebe5c40d02b524bfebd707b430",
            "gfx/nvn/nvn_tex.h": "e3dabbe86b98fa2aa0e4ae6f8d6ae93cc70793423e52e8140508569922bce2ff",
            "gfx/nvn/nvn_obj.h": "d4df3f175954265b95b5583abd2bfde86ca3dca200b16bf658d625501155e639",
            "gfx/nvn/include/nvn.h": "b01289f873f0885a0f644d199266d4071ae38dac752a42ae0b07585d42231735",
        }
        data = {}
        for path, digest in pins.items():
            raw = (self.directory.parent / path).read_bytes()
            self.assertEqual(sha256(raw).hexdigest(), digest)
            data[Path(path).name] = raw.decode()
        obj = data["nvn_obj.h"].splitlines()
        api = data["nvn.h"].splitlines()
        declarations = "\n".join([
            "#include <stdint.h>", "#include <stddef.h>", obj[9], "enum {",
            *api[605:616], *api[749:760], api[434], api[551], api[778], "};",
            between(data["nvn_tex.h"], "typedef struct {", "void nvn_tex_layout("),
            obj[21].split("FITS")[0], "typedef struct {", *obj[38:40], "} tex_t;",
            "typedef int VkFormat, VkComponentMapping;", data["gfx_vk.h"].splitlines()[113],
            "enum { VK_FORMAT_B8G8R8A8_UNORM=44, VK_IMAGE_LAYOUT_UNDEFINED=0 };",
            "enum { TEXT_UNUSED=-1, TEX_CONTENT_NONE, TEX_CONTENT_TRACKED, TEX_CONTENT_INITIAL };",
            "#define DM_GAME_TEX_CPU_UNCACHED 0", "#define DM_GAME_TEX_SPARSE_UPLOAD 0",
            "#define VKLOG(...) ((void)0)",
            """typedef struct {
               uint64_t pool,wseq; int64_t off,size;
               int flags, pix, gpu_w, packaged, lin_mem, fb_on, bc_of, novl, fmt, nvn_format, layout;
               unsigned w,h,d,layers,levels,samples;
            } vkimg_t;""", "",
        ])
        body = between(self.tex, "static const char *boot101_seed_check", "static int packaged_tex(const tex_t *t) {")
        check(declarations + layer.TARGET + """
        #include <stdlib.h>
        extern _Thread_local uint64_t boot101_sampling;
        int sparse_tex(const tex_t *);
        int mtl_addr(uint64_t,uint64_t,void **,uint64_t *);
        int vk_ubd_overlaps(uint64_t,uint64_t),vk_gpu_pending(uint64_t,uint64_t);
        const void *nvn_dirty_span(const void *,size_t), *nvn_sparse_address_pool(uint64_t,uint64_t);
        void nvn_tex_layout(const nvn_texdesc *,nvn_texlayout *);
        int mem_any(const uint8_t *,uint64_t),cpu_storage_gpu_written(const tex_t *);
        void mtl_tex_cpu_written(const tex_t *);
        typedef struct {const char *status;} upload_t;
        upload_t *boot101_begin_upload(const vkimg_t *,uint64_t);
        """ + body)
        layout = between(data["nvn_tex.c"], "typedef struct {", "uint64_t nvn_tex_level_offset")
        layout = layout.replace("static const ", "const ").replace("static ", "constexpr ")
        layout = layout.replace("void nvn_tex_layout(", "constexpr void nvn_tex_layout(")
        layout = layout.replace("b8 ? 8 : 16", "(uint8_t)(b8 ? 8 : 16)")
        original = self.tree[layer.TEXTURES].decode()
        prior = between(original[original.index("static int boot101_initial"):],
                        "static int cpu_content_tex(", "static int packaged_tex(")
        functions = layer.TARGET + body + prior.replace("cpu_content_tex(", "prior(")
        functions = functions.replace("static int ", "int ").replace("static const char *", "constexpr const char *")
        functions = re.sub(r"\bint (boot101_target|boot101_initial|cpu_content_tex|prior)\(", r"constexpr int \1(", functions)
        functions = functions.replace("(uint64_t)(uintptr_t)t->pool", "pool_id(t->pool)")
        functions = functions.replace("static int n;", "int n=0;").replace("int n; if (n++", "int n=0; if (n++")
        trial = """
struct Trial {
    pool_t pool{MAGIC('P','O','O','L'),33,0x200000,4194304,nullptr,0};
    tex_t t{};
    vkimg_t im{};
    vkfmt_t f{};
    uint64_t boot101_sampling=7, needle=0, scan=0;
    int deny=0, unused=1;
    bool disabled=false,tracked=false;
    struct {const char *status;} note{};
    constexpr Trial(unsigned side=64) {
        t.d={NVN_TEXTURE_TARGET_2D,NVN_FORMAT_BGRA8,0,1,side,side,1,1,0,0};
        t.mem=pool.mem; t.pool=&pool; t.serial=7;
        nvn_tex_layout(&t.d,&t.L);
        im.pool=1; im.size=t.L.size; im.pix=1;
        im.fmt=f.vk=44; im.nvn_format=154; im.w=im.h=side;
        im.d=im.layers=im.levels=im.samples=1;
        f.bpb=4; f.bw=f.bh=1;
    }
    constexpr auto boot101_begin_upload(const vkimg_t *,uint64_t) {return &note;}
    constexpr uint64_t pool_id(const pool_t *p) {return p==&pool ? 1 : 0;}
    constexpr bool sparse_tex(const tex_t *) {return deny==1;}
    constexpr bool nvn_dirty_span(uintptr_t,uint64_t) {return deny!=2;}
    constexpr bool nvn_sparse_address_pool(uint64_t,uint64_t) {return deny==3;}
    constexpr bool mtl_addr(uint64_t,uint64_t,void **,uint64_t *) {return deny!=4;}
    constexpr bool vk_ubd_overlaps(uint64_t,uint64_t) {return deny==5;}
    constexpr bool vk_gpu_pending(uint64_t,uint64_t) {return deny==6;}
    constexpr bool cpu_storage_gpu_written(const tex_t *) {return deny==7;}
    constexpr bool mem_any(uintptr_t a,uint64_t n) {
        if (scan || a!=t.mem || n!=t.L.size || n>4194304) throw 1;
        scan=n;
        return needle<n;
    }
    constexpr void mtl_tex_cpu_written(const tex_t *) {tracked=true;}
    constexpr const char *getenv(const char *) {return disabled ? "0" : nullptr;}
    constexpr int atoi(const char *) {return 0;}
    constexpr bool rejected() {
        return cpu_content_tex(&t,&f,unused,&im)==TEX_CONTENT_NONE && !scan && !tracked;
    }
    constexpr bool positive(unsigned flags) {
        pool.flags=flags;
        needle=t.L.size-1;
        return t.L.size==4*t.d.width*t.d.height && t.L.tileH==(t.d.width==64?3:4) &&
            prior(&t,&f,unused)==TEX_CONTENT_NONE && !scan &&
            cpu_content_tex(&t,&f,unused,&im)==TEX_CONTENT_INITIAL && !tracked && scan==t.L.size;
    }
"""
        cases = [
            "unused=0", "disabled=true", "boot101_sampling=0", "t.serial++", "im.gpu_w=1", "im.wseq=1",
            "im.novl=1", "im.packaged=1", "im.lin_mem=1", "im.fb_on=1", "im.bc_of=1", "im.flags=1",
            "im.pix=0", "im.pool++", "im.off++", "im.size--", "im.fmt++", "im.nvn_format++", "im.w++",
            "im.h++", "im.d++", "im.levels++", "im.layers++", "im.samples++", "im.layout=1",
            "t.d.target=0", "t.d.depth=2", "t.d.levels=2", "t.d.samples=-1", "t.d.samples=2",
            "t.d.stride=256", "t.d.pkg_block_h=1", "t.d.width++", "t.d.height++", "t.d.format=156",
            "t.has_layout=1", "t.has_pkg_data=1", "f.compressed=1", "f.dec=1", "f.depth=1",
            "f.stencil=1", "f.bpb=8", "f.bw=4", "f.bh=4", "f.vk++", "t.pool=nullptr", "pool.magic=0",
            "pool.mem=0", "t.mem=0", "pool.vmode=1", "pool.size=16383", "pool.size=UINT64_MAX",
            "t.mem+=512", "t.off=a.im.off=-512", "t.off=a.im.off=1", "t.off=a.im.off=INT64_MAX-511",
            "t.L.size--", "t.L.layer_size--", "t.L.align++", "t.L.layers++", "t.L.tileH++",
            "t.L.tileD++", "t.L.bpb++",
        ] + ["deny=" + str(i) for i in range(1, 8)] + ["t.d.flags=" + str(1 << i) for i in range(11)]
        assertions = "".join("static_assert([]{Trial a; a." + case + "; return a.rejected();}());\n" for case in cases)
        assertions += "".join(f"static_assert(Trial({w}).positive({flags}));\n"
                              for w in (64,512,1024) for flags in (33,34,36))
        check(declarations.replace("uint8_t *mem;", "uintptr_t mem;") + layout + trial + functions + """
};
static_assert(Trial(128).rejected() && Trial(256).rejected() && Trial(2048).rejected());
static_assert([]{ Trial a; a.needle=a.t.L.size; return !a.cpu_content_tex(&a.t,&a.f,1,&a.im) && a.scan==16384; }());
static_assert([]{ for (unsigned n=0;n<1024;n++) {
    if (n==33 || n==34 || n==36) continue;
    Trial a; a.pool.flags=n; if (!a.rejected()) return false;
} return true; }());
""" + assertions, cpp=True)

    def test_locked_mapping(self):
        supplied = {**self.tree, "elsewhere.inc": b"keep"}
        before = supplied.copy()
        self.assertEqual(layer.apply(supplied), self.result)
        self.assertEqual(supplied, before)
        self.assertEqual({name: sha256(b).hexdigest() for name, b in self.result.items()}, EXPECTED)
        with self.assertRaises(ValueError):
            layer.apply(self.result)
        for name in EXPECTED:
            for value in (None, bytearray(self.tree[name]), self.tree[name] + b"\n"):
                changed = self.tree.copy()
                if value is None:
                    del changed[name]
                else:
                    changed[name] = value
                with self.assertRaisesRegex(ValueError, name):
                    layer.apply(changed)
        for text in ("", "aa"):
            with self.assertRaises(ValueError):
                layer.insert(text, "a")

    def test_limited_delta(self):
        for name, result in self.result.items():
            old = self.tree[name].decode().splitlines()
            cursor = 0
            added = []
            for line in result.decode().splitlines():
                if "cpu_content_tex(" in line:
                    line = line.replace("int unused, const vkimg_t *im)", "int unused)").replace("!im->gpu_w, im)", "!im->gpu_w)")
                if cursor < len(old) and old[cursor] == line:
                    cursor += 1
                else:
                    added.append(line)
            self.assertEqual(cursor, len(old))
            delta = "\n".join(added)
            self.assertNotRegex(delta, r"%p|%[#0-9]*[xX]|->pkg_mem|DM_|getenv|\b(?:memcpy|fopen|fwrite|vkCmd\w+|vk_tex\w*|samp_for|tex_desc_for|vk_scratch|mtl_tex_cpu_written|nvn_dirty_protect)\(")
            self.assertNotRegex(delta, r"\b(?:g_tvc\[ck\]\.|im->|t->|ii->|m->)\w+\s*=(?!=)")
            if name == layer.DESCRIPTORS:
                self.assertNotRegex(delta, r"->mem\b|\bnvn_\w+\(")
            else:
                self.assertNotIn("VKLOG(", delta)
                self.assertEqual(delta.count("mem_any(t->mem, n)"), 1)
        self.assertNotRegex(layer.REPORT.split("static void boot101_value_texture")[1],
                            r"->mem\b|->pool\b|uintptr_t|->serial|->off|->view[,)]")
        self.assertEqual(layer.REPORT.count("VKLOG("), 2)
        self.assertEqual(layer.REPORT.count("boot101 texture ticket=%llu draw=%u"), 2)
        self.assertIn("__atomic_fetch_or(&emitted[ticket == 2100], bit", layer.REPORT)
        self.assertIn("pool=unknown", layer.REPORT)
        self.assertIn("gpu_pixels=unknown", layer.REPORT)
        for size, start in ((576, "image=at_view"), (128, "cpu=upload_")):
            fmt = between(layer.REPORT, start, '",')
            fmt = re.sub(r'"\s*"', "", fmt)
            self.assertLess(len(fmt.replace("%u", "4294967295").replace("%llu", "9"*20).replace("%s", "x"*16)), size)

    def test_resolution_order(self):
        for text, markers in (
            (self.tex, ["boot101_cpu = boot101_begin_upload", "if (boot101_seed && (!boot101_span",
                        "if (linear) {", "else if (nvn_deswizzle(", "if (boot101_seed) {", "mem_any(dst, slab)",
                        "nvn_dirty_since_span(boot101_span", "boot101_cpu->counts =", "vkCmdCopyBufferToImage(",
                        "boot101_cpu->status = track_writes"]),
            (self.tex, ["texture_storage_lookup(&k, t)", "unused = boot101_claim(", "evict_overlaps(k.pool",
                        "im = img_new(", "int first = !__atomic_exchange_n", "if (t->mem && lin_copy",
                        "if (packaged_tex(t)", "else if (first) content = cpu_content_tex(t, f, unused && !im->gpu_w, im)",
                        "if (content == TEX_CONTENT_INITIAL) pkg_upload(im, t, f, 0, NULL);"]),
            (self.tex, ["static void img_drop(vkimg_t *im) {", "__atomic_add_fetch(&boot101_revisions[boot101_bucket(im)]",
                        "free(im);"]),
            (self.desc, ["case RS_TEX: sid =", "boot101_collect->sid = sid", "return s ? s : vk_dummy_sampler()",
                         "boot101_collect->tid = tid", "boot101_collect->hit = 1", "return g_tvc[ck].num",
                         "boot101_gen = ", "vk_tex_by_id(tid,", "boot101_sampling = !storage && !g_fb_redirect",
                         "vk_tex_view(t, v,", "boot101_sampling = 0;", "boot101_views[ck] = info",
                         "g_tvc[ck].epoch = g_set_epoch"]),
            (self.desc, ["boot101_collect = &boot101_entry", "int num = tex_desc_for(", "boot101_collect = NULL",
                         "boot101_entry.texture =", "boot101_history[boot101_next++", "static void boot101_value_texture"]),
        ):
            pos = 0
            for marker in markers:
                pos = text.index(marker, pos) + len(marker)
        for token in ("epoch == g_set_epoch", "gen == g_tvc[ck].gen", "tid == (unsigned)tid",
                      "view == ii->imageView", "__atomic_load_n(&g_tex_gen"):
            self.assertIn(token, layer.HIT)
        for token in ("u->revision ==", "u->image ==", "u->gen ==", "u->serial =="):
            self.assertIn(token, layer.UPLOAD)
        self.assertNotRegex(layer.HIT, r"(?:->|\.)im\b")
        self.assertIn("44760c2d97b3b772", layer.COLLECT)
        self.assertIn("e404f2c96f5a4db6", layer.REPORT)

    def test_frontend_fragments(self):
        binding = between(self.desc, "typedef struct {\n    uint64_t epoch, key;", "static _Thread_local VkImageView boot101_dummy")
        check(DEFS + layer.UPLOAD + layer.TYPES + binding + """
static uint64_t g_set_epoch,g_samp_gen,g_bind_gen[2];
static unsigned vk_view_fmt,vk_view_lv0,vk_view_nlv,vk_view_ly0,vk_view_layers,g_fb_redirect;
static struct { vkshader_t *sh[2]; } S;
static set_memo_t *g_smemo[2];
static const void *boot101_used[2];
uint32_t vk_pool_gen(void);
#define VKLOG(...) printf(__VA_ARGS__)
""" + layer.VIEWS + layer.REPORT + """
void collect(vkshader_t *s, boot101_binding boot101_entry, tex_t *t, vkimg_t *im) {
    enum {RK_TEX=1, RD_SAMPLED=2, RS_TEX=3};
    struct binding { int kind,desc,binding,reg,samp; } *b;
    int st,cnt,tid,ck;
    uint64_t gtex,gsamp,boot101_gen;
    uint32_t gpool;
    struct descriptor { VkImageView imageView; } *ii;
    struct cached { uint64_t gen; } g_tvc[TVC];
""" + layer.COLLECT + layer.HIT + layer.FILL + """
}
void sampler(int sid, int s, uint64_t seq) {
""" + layer.SAMPLER + """
}
_Static_assert(sizeof boot101_views <= 512*1024, "view metadata budget");
_Static_assert(sizeof boot101_uploads <= 16384, "thread upload budget");
""")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: test_texture_values.py /path/to/dm/android")
    Delta.directory = Path(sys.argv.pop())
    results = unittest.main(verbosity=2, exit=False).result
    print("peak child RSS KiB:", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    raise SystemExit(0 if results.wasSuccessful() and not results.skipped else 1)
