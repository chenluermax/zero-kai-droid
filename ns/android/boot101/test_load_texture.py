"""Offline checks for run-map01 LOAD metadata. No compiled fixture is run."""

from hashlib import sha256
from pathlib import Path
import re
import resource
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import load_texture as load


PINS = {
    "gfx_vk_exec_descriptors.inc": "9b62eb891e4de936d757c1d390b9ee60aed692c01bccaa56bc531b15c669d0f8",
    "gfx_vk_exec_passes.inc": "d9fa278d33976f08d0144c7b3975e46ec9d66cc87fdc957d2896435e110c2f81",
    "gfx_vk_exec_copies.inc": "dd93dd9498e30b4564cd680b50b39ab93b720ff7695c81ce7d2b502ee1ba9c50",
    "gfx_vk_core.c": "f8e59e9ea645b2ff7c94fb6766d6e53588e44fb1e3cdfcb01330c149beaaec17",
    "gfx_vk.h": "4593353263331176fe16e70f24daa91f18c729e69706a087f42180cf5c45ad57",
    "../gfx/nvn/hle_nvn.c": "2f0e51071084ae38fab0b7e41bb7cf81592abba5d621fad8236b5de49200058b",
    "../gfx/nvn/nvn_tex.h": "e3dabbe86b98fa2aa0e4ae6f8d6ae93cc70793423e52e8140508569922bce2ff",
    "../gfx/nvn/nvn_tex.c": "28b741604af272cbcf254a2a7003b313fa2686ebe5c40d02b524bfebd707b430",
    "../gfx/nvn/nvn_obj.h": "d4df3f175954265b95b5583abd2bfde86ca3dca200b16bf658d625501155e639",
    "../gfx/nvn/include/nvn.h": "b01289f873f0885a0f644d199266d4071ae38dac752a42ae0b07585d42231735",
    "../gfx/nvn/nvn_dirty.c": "b8de92678623b5e3c4ddf8963a191c1dd1a80ce96d289c901def0979dc634e6a",
    "../gfx/nvn/nvn_mtl.h": "a4d901f4a95ef1b45d6d850382d72a5524795ac7fbb2d535812bbcc038cc3e21",
}


def span(s, start, stop):
    i = s.index(start)
    return s[i:s.index(stop, i)]


