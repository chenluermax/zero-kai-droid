"""Offline patch invariants and Clang syntax/constant evaluation. No linking or execution."""

from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys


def clang(code, *flags, cpp=False):
    result = subprocess.run(
        ["/usr/bin/clang", "-fsyntax-only", "-Werror", "-Wformat=2", "-x",
         "c++" if cpp else "c", "-std=gnu++20" if cpp else "-std=gnu11", *flags, "-"],
        input=code, text=True, capture_output=True, timeout=10,
    )
    if result.returncode:
        raise AssertionError(result.stderr[:2500])


def declarations(directory):
    def lines(name, digest):
        data = (directory / name).read_bytes()
        assert sha256(data).hexdigest() == digest
        return data.decode().splitlines()

    obj = lines("../gfx/nvn/nvn_obj.h", "d4df3f175954265b95b5583abd2bfde86ca3dca200b16bf658d625501155e639")
    nvn = lines("../gfx/nvn/include/nvn.h", "b01289f873f0885a0f644d199266d4071ae38dac752a42ae0b07585d42231735")
    vk = lines("gfx_vk.h", "4593353263331176fe16e70f24daa91f18c729e69706a087f42180cf5c45ad57")
    mtl = lines("../gfx/nvn/nvn_mtl.h", "a4d901f4a95ef1b45d6d850382d72a5524795ac7fbb2d535812bbcc038cc3e21")
    core = lines("gfx_vk_core.c", "f8e59e9ea645b2ff7c94fb6766d6e53588e44fb1e3cdfcb01330c149beaaec17")
    assert "pool_find(addr, len ? len : 1, 0)" in core[1362]
    assert "*buf = (void *)(uintptr_t)p->lo" in core[1364] and "*off = addr - p->lo" in core[1364]
    assert "void vk_ubd_read(uint64_t a, uint64_t n, uint8_t *dst)" in core[2399]
    return "\n".join([
        "#define VK_USE_64_BIT_PTR_DEFINES 0", "#include <vulkan/vulkan_core.h>",
        "#include <stddef.h>", "#include <string.h>", "#include <stdio.h>",
        nvn[40], *nvn[82:86], "enum {", *nvn[410:444], *nvn[506:517], *nvn[550:552], *nvn[605:615], "};",
        obj[114].split("FITS")[0], obj[115].split("FITS")[0], *obj[164:166],
        vk[79], vk[186], *vk[188:209], mtl[18], "",
    ])


def formats(directory):
    # Build the float-input fixture from the frozen replay tables, including the RGB exception.
    source = (directory / "gfx_vk_exec_formats.inc").read_bytes()
    assert sha256(source).hexdigest() == "c3b2a54e263a97f0837af66bc1d65c3c18434ba7eb1df9f382888b5c367249c1"
    tex = (directory / "gfx_vk_tex.c").read_bytes()
    assert sha256(tex).hexdigest() == "4937f190166fb28b3a276b0af984942a3cefb2d0da944fbc85dfd7412f2a06f0"
    rgb = re.search(r"uint16_t rgb\[\] = \{([^}]+)\}", source.decode())[1]
    table = dict(enumerate(re.findall(r"VK_FORMAT_\w+", rgb), 0x19))
    for line in tex.decode().splitlines():
        first = re.match(r"    \[(0x\w+)\] = ", line)
        if first and int(first[1], 16) in (0x0d, 0x11, 0x16, 0x25, 0x29, 0x2e, 0x6d, 0x71, 0x76, 0x99):
            table.update(enumerate(re.findall(r"VK_FORMAT_\w+", line), int(first[1], 16)))
    assert table[0x22] == "VK_FORMAT_R32G32B32_SFLOAT" and table[0x16] == "VK_FORMAT_R32G32_SFLOAT"
    assert table[0x25] == "VK_FORMAT_R8G8B8A8_UNORM" and table[0x9a] == "VK_FORMAT_B8G8R8A8_UNORM"
    return ("constexpr VkFormat vertex_format(int f, int, int) { switch(f) {\n" +
            "".join(f"case {key}: return {value};\n" for key, value in table.items()) +
            "default: return VK_FORMAT_UNDEFINED; } }\n")


STATE = """
struct { VkBuffer vb[17], ib; VkDeviceSize vo[17], io; VkIndexType it; uint64_t gen; } g_bc;
struct { vkshader_t *sh[6]; NVNbufferRange vbuf[16]; vs_st vstream[16];
         int prim_restart, rast_discard; uint32_t vattr[16]; } S;
VkBuffer boot101_zero;
int g_tf_on, g_var_now, g_bc_stale, g_x_nobc;
uint64_t g_cmd_gen;
"""

