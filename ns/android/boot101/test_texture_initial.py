"""Pinned Android texture decisions, checked entirely in Clang's frontend."""

import hashlib
from pathlib import Path
import resource
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import texture_initial as layer


PINS = {
    "android/gfx_vk_tex.c": layer.PREIMAGE,
    "android/gfx_vk_core.c": "f8e59e9ea645b2ff7c94fb6766d6e53588e44fb1e3cdfcb01330c149beaaec17",
    "android/gfx_vk.h": "4593353263331176fe16e70f24daa91f18c729e69706a087f42180cf5c45ad57",
    "gfx/nvn/hle_nvn.c": "1d70fb307a51b7cf1458c5af05633e4db1b39c84fa9d8a2e87cea59d6e95436a",
    "gfx/nvn/nvn_obj.h": "d4df3f175954265b95b5583abd2bfde86ca3dca200b16bf658d625501155e639",
    "gfx/nvn/nvn_tex.h": "e3dabbe86b98fa2aa0e4ae6f8d6ae93cc70793423e52e8140508569922bce2ff",
    "gfx/nvn/nvn_tex.c": "28b741604af272cbcf254a2a7003b313fa2686ebe5c40d02b524bfebd707b430",
    "gfx/nvn/include/nvn.h": "b01289f873f0885a0f644d199266d4071ae38dac752a42ae0b07585d42231735",
}
POSTIMAGE = "4937f190166fb28b3a276b0af984942a3cefb2d0da944fbc85dfd7412f2a06f0"


def locked(root):
    result = {}
    for name, expected in PINS.items():
        payload = (root / name).read_bytes()
        if hashlib.sha256(payload).hexdigest() != expected:
            raise ValueError(name)
        result[Path(name).name] = payload.decode()
    return result


def span(text, start, end):
    begin = text.index(start)
    return text[begin:text.index(end, begin)]


def check(code, cpp=False):
    flags = ["-x", "c++", "-std=gnu++20", "-fconstexpr-steps=3000000"] if cpp else ["-x", "c", "-std=gnu11"]
    result = subprocess.run(["/usr/bin/clang", *flags, "-fsyntax-only", "-Werror", "-"],
                            input=code, text=True, capture_output=True, timeout=10)
    if result.returncode:
        raise AssertionError(result.stderr[:1800])


def declarations(inputs, source):
    header = inputs["nvn_obj.h"].splitlines()
    public = inputs["nvn.h"].splitlines()
    return "\n".join([
        "#include <stdint.h>", "#include <stddef.h>", "#include <stdlib.h>", "#include <string.h>",
        header[9], "enum {", *public[605:616], *public[749:760], public[434], public[778], "};",
        span(inputs["nvn_tex.h"], "typedef struct {", "void nvn_tex_layout("),
        header[21].split("FITS")[0], "typedef struct {", *header[38:40], "} tex_t;",
        "typedef int VkFormat, VkComponentMapping;",
        inputs["gfx_vk.h"].splitlines()[113],
        source.splitlines()[456],
        "#define DM_GAME_TEX_CPU_UNCACHED 0", "#define DM_GAME_TEX_SPARSE_UPLOAD 0",
        "#define VKLOG(...) ((void)0)", "",
    ])


def decision(source):
    return span(
        source[source.index("static int cpu_storage_gpu_written"):],
        "static int cpu_content_tex(const tex_t", "static int packaged_tex(const tex_t")


def c_check(inputs, source):
    signatures = """
int mtl_addr(uint64_t, uint64_t, void **, uint64_t *);
int vk_ubd_overlaps(uint64_t, uint64_t);
const void *nvn_sparse_address_pool(uint64_t, uint64_t);
const void *nvn_dirty_span(const void *, size_t);
void mtl_tex_cpu_written(const tex_t *);
int cpu_storage_gpu_written(const tex_t *);
void nvn_tex_layout(const nvn_texdesc *, nvn_texlayout *);
"""
    functions = span(source, "static int mem_any(", "// An uncompressed texture may alias")
    if "boot101_claim" in source:
        functions += span(source, "static uint64_t boot101_seen", "static int cpu_content_tex")
        functions += span(source, "int vk_gpu_pending(", "static int cpu_content_tex")
        functions += '_Static_assert(sizeof boot101_seen == 8192, "history budget");\n'
    check(declarations(inputs, source) + signatures + functions + decision(source))


