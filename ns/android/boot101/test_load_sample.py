"""Offline frontend and constant-evaluation tests for the layered LOAD patch."""

from hashlib import sha256
from pathlib import Path
import resource
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import load_sample as s
import load_texture as single
from test_load_texture import PINS, check, declarations, locked, span


EXTRA = {
    "gfx_vk_exec.c": "919f5d8d5c0adc13b1ab90e7805d50f907dec67ebeeadf107777b02fec3c5a04",
    "gfx_vk_exec_state.inc": "43cb21482d0edf742247c0a7a0111ecc7162cd04f19ff200e4aed45ff98772c3",
    "gfx_vk_quirks.h": "63c8ba66872265de3faa683cfe9181012dc5bef87aa475cab36cf73389b8d239",
    "../gfx/tex/nvn_deswizzle.h": "86d6235a44904dff8cd93157a0693f974c34db49329c75353885572ad4aa7ba2",
    "../gfx/tex/nvn_deswizzle.c": "88389bdf8f7b93db6f21fc4d092e6a7df1331b830246293459abff04b8e7c2f1",
}
ENUMS = """
enum { VK_IMAGE_LAYOUT_UNDEFINED=0, VK_IMAGE_VIEW_TYPE_2D=1, VK_IMAGE_USAGE_SAMPLED_BIT=4,
       VK_IMAGE_ASPECT_DEPTH_BIT=2, VQ_ZC_FLUSH=2 };
"""