C_API = """
#define VKLOG(...) printf("[vk] " __VA_ARGS__)
static uint64_t boot101_value_ticket(void) { return 1800; }
static unsigned boot101_value_draw(void) { return 1; }
vkpool_t *vk_pool_of(uint64_t, uint64_t);
uint32_t vk_pool_gen(void);
const void *nvn_sparse_address_pool(uint64_t, uint64_t);
int vk_ubd_overlaps(uint64_t, uint64_t);
void vk_ubd_read(uint64_t, uint64_t, uint8_t *);
int dbg_draw(void);
VkFormat vertex_format(int, int, int);
"""

MODEL = """
struct Replay {
    vkpool_t p;
    vkshader_t vs, fs;
    uint8_t bytes[128];
    unsigned reads, logs, number, debug;
    uint64_t ticket;
    bool pending, deferred, untracked, sparse;
    unsigned gen, fault, seen;
    const char *reason, *stage;
    constexpr unsigned vk_pool_gen() { return gen; }
    constexpr bool mtl_addr(uint64_t a, uint64_t n, const uint8_t **chunk, uint64_t *offset) {
        if (pending || deferred || untracked || sparse || n > 16 || a < p.lo || a > p.hi || n > p.hi-a) throw 3;
        if (fault==1) return false;
        *chunk = bytes;
        *offset = a - p.lo + (fault==2);
        if (fault==3) ++gen;
        return true;
    }
    constexpr const void *nvn_dirty_span(const uint8_t *mapped, uint64_t n) {
        if (fault==5) return nullptr;
        return bytes + (fault==6 && reads);
    }
    template<class... T>
    constexpr void note(const char *, unsigned long long, unsigned, const char *, T...) { ++logs; }
    constexpr void note(const char *, unsigned long long, unsigned) { ++logs; }
    constexpr void failed(const char *s, const char *why) { stage=s; reason=why; }
    template<class... T>
    constexpr void note(const char *, unsigned long long t, unsigned draw, unsigned loc, unsigned fmt,
                        unsigned vk, unsigned stream, long long stride, T... args) {
        if (ticket!=t || draw!=number || loc>=4 || loc==1 || (seen & (1u<<loc))) throw 4;
        if (fmt!=S.vattr[loc].fmt || stream!=S.vattr[loc].stream ||
            stride!=(stream<16 ? (long long)S.vstream[stream].stride : -1)) throw 5;
        if (vk!=(unsigned)vertex_format(fmt,0,0)) throw 6;
        if constexpr (sizeof...(args)==2) failed(args...);
        seen |= 1u<<loc;
        ++logs;
    }
    constexpr uint64_t boot101_value_ticket() { return ticket; }
    constexpr unsigned boot101_value_draw() { return number; }
    constexpr unsigned dbg_draw() { return debug; }
    constexpr bool nvn_sparse_address_pool(uint64_t, uint64_t) { return sparse; }
    constexpr bool nvn_dirty_span(uint64_t, uint64_t) { return !untracked; }
    constexpr bool vk_gpu_pending(uint64_t, uint64_t) { return pending; }
    constexpr bool vk_ubd_overlaps(uint64_t, uint64_t) { return deferred; }
    constexpr vkpool_t *vk_pool_of(uint64_t a, uint64_t n) {
        if (n != 1 || (a != 1024 && a != 1040 && a != 1056)) throw 1;
        return &p;
    }
    constexpr void vk_ubd_read(uint64_t a, uint64_t n, uint8_t *dst) {
        if (pending || deferred || untracked || sparse || n > 16 || a < p.lo || a > p.hi || n > p.hi-a) throw 2;
        ++reads;
        for (unsigned i=0; i<n; ++i) dst[i] = bytes[a-1024+i];
        if (fault==4) dst[0] ^= 1;
        if (fault==7) ++gen;
        if (fault==8) pending=true;
        if (fault==9) deferred=true;
    }
#define VKLOG(...) note(__VA_ARGS__)
#define memcpy __builtin_memcpy
#define memcmp __builtin_memcmp
"""