STUBS = """
struct Trial {
    pool_t pool = {MAGIC('P','O','O','L'), 33, 0x200000, 131072, nullptr, 0};
    tex_t texture = {};
    vkfmt_t format = {};
    uint64_t needle = 65600, scanned = 0;
    int reject = 0;
    bool disabled = false;
    bool packaged = false;
    constexpr bool packaged_tex(const tex_t *) { return packaged; }
    constexpr bool nvn_ft_written(const tex_t *) { return false; }
    constexpr Trial() {
        texture.pool = &pool;
        texture.mem = pool.mem;
        texture.d = {NVN_TEXTURE_TARGET_2D, NVN_FORMAT_RGBA8, 0, 1, 256, 128, 1, 1, 0, 0};
        nvn_tex_layout(&texture.d, &texture.L);
    }
    constexpr int mem_any(uintptr_t start, uint64_t size) {
        if (start != texture.mem + 65536 || size != texture.L.size - 65536 ||
            size > 1048576-65536 || scanned) throw 1;
        scanned = size;
        return needle >= 65536 && needle < texture.L.size;
    }
    constexpr bool nvn_dirty_span(uintptr_t, uint64_t) { return reject != 1; }
    constexpr bool mtl_addr(uint64_t, uint64_t, void **, uint64_t *) { return reject != 2; }
    constexpr bool nvn_sparse_address_pool(uint64_t, uint64_t) { return reject == 3; }
    constexpr bool vk_ubd_overlaps(uint64_t, uint64_t) { return reject == 4; }
    constexpr bool vk_gpu_pending(uint64_t, uint64_t) { return reject == 5; }
    constexpr bool cpu_storage_gpu_written(const tex_t *) { return false; }
    constexpr void mtl_tex_cpu_written(const tex_t *) {}
    constexpr const char *getenv(const char *) { return disabled ? "0" : nullptr; }
    constexpr int atoi(const char *) { return 0; }
"""

