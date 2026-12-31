"""One-shot initial data for bounded, previously unseen Android texture storage."""

from hashlib import sha256

PREIMAGE = "d9ec5e175384d6edabfe339e011e9518e929b00b6e52b2f47cba84155bedb73b"

HISTORY = """static uint64_t boot101_seen[1024];

static int boot101_claim(uintptr_t start, uint64_t bytes) {
    if (!start || !bytes || bytes > UINTPTR_MAX - start) return 0;
    uint64_t first = start >> 16, last = (start + bytes - 1) >> 16;
    if (last - first >= 65535) {
        memset(boot101_seen, 255, sizeof boot101_seen);
        return 0;
    }
    int unused = 1;
    for (uint64_t page = first; page <= last; ++page) {
        uint64_t *word = &boot101_seen[(page >> 6) & 1023];
        uint64_t mask = UINT64_C(1) << (page & 63);
        if (*word & mask) unused = 0;
        *word |= mask;
    }
    return unused;
}

"""

CHECK = """int vk_gpu_pending(uint64_t addr, uint64_t size);

static int boot101_initial(const tex_t *texture) {
    const pool_t *pool = texture->pool;
    const nvn_texdesc *desc = &texture->d;
    uint64_t bytes = texture->L.size;
    if (!pool || !pool->mem || !texture->mem || pool->magic != MAGIC('P','O','O','L') ||
        pool->flags != (NVN_MEMORY_POOL_FLAGS_CPU_NO_ACCESS | NVN_MEMORY_POOL_FLAGS_GPU_CACHED) ||
        pool->vp || pool->vmode || texture->has_pkg_data || texture->has_layout ||
        desc->format != NVN_FORMAT_RGBA8 || desc->target != NVN_TEXTURE_TARGET_2D ||
        desc->flags || desc->stride || desc->pkg_block_h || (unsigned)desc->samples > 1 ||
        desc->levels != 1 || desc->depth != 1 || !desc->width || !desc->height ||
        desc->width > 4096 || desc->height > 4096 || bytes <= 65536 || bytes > 1048576) return 0;
    uintptr_t base = (uintptr_t)pool->mem, start = (uintptr_t)texture->mem;
    if (pool->size > UINTPTR_MAX - base || texture->off < 0 || (texture->off & 511) || (start & 511) ||
        (uint64_t)texture->off > INT64_MAX - bytes || bytes > pool->size ||
        (uint64_t)texture->off > pool->size - bytes || start != base + (uint64_t)texture->off) return 0;
    nvn_texlayout layout;
    nvn_tex_layout(desc, &layout);
    if (layout.size != bytes || layout.layer_size != texture->L.layer_size ||
        layout.layers != texture->L.layers || layout.align != texture->L.align ||
        layout.bpb != texture->L.bpb || layout.tileH != texture->L.tileH ||
        layout.tileD != texture->L.tileD || !nvn_dirty_span(texture->mem, bytes) ||
        !mtl_addr(start, bytes, NULL, NULL) || nvn_sparse_address_pool(start, bytes) ||
        vk_ubd_overlaps(start, bytes) || vk_gpu_pending(start, bytes)) return 0;
    return mem_any(texture->mem + 65536, bytes - 65536);
}

"""

DECISION = """    if (no_cpu && !guest_comp && t->d.target == NVN_TEXTURE_TARGET_2D && !t->d.flags)
        return unused && boot101_initial(t) ? TEX_CONTENT_INITIAL : TEX_CONTENT_NONE;
"""


def change(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise ValueError("texture initial anchor mismatch")
    return source.replace(anchor, replacement)


def apply(payload: bytes) -> bytes:
    if type(payload) is not bytes or sha256(payload).hexdigest() != PREIMAGE:
        raise ValueError("run-input01 gfx_vk_tex.c preimage mismatch")
    source = payload.decode()
    signature = "static int cpu_content_tex(const tex_t *t, const vkfmt_t *f)"
    updated = signature[:-1] + ", int unused)"
    source = change(source, signature + ";", HISTORY + updated + ";")
    source = change(source, signature + " {", CHECK + updated + " {")
    anchor = "    int keyed = t->pool != NULL;"
    source = change(source, anchor, anchor + "\n    int unused = 0;")
    anchor = "        if (keyed) evict_overlaps(k.pool, t->off, (int64_t)t->L.size);"
    source = change(source, anchor,
                    "        if (keyed) unused = boot101_claim((uintptr_t)t->mem, t->L.size);\n" + anchor)
    source = change(source, "else if (first) content = cpu_content_tex(t, f);",
                    "else if (first) content = cpu_content_tex(t, f, unused && !im->gpu_w);")
    anchor = "    int initial_only = 0;"
    return change(source, anchor, DECISION + anchor).encode()