CASES = """
    constexpr void setup() {
        ticket = 1800; number = 1;
        vs.key = 0xe404f2c96f5a4db6ULL; fs.key = 0x44760c2d97b3b772ULL;
        S.sh[0] = &vs; S.sh[1] = &fs; vs.local[0] = 13;
        p.buf = 2; p.base = p.lo = 1024; p.end = p.hi = 1152; p.boff = 32;
        p.flags = NVN_MEMORY_POOL_FLAGS_CPU_UNCACHED | NVN_MEMORY_POOL_FLAGS_GPU_CACHED;
        p.zero_copy = 1;
        g_bc.ib = g_bc.vb[0] = 2; g_bc.io = 32; g_bc.vo[0] = 48;
        g_bc.it = VK_INDEX_TYPE_UINT16;
        S.vbuf[0] = {1040, 16}; S.vstream[0] = {4, 0};
        S.vattr[0] = S.vattr[2] = S.vattr[3] = {0x25, 0, 0};
        bytes[0] = 2; bytes[2] = 3; bytes[4] = 4;
        bytes[20] = 255; bytes[25] = 255; bytes[31] = 255;
    }
};
constexpr bool formats() {
    Replay r = {};
    float x[4] = {};
    const uint8_t rgb[] = {0,0,128,63, 0,0,0,192, 0,0,0,63};
    const uint8_t uv[] = {0,60, 0,184};
    const uint8_t rgba[] = {255,0,128,0};
    const uint8_t rgb16[] = {0,128,255,127,255,255};
    const uint8_t bad[] = {0,124,0,0,0,0,128,127};
    return r.boot101_vdecode(VK_FORMAT_R32G32B32_SFLOAT, rgb, x) &&
        x[0] == 1 && x[1] == -2 && x[2] == .5f && x[3] == 1 &&
        r.boot101_vdecode(VK_FORMAT_R16G16_SFLOAT, uv, x) && x[0] == 1 && x[1] == -.5f && x[2] == 0 &&
        r.boot101_vdecode(VK_FORMAT_R8G8B8A8_UNORM, rgba, x) && x[0] == 1 && x[2] == 128.f/255 && x[3] == 0 &&
        r.boot101_vdecode(VK_FORMAT_B8G8R8A8_UNORM, rgba, x) && x[2] == 1 &&
        r.boot101_vdecode(VK_FORMAT_R8G8B8A8_SNORM, rgba, x) && x[2] == -1 &&
        r.boot101_vdecode(VK_FORMAT_R8G8B8_SNORM, rgba, x) && x[2] == -1 && x[3] == 1 &&
        r.boot101_vdecode(VK_FORMAT_R16G16B16_SNORM, rgb16, x) && x[0] == -1 && x[1] == 1 && x[3] == 1 &&
        r.boot101_vdecode(VK_FORMAT_R16G16B16_UNORM, rgb16, x) && x[2] == 1 && x[3] == 1 &&
        r.boot101_vdecode(VK_FORMAT_R16G16_UNORM, rgba, x) && x[0] == 255.f/65535 &&
        !r.boot101_vdecode(VK_FORMAT_R16G16_SFLOAT, bad, x) &&
        !r.boot101_vdecode(VK_FORMAT_R32G32_SFLOAT, bad, x) &&
        !r.boot101_vdecode(VK_FORMAT_R8G8_UINT, rgba, x);
}
static_assert(formats());
constexpr bool triangle() {
    Replay r = {}; r.setup();
    p_draw_idx d = {4,1,3,-1,0,1,1024};
    uint32_t id[3] = {};
    float v[3][4] = {};
    if (r.boot101_vindices(&d,id,0) || id[0]!=1 || id[1]!=2 || id[2]!=3 ||
        r.boot101_vfetch(r.S.vattr[0],VK_FORMAT_R8G8B8A8_UNORM,id,r.g_bc.ib,v,0) || v[2][3]!=1 || r.boot101_varea(v)!=1) return false;
    id[2]=1;
    return !r.boot101_vfetch(r.S.vattr[0],VK_FORMAT_R8G8B8A8_UNORM,id,r.g_bc.ib,v,0) && r.boot101_varea(v)==0;
}
static_assert(triangle());
constexpr bool indexed6(unsigned failure, int flags, unsigned reads, const char *expected) {
    Replay r = {}; r.setup();
    r.fault=failure;
    r.p.flags=flags;
    if (failure==10 || failure==11) r.p.zero_copy=0;
    if (failure==11) r.p.shadow=r.bytes;
    if (failure==12) r.p.lazy=1;
    r.number=10; r.ticket=2100;
    p_draw_idx d = {4,2,6,0,0,1,1024};
    r.g_bc.it=VK_INDEX_TYPE_UINT32;
    r.bytes[0]=r.bytes[2]=0; r.bytes[4]=1; r.bytes[8]=2;
    r.S.vbuf[0] = {1056,72}; r.g_bc.vo[0]=64;
    r.S.vstream[0].stride=24;
    r.S.vattr[0]={NVN_FORMAT_RGB32F,0,0};
    r.S.vattr[2]={NVN_FORMAT_RG32F,12,0};
    r.S.vattr[3]={NVN_FORMAT_RGBA8,20,0};
    r.boot101_vemit(nullptr,&d,6,1,0);
    if (r.reads!=reads || r.logs!=4 || r.seen!=13) return false;
    if (!expected) return !r.reason;
    return r.reason && !__builtin_strcmp(r.stage,"index") && !__builtin_strcmp(r.reason,expected);
}
static_assert(indexed6(0,0x22,10,nullptr));
static_assert(indexed6(0,0x24,10,nullptr));
static_assert(indexed6(0,0x21,0,"cpu_no_access"));
static_assert(indexed6(0,0x28,0,"gpu_no_access"));
static_assert(indexed6(0,0x62,0,"shader_pool"));
static_assert(indexed6(0,0x20,0,"cpu_mode"));
static_assert(indexed6(0,0x26,0,"cpu_mode"));
static_assert(indexed6(0,0x122,0,"alias"));
static_assert(indexed6(0,0x222,0,"alias"));
static_assert(indexed6(1,0x22,0,"no_mapping"));
static_assert(indexed6(2,0x22,0,"mapping_mismatch"));
static_assert(indexed6(3,0x22,0,"pool_changed"));
static_assert(indexed6(4,0x22,1,"replay_mismatch"));
static_assert(indexed6(5,0x22,0,"untracked_sample"));
static_assert(indexed6(6,0x22,1,"tracking_changed"));
static_assert(indexed6(7,0x22,1,"pool_changed"));
static_assert(indexed6(8,0x22,1,"gpu_pending"));
static_assert(indexed6(9,0x22,1,"deferred_update"));
static_assert(indexed6(10,0x22,0,"no_backing"));
static_assert(indexed6(11,0x24,10,nullptr));
static_assert(indexed6(12,0x22,0,"lazy"));
constexpr bool check(unsigned scenario) {
    Replay r = {}; r.setup();
    p_draw_idx d = {4,1,3,-1,0,1,1024};
    p_draw a = {4,1,3,1};
    unsigned reads = 0, logs = 4;
    switch (scenario) {
    case 0: reads=10; logs=4; break;
    case 1: r.ticket=0; logs=0; break;
    case 2: r.number=0; logs=0; break;
    case 3: r.ticket=2100; r.number=24; reads=10; logs=4; break;
    case 4: r.number=25; logs=0; break;
    case 5: r.fs.key=0; logs=1; break;
    case 6: r.vs.local[1]=1; break;
    case 7: r.g_var_now=5; break;
    case 8: r.debug=2; break;
    case 9: r.g_bc.gen=5; break;
    case 10: r.pending=true; break;
    case 11: r.deferred=true; break;
    case 12: r.sparse=true; break;
    case 13: r.untracked=true; break;
    case 14: r.p.has_inner=1; break;
    case 15: r.p.hi=1029; break;
    case 16: d.count=65; break;
    case 17: d.ibuf=UINT64_MAX-1; break;
    case 18: r.g_bc.io=33; break;
    case 19: r.g_bc.ib=9; break;
    case 20: d.base_vertex=-3; reads=1; break;
    case 21: d.itype=3; break;
    case 22: d.itype=2; r.g_bc.it=VK_INDEX_TYPE_UINT32;
             for(int i=0;i<4;++i) r.bytes[i]=255;
             d.base_vertex=1; reads=1; break;
    case 23: d.itype=0; r.g_bc.it=VK_INDEX_TYPE_UINT8_EXT;
             r.bytes[0]=255; r.S.prim_restart=1; reads=1; break;
    case 24: d.itype=0; r.g_bc.it=VK_INDEX_TYPE_UINT8_EXT;
             r.bytes[1]=3; reads=10; logs=4; break;
    case 25: d.itype=2; r.g_bc.it=VK_INDEX_TYPE_UINT32;
             r.bytes[2]=0; r.bytes[8]=1; reads=10; logs=4; break;
    default:
        logs=4;
        switch (scenario) {
        case 26: reads=9; break;
        case 27: r.S.vbuf[0].size=15; break;
        case 28: r.S.vstream[0].stride=0; break;
        case 29: r.S.vstream[0].divisor=1; break;
        case 30: r.S.vattr[0].stream=16; reads=6; break;
        case 31: r.S.vattr[2].fmt=0; reads=6; break;
        case 32: r.S.vattr[3].fmt=0xff; reads=6; break;
        case 33: r.S.vattr[3].offset=1; reads=6; break;
        case 34: r.g_bc.vb[0]=7; break;
        case 35: r.boot101_zero=2; break;
        case 36: r.g_bc.vo[0]=0; break;
        case 37: r.g_bc.vo[0]=47; break;
        case 38: r.pending=true; break;
        case 39: r.deferred=true; break;
        case 40: r.S.vbuf[0].size=UINT64_MAX; break;
        case 41: r.S.vstream[0].stride=UINT32_MAX; a.first=INT32_MAX; break;
        case 42: a.first=-1; break;
        case 43: a.count=2; break;
        case 44: break;
        case 45: logs=1; break;
        case 46: r.fault=1; break;
        case 47: r.fault=2; break;
        case 48: r.fault=3; break;
        case 49: r.fault=4; reads=3; break;
        case 50: r.fault=1; break;
        case 51: r.fault=4; reads=1; break;
        default: return false;
        }
    }
    if (scenario == 45) r.boot101_vemit(nullptr,nullptr,0,0,0);
    else if (scenario >= 26 && scenario < 50) r.boot101_vemit(&a,nullptr,a.count,1,scenario==44);
    else r.boot101_vemit(nullptr,&d,d.count,1,0);
    return r.logs==logs && r.reads==reads && r.seen==(logs==4 ? 13u : 0u);
}
"""


