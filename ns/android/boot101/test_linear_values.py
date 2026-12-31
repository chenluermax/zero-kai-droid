"""Read the frozen R2 inputs, then check the derived C in Clang's frontend only."""

from hashlib import sha256
from pathlib import Path
import re
import resource
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import linear_values as layer


RESULT = {
    layer.TEXTURES: "1bb2814a67d3bac12661f9a8322d0e8dd499b476ee1f59985d34ad4af7dfade4",
    layer.DESCRIPTORS: "9b62eb891e4de936d757c1d390b9ee60aed692c01bccaa56bc531b15c669d0f8",
}
PINS = {
    "android/gfx_vk.h": "4593353263331176fe16e70f24daa91f18c729e69706a087f42180cf5c45ad57",
    "android/gfx_vk_core.c": "f8e59e9ea645b2ff7c94fb6766d6e53588e44fb1e3cdfcb01330c149beaaec17",
    "android/gfx_vk_exec_passes.inc": "d3a1307da43f43754d2f87dd01fa25497acb546e0f680599796f2c6025e50609",
    "gfx/nvn/nvn_tex.h": "e3dabbe86b98fa2aa0e4ae6f8d6ae93cc70793423e52e8140508569922bce2ff",
    "gfx/nvn/nvn_obj.h": "d4df3f175954265b95b5583abd2bfde86ca3dca200b16bf658d625501155e639",
    "gfx/nvn/include/nvn.h": "b01289f873f0885a0f644d199266d4071ae38dac752a42ae0b07585d42231735",
}


def span(source, start, stop):
    left = source.index(start)
    return source[left:source.index(stop, left)]


def frontend(source, cpp=False):
    lang = ["-x", "c++", "-std=gnu++20"] if cpp else ["-x", "c", "-std=gnu11"]
    proc = subprocess.run(["/usr/bin/clang", *lang, "-Werror", "-Wformat", "-fsyntax-only", "-"],
                          input=source, capture_output=True, text=True, timeout=12)
    if proc.returncode:
        raise AssertionError(proc.stderr[:1800])


def declarations(data):
    api = data["nvn.h"].splitlines()
    obj = data["nvn_obj.h"].splitlines()
    vk = data["gfx_vk.h"].splitlines()
    return "\n".join([
        "#include <stdint.h>", "#include <stddef.h>", "#include <stdio.h>", "#include <string.h>",
        "#include <stdlib.h>", obj[9], "enum {", *api[605:616], *api[749:760], api[551], api[778],
        "VK_FORMAT_B8G8R8A8_UNORM=44, VK_IMAGE_ASPECT_COLOR_BIT=1, VK_IMAGE_LAYOUT_GENERAL=1, VQ_ZC_FLUSH=2 };",
        span(data["nvn_tex.h"], "typedef struct {", "void nvn_tex_layout("),
        obj[21].split("FITS")[0], "typedef struct {", *obj[38:40], "} tex_t;",
        "typedef uint64_t VkBuffer, VkDeviceSize, VkDeviceMemory, VkImageView, VkImage, VkBufferView, VkCommandBuffer;",
        "typedef int VkFormat, VkComponentMapping, VkImageUsageFlags, VkImageCreateFlags, VkImageViewType, VkImageAspectFlags, VkImageLayout;",
        vk[79], vk[113], *vk[117:162], "",
    ])


