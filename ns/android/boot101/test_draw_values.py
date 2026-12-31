"""Run with the run-onepad01 Android source directory. No executable is produced."""

from hashlib import sha256
import importlib.util
from pathlib import Path
import re
import subprocess
import sys
import unittest


def load_values():
    path = Path(__file__).resolve().with_name("draw_values.py")
    spec = importlib.util.spec_from_file_location("draw_values", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VALUES = load_values()
POST = {
    VALUES.PASSES: "d3a1307da43f43754d2f87dd01fa25497acb546e0f680599796f2c6025e50609",
    VALUES.DRAWS: "f5d8a56c3d6b4c907e8cc9d094019fa3bea98943ac22269f75a19335e1d36226",
    VALUES.PIPELINES: "0e432c8bdc75d5229d34e0bead8a29b0edecf4c291d85ad5d26332a7f05221a8",
}


def section(source, start, stop):
    begin = source.index(start)
    return source[begin:source.index(stop, begin)]


def check(source, *flags):
    job = subprocess.run(["clang", "-fsyntax-only", "-fno-modules", "-Werror", "-Wformat", *flags, "-"],
                         input=source, text=True, capture_output=True, timeout=8)
    if job.returncode:
        raise AssertionError(job.stderr)


TYPES = r"""
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
typedef uint64_t VkImage, VkDescriptorSetLayout, VkDescriptorSet;
typedef struct { float x,y,width,height,minDepth,maxDepth; } VkViewport;
typedef struct { struct { int x,y; } offset; struct { unsigned width,height; } extent; } VkRect2D;
typedef struct { uint64_t img; int layout,nvn_format; } vkimg_t;
typedef struct { int kind,desc,reg; unsigned binding; } dmsv_bind;
typedef struct { uint64_t key; int nbind,ndyn; const dmsv_bind *b; unsigned dyn[96]; } vkshader_t;
typedef struct { int stage,index; uint64_t addr,size; } p_bind_buf;
typedef struct { uint64_t buffer,offset,range; } descriptor;
typedef struct { uint64_t lo,hi,buf,boff; int lazy,flags,has_inner; uint64_t base,end; } vkpool_t;
typedef struct {
    const vkshader_t *s; uint64_t epoch,ubo,ubd,bind,pool,set;
    int ncb; unsigned ci[1],cpos[1],dofs[96]; descriptor cd[1];
} set_memo_t;
typedef struct {
    uint64_t epoch,gen,view;
    unsigned tid,nvn,view_format,nlevels,nlayers,level,layer;
} boot101_image_info;
typedef struct { uint64_t tex; int tid; boot101_image_info image; } boot101_resolution;
typedef struct {
    uint64_t set; const void *memo; const char *constant,*texture,*reason;
    uint64_t epoch; boot101_resolution resolution;
} boot101_binding;
enum { TVC = 4096 };
typedef struct {
    uint64_t epoch,gen; int tid,dim,arr,num,sc; uint64_t v; vkimg_t *im; unsigned lv0,nlv,ly0,nly;
} cache_view;
typedef struct { int pass_open,prog_ok; unsigned pass_w,pass_h; const void *prog; vkshader_t *sh[6]; p_bind_buf ubo[2][2]; } state;
typedef struct { uint64_t draws,passes,skip_prog; } stats;
typedef struct {
    uint64_t key[2]; unsigned front,cull,dt,df,st,debug_mode,ncol,wmask[8],raster_discard,blend_en;
    struct { unsigned src,dst,eq; } bl[8];
} pipeline;
enum { RK_CBUF=1, RD_UBO=2, NVN_MEMORY_POOL_FLAGS_VIRTUAL=512, NVN_MEMORY_POOL_FLAGS_PHYSICAL=256,
       NVN_MEMORY_POOL_FLAGS_CPU_NO_ACCESS=1, NVN_MEMORY_POOL_FLAGS_GPU_NO_ACCESS=8, NVN_MEMORY_POOL_FLAGS_SHADER_CODE=64,
       NVN_MEMORY_POOL_FLAGS_CPU_CACHED=4, NVN_MEMORY_POOL_FLAGS_CPU_UNCACHED=2,
       VK_IMAGE_LAYOUT_GENERAL=1, VK_ATTACHMENT_LOAD_OP_CLEAR=1, VK_ATTACHMENT_LOAD_OP_LOAD=0,
       VK_FORMAT_R16G16B16A16_UNORM=91, VK_FORMAT_B8G8R8A8_UNORM=44, VK_FORMAT_R8G8B8A8_UNORM=37,
       VK_FORMAT_B8G8R8A8_SRGB=50, VK_FORMAT_R8G8B8A8_SRGB=43 };
"""

STUBS = r"""
#define VKLOG(...) fprintf(stderr, __VA_ARGS__)
typedef struct { const void *prog; int stages; } p_bind_program;
int prog_key(const void *, unsigned, uint8_t *);
uint64_t key64(uint8_t *);
vkshader_t *vk_shader(uint64_t,int);
void shader_dump(const void *,unsigned,uint64_t);
vkimg_t g_s0_image;
stats g_vkst;
state S;
uint64_t g_tex_frame, g_set_epoch, g_ubd_gen, g_bind_gen[2], g_ubo_gen[2], g_cmd_gen;
int g_bc_stale, g_dbg_draw_live;
struct { struct { struct { uint64_t minUniformBufferOffsetAlignment; } limits; } props; } V;
struct { unsigned colorAttachmentCount,layerCount; VkRect2D renderArea; } P_ri;
struct { int imageView,resolveImageView,loadOp,storeOp; struct { struct { float float32[4]; } color; } clearValue; } P_ca[8];
struct { vkimg_t *im; unsigned fmt,lv,ly,layers,w,h; } P_att[8];
cache_view g_tvc[TVC];
int boot101_texture_current(const boot101_binding *);
int mtl_addr(uint64_t,uint64_t,void **,uint64_t *);
void vk_ubd_read(uint64_t,uint64_t,uint8_t *);
struct { VkViewport vp; VkRect2D sc; uint64_t gen,lay,sets[5]; unsigned nsets,ndofs,dofs[288]; } g_bc;
const set_memo_t *g_smemo[2];
uint32_t vk_pool_gen(void);
const vkpool_t *vk_pool_of(uint64_t, uint64_t);
int nvn_sparse_address_pool(uint64_t, uint64_t);
int vk_ubd_overlaps(uint64_t, uint64_t);
unsigned bfac(unsigned);
unsigned bop(unsigned);
const boot101_binding *boot101_lookup(const vkshader_t *,int,VkDescriptorSet);
static void boot101_value_texture(const boot101_binding *fragment, uint64_t ticket, unsigned draw) {}
"""

CASES = r"""
constexpr bool routes() {
    Replay replay{};
    replay.boot101_frame.active = 1;
    replay.boot101_frame.previous = 1799;
    replay.g_tex_frame = replay.boot101_frame.frame = 11;
    replay.boot101_frame.draws = replay.g_vkst.draws = replay.boot101_values.draws = 333;
    if (replay.boot101_value_ticket() != 1800 || replay.boot101_value_draw()) return false;
    replay.boot101_frame.passes = replay.g_vkst.passes = 2;
    for (unsigned number = 1; number <= 25; ++number) {
        ++replay.boot101_frame.draws;
        ++replay.g_vkst.draws;
        replay.prepare(number == 1, number == 2 ? 3 : 2);
        if (replay.boot101_value_draw() != (number <= 24 ? number : 0)) return false;
        if (number == 2) {
            if (replay.boot101_frame.colors[0].later_write) return false;
            replay.boot101_note(&replay.images[2], BOOT101_CLEAR);
        }
    }
    const auto &color = replay.boot101_frame.colors[0];
    if (color.first_pair != 1 || !color.later_clear || !color.later_write || !replay.boot101_values.overflow ||
        replay.boot101_values.rows[0].pass != 2 || replay.boot101_values.rows[1].slots[0].image != 2) return false;
    replay.boot101_frame.previous = 2099;
    if (replay.boot101_value_ticket() != 2100) return false;
    ++replay.g_tex_frame;
    if (replay.boot101_value_ticket() || replay.boot101_value_draw()) return false;
    --replay.g_tex_frame;
    replay.boot101_frame.active = 0;
    if (replay.boot101_value_ticket()) return false;
    replay.boot101_frame.active = 1;
    for (uint64_t ticket = 1; ticket <= 4000; ++ticket) {
        replay.boot101_frame.previous = ticket-1;
        if (bool(replay.boot101_value_ticket()) != (ticket == 1800 || ticket == 2100)) return false;
        if (replay.boot101_skip_window() != (ticket == 605)) return false;
        if (replay.boot101_sample(ticket) != (ticket == 3 || ticket == 600 || ticket == 1800 ||
            ticket == 2100 || ticket == 2400 || ticket == 3600)) return false;
    }
    return true;
}
static_assert(routes());
static_assert(sizeof(Replay::boot101_values) < 8192);
constexpr bool skips() {
    Replay replay{};
    replay.boot101_frame.previous = 604;
    replay.boot101_bind.observed = 1;
    replay.boot101_bind.mask = 17;
    replay.boot101_bind.count = 3;
    replay.boot101_bind.keys[0] = replay.boot101_bind.keys[1] = 7;
    replay.boot101_bind.stages[0] = 1;
    replay.boot101_bind.stages[1] = -1;
    replay.boot101_value_skip();
    replay.boot101_bind.frame = 2;
    for (int number=0; number<7; ++number) replay.boot101_value_skip();
    auto &entry = replay.boot101_values.skips[0];
    return replay.boot101_values.seen == 4 && entry.valid && entry.stages == 2 && entry.mask == 17 &&
           entry.zero == 1 && entry.missing == 1 && !replay.boot101_values.skips[1].valid;
}
static_assert(skips());
"""

CPU_MOCK = r"""
#define __atomic_load_n(pointer, order) (*(pointer))
#define vk_ubd_read(address,length,destination) read_values(values,length)
#define strcmp __builtin_strcmp
struct Constant {
    uint64_t g_set_epoch, g_ubo_gen[2], g_ubd_gen, g_bind_gen[2];
    state S;
    const set_memo_t *g_smemo[2];
    struct { struct { struct { uint64_t minUniformBufferOffsetAlignment; } limits; } props; } V;
    struct { unsigned ndofs, dofs[288]; } g_bc;
    vkpool_t pool;
    int mode, reads;
    constexpr void read_values(float *values, uint64_t bytes) {
        ++reads;
        if (bytes != (S.sh[0] ? 16 : 12)) ++reads;
        if (mode == 10) values[2] = __builtin_nanf("");
        if (mode == 11) values[3] = __builtin_inff();
    }
    constexpr bool mtl_addr(uint64_t addr,uint64_t,void **mapping,uint64_t *offset) {
        *mapping = &pool;
        *offset = addr-pool.lo+(mode == 9);
        return mode != 8;
    }
    constexpr int vk_gpu_pending(uint64_t,uint64_t) { return mode == 1 || (mode == 35 && reads); }
    constexpr int vk_ubd_overlaps(uint64_t,uint64_t) { return mode == 2 || (mode == 36 && reads); }
    constexpr int nvn_sparse_address_pool(uint64_t,uint64_t) { return mode == 3; }
    constexpr unsigned vk_pool_gen() { return mode == 4 || (mode == 12 && reads); }
    constexpr const void *tracking() { return mode == 5 || (mode == 37 && reads) ? nullptr : &pool; }
    constexpr const vkpool_t *vk_pool_of(uint64_t,uint64_t) { return mode == 6 ? nullptr : &pool; }
"""
CPU_CHECKS = r"""
};
constexpr bool check_constants(unsigned stage, int mode, const char *expected, int count) {
    Constant probe{};
    probe.mode = mode;
    probe.pool = {4096,8192,10,512,0,4,0,4096,8192};
    probe.V.props.limits.minUniformBufferOffsetAlignment = 256;
    dmsv_bind reflection{RK_CBUF,RD_UBO,(int)stage,stage+1};
    vkshader_t shader{};
    shader.b = &reflection;
    shader.ndyn = shader.nbind = shader.dyn[0] = 1;
    probe.S.sh[stage] = &shader;
    probe.S.ubo[stage][stage] = {(int)stage,(int)stage,4352,64};
    set_memo_t memo{};
    memo.s = &shader;
    memo.set = memo.ncb = 1;
    memo.cd[0] = {10,512,64};
    memo.dofs[0] = 768;
    probe.g_smemo[stage] = &memo;
    probe.g_bc.ndofs = 2;
    probe.g_bc.dofs[stage] = 768;
    boot101_binding binding{1,&memo,"bound",nullptr,nullptr};
    unsigned at[] = {0,1,2};
    float values[4] = {};
    if (mode == 7) ++probe.g_bc.dofs[stage];
    if (mode == 13) ++probe.S.ubo[stage][stage].addr;
    if (mode == 14) probe.S.ubo[stage][stage].size = 11;
    if (mode == 15) probe.pool.has_inner = 1;
    if (mode == 16) memo.cd[0].buffer = 11;
    if (mode == 17) memo.cpos[0] = 96;
    if (mode == 18) ++memo.epoch;
    if (mode == 19) probe.S.ubo[stage][stage].addr = UINT64_MAX - 15;
    if (mode == 20) binding.constant = "zero";
    if (mode == 21) probe.pool.flags = 256;
    if (mode == 22) { shader.dyn[0] = 0; memo.cpos[0] = 255; memo.cd[0].offset = 768; }
    if (mode == 23) ++probe.g_ubo_gen[stage];
    if (mode == 24) binding.memo = nullptr;
    if (mode == 25) ++probe.pool.boff;
    if (mode == 26) ++probe.pool.lo;
    if (mode == 27) probe.pool.flags = 1;
    if (mode == 28) probe.pool.flags = 8;
    if (mode == 29) probe.pool.flags = 64;
    if (mode == 30) probe.pool.lazy = 1;
    if (mode == 31) --probe.pool.end;
    if (mode == 32) probe.pool.hi = 4360;
    if (mode == 33) probe.pool.flags = 0;
    if (mode == 34) probe.pool.flags = 6;
    if (mode == 38) probe.pool.flags = 2;
    if (mode == 39) ++memo.cd[0].range;
    if (mode == 40) ++memo.ncb;
    if (mode == 41) ++memo.ubd;
    if (mode == 42) ++reflection.binding;
    const char *status = probe.boot101_cpu(&binding,stage,at,values);
    return !strcmp(expected,status) && probe.reads == count;
}
constexpr bool all_constants() {
    const char *reasons[] = {
        "cpu","gpu_pending","deferred","sparse","pool_generation","untracked","pool_unavailable",
        "dynamic_offset","no_mapping","mapping_mismatch","nonfinite","nonfinite","changed_after",
        "misaligned","short_binding","pool_alias","buffer_mismatch","dynamic_index","submission",
        "address_range","zero_buffer","special_pool","cpu","bind_generation","no_current_memo",
        "pool_offset","misaligned","cpu_no_access","gpu_no_access","shader_pool","pool_unavailable",
        "chunk_bounds","chunk_bounds","cpu_mode","cpu_mode","pending_after","update_after",
        "changed_after","cpu","descriptor_range","constant_count","update_generation","reflection_slot"
    };
    for (unsigned stage=0; stage<2; ++stage) {
        for (int mode=0; mode<43; ++mode) {
            const char *expected = mode == 11 && stage ? "cpu" : reasons[mode];
            if (!check_constants(stage,mode,expected,mode == 0 || mode == 22 ||
                                 (mode >= 10 && mode <= 12) || (mode >= 35 && mode <= 38))) return false;
        }
    }
    return true;
}
static_assert(all_constants());
"""


ALPHA_SETUP = r"""
#define __atomic_load_n(pointer, order) (*(pointer))
#define strcmp __builtin_strcmp
struct Alpha {
    uint64_t g_tex_gen;
    struct { unsigned passes; } boot101_values;
    struct boot101_color { unsigned id; };
    struct { unsigned passes; boot101_color colors[2]; } boot101_frame;
    enum { BOOT101_VALUE_LIMIT = 24 };
    constexpr unsigned boot101_value_ticket() { return 1800; }
    constexpr bool boot101_texture_current(const boot101_binding *fragment) { return fragment->set != 0; }
    cache_view g_tvc[TVC];
"""

ALPHA_CHECKS = r"""
};
constexpr bool alpha_route() {
    Alpha replay{};
    vkimg_t primary{1,1,42}, other{2,1,42};
    replay.g_tex_gen = 8;
    replay.boot101_frame.passes = 3;
    replay.P_ri.layerCount = 1;
    replay.P_ri.renderArea.extent = {1280,720};
    replay.P_att[0] = {&primary,91,0,0,1,1280,720};
    auto &attachment = replay.P_ca[0];
    attachment.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
    replay.boot101_alpha_begin(&replay.boot101_frame.colors[0], 0);
    auto *entry = replay.boot101_alpha_slot(0);
    if (!entry || entry->pass != 3 || entry->image != 1 || entry->nvn != 42 || !entry->full ||
        entry->initial != 0 || strcmp(replay.boot101_alpha_start(entry),"clear")) return false;
    entry->writes |= 7;
    replay.boot101_alpha_clear(0,7,1,replay.P_ri.renderArea);
    if (entry->alpha_clears || entry->clear_mask != 7 || entry->writes != 7) return false;
    replay.boot101_alpha_clear(0,15,0.5f,replay.P_ri.renderArea);
    if (entry->alpha_clears != 1 || entry->last != 0.5f || !entry->last_full) return false;
    replay.boot101_frame.passes = 4;
    replay.P_att[0].im = &other;
    attachment.loadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
    replay.boot101_alpha_begin(&replay.boot101_frame.colors[1], 0);
    auto *next = replay.boot101_alpha_slot(0);
    if (!next || !strcmp(replay.boot101_alpha_start(next),"clear")) return false;
    next->load = 2;
    if (strcmp(replay.boot101_alpha_start(next),"discard_or_other")) return false;
    next->load = 1;
    next->initial = __builtin_nanf("");
    if (strcmp(replay.boot101_alpha_start(next),"nonfinite")) return false;
    next->format = 0;
    if (strcmp(replay.boot101_alpha_start(next),"format")) return false;
    boot101_binding fragment{};
    fragment.set = 1;
    fragment.epoch = 77;
    fragment.texture = "real";
    fragment.resolution = {8,405,{77,8,55,405,42,91,1,1,0,0}};
    auto &view = replay.g_tvc[(405u * 2654435761u ^ 97u) % TVC];
    view = {77,8,405,1,0,0,0,55,&primary,0,1,0,1};
    const Alpha::boot101_attachment *source = nullptr;
    if (strcmp(replay.boot101_alpha_source(&fragment,4,&source),"matched") || source != entry) return false;
    source = nullptr;
    view.im = &other;
    if (strcmp(replay.boot101_alpha_source(&fragment,4,&source),"feedback") || source) return false;
    view.im = &primary;
    ++view.v;
    if (strcmp(replay.boot101_alpha_source(&fragment,4,&source),"view_cache") || source) return false;
    --view.v;
    ++entry->layer;
    if (strcmp(replay.boot101_alpha_source(&fragment,4,&source),"subresource") || source) return false;
    --entry->layer;
    ++entry->generation;
    if (strcmp(replay.boot101_alpha_source(&fragment,4,&source),"image_generation") || source) return false;
    for (int index=0; index<23; ++index) replay.boot101_alpha_begin(&replay.boot101_frame.colors[1],0);
    return replay.boot101_alpha.count == 24 && replay.boot101_alpha.overflow &&
           !strcmp(replay.boot101_alpha_source(&fragment,4,&source),"capacity_or_slot") && !source;
}
static_assert(alpha_route());
"""


class DrawValues(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not hasattr(cls, "directory"):
            raise unittest.SkipTest("supply run-onepad01/source/nxnative/dm/android")
        cls.tree = {name: (cls.directory / name).read_bytes() for name in POST}
        result = VALUES.apply(cls.tree)
        cls.passes = result[VALUES.PASSES].decode()
        cls.pipelines = result[VALUES.PIPELINES].decode()
        cls.draws = result[VALUES.DRAWS].decode()

    def test_locks(self):
        supplied = dict(self.tree, extra=b"separate")
        before = supplied.copy()
        result = VALUES.apply(supplied)
        self.assertEqual(supplied, before)
        self.assertEqual({name: sha256(data).hexdigest() for name, data in result.items()}, POST)
        for name in POST:
            for replacement in (result[name], self.tree[name] + b"\n", bytearray(self.tree[name]), None):
                with self.assertRaises(ValueError):
                    VALUES.apply({**supplied, name: replacement})
            with self.assertRaises(ValueError):
                VALUES.apply({key: data for key, data in supplied.items() if key != name})

    def test_contract(self):
        old_draws = self.tree[VALUES.DRAWS].decode()
        self.assertEqual(re.findall(r"vkCmd\w+\(.*?;", old_draws), re.findall(r"vkCmd\w+\(.*?;", self.draws))
        self.assertEqual(self.draws.count("boot101_value_texture(fragment, boot101_value_ticket(), boot101_value_draw());"), 1)
        self.assertLess(self.draws.rindex("vkCmdBindDescriptorSets("), self.draws.index("boot101_value_texture("))
        self.assertIn("if (fragment) {", VALUES.OBSERVE)
        self.assertIn("!record->checked && boot101_target_pair", VALUES.OBSERVE)
        self.assertIn("boot101_value_report(number, 0)", self.passes)
        self.assertIn("boot101_value_report(number, matched.events & BOOT101_TARGET ? image : 0)", self.passes)
        for part in (VALUES.VALUES, VALUES.CPU, VALUES.OBSERVE, VALUES.OUTPUT, VALUES.PREPARE, VALUES.SKIP,
                     VALUES.ALPHA, VALUES.LINK, VALUES.UNCHECKED):
            self.assertNotRegex(part, r"%p|vkCmd|vkWait|vm_read_overwrite|process_vm|getenv\(|fopen\(|->addr, .*VKLOG")
        self.assertEqual(VALUES.CPU.count("vk_ubd_read("), 1)
        self.assertIn("boot101_alpha_clear(0, c->mask, c->rgba[3], r)", self.passes)
        self.assertIn("boot101_alpha_clear((unsigned)c->index, 15u, c->rgba[3], r.rect)", self.passes)
        self.assertIn("boot101_alpha_begin(boot101_note(", self.passes)
        self.assertIn("attachment->writes |= k.wmask[slot]", self.draws)
        self.assertIn("view=unknown reason=%s", self.draws)
        self.assertNotIn('return "unknown";', VALUES.CPU)
        self.assertEqual(re.findall(r"vkCmd\w+\(.*?;", self.tree[VALUES.PASSES].decode()),
                         re.findall(r"vkCmd\w+\(.*?;", self.passes))

    def test_c_fragments(self):
        observers = section(self.passes, "enum { BOOT101_TARGET", "static void lin_back")
        binding = section(self.pipelines, "static _Thread_local struct", "typedef struct {")
        cpu = section(self.draws, "static const char *boot101_alpha_source", "static int prepare_draw")
        view = section(self.draws, "    VkViewport value_view", "    if (var == 1)")
        recording = section(self.draws, "    if (boot101_frame.active) {", "    // vertex buffers")
        mock_draw = """
void prepare(pipeline k, uint64_t layout, int nsets, uint64_t sets[5],
             unsigned ndofs, uint32_t dall[288], uint32_t at[6]) {
""" + view + recording + "}\n"
        check(TYPES + STUBS + observers + binding + cpu + mock_draw,
              "-x", "c", "-std=gnu11", "-I", str(self.directory / "compat/include"))

    def test_constant_evaluation(self):
        cpu = section(VALUES.ALPHA, "static int boot101_finite", "static int boot101_alpha_format")
        cpu += section(VALUES.CPU, "static const char *boot101_cpu", "static void boot101_cpu_report")
        cpu = cpu.replace("static ", "constexpr ").replace("memcpy(&bits, &value, sizeof bits);",
                                                        "bits = __builtin_bit_cast(uint32_t, value);")
        cpu = cpu.replace("nvn_dirty_span((const void *)(uintptr_t)slot->addr, bytes)", "tracking()")
        cpu = cpu.replace("(uintptr_t)mapping != pool->lo", "mapping != &this->pool")
        check(TYPES + CPU_MOCK + cpu + CPU_CHECKS, "-x", "c++", "-std=gnu++20")

    def test_alpha_routing(self):
        body = section(STUBS, "struct { unsigned colorAttachmentCount", "cache_view g_tvc")
        body += section(VALUES.ALPHA, "typedef struct", "static void boot101_alpha_report")
        body += section(VALUES.LINK, "static const char *boot101_alpha_source", "static void boot101_alpha_sample")
        body = body.replace("static _Thread_local ", "").replace("static ", "constexpr ")
        body = body.replace("memcpy(&bits, &value, sizeof bits);", "bits = __builtin_bit_cast(uint32_t, value);")
        for token in ("image", "P_att[slot].im", "view->im"):
            body = body.replace("(uintptr_t)" + token, token + "->img")
        check(TYPES + ALPHA_SETUP + body + ALPHA_CHECKS, "-x", "c++", "-std=gnu++20")

    def test_ticket_and_routing(self):
        replay = section(self.passes, "enum { BOOT101_TARGET", "static void boot101_skip_report")
        replay += section(self.passes, "static int boot101_sample", "static void boot101_pass(void) {")
        replay += section(self.pipelines, "static _Thread_local struct", "static void boot101_first_skip")
        replay += VALUES.SKIP
        replay = replay.replace("static _Thread_local ", "").replace("static ", "constexpr ")
        frame = """
struct Replay {
    struct boot101_attachment { unsigned writes; } attachment;
    struct { unsigned overflow; } boot101_alpha;
    constexpr boot101_attachment *boot101_alpha_slot(unsigned) { return &attachment; }
    uint64_t g_tex_frame;
    stats g_vkst;
    state S;
    vkimg_t g_s0_image, images[4];
""" + replay + """
    constexpr void prepare(bool pair, unsigned image) {
        pipeline k{};
        VkViewport value_view{};
        VkRect2D value_clip{};
        k.key[0] = 0xe404f2c96f5a4db6ULL;
        k.key[1] = pair ? 0x44760c2d97b3b772ULL : 1;
""" + VALUES.PREPARE + """
        images[image].img = image;
        auto *color = boot101_note(&images[image], BOOT101_TARGET | BOOT101_WRITE);
        unsigned slot = 0;
""" + VALUES.OUTPUT + """
        color->draw = boot101_frame.draws;
    }
};
"""
        check(TYPES + frame + CASES.replace("BOOT101_CLEAR", "Replay::BOOT101_CLEAR"),
              "-x", "c++", "-std=gnu++20")


if __name__ == "__main__":
    DrawValues.directory = Path(sys.argv.pop(1)).resolve()
    unittest.main(verbosity=2)