def verify(directory):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from vertex_values import NAME, apply

    original = (directory / NAME).read_bytes()
    tree = {NAME: original, "other.inc": b"unchanged"}
    result = apply(tree)
    assert list(result) == [NAME] and tree == {NAME: original, "other.inc": b"unchanged"}
    assert sha256(result[NAME]).hexdigest() == "7ac9b70c947355530e9c4cf4bb75fa75652af6f9bdc0e96dac34e95985853ac4"
    for bad in (None, {}, result, {NAME: bytearray(original)}, {NAME: original + b"\n"}):
        try:
            apply(bad)
        except ValueError:
            continue
        raise AssertionError("accepted invalid source")
    source = result[NAME].decode()
    start = source.index("// CPU view at command recording.")
    stop = source.index("static void draw(const p_draw *d) {", start)
    helpers = source[start:stop]
    assert not re.search(r"vkCmd|vk_zero_buffer|vk_scratch|mtl_wait|getenv|%[px]|%llx|DM_", helpers)
    assert not re.search(r"vm_read|mach_task|syscall|unverified|/proc/|%#llx", helpers)
    assert helpers.count("vk_ubd_read(") == 1
    assert "loc=%u fmt=%u vkfmt=%u stream=%u stride=%lld" in helpers
    calls = re.findall(r"vkCmdDraw\w*\(cb, [^;]+;", source)
    assert len(calls) == 11
    assert source.count(" boot101_vemit(") == 9
    for line in source.splitlines():
        if re.search(r"vkCmdDraw\w*\(cb,", line):
            assert "if (!(dbg_draw() & 1) && g_ok) {" in line
            assert line.count("boot101_vemit(") == 1 and line.rindex("vkCmdDraw") < line.index("boot101_vemit(")
    restored = re.sub(r" boot101_vemit\([^;]+;", "", source[:start] + source[stop:])
    restored = re.sub(r"\{ (vkCmdDrawIndexed\(cb, (?:nq|\(uint32_t\)n)[^;]*;) \}", r"\1", restored)
    assert restored.encode() == original
    sizes = source[source.index("static uint32_t vfmt_bytes("):source.index("static uint64_t g_vbound_n;")]
    header = declarations(directory)
    clang(header + STATE + C_API + sizes + helpers)
    body = (sizes + helpers[helpers.index("static const char *boot101_vmap"):]).replace("static ", "constexpr ")
    body = body.replace("__atomic_load_n(&p->has_inner, __ATOMIC_ACQUIRE)", "p->has_inner")
    body = body.replace("__atomic_load_n(&p->lazy, __ATOMIC_ACQUIRE)", "p->lazy")
    body = body.replace("(const void *)(uintptr_t)base", "base")
    body = body.replace("void *chunk = NULL", "const uint8_t *chunk = NULL").replace("(uintptr_t)chunk", "p.lo")
    cases = "".join(f"static_assert(check({i}));\n" for i in range(52))
    clang(header + MODEL + STATE.replace("uint32_t vattr", "va_st vattr") + formats(directory) + body + CASES + cases, cpp=True)
    print("Locked delta, 11 draw commands, C syntax, formats, triangle, 52 general and 21 indexed6 cases passed")
    print("preimage", len(original), sha256(original).hexdigest())
    print("derived", len(result[NAME]), sha256(result[NAME]).hexdigest())


if __name__ == "__main__":
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit("test_vertex_values.py <run-onepad01/source/nxnative/dm/android> without -O")
    verify(Path(sys.argv[1]))