def locked(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(path.name)
    return data.decode(errors="replace")


def check(code, cpp=False):
    args = ["-x", "c++", "-std=gnu++20"] if cpp else ["-x", "c", "-std=gnu11"]
    p = subprocess.run(["/usr/bin/clang", *args, "-Werror", "-Wformat", "-fsyntax-only", "-"],
                       input=code, capture_output=True, text=True, timeout=15)
    if p.returncode:
        raise AssertionError(p.stderr[:1500])


def declarations(data):
    api = data["nvn.h"].splitlines()
    obj = data["nvn_obj.h"].splitlines()
    vk = data["gfx_vk.h"].splitlines()
    return "\n".join([
        "#include <stdint.h>", "#include <stddef.h>", "#include <stdio.h>", "#include <string.h>",
        "#include <stdlib.h>", obj[9], "enum {", *api[605:616], *api[749:760], api[438], api[778],
        "VK_FORMAT_R16G16B16A16_SFLOAT=97, VK_IMAGE_ASPECT_COLOR_BIT=1, VK_IMAGE_LAYOUT_GENERAL=1,",
        "VK_IMAGE_USAGE_TRANSFER_DST_BIT=2, TEX_CONTENT_NONE, TEX_CONTENT_TRACKED, TEX_CONTENT_INITIAL };",
        span(data["nvn_tex.h"], "typedef struct {", "void nvn_tex_layout("),
        obj[21].split("FITS")[0], "typedef struct {", *obj[38:40], "} tex_t;",
        "typedef uint64_t VkBuffer, VkDeviceSize, VkDeviceMemory, VkImageView, VkImage, VkBufferView, VkCommandBuffer;",
        "typedef int VkFormat, VkComponentMapping, VkImageUsageFlags, VkImageCreateFlags, VkImageViewType, VkImageAspectFlags, VkImageLayout;",
        vk[79], vk[113], *vk[117:162], "",
    ])


class Texture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not hasattr(cls, "directory"):
            raise unittest.SkipTest("provide run-map01 android directory")
        cls.data = {Path(k).name: locked(cls.directory / k, v) for k, v in PINS.items()}
        cls.types = declarations(cls.data)
        cls.source = (cls.directory / load.NAME).read_bytes()
        cls.result = load.apply({load.NAME: cls.source})[load.NAME]

    def test_locks(self):
        tree = {load.NAME: self.source, "other": b"keep"}
        self.assertEqual(load.apply(tree), {load.NAME: self.result})
        self.assertEqual(tree, {load.NAME: self.source, "other": b"keep"})
        self.assertEqual(sha256(self.result).hexdigest(), load.POSTIMAGE)
        for bad in (None, {}, {load.NAME: bytearray(self.source)}, {load.NAME: self.source + b" "},
                    {load.NAME: self.result}):
            with self.assertRaises(ValueError):
                load.apply(bad)
        with patch.object(load, "POSTIMAGE", "wrong"), self.assertRaises(ValueError):
            load.apply(tree)
        with patch.object(load, "EDITS", ((b"if (", b"x"),)), self.assertRaises(ValueError):
            load.apply(tree)

    def test_insertion_only(self):
        self.assertEqual(self.result.count(load.MARK), 1)
        b = self.result
        for anchor, insert in reversed(load.EDITS):
            self.assertEqual(b.count(insert+anchor), 1)
            b = b.replace(insert+anchor, anchor, 1)
        self.assertEqual(b, self.source)
        delta = b"".join(insert for _, insert in load.EDITS).decode()
        self.assertNotRegex(delta, r"\b(vkCmd\w*|vkQueue\w*|vk_upload_cmd|pkg_upload|nvn_ft_written|"
                            r"nvn_dirty_protect|memcpy|mem_any|nvn_deswizzle|vk_pool_of|vk_buf_at|fopen|getenv)\(")
        self.assertNotRegex(delta, r"->mem\[|%[0-9#]*[pxX]|\b(?:im|p|t|f)->\w+\s*=(?!=)")
        self.assertEqual(delta.count("VKLOG("), 1)

    def test_observation_order(self):
        d = self.data["gfx_vk_exec_descriptors.inc"]
        self.assertIn("!storage && !g_fb_redirect && t->d.format == NVN_FORMAT_BGRA8", d)
        self.assertLess(d.index("if (storage && im) im->gpu_w = 1"), d.index("boot101_image_info info = boot101_view_info"))
        self.assertIn(".upload = boot101_upload_status(im, t->serial)", d)
        s = self.result.decode()
        self.assertLess(s.index("boot101_load_edge(im, t->serial, 0"), s.index("im->wseq = ++g_wseq"))
        self.assertLess(s.index("else if (first) vk_tex_prepare"), s.index("boot101_load_observe(t, im"))
        self.assertIn("if (!no_cpu || t->d.target != NVN_TEXTURE_TARGET_2D) return 0", s)
        self.assertIn("g_fl[i].lo < a + n", self.data["hle_nvn.c"])

    def test_c(self):
        check(self.types + """
uint64_t g_tex_frame,g_tex_gen,boot101_revisions[256];
unsigned boot101_bucket(const vkimg_t *);
int sparse_tex(const tex_t *), vk_gpu_pending(uint64_t,uint64_t), vk_ubd_overlaps(uint64_t,uint64_t);
int mtl_addr(uint64_t,uint64_t,void **,uint64_t *);
const void *nvn_sparse_address_pool(uint64_t,uint64_t), *nvn_dirty_span(const void *,size_t);
uint32_t vk_pool_gen(void);
#define VKLOG(...) printf(__VA_ARGS__)
""" + load.EDITS[0][1].decode() + load.HELPERS.decode() + """
static int cpu_storage_gpu_written(const tex_t *t) {return 0;}
_Static_assert(sizeof(boot101_load_state)<=128, "bounded TLS");
""")

    def test_guards_and_roles(self):
        code = load.HELPERS.decode()
        types = span(code, "enum { LT_LOOKUP", "static _Thread_local")
        # C++ requires designated initialization in declaration order.
        types = types.replace("gen, revision;\n    uint32_t pools;", "gen; uint32_t pools; uint64_t revision;")
        types = types.replace("fresh, gpu, attachment, alias, tracked, index,", "fresh, index, gpu, attachment, alias, tracked,")
        methods = code[code.index("static int boot101_load_target"):]
        methods = methods.replace("static unsigned seen[LT_KINDS][2];", "")
        methods = methods.replace("static ", "constexpr ").replace("constexpr const char *const roles[]", "const char *const roles[]")
        methods = methods.replace("(uint64_t)(uintptr_t)t->pool", "identity(t->pool)").replace("(uintptr_t)im", "identity(im)")
        methods = methods.replace("void *lo = NULL, *hi = NULL", "uintptr_t lo=0, hi=0")
        code = self.types.replace("uint8_t *mem;", "uintptr_t mem;") + types + """
#define __atomic_load_n(p,order) (*(p))
#define __atomic_fetch_add(p,n,order) ((*(p))++)
#define VKLOG(...) (role=kind, logs++)
struct Trial {
    pool_t pool{MAGIC('P','O','O','L'),34,0x100000,0x100000,nullptr,0};
    tex_t t{};
    vkimg_t im{};
    vkfmt_t f{};
    boot101_load_state boot101_load{};
    uint64_t g_tex_gen=1,g_tex_frame=2,boot101_revisions[1]={};
    unsigned seen[LT_KINDS][2]={},role=99,logs=0,fail=0,pools=1;
    constexpr Trial() {
        t.serial=3; t.pool=&pool; t.off=512; t.mem=pool.mem+t.off;
        t.d={1,41,4,1,228,128,1,1,0,0};
        t.L={237568,237568,512,1,8,4,0};
        im.w=228; im.h=128; im.flags=4; im.nvn_format=41; im.fmt=f.vk=97;
        im.d=im.levels=im.layers=im.samples=im.pix=im.aspect=1;
        im.pool=1; im.off=t.off; im.size=t.L.size; im.usage=2;
        f.bw=f.bh=1; f.bpb=8;
    }
    constexpr unsigned identity(const pool_t *p){return p==&pool;}
    constexpr unsigned identity(const vkimg_t *i){return i==&im;}
    constexpr unsigned boot101_bucket(const vkimg_t *){return 0;}
    constexpr unsigned vk_pool_gen(){return pools;}
    constexpr bool sparse_tex(const tex_t *){return fail==1;}
    constexpr bool nvn_sparse_address_pool(uintptr_t,uint64_t){return fail==2;}
    constexpr bool vk_gpu_pending(uintptr_t,uint64_t){return fail==3;}
    constexpr bool vk_ubd_overlaps(uintptr_t,uint64_t){return fail==4;}
    constexpr bool cpu_storage_gpu_written(const tex_t *){return fail==5;}
    constexpr bool nvn_dirty_span(uintptr_t,uint64_t){return fail!=6;}
    constexpr bool mtl_addr(uintptr_t a,uint64_t n,uintptr_t *b,uint64_t *off){
        if(n!=1 || (a!=t.mem && a!=t.mem+237567)) throw 1;
        *b=pool.mem; *off=a-*b+(fail==8); return fail!=7;
    }
    constexpr bool nvn_flushed(uintptr_t,uint64_t){return fail==9;}
""" + methods + """
    constexpr void begin(bool first=true) {
        boot101_load_observe(&t,&im,&f,first,!first,first,TEX_CONTENT_NONE,first);
    }
    constexpr void view(bool attach=false) {boot101_load_edge(&im,3,0,attach);}
    constexpr void desc() {boot101_load_edge(&im,3,1,0);}
    constexpr bool mapping(const char *why){
        begin(); return role==LT_LOOKUP && !__builtin_strcmp(boot101_load.mapping,why);
    }
};
static_assert([]{Trial a; a.begin(); a.view(); a.desc(); a.desc(); return a.logs==2 && a.role==LT_SAMPLE &&
                 !__builtin_strcmp(a.boot101_load.plan,"prepare_zero");}());
static_assert([]{Trial a; a.begin(); a.view(true); a.desc(); return a.logs==2 && a.role==LT_ATTACHMENT;}());
static_assert([]{Trial a; a.begin(); a.view(); a.im.gpu_w=1; a.desc(); return a.role==LT_STORAGE;}());
static_assert([]{Trial a; a.im.gpu_w=1; a.begin(false); a.view(); a.desc(); return a.role==LT_OWNED;}());
static_assert([]{Trial a; a.begin(); a.desc(); return a.logs==1;}());
static_assert([]{Trial a; a.fail=9; return a.mapping("endpoints") && !__builtin_strcmp(a.boot101_load.flush,"overlap");}());
static_assert([]{Trial a; for(int i=0;i<20;i++){a.begin(); a.view(); a.desc();} return a.logs==16;}());
"""
        for expr in ("t.d.width++", "t.d.height--", "t.d.format++", "t.d.flags=0", "t.d.samples=4",
                     "t.d.stride=1824", "t.has_layout=1", "t.has_pkg_data=1", "pool.flags=33",
                     "im.fmt=91", "im.layers++", "im.samples++", "im.nvn_format++", "f.bpb=4"):
            code += "static_assert([]{Trial a; a."+expr+"; a.begin(); return !a.logs;}());\n"
        for expr in ("g_tex_frame++", "g_tex_gen++", "pools++", "boot101_revisions[0]++", "im.fb_on=1",
                     "boot101_load.serial++", "boot101_load.image++"):
            code += "static_assert([]{Trial a; a.begin(); a.view(); a."+expr+"; a.desc(); return a.logs==1;}());\n"
        cases = {"range": ["t.mem++", "t.off=a.im.off=-1", "pool.size=237568", "pool.size=UINT64_MAX"],
                 "layout": ["t.L.size=233472", "im.size=233472", "t.L.tileH--", "t.L.align=32"],
                 "sparse": ["pool.vmode=1", "fail=1", "fail=2"], "pending": ["fail=3"],
                 "deferred": ["fail=4"], "shared": ["im.novl=1", "im.pix=0"], "gpu_alias": ["fail=5"],
                 "owned": ["im.gpu_w=1", "im.wseq=1"], "no_span": ["fail=6"], "unmapped": ["fail=7"],
                 "split": ["fail=8"], "endpoints": ["fail=0"]}
        for why, mutations in cases.items():
            for expr in mutations:
                code += 'static_assert([]{Trial a; a.' + expr + ';return a.mapping("' + why + '");}());\n'
        check(code, True)


if __name__ == "__main__":
    Texture.directory = Path(sys.argv.pop(1)).resolve(strict=True)
    outcome = unittest.main(verbosity=2, exit=False).result
    print("peak child RSS KiB:", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    raise SystemExit(0 if outcome.wasSuccessful() and not outcome.skipped else 1)