TRIALS = """
constexpr bool route_checks() {
    if (route(false,true,false) || route(true,false,false) || route(true,true,true) || scanned) return false;
    packaged = true;
    if (route(true,true,false) != TEX_CONTENT_TRACKED || scanned) return false;
    packaged = false;
    pool.size += 512;
    texture.off = 512;
    texture.mem += 512;
    if (route(true,true,false) != TEX_CONTENT_INITIAL || route(false,false,false)) return false;
    return scanned == 65536;
}
constexpr bool initial(uint64_t offset) {
    needle = offset;
    return texture.L.size == 131072 && texture.L.tileH == 4 &&
           cpu_content_tex(&texture, &format, 1) == TEX_CONTENT_INITIAL && scanned == 65536;
}
constexpr bool skip() {
    return cpu_content_tex(&texture, &format, 1) == TEX_CONTENT_NONE && !scanned;
}
constexpr bool boundaries() {
    if (!boot101_claim(0x200000,131072) || boot101_claim(0x200000,131072)) return false;
    if (boot101_claim(0x21ffff,2) || boot101_claim(0x220000,1)) return false;
    if (!boot101_claim(0x230000,1) || boot101_claim(0x230001,1)) return false;
    if (boot101_claim(0x100200000ull,1) || boot101_claim(UINTPTR_MAX-1,2)) return false;
    if (boot101_claim(0,123) || boot101_claim(1,0)) return false;
    for (unsigned index = 0; index < 12; ++index)
        if (!boot101_claim(0x400000 + index*65536,65536)) return false;
    if (boot101_claim(0x400000,12*65536) || boot101_claim(0x4b0000,1)) return false;
    if (boot101_claim(0x10000,UINT64_C(1)<<32) || boot101_claim(0x600000,1)) return false;
    return true;
}
constexpr bool guards() {
    if (cpu_content_tex(&texture,&format,0) || scanned) return false;
    for (int reason = 1; reason <= 5; ++reason) {
        Trial sample;
        sample.reject = reason;
        if (!sample.skip()) return false;
    }
    for (unsigned flags = 0; flags < 1024; ++flags) {
        if (flags == 33) continue;
        Trial sample;
        sample.pool.flags = flags;
        if (!sample.skip()) return false;
    }
    for (int bit = 1; bit <= 1024; bit *= 2) {
        Trial sample;
        sample.texture.d.flags = bit;
        if (!sample.skip()) return false;
    }
    return true;
}
constexpr bool size_limit() {
    texture.d.width = texture.d.height = 512;
    pool.size = 1048576;
    needle = pool.size - 1;
    nvn_tex_layout(&texture.d, &texture.L);
    if (cpu_content_tex(&texture, &format, 1) != TEX_CONTENT_INITIAL || scanned != 983040) return false;
    scanned = 0;
    texture.d.width++;
    nvn_tex_layout(&texture.d, &texture.L);
    pool.size = texture.L.size;
    return pool.size > 1048576 && skip();
}
};
static_assert(Trial{}.initial(65600));
static_assert(Trial{}.initial(131071));
static_assert(Trial{}.route_checks());
static_assert(Trial{}.boundaries());
static_assert(Trial{}.guards());
static_assert(Trial{}.size_limit());
static_assert([]{ Trial sample; sample.needle = UINT64_MAX;
                  return !sample.cpu_content_tex(&sample.texture,&sample.format,1) && sample.scanned==65536; }());
"""


def constexpr_checks(inputs, source, original):
    types = declarations(inputs, source).replace("uint8_t *mem;", "uintptr_t mem;")
    layout = span(inputs["nvn_tex.c"], "typedef struct {", "uint64_t nvn_tex_level_offset")
    layout = layout.replace("static const ", "const ").replace("static ", "constexpr ")
    layout = layout.replace("void nvn_tex_layout(", "constexpr void nvn_tex_layout(")
    layout = layout.replace("b8 ? 8 : 16", "(uint8_t)(b8 ? 8 : 16)")
    functions = span(source, "static uint64_t boot101_seen", "static int cpu_content_tex")
    functions = functions.replace("static uint64_t", "uint64_t").replace("static int", "constexpr int")
    functions = functions.replace("boot101_seen[1024];", "boot101_seen[1024] = {};")
    functions = functions.replace("memset(boot101_seen, 255, sizeof boot101_seen);",
                                  "for (auto &word:boot101_seen) word=UINT64_MAX;")
    functions += span(source, "static int boot101_initial(", "static int cpu_content_tex").replace("static int", "constexpr int")
    conditions = decision(original).replace("cpu_content_tex(", "prior(") + decision(source)
    conditions = conditions.replace("static int ", "int ").replace("int cpu_content_tex(", "constexpr int cpu_content_tex(")
    conditions = conditions.replace("int prior(", "constexpr int prior(")
    branch = span(source, "int content = TEX_CONTENT_NONE;", "if (content == TEX_CONTENT_INITIAL)")
    branch = branch.replace("t->mem", "texture.mem").replace("tex(t)", "tex(&texture)")
    branch = branch.replace("written(t)", "written(&texture)").replace("tex(t, f,", "tex(&texture, &format,")
    routing = """
    constexpr int route(bool first, bool unused, bool written) {
        struct Image { bool gpu_w, packaged; } image = {written,false};
        const Image *im = &image;
    """ + branch + "return content;}\n"
    sample = span(inputs["hle_nvn.c"], "size_t i = 0, n = o->L.size, head", "if (data) { mtl_tex_cpu_written")
    sample = sample.replace("o->L.size", "131072").replace("o->mem[i] != 0", "i == needle")
    sample = sample.replace("o->mem[k] != 0", "k == needle")
    prior = """
static_assert([]{ Trial test; return !test.prior(&test.texture, &test.format) && !test.scanned; }());
static_assert(probe(65535) && probe(65536) && probe(65599) && !probe(65600));
static_assert(!probe(69631) && probe(69632) && !probe(131071));
"""
    invalid = [
        "disabled = true", "pool.magic = 0", "pool.vmode = 1", "pool.mem = 0",
        "pool.size--", "pool.size = UINT64_MAX", "texture.mem = 0", "texture.pool = nullptr",
        "texture.mem++", "texture.off = -512", "texture.off = INT64_MAX-511",
        "texture.off = 512", "texture.has_layout = 1", "texture.has_pkg_data = 1",
        "texture.d.stride = 1", "texture.d.samples = -1", "texture.d.samples = 4",
        "texture.d.target = 0", "texture.d.format++", "texture.d.levels++", "texture.d.depth++",
        "texture.d.width = 0", "texture.d.height = UINT32_MAX", "texture.d.pkg_block_h++",
        "texture.L.size = 65536", "texture.L.size = UINT64_MAX", "texture.L.bpb++",
        "texture.L.layer_size++", "texture.L.layers++", "texture.L.tileH++", "texture.L.tileD++",
        "texture.L.align++",
    ]
    checks = "".join("static_assert([] { Trial sample; sample." + mutation +
                     "; return sample.skip(); }());\n" for mutation in invalid)
    code = types + layout + "constexpr bool probe(size_t needle) {" + sample + "return data;}\n"
    check(code + STUBS + functions + conditions + routing + TRIALS + prior + checks, True)


