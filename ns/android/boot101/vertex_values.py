"""Derive a ticket-scoped, replay-side vertex diagnostic from OnePadWindow."""

from hashlib import sha256


NAME = "gfx_vk_exec_xfb.inc"
PREIMAGE = "40ad91f2d36b463648158ce8f28ec23716d69cd0998b2109e165fe938000fc6a"

HELPERS = r"""// CPU view at command recording. No submission, wait, buffer creation or readback.
_Static_assert(sizeof(va_st) == 4 && sizeof(S.vattr[0]) == 4 && sizeof(float) == 4 &&
               sizeof(_Float16) == 2 && sizeof(uintptr_t) == 8 &&
               __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__, "boot101 vertex ABI");
int vk_gpu_pending(uint64_t, uint64_t);
const void *nvn_dirty_span(const void *, size_t);

static const char *boot101_vmap(uint64_t base, uint64_t size, VkBuffer bound, uint64_t off, uint64_t *lo) {
    if (!bound) return "unbound";
    if (!base || !size || size > UINTPTR_MAX - base || size > UINT64_MAX - off) return "range";
    if (nvn_sparse_address_pool(base, 1)) return "sparse";
    // Repeat only the already resolved non-sparse binding lookup, never a new fetch address.
    const vkpool_t *p = vk_pool_of(base, 1);
    if (!p) return "no_pool";
    if (__atomic_load_n(&p->lazy, __ATOMIC_ACQUIRE)) return "lazy";
    if (p->buf != bound) return "replacement";
    if (!p->zero_copy && !p->shadow) return "no_backing";
    if (p->base > p->lo || p->hi > p->end || p->lo > base || p->hi <= base || size > p->hi - base) return "chunk_range";
    if (off < p->boff || off - p->boff != base - p->lo) return "binding_offset";
    if (__atomic_load_n(&p->has_inner, __ATOMIC_ACQUIRE)) return "nested";
    if (p->flags & (NVN_MEMORY_POOL_FLAGS_VIRTUAL | NVN_MEMORY_POOL_FLAGS_PHYSICAL)) return "alias";
    if (p->flags & NVN_MEMORY_POOL_FLAGS_CPU_NO_ACCESS) return "cpu_no_access";
    if (p->flags & NVN_MEMORY_POOL_FLAGS_GPU_NO_ACCESS) return "gpu_no_access";
    if (p->flags & NVN_MEMORY_POOL_FLAGS_SHADER_CODE) return "shader_pool";
    unsigned access = p->flags & (NVN_MEMORY_POOL_FLAGS_CPU_CACHED | NVN_MEMORY_POOL_FLAGS_CPU_UNCACHED);
    if (access != NVN_MEMORY_POOL_FLAGS_CPU_CACHED && access != NVN_MEMORY_POOL_FLAGS_CPU_UNCACHED) return "cpu_mode";
    if (!nvn_dirty_span((const void *)(uintptr_t)base, size)) return "untracked";
    *lo = p->lo;
    return NULL;
}

static const char *boot101_vbusy(uint64_t a, uint64_t size) {
    if (vk_gpu_pending(a, size)) return "gpu_pending";
    if (vk_ubd_overlaps(a, size)) return "deferred_update";
    return NULL;
}

// Android mtl_addr returns the CPU mapping of the existing chunk, without backing a lazy pool.
// Require the same view as replay, including any already landed inline updates.
static const char *boot101_vread(uint64_t a, unsigned n, uint8_t *dst, uint32_t gen, uint64_t lo) {
    if (!n || n > 16 || a < lo || n > UINTPTR_MAX - a) return "sample_range";
    if (gen != vk_pool_gen()) return "pool_changed";
    if (nvn_sparse_address_pool(a, n)) return "sparse";
    void *chunk = NULL;
    uint64_t offset = 0;
    if (!mtl_addr(a, n, &chunk, &offset) || !chunk) return "no_mapping";
    if ((uintptr_t)chunk != lo || offset != a - lo) return "mapping_mismatch";
    const uint8_t *mapped = (const uint8_t *)chunk + offset;
    const void *span = nvn_dirty_span(mapped, n);
    if (!span) return "untracked_sample";
    const char *why = boot101_vbusy(a, n);
    if (why) return why;
    if (gen != vk_pool_gen()) return "pool_changed";
    vk_ubd_read(a, n, dst);
    if (gen != vk_pool_gen()) return "pool_changed";
    if (nvn_dirty_span(mapped, n) != span) return "tracking_changed";
    why = boot101_vbusy(a, n);
    if (why) return why;
    if (memcmp(dst, mapped, n)) return "replay_mismatch";
    return gen == vk_pool_gen() ? NULL : "pool_changed";
}

static uint32_t boot101_vword(const uint8_t *src, unsigned n) {
    uint32_t v = 0;
    for (unsigned i = 0; i < n; ++i) v |= (uint32_t)src[i] << (8 * i);
    return v;
}

static const char *boot101_vindices(const p_draw_idx *d, uint32_t id[3], uint32_t gen) {
    if ((unsigned)d->itype > 2 || d->count < 3) return "index_type_or_count";
    unsigned width = 1u << d->itype;
    VkIndexType t = width == 1 ? VK_INDEX_TYPE_UINT8_EXT : width == 2 ? VK_INDEX_TYPE_UINT16 : VK_INDEX_TYPE_UINT32;
    if (g_bc.it != t || g_bc.io % width || d->ibuf % width) return "index_binding";
    uint64_t bytes = (uint64_t)(uint32_t)d->count * width;
    uint64_t lo;
    const char *why = boot101_vmap(d->ibuf, bytes, g_bc.ib, g_bc.io, &lo);
    if (why) return why;
    why = boot101_vbusy(d->ibuf, bytes);
    if (why) return why;
    uint8_t indices[12];
    why = boot101_vread(d->ibuf, 3 * width, indices, gen, lo);
    if (why) return why;
    for (unsigned i = 0; i < 3; ++i) {
        uint32_t v = boot101_vword(indices + i * width, width);
        if (S.prim_restart && v == (UINT32_MAX >> (32 - 8 * width))) return "restart";
        int64_t adjusted = (int64_t)v + d->base_vertex;
        if (adjusted < 0 || adjusted > UINT32_MAX) return "base_vertex";
        id[i] = (uint32_t)adjusted;
    }
    return NULL;
}

// Only float inputs with a known fetch layout. Fill missing Vulkan components with (0,0,0,1).
static unsigned boot101_vwidth(VkFormat f) {
    switch (f) {
    case VK_FORMAT_R32G32_SFLOAT: case VK_FORMAT_R32G32B32_SFLOAT: case VK_FORMAT_R32G32B32A32_SFLOAT: return 4;
    case VK_FORMAT_R16G16_SFLOAT: case VK_FORMAT_R16G16B16_SFLOAT: case VK_FORMAT_R16G16B16A16_SFLOAT:
    case VK_FORMAT_R16G16_UNORM: case VK_FORMAT_R16G16B16_UNORM: case VK_FORMAT_R16G16B16A16_UNORM:
    case VK_FORMAT_R16G16_SNORM: case VK_FORMAT_R16G16B16_SNORM: case VK_FORMAT_R16G16B16A16_SNORM: return 2;
    case VK_FORMAT_R8G8_UNORM: case VK_FORMAT_R8G8B8_UNORM: case VK_FORMAT_R8G8B8A8_UNORM:
    case VK_FORMAT_B8G8R8A8_UNORM: case VK_FORMAT_R8G8_SNORM: case VK_FORMAT_R8G8B8_SNORM: case VK_FORMAT_R8G8B8A8_SNORM: return 1;
    default: return 0;
    }
}

static int boot101_vdecode(VkFormat f, const uint8_t *src, float out[4]) {
    unsigned w = boot101_vwidth(f), bytes = vfmt_bytes(f);
    if (!w || bytes % w || bytes / w > 4) return 0;
    out[0] = out[1] = out[2] = 0; out[3] = 1;
    for (unsigned i = 0; i < bytes / w; ++i) {
        uint32_t x = boot101_vword(src + i * w, w);
        if (w == 4) {
            if ((x & 0x7f800000u) == 0x7f800000u) return 0;
            out[i] = __builtin_bit_cast(float, x);
        } else if (f == VK_FORMAT_R16G16_SFLOAT || f == VK_FORMAT_R16G16B16_SFLOAT || f == VK_FORMAT_R16G16B16A16_SFLOAT) {
            if ((x & 0x7c00u) == 0x7c00u) return 0;
            out[i] = (float)__builtin_bit_cast(_Float16, (uint16_t)x);
        } else if (f == VK_FORMAT_R8G8_SNORM || f == VK_FORMAT_R8G8B8_SNORM || f == VK_FORMAT_R8G8B8A8_SNORM ||
                   f == VK_FORMAT_R16G16_SNORM || f == VK_FORMAT_R16G16B16_SNORM || f == VK_FORMAT_R16G16B16A16_SNORM) {
            int sign = 1 << (8 * w - 1);
            int s = (int)x >= sign ? (int)x - 2 * sign : (int)x;
            out[i] = s == -sign ? -1.0f : (float)s / (float)(sign - 1);
        } else {
            unsigned j = f == VK_FORMAT_B8G8R8A8_UNORM && i < 3 ? 2 - i : i;
            out[j] = (float)x / (w == 1 ? 255.0f : 65535.0f);
        }
    }
    return 1;
}

static const char *boot101_vfetch(va_st a, VkFormat f, const uint32_t id[3], VkBuffer index, float v[3][4], uint32_t gen) {
    unsigned b = a.stream;
    if (b >= 16) return "invalid_stream";
    if (!a.fmt) return "disabled";
    if (!S.vbuf[b].address) return "missing_stream";
    // Exclude texture-only formats, even if a device's texture fallback is RGBA8.
    if (!((a.fmt >= NVN_FORMAT_RG8 && a.fmt <= NVN_FORMAT_RGBA32F) ||
          (a.fmt >= NVN_FORMAT_RGBX8 && a.fmt <= NVN_FORMAT_RGBX32F) ||
          a.fmt == NVN_FORMAT_BGRX8 || a.fmt == NVN_FORMAT_BGRA8)) return "nvn_format";
    unsigned w = boot101_vwidth(f), bytes = vfmt_bytes(f);
    if (!w || !bytes || bytes > 16) return "format";
    uint64_t base = S.vbuf[b].address, size = S.vbuf[b].size;
    uint32_t stride = S.vstream[b].stride;
    if (S.vstream[b].divisor) return "instance_rate";
    if (!stride || stride % w || a.offset % w || g_bc.vo[b] % w ||
        a.offset > stride || bytes > stride - a.offset) return "stride";
    // A failed pool bind uses the zero buffer at offset 0. Do not retry a possibly lazy
    // allocation if we cannot distinguish it from a valid binding without making a buffer.
    if (!g_bc.vb[b]) return "unbound";
    if (g_bc.vb[b] == boot101_zero) return "zero";
    if (!g_bc.vo[b] && !boot101_zero && g_bc.vb[b] != index) return "zero_unresolved";
    uint64_t lo;
    const char *why = boot101_vmap(base, size, g_bc.vb[b], g_bc.vo[b], &lo);
    if (why) return why;
    uint64_t at[3];
    for (unsigned i = 0; i < 3; ++i) {
        uint64_t start = (uint64_t)id[i] * stride;
        if (start > size || a.offset > size - start || bytes > size - start - a.offset) return "vertex_range";
        at[i] = base + start + a.offset;
        why = boot101_vbusy(at[i], bytes);
        if (why) return why;
    }
    for (unsigned i = 0; i < 3; ++i) {
        uint8_t data[16];
        why = boot101_vread(at[i], bytes, data, gen, lo);
        if (why) return why;
        if (!boot101_vdecode(f, data, v[i])) return "nonfinite";
    }
    return NULL;
}

static double boot101_varea(const float v[3][4]) {
    double x = v[0][0], y = v[0][1];
    return (v[1][0] - x) * (v[2][1] - y) - (v[2][0] - x) * (v[1][1] - y);
}

static void boot101_vemit(const p_draw *arr, const p_draw_idx *idx, uint32_t count, uint32_t inst, int converted) {
    unsigned long long ticket = boot101_value_ticket();
    unsigned draw_no = boot101_value_draw();
    if ((ticket != 1800 && ticket != 2100) || !draw_no || draw_no > 24) return;
    if (!arr && !idx) {
        VKLOG("boot101 emit ticket=%llu draw=%u emit=indirect count=unknown instances=unknown vertex=unknown", ticket, draw_no);
        return;
    }
    int pair = S.sh[0] && S.sh[1] && S.sh[0]->key == UINT64_C(0xe404f2c96f5a4db6) &&
               S.sh[1]->key == UINT64_C(0x44760c2d97b3b772);
    const char *type = converted ? "u32" : !idx ? "none" : idx->itype == 0 ? "u8" : idx->itype == 1 ? "u16" : "u32";
    VKLOG("boot101 emit ticket=%llu draw=%u emit=%s count=%u index=%s instances=%u prim=%d pair=%d",
          ticket, draw_no, converted ? "quad_indexed" : idx ? "indexed" : "arrays",
          count, type, inst, idx ? idx->prim : arr->prim, pair);
    if (!pair) return;
    uint32_t id[3] = {0}, gen = vk_pool_gen();
    const char *why = NULL, *stage = "draw";
    if (converted) why = "converted";
    else if (g_tf_on || S.sh[2] || S.rast_discard || g_var_now) why = "variant";
    else if ((dbg_draw() & 2) || g_bc_stale || g_bc.gen != g_cmd_gen || g_x_nobc) why = "binding_cache";
    else if (S.sh[0]->local[0] != 13 || S.sh[0]->local[1] || S.sh[0]->local[2]) why = "reflection";
    else if (count < 3 || count > INT32_MAX || inst > INT32_MAX) why = "count";
    else if (idx) { stage = "index"; why = boot101_vindices(idx, id, gen); }
    else if (arr->first < 0 || count - 1 > UINT32_MAX - (uint32_t)arr->first) why = "first";
    else for (unsigned i = 0; i < 3; ++i) id[i] = (uint32_t)arr->first + i;
    // Each location reports the recorded NVN layout even when the index sample failed.
#define BOOT101_VROW "boot101 vertex ticket=%llu draw=%u loc=%u fmt=%u vkfmt=%u stream=%u stride=%lld "
#define BOOT101_VARGS ticket, draw_no, loc, (unsigned)a.fmt, (unsigned)f, (unsigned)a.stream, stride
    for (unsigned loc = 0; loc <= 3; ++loc) {
        if (loc == 1) continue;
        va_st a;
        memcpy(&a, &S.vattr[loc], sizeof a);
        long long stride = a.stream < 16 ? (long long)S.vstream[a.stream].stride : -1;
        VkFormat f = a.fmt && (S.sh[0]->local[0] & (1u << loc)) ?
            vertex_format(a.fmt, (S.sh[0]->local[1] | S.sh[0]->local[2]) >> loc & 1,
                          S.sh[0]->local[1] >> loc & 1) : VK_FORMAT_UNDEFINED;
        float v[3][4];
        const char *failure = why ? why : boot101_vfetch(a, f, id, idx ? g_bc.ib : VK_NULL_HANDLE, v, gen);
        if (failure) {
            VKLOG(BOOT101_VROW "vertex=unknown stage=%s reason=%s", BOOT101_VARGS, why ? stage : "attribute", failure);
        } else if (loc == 0) {
            VKLOG(BOOT101_VROW "cpu_xyz=%.9g,%.9g,%.9g/%.9g,%.9g,%.9g/%.9g,%.9g,%.9g xy_area2=%.17g",
                  BOOT101_VARGS, v[0][0], v[0][1], v[0][2], v[1][0], v[1][1], v[1][2],
                  v[2][0], v[2][1], v[2][2], boot101_varea(v));
        } else if (loc == 2) {
            VKLOG(BOOT101_VROW "cpu_uv=%.9g,%.9g/%.9g,%.9g/%.9g,%.9g uv_area2=%.17g",
                  BOOT101_VARGS, v[0][0], v[0][1], v[1][0], v[1][1], v[2][0], v[2][1], boot101_varea(v));
        } else {
            VKLOG(BOOT101_VROW "cpu_rgba=%.9g,%.9g,%.9g,%.9g/%.9g,%.9g,%.9g,%.9g/%.9g,%.9g,%.9g,%.9g alpha_all_zero=%d",
                  BOOT101_VARGS, v[0][0], v[0][1], v[0][2], v[0][3], v[1][0], v[1][1], v[1][2], v[1][3],
                  v[2][0], v[2][1], v[2][2], v[2][3], v[0][3] == 0 && v[1][3] == 0 && v[2][3] == 0);
        }
    }
#undef BOOT101_VARGS
#undef BOOT101_VROW
}

"""


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    data = tree.get(NAME) if type(tree) is dict else None
    if type(data) is not bytes or sha256(data).hexdigest() != PREIMAGE:
        raise ValueError(f"OnePadWindow {NAME} preimage mismatch")
    source = data.decode()

    def change(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f"{NAME} emission anchor mismatch")
        source = source.replace(old, new)

    anchor = "static void draw(const p_draw *d) {"
    change(anchor, HELPERS + anchor)
    for args, call in (
        ("d, NULL", "vkCmdDraw(cb, (uint32_t)d->count, inst, (uint32_t)d->first, (uint32_t)d->base_instance);"),
        ("NULL, d", "vkCmdDrawIndexed(cb, (uint32_t)d->count, inst, 0, d->base_vertex, (uint32_t)d->base_instance);"),
    ):
        change(call, call + f" boot101_vemit({args}, (uint32_t)d->count, inst, 0);")
    for args, count, base in (
        ("d, NULL", "nq * 6", "g_var_now == 4 ? 0 : d->first"),
        ("NULL, d", "(uint32_t)n", "d->base_vertex"),
    ):
        call = f"vkCmdDrawIndexed(cb, {count}, inst, 0, {base}, (uint32_t)d->base_instance);"
        change(call, "{ " + call + f" boot101_vemit({args}, {count}, inst, 1); }}")
    for call in (
        "vkCmdDrawIndexedIndirect(cb, qib, qio, 1, 20);",
        "vkCmdDrawIndirect(cb, b, o, 1, 16);",
        "vkCmdDrawIndexedIndirect(cb, b, o, 1, 20);",
        "vkCmdDrawIndirectByteCountEXT(cb, inst, (uint32_t)d->base_instance, g_tfc_buf, (VkDeviceSize)g_bc_slot * 16, 0, st);",
    ):
        change(call, call + " boot101_vemit(NULL, NULL, 0, 0, 0);")
    return {NAME: source.encode()}