class Linear(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not hasattr(cls, "directory"):
            raise unittest.SkipTest("provide run-values02 Android directory")
        cls.original = {k: (cls.directory / k).read_bytes() for k in layer.PINS}
        cls.output = layer.apply(cls.original.copy())
        cls.tex = cls.output[layer.TEXTURES].decode()
        cls.desc = cls.output[layer.DESCRIPTORS].decode()
        cls.data = {}
        for name, digest in PINS.items():
            b = (cls.directory.parent / name).read_bytes()
            if sha256(b).hexdigest() != digest:
                raise ValueError(name)
            cls.data[Path(name).name] = b.decode()
        cls.types = declarations(cls.data)

    def test_frozen(self):
        tree = {**self.original, "untouched": b"ignored"}
        before = tree.copy()
        self.assertEqual(layer.apply(tree), self.output)
        self.assertEqual(tree, before)
        self.assertEqual({k: sha256(v).hexdigest() for k, v in self.output.items()}, RESULT)
        for k, payload in self.original.items():
            for value in (None, payload + b"\n", bytearray(payload), self.output[k]):
                altered = self.original.copy()
                if value is None:
                    del altered[k]
                else:
                    altered[k] = value
                with self.assertRaisesRegex(ValueError, k):
                    layer.apply(altered)
        for source in ("", "xx"):
            with self.assertRaises(ValueError):
                layer.change(source, "x", "y")

    def test_copy_unchanged(self):
        begin = "static int lin_copy(vkimg_t *im, const tex_t *t, const vkfmt_t *f) {"
        end = "// A texture the CPU filled before its first use"
        original = span(self.original[layer.TEXTURES].decode(), begin, end)
        derived = span(self.tex, begin, end)
        stripped = derived.replace(span(derived, "    uint64_t boot101_ticket =", "    size_t stride ="), "")
        stripped = stripped.replace(layer.OBSERVE, '    if (boot101_target(t)) boot101_begin_upload(im, t->serial)->status = "linear";')
        self.assertEqual(original, stripped)
        self.assertLess(derived.index("vkCmdCopyBufferToImage("), derived.index(layer.OBSERVE))
        self.assertIn("stride / f->bpb", original)
        self.assertIn("if (im->lin_gen == g_up_gen) return 1;", original)
        self.assertIn("if (im->gpu_w && !im->lin_mem)", original)
        core = self.data["gfx_vk_core.c"]
        self.assertIn("*off = addr - p->lo + p->boff;", core)
        self.assertIn("if (!p->noncoherent) return;", core)
        self.assertIn("if (!zc && last) pool_cache_sync(p, 0, first, last);", core)
        self.assertIn("if (s->up_used) cbs[ncb++] = s->up; for (int i = s->nmain_sent;", core)
        self.assertIn("static uint64_t boot101_value_ticket(void)", self.data["gfx_vk_exec_passes.inc"])
        self.assertNotRegex(layer.CHECK + layer.OBSERVE + layer.AT_VIEW,
                            r"\b(vkCmd\w+|vkQueue\w+|vk_buf_at|vk_ubd_read|vk_scratch|memcpy|nvn_dirty_protect|"
                            r"getenv|fopen|VKLOG|LOG|malloc|mtl_wait)\(|\b(?:p|t|im)->\w+\s*=(?!=)")
        self.assertEqual(self.desc.count("VKLOG("), self.original[layer.DESCRIPTORS].count(b"VKLOG("))
        self.assertNotRegex(self.desc[self.desc.index("static void boot101_value_texture("):], r"%p|%[0-9#]*x|->mem\b")
        self.assertIn("gpu_pixels=unknown", self.desc)
        self.assertIn("linear_guest", self.desc)
        self.assertEqual(len(layer.STATES), len(set(layer.STATES)))
        self.assertLess(len(layer.STATES), 256)

    def test_c_upload_path(self):
        code = self.types + """
typedef struct { uint64_t offset; unsigned row,height; struct { unsigned aspect,mip,layer,n; } sub;
                 struct { int x,y,z; } pos; struct { unsigned w,h,d; } size; } VkBufferImageCopy;
int sparse_tex(const tex_t *), vk_quirk(int), vk_gpu_pending(uint64_t,uint64_t), vk_ubd_overlaps(uint64_t,uint64_t);
int mtl_addr(uint64_t,uint64_t,void **,uint64_t *), vk_buf_at(uint64_t,uint64_t,VkBuffer *,VkDeviceSize *);
const void *nvn_sparse_address_pool(uint64_t,uint64_t), *nvn_dirty_span(const void *,size_t);
int nvn_dirty_since_span(const void *,const void *,size_t,uint64_t);
uint64_t nvn_dirty_now(void),pkg_hash(const uint8_t *,size_t);
void nvn_dirty_protect(const void *,size_t),nvn_dirty_release(const void *,size_t);
vkpool_t *vk_pool_of(uint64_t,uint64_t);
uint32_t vk_pool_gen(void);
VkCommandBuffer vk_upload_cmd(void);
void vk_img_barrier_all(VkCommandBuffer),vk_tex_prepare(VkCommandBuffer,vkimg_t *);
void vkCmdCopyBufferToImage(VkCommandBuffer,VkBuffer,VkImage,VkImageLayout,unsigned,const VkBufferImageCopy *);
#define VKLOG(...) ((void)0)
""" + span(self.tex, "static int boot101_target(", "static int mem_any(")
        code += span(self.tex, "static int linear_storage(", "// A texture the CPU filled before its first use")
        code += """
static int cpu_storage_gpu_written(const tex_t *t) { return 0; }
_Static_assert(sizeof boot101_uploads <= 16384, "bounded upload history");
"""
        frontend(code)

    def test_c_descriptor_path(self):
        code = self.types + """
typedef uint64_t VkDescriptorSetLayout,VkDescriptorSet;
typedef struct { uint64_t key,dsl; } vkshader_t;
typedef struct { vkshader_t *s; uint64_t epoch,bind,tex,samp,set; uint32_t pool; } set_memo_t;
static uint64_t g_set_epoch,g_tex_gen,g_samp_gen,g_bind_gen[2];
static unsigned vk_view_fmt,vk_view_lv0,vk_view_nlv,vk_view_ly0,vk_view_layers,g_fb_redirect;
static struct { vkshader_t *sh[2]; } S;
static set_memo_t *g_smemo[2];
static uint64_t boot101_value_ticket(void) {return 1800;}
uint32_t vk_pool_gen(void);
enum { TVC=4096 };
#define VKLOG(...) printf(__VA_ARGS__)
"""
        code += span(self.desc, "typedef struct {\n    uint64_t epoch, gen;", "static VkSampler samp_for(")
        code += span(self.desc, "typedef struct {\n    uint64_t epoch, key;", "static const boot101_binding *boot101_lookup")
        code += span(self.desc, "const char *boot101_upload_status(", "static int tex_desc_for(")
        code += self.desc[self.desc.index("static unsigned boot101_texture_bit("):]
        code += '_Static_assert(sizeof boot101_views <= 512*1024, "bounded view history");\n'
        frontend(code)

    def test_count_grid(self):
        grid = span(self.tex, "static unsigned boot101_rgba(", "static int mem_any(")
        frontend(self.types + grid.replace("static unsigned", "constexpr unsigned") + """
constexpr bool grid() {
    uint8_t samples[64*256]={};
    samples[4*256+4*4]=1;
    samples[4*256+4*4+3]=16;
    samples[60*256+60*4+2]=1;
    samples[60*256+60*4+3]=255;
    samples[0]=1;
    return boot101_rgba(samples,sizeof samples,256,64,64,0)==(64 | 2<<7 | 2<<14 | 1<<21) &&
           !boot101_rgba(samples,sizeof samples,260,64,64,0) &&
           !boot101_rgba(samples,sizeof samples-1,256,64,64,0);
}
static_assert(grid());
""", cpp=True)

    def test_guard(self):
        # Model addresses as integers for constant evaluation. The sole sample
        # operation must receive exactly the checked mapping, stride and extent.
        target = span(self.tex, "static int boot101_target(", "// Snapshot only the CPU copy")
        target = target.replace("static int", "constexpr int")
        body = layer.CHECK.replace("static unsigned boot101_linear_sample", "constexpr unsigned boot101_linear_sample")
        body = body.replace("(uint64_t)(uintptr_t)t->pool", "identity(t->pool)")
        body = body.replace("void *chunk = NULL", "uintptr_t chunk = 0")
        body = body.replace("const uint8_t *mapped = (const uint8_t *)chunk", "uintptr_t mapped = chunk")
        body = body.replace("static unsigned samples[2];", "")
        code = self.types.replace("uint8_t *mem;", "uintptr_t mem;") + layer.ENUM + target + """
#define __atomic_load_n(p,order) (*(p))
#define __atomic_fetch_add(p,value,order) ((*(p))++)
struct Trial {
    pool_t pool{MAGIC('P','O','O','L'),34,0x100000,0x800000,nullptr,0};
    tex_t t{};
    vkimg_t im{};
    vkfmt_t f{};
    vkpool_t p{};
    unsigned samples[2]={},ticket=1800,reads=0,refuse=0;
    uint64_t boot101_sampling=4,offset=0x3000;
    size_t len=0,stride=0;
    bool flush=false,was_gpu=false;
    constexpr Trial(unsigned side=64) {
        t.serial=4; t.pool=&pool; t.off=0x1000; t.mem=pool.mem+t.off;
        t.d={1,154,20,1,side,side,1,1,side*4,0};
        stride=side*4; len=stride*side;
        t.L={len,len,32,1,4,0,0};
        im.nvn_format=154; im.fmt=f.vk=44; im.w=im.h=side;
        im.d=im.layers=im.levels=im.samples=im.pix=1;
        im.pool=1; im.off=t.off; im.size=len;
        f.bw=f.bh=1; f.bpb=4;
        p.zero_copy=1; p.serial=7; p.flags=34; p.buf=9; p.boff=0x2000;
        p.lo=p.base=pool.mem; p.hi=p.end=pool.mem+pool.size;
    }
    constexpr uint64_t identity(const pool_t *arg) {return arg==&pool ? 1 : 0;}
    constexpr bool sparse_tex(const tex_t *) {return refuse==1;}
    constexpr bool nvn_sparse_address_pool(uintptr_t,size_t) {return refuse==2;}
    constexpr bool vk_gpu_pending(uintptr_t,size_t) {return refuse==3 || (reads && refuse==11);}
    constexpr bool vk_ubd_overlaps(uintptr_t,size_t) {return refuse==4 || (reads && refuse==12);}
    constexpr bool cpu_storage_gpu_written(const tex_t *) {return refuse==5;}
    constexpr const void *nvn_dirty_span(uintptr_t,size_t) {
        return refuse==6 || (reads && refuse==13) ? nullptr : &p;
    }
    constexpr uint32_t vk_pool_gen() {return refuse==7 || (reads && refuse==14) ? 8 : 3;}
    constexpr const vkpool_t *vk_pool_of(uintptr_t a,size_t n) {
        if (a!=t.mem || n!=len) throw 1;
        return refuse==8 ? nullptr : &p;
    }
    constexpr bool nvn_dirty_since_span(const void *,uintptr_t,size_t,uint64_t) {return refuse==15;}
    constexpr bool vk_quirk(int) {return flush;}
    constexpr bool mtl_addr(uintptr_t a,size_t n,uintptr_t *chunk,uint64_t *relative) {
        if (a!=t.mem || n!=len) throw 1;
        *chunk=p.lo; *relative=a-p.lo+(refuse==10);
        return refuse!=9;
    }
    constexpr uint64_t nvn_dirty_now() {return 1;}
    constexpr unsigned boot101_rgba(uintptr_t a,size_t n,size_t pitch,unsigned w,unsigned h,int tracked) {
        if (a!=t.mem || n!=t.L.size || pitch!=w*4 || n!=pitch*h || w!=h || tracked) throw 1;
        reads++;
        return 64;
    }
""" + body + """
    constexpr bool expect(unsigned code,unsigned n=0,bool accept=false) {
        unsigned counts=0;
        unsigned result=boot101_linear_sample(&im,&t,&f,9,offset,stride,len,3,was_gpu,ticket,&counts);
        return result==code && counts==(accept?64:0) && reads==n;
    }
    constexpr bool copy(bool nc) {
        uint8_t backing=0;
        p.zero_copy=0; p.shadow=&backing; p.synced=1; p.span=&p; p.noncoherent=nc;
        return expect(nc?B101_L_COPY_NONCOHERENT:B101_L_COPY_COHERENT,1,true);
    }
};
static_assert(Trial{64}.expect(B101_L_ZC_DIRECT,1,true));
static_assert(Trial{512}.expect(B101_L_ZC_DIRECT,1,true));
static_assert(Trial{1024}.expect(B101_L_ZC_DIRECT,1,true));
static_assert(Trial{}.copy(true) && Trial{}.copy(false));
static_assert([]{ Trial a; a.flush=true; return a.expect(B101_L_ZC_FLUSH_POLICY,1,true); }());
static_assert([]{ Trial a; a.samples[0]=24; a.ticket=2100; return a.expect(B101_L_ZC_DIRECT,1,true); }());
static_assert([]{ Trial a; uint8_t b=0; a.p.zero_copy=0; a.p.shadow=&b;
                  return a.expect(B101_L_SHADOW_UNSYNCED); }());
"""
        cases = {
            "not_sampled": ["ticket=1799", "ticket=2101", "t.serial=0", "boot101_sampling++"],
            "gpu_owned": ["was_gpu=true", "im.gpu_w=1", "im.wseq=1", "im.fb_on=1"],
            "alias": ["im.novl=1", "im.pix=0", "im.off++", "im.pool++", "refuse=5"],
            "description": ["t.d.width++", "t.d.format=37", "t.d.flags=16", "t.d.samples=-1", "im.samples=4",
                            "im.layers++", "im.levels++", "t.has_pkg_data=1", "f.bpb=8", "f.compressed=1"],
            "layout": ["len--", "stride++", "t.L.align++", "t.L.layer_size--", "t.L.tileD=1", "im.size--"],
            "pool": ["pool.magic=0", "pool.flags=33", "pool.flags=36", "pool.vmode=1"],
            "range": ["pool.size=8192", "pool.size=UINT64_MAX", "t.mem++", "offset=UINT64_MAX"],
            "sparse": ["refuse=1", "refuse=2"], "pending": ["refuse=3"], "deferred": ["refuse=4"],
            "untracked": ["refuse=6"], "pool_changed": ["refuse=7"], "unavailable": ["refuse=8", "p.lazy=1"],
            "nested": ["p.has_inner=1"], "buffer": ["p.buf++", "p.base++", "p.hi=0x101001", "p.flags=33"],
            "offset": ["offset++", "p.boff=0x4000"], "mapping": ["refuse=9", "refuse=10"],
            "backing": ["p.zero_copy=0"], "limit": ["samples[0]=24"],
            "changed": ["refuse=" + str(i) for i in range(11, 16)],
        }
        for state, mutations in cases.items():
            for expr in mutations:
                code += ("static_assert([]{ Trial a; a." + expr + "; return a.expect(B101_L_" +
                         state.upper() + (",1" if state == "changed" else "") + "); }());\n")
        frontend(code, cpp=True)

    def test_generation(self):
        record = span(self.tex, "typedef struct {\n    uintptr_t image;", "static _Thread_local boot101_upload")
        check = layer.AT_VIEW.replace("static unsigned", "constexpr unsigned")
        check = check.replace("\nunsigned boot101_linear", "\nconstexpr unsigned boot101_linear")
        code = self.types + layer.ENUM + record + """
#define __atomic_load_n(p,order) (*(p))
struct Replay {
    vkimg_t im{};
    enum { BOOT101_UPLOADS = 256 };
    boot101_upload boot101_uploads[BOOT101_UPLOADS]{};
    uint64_t boot101_revisions[BOOT101_UPLOADS]{};
    boot101_upload &upload = boot101_uploads[255];
    uint64_t g_up_gen=7,ticket=1800;
    bool missing=false;
    constexpr Replay() {
        im.lin_gen=upload.linear_up=7; upload.linear_ticket=1800; upload.linear_pool=2;
        upload.revision=boot101_revisions[255]=17;
        upload.linear_code=B101_L_ZC_DIRECT; upload.counts=64;
    }
    constexpr uint32_t vk_pool_gen(){return 2;}
    constexpr const boot101_upload *boot101_record(const vkimg_t *,uint64_t) {return missing?nullptr:&upload;}
""" + check + """
    constexpr bool check(unsigned code) {
        unsigned n=0,revision=0;
        uint16_t slot=0;
        return boot101_linear_at(&im,3,ticket,&n,&slot,&revision)==code &&
               (code==B101_L_ZC_DIRECT ? (n==64 && slot==255 && revision==17) : (!n && !slot && !revision));
    }
    constexpr bool hit(unsigned code) {
        return boot101_linear_recheck(255,17,ticket,64)==code;
    }
};
static_assert(Replay{}.check(B101_L_ZC_DIRECT) && Replay{}.hit(B101_L_ZC_DIRECT));
static_assert(Replay{}.boot101_linear_recheck(256,17,1800,64)==B101_L_CHANGED);
static_assert([]{ Replay a; a.upload.revision=1ull<<32; return a.check(B101_L_CHANGED); }());
"""
        for mutation, status in (("missing=true", "no_record"), ("im.gpu_w=1", "gpu_owned"),
                                 ("im.wseq=1", "gpu_owned"), ("ticket=2100", "other_ticket"),
                                 ("im.lin_gen++", "other_upload"), ("g_up_gen++", "other_upload"),
                                 ("upload.linear_pool++", "pool_changed")):
            code += ("static_assert([]{ Replay a; a." + mutation + "; return a.check(B101_L_" +
                     status.upper() + "); }());\n")
        for mutation, status in (("ticket=2100", "other_ticket"), ("g_up_gen++", "other_upload"),
                                 ("upload.linear_pool++", "pool_changed"), ("boot101_revisions[255]++", "changed"),
                                 ("upload.revision++", "changed"), ("upload.counts++", "changed")):
            code += ("static_assert([]{ Replay a; a." + mutation + "; return a.hit(B101_L_" +
                     status.upper() + "); }());\n")
        frontend(code, cpp=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: test_linear_values.py /path/to/run-values02/source/nxnative/dm/android")
    Linear.directory = Path(sys.argv.pop()).resolve(strict=True)
    result = unittest.main(verbosity=2, exit=False).result
    print("peak child RSS KiB:", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    raise SystemExit(0 if result.wasSuccessful() and not result.skipped else 1)