class Sample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not hasattr(cls, "directory"):
            raise unittest.SkipTest("provide run-map01 android directory")
        cls.data = {Path(k).name: locked(cls.directory / k, v) for k, v in (PINS | EXTRA).items()}
        cls.raw = {n: (cls.directory/n).read_bytes() for n in s.PRE}
        cls.tree = cls.raw | single.apply(cls.raw)
        cls.out = s.apply(cls.tree)
        cls.tex, cls.desc = (cls.out[n].decode() for n in (s.TEX, s.DESC))
        cls.types = declarations(cls.data) + ENUMS
        cls.bind = "\n".join(cls.data["gfx_vk.h"].splitlines()[183:187]) + "\n" + span(
            cls.data["nvn_obj.h"], "typedef struct { uint8_t set_levels", "FITS(view_t,") + span(
                cls.desc, "typedef struct {\n    uint64_t epoch, gen;", "static _Thread_local boot101_resolution")

    def test_pins(self):
        self.assertEqual(s.PRE[s.TEX], single.POSTIMAGE)
        self.assertEqual(s.PRE[s.DESC], PINS[s.DESC])
        tree = self.tree | {"unrelated": b"keep"}
        self.assertEqual(s.apply(tree), self.out)
        self.assertEqual(tree, self.tree | {"unrelated": b"keep"})
        self.assertEqual(set(self.out), {s.TEX, s.DESC})
        for n in s.PRE:
            for bad in (None, self.raw, self.out, {n: self.tree[n]}, tree | {n: bytearray(tree[n])},
                        tree | {n: tree[n]+b"\n"}, tree | {n: self.out[n]}):
                with self.assertRaises(ValueError):
                    s.apply(bad)
            with patch.dict(s.POST, {n: "bad"}), self.assertRaises(ValueError):
                s.apply(tree)
            with patch.dict(s.EDITS, {n: [(b"if (", b"x")]}), self.assertRaises(ValueError):
                s.apply(tree)
            b = self.out[n]
            self.assertEqual(sha256(b).hexdigest(), s.POST[n])
            for old, new in reversed(s.EDITS[n]):
                self.assertEqual(b.count(new), 1)
                b = b.replace(new, old, 1)
            self.assertEqual(b, self.tree[n])
            print(n, len(self.out[n]), s.POST[n])

    def test_order(self):
        for marker in (s.MARK, single.MARK):
            self.assertEqual(sum(v.count(marker) for v in self.out.values()), 1)
        delta = b"".join(new.replace(old, b"", 1) for edits in s.EDITS.values() for old, new in edits).decode()
        self.assertNotRegex(delta, r"%[#0-9]*[pxX]|\b(?:vkCmd\w+|vk_pool_of|vk_buf_at|"
                            r"mem_any|nvn_dirty_protect|mtl_tex_cpu_written|fopen|fwrite|getenv|malloc)\(")
        self.assertNotIn(b"nvn_flushed", s.CHECK)
        self.assertIn("if (flush) *flush = nvn_flushed", self.tex)
        self.assertEqual(delta.count("VKLOG("), 1)
        self.assertEqual(delta.count("pkg_upload(im, t, f, 0, NULL)"), 1)
        self.assertNotRegex(delta, r"\b(?:t|im|p|b|r)->\w+\s*=(?!=)")
        self.assertLess(self.data["gfx_vk_exec.c"].index("gfx_vk_exec_passes.inc"),
                        self.data["gfx_vk_exec.c"].index("gfx_vk_exec_descriptors.inc"))
        self.assertIn("vkshader_t *sh[6]", self.data["gfx_vk_exec_state.inc"])
        self.assertIn("r == &g_treg[tid].cur && (!job || r->seq < job)", self.tex)
        self.assertIn("if (!no_cpu || t->d.target != NVN_TEXTURE_TARGET_2D) return 0;", self.tex)
        for body, tokens in (
            (self.desc, ["return g_tvc[ck].num", "vk_tex_by_id(tid,", "const boot101_resolution *load =",
                         "if (load && !load_reason)", "ii->imageView = vf ?", "if (load) boot101_sample_end",
                         "boot101_sampling = 0;", "if (im) im->last_use", "boot101_image_info info ="]),
            (self.tex, ["boot101_load_existing = im != NULL", "if (keyed) unused = boot101_claim",
                        "__atomic_exchange_n(&im->looked", "content = cpu_content_tex", "s->empty = content",
                        "else if (first) vk_tex_prepare", "boot101_load_observe(t, im"]),
            (self.tex, ["int load_seed =", "boot101_sample_check(t, im, f, 1)", "if (load_seed) {\n                const",
                        "nvn_deswizzle(&t->d, lv, ly, mem, dst, pitch)", "boot101_sample_pixels(dst, pitch, slab)",
                        "boot101_sample_check(t, im, f, 1)", "boot101_sample_compare(mem, dst)",
                        "boot101_sample_check(t, im, f, 1)", "vkCmdCopyBufferToImage(cb, sb, im->img",
                        "boot101_sample.copied = 1;"])):
            start = 0
            for token in tokens:
                start = body.index(token, start) + len(token)

    def test_frontend(self):
        # Check the real upload loop, including all early exits. No Vulkan driver is linked.
        pkg = span(self.tex, "static size_t pkg_upload_(vkimg_t *im, const tex_t *t, const vkfmt_t *f, "
                   "int track_writes, const uint64_t *since) {", "// A stand-in's image")
        check(self.types + self.bind + """
typedef struct { uint64_t off; int a,b; struct {int c,d,e,f;} s; int o[3],size[3]; } VkBufferImageCopy;
typedef struct { const char *status; unsigned counts; } boot101_upload;
boot101_upload *boot101_begin_upload(const vkimg_t *,uint64_t);
uint64_t boot101_sampling,g_tex_gen,g_tex_frame,g_pkg_raced;
uint32_t vk_pool_gen(void);
uint64_t nvn_dirty_now(void),nvn_sparse_gen(void);
int vk_sub_open(void),vk_quirk(int),packaged_tex(const tex_t *),boot101_target(const tex_t *),sparse_tex(const tex_t *);
int vk_gpu_pending(uint64_t,uint64_t),vk_ubd_overlaps(uint64_t,uint64_t),mem_any(const uint8_t *,uint64_t);
int mtl_addr(uint64_t,uint64_t,void **,uint64_t *);
const void *nvn_sparse_address_pool(uint64_t,uint64_t),*nvn_dirty_span(const void *,size_t);
int nvn_dirty_since_span(const void *,const void *,size_t,uint64_t);
int cpu_storage_gpu_written(const tex_t *),nvn_flushed(const void *,uint64_t);
const vkfmt_t *vk_fmt(int);
int vk_view_fmt,vk_view_usage;
uint32_t vk_view_layers,vk_view_nlv,vk_view_lv0,vk_view_ly0,nvn_tex_level_gobs(const nvn_texdesc *,unsigned);
VkCommandBuffer vk_upload_cmd(void);
void *vk_scratch(VkDeviceSize,VkDeviceSize,VkBuffer *,VkDeviceSize *);
void vk_tex_prepare(VkCommandBuffer,vkimg_t *),pkg_upload(vkimg_t *,const tex_t *,const vkfmt_t *,int,const uint64_t *);
#define VKLOG(...) printf(__VA_ARGS__)
#define VKRED_ONCE(...) ((void)0)
#define nvn_sparse_protect(...) ((void)0)
#define nvn_sparse_copy(...) 0
#define nvn_dirty_protect(...) ((void)0)
#define pkg_hash(...) 0
#define nvn_tex_level_slice(...) 0
#define bc_decode(...) ((void)0)
#define boot101_rgba(...) 0
#define vkCmdCopyBufferToImage(...) ((void)0)
enum { NVN_FORMAT_RGBA8=1,NVN_FORMAT_RGBA8_SRGB,NVN_FORMAT_BGRA8 };
""" + self.data["nvn_deswizzle.h"].split('#include "../nvn/nvn_tex.h"')[1] + s.STATE.decode() +
              span(self.tex, "static int boot101_load_target", "static unsigned boot101_load_quota") +
              s.CHECK.decode() + pkg + s.SCOPE.decode() + """
_Static_assert(sizeof(boot101_sample_state)<=128, "bounded sample TLS");
typedef struct { int imageView; } II;
typedef struct {uint64_t key;} Shader;
struct {Shader *sh[6];} S;
boot101_resolution *boot101_collect;
int boot101_target_pair(uint64_t,uint64_t),g_fb_redirect;
void site(const tex_t *t, const view_t *v, int st, int vf, int storage, const dmsv_bind *b,
          uint64_t boot101_gen, II *ii, vkimg_t *im, int first, int unused, int boot101_load_existing, int content) {
""" + s.ARM.decode() + s.SNAP.decode() + s.END.decode() + "}\n")

    def test_scope(self):
        scope = s.SCOPE.decode().split("static const char *boot101_sample_scope", 1)[1]
        check(self.types + self.bind + """
#define __atomic_load_n(p,o) (*(p))
struct Trial {
    uint64_t g_tex_gen=1,g_samp_gen=2;
    constexpr uint32_t vk_pool_gen(){return 3;}
    dmsv_bind b{RK_TEX,RD_SAMPLED,1,0,1,1,0,RS_TEX};
    tex_t t{}; view_t v{};
    boot101_resolution r{1,2,3,420,260,1,0,0,1};
    constexpr const char *boot101_sample_scope""" + scope + """
    constexpr auto result(){return boot101_sample_scope(&b,&t,&v,1,&r);}
};
static_assert(Trial{}.result()==nullptr);
""" + "".join('static_assert([]{Trial a; a.'+expr+'; return a.result()!=nullptr;}());\n'
              for expr in ("b.kind=RK_IMG", "b.desc=RD_STORAGE", "b.reg=1", "b.dim=3", "b.flags=1",
                           "b.samp=RS_ID", "b.count=0", "b.binding=0", "r.tid=0", "r.sid=0", "r.sampler=0",
                           "r.hit=1", "r.historical=1", "r.observed=-1", "r.tex++", "r.samp++", "r.pools++",
                           "g_tex_gen++", "t.set_swz=1", "t.stencil=1", "v.set_layers=1", "v.set_levels=1",
                           "v.set_format=1", "v.set_target=1", "v.set_swizzle=1", "v.set_dsmode=1")), True)

    def test_guard(self):
        state = span(s.STATE.decode(), "enum { LS_BYTES", "static _Thread_local")
        check_fn = span(s.CHECK.decode(), "static const char *boot101_sample_check", "// The original")
        check_fn = check_fn.replace("static ", "constexpr ").replace("(uintptr_t)chunk", "chunk")
        check_fn = check_fn.replace("void *chunk = NULL;", "uintptr_t chunk = 0;")
        check_fn = check_fn.replace("strcmp(", "__builtin_strcmp(")
        code = self.types.replace("uint8_t *mem;", "uintptr_t mem;") + state + """
#define __atomic_load_n(p,o) (*(p))
struct Trial {
    pool_t pool{MAGIC('P','O','O','L'),34,0x100000,0x100000,nullptr,0};
    tex_t t{}; vkimg_t im{}; vkfmt_t f{}; vkpool_t p{};
    boot101_sample_state boot101_sample{};
    unsigned boot101_sampling=5, boot101_sample_current=1, g_tex_gen=6, g_samp_gen=7;
    unsigned gen=8,fail=0,queries=0;
    constexpr Trial() {
        t.serial=5; t.pool=&pool; t.off=512; t.mem=pool.mem+512;
        im.layout=VK_IMAGE_LAYOUT_GENERAL; im.usage=2;
        im.target=NVN_TEXTURE_TARGET_2D; im.vtype=VK_IMAGE_VIEW_TYPE_2D;
        p.lo=p.base=pool.mem; p.hi=p.end=p.lo+pool.size; p.serial=9;
        p.buf=1; p.zero_copy=1; p.flags=34; p.boff=512;
        auto &s=boot101_sample;
        s.image=&im; s.serial=5; s.gen=6; s.samp=7; s.pools=8;
        s.first=s.fresh=s.enabled=s.empty=s.initial=1;
    }
    constexpr bool vk_sub_open(){return fail!=1;}
    constexpr unsigned vk_pool_gen(){return gen;}
    constexpr bool packaged_tex(const tex_t *){return fail==2;}
    constexpr bool boot101_load_target(const tex_t *,const vkimg_t *,const vkfmt_t *){return fail!=3;}
    constexpr const char *boot101_load_mapping(const tex_t *,const vkimg_t *,const char **flush){
        if(flush) throw 1;
        return fail==4?"pending":fail==5?"deferred":fail==6?"gpu_alias":fail==7?"owned":"endpoints";
    }
    constexpr int nvn_deswizzle_geom(const nvn_texdesc *,int,int,unsigned *row,unsigned *rows,
                      unsigned *z,uint64_t *base,unsigned *th,unsigned *td,unsigned *bpb){
        *row=1824; *rows=128; *z=1; *base=0; *th=4; *td=0; *bpb=8; return fail==8;
    }
    constexpr int nvn_tex_level_gobs(const nvn_texdesc *,int){return fail==9?28:29;}
    constexpr const vkpool_t *boot101_load_pool(uint64_t a,uint64_t n){
        if(a!=t.mem || n!=237568) throw 1;
        ++queries; if(fail==10) gen++; return fail==11?nullptr:&p;
    }
    constexpr int vk_quirk(int){return fail==12;}
    constexpr bool mtl_addr(uint64_t a,uint64_t n,uintptr_t *lo,uint64_t *off){
        if(a!=t.mem||n!=237568)throw 1;
        *lo=p.lo; *off=512+(fail==13); return fail!=14;
    }
    constexpr const void *nvn_dirty_span(uintptr_t,size_t){return fail==15?nullptr:&p;}
    constexpr bool nvn_dirty_since_span(const void *,uintptr_t,size_t,uint64_t){
        if(fail==16)g_tex_gen++; return fail==17;
    }
""" + check_fn + """
    constexpr auto run(int again=0){return boot101_sample_check(&t,&im,&f,again);}
};
static_assert([]{Trial a; return !a.run() && !a.run(1) && a.queries==2 && a.boot101_sample.offset==1024;}());
"""
        cases = {
            "registration": ["boot101_sample_current=0", "boot101_sampling++", "t.serial++", "fail=1"],
            "generation": ["g_tex_gen++", "g_samp_gen++"], "pool_changed": ["gen++", "fail=10"],
            "reuse": ["boot101_sample.first=0", "boot101_sample.existing=1"],
            "occupied": ["boot101_sample.fresh=0"], "disabled": ["boot101_sample.enabled=0"],
            "tracked": ["fail=2", "im.packaged=1", "im.pkg_sparse=1", "boot101_sample.empty=0"],
            "layout_state": ["im.layout=0", "im.usage=0", "boot101_sample.initial=0"],
            "description": ["fail=3", "im.target=0", "t.set_swz=1", "im.vtype=0"],
            "history": ["im.rt_last=1", "im.fb_twin=&a.im", "im.bc_draw=&a.im", "im.last_use=1"],
            "pending": ["fail=4"], "deferred": ["fail=5"], "gpu_alias": ["fail=6"], "owned": ["fail=7"],
            "geometry": ["fail=8", "fail=9"], "pool_unavailable": ["fail=11"], "lazy": ["p.lazy=1"],
            "nested": ["p.has_inner=1"], "shadow": ["p.shadow=&byte"],
            "backing": ["p.buf=0", "p.zero_copy=0", "p.serial=0", "p.left=1"],
            "coherence": ["p.noncoherent=1", "fail=12"],
            "pool_range": ["p.base++", "p.end--", "p.hi=a.t.mem+233472", "p.flags=33", "p.lo=a.t.mem+1"],
            "offset": ["p.boff=UINT64_MAX", "fail=13", "fail=14"],
            "span_changed": ["fail=15"], "changed": ["fail=16"], "dirty": ["fail=17"],
            "rebound": ["p.serial++", "p.buf++", "p.boff++", "boot101_sample.span=&a.im"],
        }
        for why, changes in cases.items():
            for change in changes:
                code += ('static_assert([]{Trial a; uint8_t byte=0; if(a.run())return false; a.' + change +
                         '; return !__builtin_strcmp(a.run(1),"' + why + '");}());\n')
        check(code, True)

    def test_lifetime(self):
        state = span(s.STATE.decode(), "enum { LS_BYTES", "static _Thread_local")
        end = s.CHECK.decode().split("// view returned to this descriptor may take the existing one-shot upload.")[1]
        end = end.replace("void boot101_sample_end", "constexpr void boot101_sample_end")
        end = end.replace("static unsigned seen[2];", "")
        check(self.types + state + """
#define __atomic_load_n(p,o) (*(p))
#define __atomic_fetch_add(p,n,o) ((*(p))++)
#define VKLOG(...) (logs++,seed=match && s->copied)
struct Trial {
    int vk_view_fmt=97,vk_view_lv0=0,vk_view_ly0=0,vk_view_layers=1,vk_view_nlv=1,vk_view_usage=4;
    unsigned seen[2]={},logs=0,uploads=0,fail=0,seed=0;
    boot101_sample_state boot101_sample{};
    tex_t t{}; vkimg_t im{}; vkfmt_t f{};
    constexpr Trial(){t.serial=4; arm();}
    constexpr void arm(){
        boot101_sample.serial=4; boot101_sample.image=&im;
        boot101_sample.first=boot101_sample.fresh=1;
    }
    constexpr const vkfmt_t *vk_fmt(int){return &f;}
    constexpr const char *boot101_sample_check(const tex_t *,const vkimg_t *,const vkfmt_t *,int){
        if(boot101_sample.gen!=1||boot101_sample.samp!=2||boot101_sample.pools!=3)throw 1;
        return fail==1?"changed":nullptr;
    }
    constexpr void pkg_upload(vkimg_t *i,const tex_t *a,const vkfmt_t *b,int track,const uint64_t *since){
        if(i!=&im || a!=&t || b!=&f || track || since || !boot101_sample.active)throw 1;
        ++uploads; if(fail!=2)boot101_sample.copied=1;
    }
""" + end + """
    constexpr void run(int view=1,const char *why=nullptr){boot101_sample_end(&t,&im,view,1,2,3,why);}
};
static_assert([]{Trial a; a.run(); if(!a.seed || a.boot101_sample.image)return false;
                 a.run(); return !a.seed && a.uploads==1 && !a.boot101_sample.active;}());
static_assert([]{Trial a; a.fail=2; a.run(); return !a.seed && a.uploads==1 && !a.boot101_sample.active;}());
static_assert([]{Trial a; a.run(0); a.arm(); a.run(1,"binding"); return !a.uploads && !a.seed;}());
static_assert([]{Trial a; a.fail=1; for(int i=0;i<50;++i){a.arm();a.run();a.run();}
                 return !a.uploads && !a.seed && a.logs==32;}());
""" + "".join("static_assert([]{Trial a; a."+expr+"; a.run();return !a.seed && !a.uploads;}());\n"
              for expr in ("vk_view_lv0++", "vk_view_ly0++", "vk_view_layers++", "vk_view_nlv++",
                           "vk_view_usage=0", "vk_view_fmt++", "boot101_sample.image=nullptr", "t.serial++")), True)

    def test_pixels_and_layout(self):
        funcs = span(self.data["nvn_deswizzle.c"], "static uint32_t gob_off", "static uint32_t mip")
        funcs = funcs.replace("static uint32_t gob_off", "constexpr uint32_t gob_off").replace(
            "uint64_t nvn_bl_offset", "constexpr uint64_t nvn_bl_offset")
        methods = s.STATE.decode().split("// Little-endian")[1]
        methods = methods[methods.index("static const char *boot101_sample_pixels"):]
        methods = methods.replace("static const char *", "constexpr const char *").replace("memcmp(", "__builtin_memcmp(")
        code = self.types + span(s.STATE.decode(), "enum { LS_BYTES", "typedef struct") + funcs + methods + """
constexpr bool pixels(int mode) {
    uint8_t b[LS_USED+32]={};
    b[LS_USED+1]=0x3c; b[LS_USED+7]=0x3c;
    if(mode) b[1]=0x38;
    if(mode>=2) b[7]=0x3c;
    if(mode==3) b[LS_USED-3]=0x7c;
    if(mode==4) b[LS_USED-3]=0xff;
    if(mode==5) b[LS_USED-1]=0xbc;
    if(mode==6) b[LS_USED-1]=0x40;
    auto x=boot101_sample_pixels(b,LS_PITCH,LS_USED);
    return mode==2 ? !x : x && !__builtin_strcmp(x,mode<2?"empty":mode<5?"nonfinite":"alpha_range");
}
constexpr bool compare() {
    uint8_t a[LS_BYTES]={},b[LS_USED]={};
    auto last=nvn_bl_offset(1808,127,0,1856,128,4,0);
    a[nvn_bl_offset(1824,127,0,1856,128,4,0)]=1;
    a[last+15]=1; b[LS_USED-1]=1;
    if(boot101_sample_compare(a,b))return false;
    a[last+15]=0;
    return boot101_sample_compare(a,b)!=nullptr;
}
static_assert(compare());
static_assert(boot101_sample_pixels(nullptr,1824,233472)!=nullptr);
static_assert([]{uint8_t a[8]={}; return boot101_sample_pixels(a,1856,233472) &&
      boot101_sample_pixels(a,1824,237568) && boot101_sample_pixels(a,1824,233471);}());
""" + "".join(f"static_assert(pixels({i}));\n" for i in range(7))
        p = subprocess.run(["/usr/bin/clang", "-x", "c++", "-std=gnu++20", "-Werror",
                            "-fconstexpr-steps=5000000", "-fsyntax-only", "-"], input=code,
                           capture_output=True, text=True, timeout=25)
        self.assertEqual(p.returncode, 0, p.stderr[:1600])


if __name__ == "__main__":
    Sample.directory = Path(sys.argv.pop(1)).resolve(strict=True)
    outcome = unittest.main(verbosity=2, exit=False).result
    print("peak child RSS KiB:", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    raise SystemExit(0 if outcome.wasSuccessful() and not outcome.skipped else 1)