def verify(folder):
    inputs = locked(folder)
    original = inputs["gfx_vk_tex.c"]
    output = layer.apply(original.encode())
    assert hashlib.sha256(output).hexdigest() == POSTIMAGE
    for invalid in (output, original.encode() + b"\n", bytearray(original.encode())):
        try:
            layer.apply(invalid)
        except ValueError:
            continue
        raise AssertionError("preimage accepted")
    for text in ("", "anchoranchor"):
        try:
            layer.change(text, "anchor", "returned")
        except ValueError:
            continue
        raise AssertionError("anchor accepted")
    print("pins: exact input and output, drift and reapplication refused")
    changed = output.decode()
    order = ["pthread_mutex_lock(&g_img_mu)", "texture_storage_lookup(&k, t)", "if (!im) {",
             "if (keyed) unused = boot101_claim(", "if (keyed) evict_overlaps(",
             "im = img_new(", "im->used = g_tex_frame", "pthread_mutex_unlock(&g_img_mu)",
             "if (!vk_sub_open())", "int first = !__atomic_exchange_n", "if (packaged_tex(t)",
             "else if (first) content = cpu_content_tex(t, f, unused && !im->gpu_w)",
             "if (content == TEX_CONTENT_INITIAL) pkg_upload(im, t, f, 0, NULL);"]
    offset = changed.index("static vkimg_t *vk_tex_(const tex_t *t) {")
    for anchor in order:
        offset = changed.index(anchor, offset) + len(anchor)
    for left, right in (("static size_t pkg_upload_(", "static int packaged_tex("),
                        ("static int mem_any(", "static int cpu_storage_gpu_written("),
                        ("static int packaged_tex(const tex_t *t) {", "static void vk_tex_view_drop_all(")):
        assert span(original, left, right) == span(changed, left, right)
    print("route: claim before eviction, tracked branch first, unchanged upload and storage checks")
    c_check(inputs, original)
    c_check(inputs, changed)
    constexpr_checks(inputs, changed, original)
    print("Clang: GNU C11 fragments and C++20 compile-time checks passed")
    print("peak child RSS KiB:", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


if __name__ == "__main__":
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit("test_texture_initial.py <run-input01/source/nxnative/dm> without -O")
    verify(Path(sys.argv[1]))
