"""Offline checks of Wait descriptor scope. Clang frontend only, no execution."""

from hashlib import sha256
from pathlib import Path
import resource
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import load_view as m


PINS = {
    "gfx_vk_tex.c": "83da8c2bd08c361aecd36ffd1ec262c7101f4f327c37a19fe7146f9267f82797",
    "gfx_vk_core.c": "4013a272861caf515b01e41a26014b492599d5ec19a915c939dba52cc54c4473",
    "gfx_vk.h": "4593353263331176fe16e70f24daa91f18c729e69706a087f42180cf5c45ad57",
    "../gfx/nvn/nvn_obj.h": "d4df3f175954265b95b5583abd2bfde86ca3dca200b16bf658d625501155e639",
    "../gfx/nvn/nvn_tex.h": "e3dabbe86b98fa2aa0e4ae6f8d6ae93cc70793423e52e8140508569922bce2ff",
    "../gfx/nvn/include/nvn.h": "b01289f873f0885a0f644d199266d4071ae38dac752a42ae0b07585d42231735",
    "../gfx/nvn/hle_nvn.c": "6827514aa5572938f66325d03c4e1287d2dfb5328b78224fb2f7d0478a4e456a",
}


def locked(path, pin):
    data = path.read_bytes()
    if sha256(data).hexdigest() != pin:
        raise ValueError(path.name)
    return data.decode(errors="replace")


def span(src, first, after):
    start = src.index(first)
    return src[start:src.index(after, start)]


def check(code, cpp=True):
    lang = ["c++", "-std=gnu++20"] if cpp else ["c", "-std=gnu11"]
    p = subprocess.run(["/usr/bin/clang", "-x", *lang, "-Werror", "-fsyntax-only", "-"],
                       input=code, capture_output=True, text=True, timeout=12)
    if p.returncode:
        raise AssertionError(p.stderr[:1400])


def scope(src):
    return span(src, "static const char *boot101_sample_scope", "static int tex_desc_for")


def declarations(data, desc):
    api = data["nvn.h"].splitlines()
    obj = data["nvn_obj.h"].splitlines()
    return "\n".join([
        "#include <stddef.h>", "#include <stdint.h>", "typedef uint64_t VkImageView;",
        "enum {", api[438], api[510], *api[620:626], api[751], *api[778:782], *api[793:795], "};",
        span(data["nvn_tex.h"], "typedef struct {", "void nvn_tex_layout("),
        obj[21].split("FITS")[0], "typedef struct {", *obj[38:40], "} tex_t;",
        span(data["nvn_obj.h"], "typedef struct { uint8_t set_levels", "FITS(view_t,"),
        *data["gfx_vk.h"].splitlines()[183:187],
        span(desc, "typedef struct {\n    uint64_t epoch, gen;", "static _Thread_local boot101_resolution"),
    ])


TRIAL = """
#define __atomic_load_n(p,order) (*(p))
struct Trial {
    uint64_t g_tex_gen=1, g_samp_gen=2;
    uint32_t pools=3;
    constexpr uint32_t vk_pool_gen(){return pools;}
    dmsv_bind b{RK_TEX,RD_SAMPLED,1,0,1,1,0,RS_TEX};
    tex_t t{}; view_t v{};
    boot101_resolution r{1,2,3,7,8,1,0,0,1};
    constexpr Trial(){
        t.d={NVN_TEXTURE_TARGET_2D,NVN_FORMAT_RGBA16F,NVN_TEXTURE_FLAGS_IMAGE,1,228,128,1,1,0,0};
        t.L={237568,237568,512,1,8,4,0};
    }
    constexpr void explicit_view(){
        v.set_levels=v.set_layers=v.set_format=v.set_target=v.set_swizzle=1;
        v.nlevels=v.nlayers=1; v.format=NVN_FORMAT_RGBA16F; v.target=NVN_TEXTURE_TARGET_2D;
        v.swz[0]=2; v.swz[1]=3; v.swz[2]=4; v.swz[3]=5;
    }
    constexpr auto result(){return boot101_sample_scope(&b,&t,&v,1,&r);}
    constexpr bool denied(const char *reason){
        auto why=result(); return why && !__builtin_strcmp(why,reason);
    }
"""


class LoadView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not hasattr(cls, "directory"):
            raise unittest.SkipTest("supply run-wait02 android directory")
        cls.data = {Path(k).name: locked(cls.directory/k, v) for k, v in PINS.items()}
        cls.raw = (cls.directory/m.NAME).read_bytes()
        cls.out = m.apply({m.NAME: cls.raw})[m.NAME]
        cls.desc = cls.out.decode()
        cls.tex = cls.data["gfx_vk_tex.c"]
        cls.types = declarations(cls.data, cls.desc)
        cls.model = (cls.types + TRIAL +
                     scope(cls.raw.decode()).replace("static ", "constexpr ").replace(
                         "boot101_sample_scope", "old_scope") +
                     scope(cls.desc).replace("static ", "constexpr ") + "};\n")

    def test_locks_and_delta(self):
        tree = {m.NAME: self.raw, "extra": b"keep"}
        self.assertEqual(m.apply(tree), {m.NAME: self.out})
        self.assertEqual(tree, {m.NAME: self.raw, "extra": b"keep"})
        self.assertEqual(sha256(self.out).hexdigest(), m.POSTIMAGE)
        self.assertEqual(self.out.count(m.NEW), 1)
        self.assertEqual(self.out.replace(m.NEW, m.OLD), self.raw)
        self.assertIn(m.NEW.decode(), scope(self.desc))
        for bad in (None, {}, {m.NAME: bytearray(self.raw)}, {m.NAME: self.raw+b" "}, {m.NAME: self.out}):
            with self.assertRaises(ValueError):
                m.apply(bad)
        with patch.object(m, "OLD", b"if ("), self.assertRaises(ValueError):
            m.apply(tree)
        with patch.object(m, "POSTIMAGE", "bad"), self.assertRaises(ValueError):
            m.apply(tree)
        print(m.NAME, len(self.raw), m.PREIMAGE, len(self.out), m.POSTIMAGE)

    def test_remaining_guards(self):
        self.assertIn('if (!s->fresh) return "occupied";', self.tex)
        self.assertIn('t->stencil || t->set_swz) return "description";', self.tex)
        self.assertIn("s->existing = boot101_load_existing; s->fresh = unused;", self.tex)
        self.assertIn("if (load && !load_reason) boot101_sampling = t->serial;", self.desc)
        self.assertIn("st == 1 && !storage && !vf && !g_fb_redirect", self.desc)
        self.assertIn("boot101_load_pool(a, LS_BYTES)", self.tex)
        self.assertIn("boot101_load_pool(", self.data["gfx_vk_core.c"])

    def test_frontend(self):
        for src in (self.raw.decode(), self.desc):
            check(self.types + """
_Static_assert(sizeof(view_t)==16, "actual view layout");
_Static_assert(NVN_TEXTURE_SWIZZLE_R==2 && NVN_TEXTURE_SWIZZLE_G==3 &&
               NVN_TEXTURE_SWIZZLE_B==4 && NVN_TEXTURE_SWIZZLE_A==5, "NVN selectors");
_Static_assert(NVN_FORMAT_RGBA16F==41 && NVN_TEXTURE_TARGET_2D==1, "NVN target");
uint64_t g_tex_gen, g_samp_gen;
uint32_t vk_pool_gen(void);
""" + scope(src), False)

    def test_equivalent_views(self):
        check(self.model + """
constexpr bool combinations(){
    unsigned count=0;
    for(int level=0;level<3;++level) for(int layer=0;layer<3;++layer)
    for(int mask=0;mask<16;++mask){
        Trial a; a.explicit_view();
        a.v.set_levels=level!=0; a.v.nlevels=level==2;
        a.v.set_layers=layer!=0; a.v.nlayers=layer==2;
        a.v.set_format=!!(mask&1); a.v.set_target=!!(mask&2); a.v.set_swizzle=!!(mask&4);
        a.t.set_swz=!!(mask&8); a.t.swz=2|(3<<3)|(4<<6)|(5<<9);
        auto old=a.old_scope(&a.b,&a.t,&a.v,1,&a.r);
        if(a.result() || (!!old != !!(mask||level||layer)))return false;
        if(old && __builtin_strcmp(old,"override"))return false;
        ++count;
    }
    return count==144;
}
static_assert(combinations());
static_assert([]{Trial a; return !a.boot101_sample_scope(&a.b,&a.t,nullptr,1,&a.r);}());
static_assert([]{Trial a; a.t.d.samples=0; a.v.format=113; a.v.base_level=4; a.v.dsmode=1;
    a.v.swz[1]=0; return !a.result();}());
""")

    def test_harmful_and_stale(self):
        cases = {
            "override": ["v.base_level=1", "v.nlevels=2", "v.nlevels=255", "v.min_layer=1", "v.nlayers=2",
                         "v.nlayers=65535", "v.format=0", "v.format=NVN_FORMAT_RGBX16F", "v.format=42",
                         "v.target=NVN_TEXTURE_TARGET_2D_ARRAY", "v.target=NVN_TEXTURE_TARGET_3D",
                         "t.d.levels=2", "t.d.samples=4", "t.d.samples=-1", "t.L.layers=2", "t.d.depth=2",
                         "t.d.target=NVN_TEXTURE_TARGET_3D", "t.d.format=NVN_FORMAT_RGBX16F", "t.stencil=1",
                         "t.set_swz=1; a.t.swz=0", "t.set_swz=1; a.t.swz=0xfb1a",
                         "v.set_dsmode=1; a.v.dsmode=NVN_TEXTURE_DEPTH_STENCIL_MODE_DEPTH",
                         "v.set_dsmode=1; a.v.dsmode=NVN_TEXTURE_DEPTH_STENCIL_MODE_STENCIL",
                         "v.set_dsmode=1; a.v.dsmode=3"],
            "generation": ["r.tex++", "r.samp++", "r.pools++", "g_tex_gen++", "g_samp_gen++", "pools++"],
            "binding": ["b.dim=2", "b.flags=1", "b.reg=1", "b.binding=0", "b.desc=RD_STORAGE", "b.kind=RK_IMG",
                        "b.count=2", "b.samp=RS_ID", "r.observed=-1", "r.hit=1", "r.tid=0"],
            "sampler": ["r.sid=0", "r.sampler=0", "r.historical=1"],
        }
        code = self.model + """
constexpr bool channels(){
    for(int c=0;c<4;c++) for(int value=0;value<256;value++){
        Trial a; a.explicit_view(); a.v.swz[c]=value;
        if(a.denied("override") != (value!=2+c))return false;
    }
    for(int c=0;c<4;c++) for(int value=0;value<8;value++){
        Trial a; a.explicit_view(); a.t.set_swz=1;
        a.t.swz=(0xb1a & ~(7<<(3*c))) | (value<<(3*c));
        if(a.denied("override") != (value!=2+c))return false;
    }
    return true;
}
static_assert(channels());
"""
        for reason, changes in cases.items():
            for change in changes:
                code += ('static_assert([]{Trial a; a.explicit_view(); a.' + change +
                         '; return a.denied("' + reason + '");}());\n')
        check(code)

    def test_unchanged_history_gate(self):
        claim = span(self.tex, "static int boot101_claim(", "static int cpu_content_tex(")
        guard = span(self.tex, "    if (!s->first || s->existing)", "    if (!s->empty")
        check(self.types + """
struct History {
    uint64_t boot101_seen[1024]{};
""" + claim.replace("static int boot101_claim", "constexpr int boot101_claim").replace(
            "memset(boot101_seen, 255, sizeof boot101_seen);",
            "for(auto &word:boot101_seen)word=UINT64_MAX;") + """
    struct State {int first,existing,fresh;};
    constexpr const char *reason(const State *s) {
""" + guard + """
        return nullptr;
    }
    constexpr bool occupied(uint64_t prior){
        if(!boot101_claim(prior,512))return false;
        State candidate{1,0,boot101_claim(65536+512,237568)};
        auto why=reason(&candidate); return why && !__builtin_strcmp(why,"occupied");
    }
};
static_assert(History{}.occupied(65536+512), "actual overlap");
static_assert(History{}.occupied(65536), "adjacent, same 64 KiB");
static_assert(History{}.occupied(65536+(1ull<<32)), "disjoint, same bit");
static_assert(!History{}.occupied(6*65536));
""")

    def test_actual_resolver(self):
        hle = self.data["hle_nvn.c"]
        self.assertIn("memset(v, 0, sizeof(view_t))", hle)
        self.assertIn("VW(v)->base_level = base; VW(v)->nlevels = n;", hle)
        self.assertIn("VW(v)->min_layer = min; VW(v)->nlayers = n;", hle)
        self.assertIn("w->swz[0] = (uint8_t)r;", hle)
        self.assertIn("[0x29] = F(VK_FORMAT_R16G16B16A16_SFLOAT)", self.tex)
        self.assertIn("[0x71] = FX(VK_FORMAT_R16G16B16A16_SFLOAT)", self.tex)
        resolver = span(self.tex, "static VkComponentSwizzle swz_comp", "__thread VkFormat vk_view_fmt;")
        levels = span(self.tex, "uint32_t lv0 = vw && vw->set_levels", "// A block-compressed image drawn into")
        check(self.model + """
enum { VK_COMPONENT_SWIZZLE_IDENTITY, VK_COMPONENT_SWIZZLE_ZERO, VK_COMPONENT_SWIZZLE_ONE,
       VK_COMPONENT_SWIZZLE_R, VK_COMPONENT_SWIZZLE_G, VK_COMPONENT_SWIZZLE_B, VK_COMPONENT_SWIZZLE_A,
       VK_IMAGE_VIEW_TYPE_3D };
using VkComponentSwizzle=int;
struct VkComponentMapping {int r,g,b,a;};
""" + resolver.replace("static ", "constexpr ") + """
constexpr bool resolved(const view_t *vw) {
    struct {unsigned levels,layers,d,vtype;} image{1,1,1,0};
    auto im=&image; bool as_attachment=false;
""" + levels + """
    return lv0==0 && nlv==1 && ly0==0 && nly==1;
}
static_assert([]{Trial a; a.explicit_view(); VkComponentMapping fmt{};
    auto sw=sample_swizzle(&fmt,&a.t,&a.v,0);
    if(sw.r!=VK_COMPONENT_SWIZZLE_R || sw.g!=VK_COMPONENT_SWIZZLE_G ||
       sw.b!=VK_COMPONENT_SWIZZLE_B || sw.a!=VK_COMPONENT_SWIZZLE_A)return false;
    if(!resolved(nullptr)||!resolved(&a.v)||a.result())return false;
    a.v.nlevels=a.v.nlayers=0; if(!resolved(&a.v)||a.result())return false;
    a.v.base_level=a.v.min_layer=2; a.v.nlayers=4; a.v.nlevels=4;
    return resolved(&a.v) && a.denied("override");
}());
""")


if __name__ == "__main__":
    LoadView.directory = Path(sys.argv.pop(1)).resolve(strict=True)
    outcome = unittest.main(verbosity=2, exit=False).result
    print("peak child RSS KiB:", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    raise SystemExit(0 if outcome.wasSuccessful() and not outcome.skipped else 1)
