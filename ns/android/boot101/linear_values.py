"""Report a bounded CPU view of the linear copy recorded by Values R2."""

from hashlib import sha256


TEXTURES = "gfx_vk_tex.c"
DESCRIPTORS = "gfx_vk_exec_descriptors.inc"
PINS = {
    TEXTURES: "09bd598418fc9089a5f5e63546609a1236acb22c6cc90db7b64338a590e2f486",
    DESCRIPTORS: "6285f8522289e14d881dce33bcab195fcc1ace7e30e8a8d716f64773dd4d5256",
}

# Fit a code and a checked history reference into the view's existing padding.
# No mapping or VkBuffer is retained. Reject any revision that would truncate.
STATES = (
    "none", "no_record", "other_ticket", "other_upload", "pool_changed", "not_sampled",
    "gpu_owned", "alias", "description", "layout", "pool", "range", "sparse", "pending",
    "deferred", "untracked", "unavailable", "nested", "buffer", "offset", "mapping",
    "backing", "shadow_unsynced", "changed", "limit", "view", "zc_direct", "zc_flush_policy",
    "copy_coherent", "copy_noncoherent",
)
ENUM = "enum { " + ", ".join("B101_L_" + name.upper() for name in STATES) + " };\n"
LABELS = '    "",\n' + "".join(f'    " linear={name}",\n' for name in STATES[1:])

FIELDS = """    uint64_t linear_up;
    uint32_t linear_pool;
    uint16_t linear_ticket;
    uint8_t linear_code;
"""

CHECK = """// Validate the exact non-sparse range that vk_buf_at has already backed.
// Only the guest mapping is sampled, even when the device uses a shadow.
static unsigned boot101_linear_sample(const vkimg_t *im, const tex_t *t, const vkfmt_t *f,
                                      VkBuffer bound, VkDeviceSize offset, size_t stride, size_t len,
                                      uint32_t gen, int was_gpu, unsigned ticket, unsigned *counts) {
    if ((ticket != 1800 && ticket != 2100) || !t->serial || boot101_sampling != t->serial)
        return B101_L_NOT_SAMPLED;
    if (was_gpu || im->gpu_w || im->wseq || im->lin_mem || im->fb_on || im->bc_of)
        return B101_L_GPU_OWNED;
    if (im->novl || !im->pix || im->pool != (uint64_t)(uintptr_t)t->pool || im->off != t->off)
        return B101_L_ALIAS;
    const nvn_texdesc *d = &t->d;
    if (!boot101_target(t) || d->target != NVN_TEXTURE_TARGET_2D || d->depth != 1 || d->levels != 1 ||
        (unsigned)d->samples > 1 || d->flags != (NVN_TEXTURE_FLAGS_LINEAR | NVN_TEXTURE_FLAGS_IMAGE) ||
        d->pkg_block_h || t->has_layout || t->has_pkg_data || im->nvn_format != d->format ||
        im->fmt != VK_FORMAT_B8G8R8A8_UNORM || f->vk != im->fmt || f->bw != 1 || f->bh != 1 ||
        f->bpb != 4 || f->compressed || f->dec || f->depth || f->stencil || im->samples != 1 ||
        im->d != 1 || im->levels != 1 || im->layers != 1 || im->w != d->width || im->h != d->height)
        return B101_L_DESCRIPTION;
    if (stride != d->stride || stride != (size_t)d->width * 4 || len != stride * d->height ||
        im->size <= 0 || (uint64_t)im->size != len || t->L.size != len || t->L.layer_size != len ||
        t->L.align != 32 || t->L.bpb != 4 || t->L.layers != 1 || t->L.tileH || t->L.tileD)
        return B101_L_LAYOUT;
    const pool_t *pool = t->pool;
    if (!pool || pool->magic != MAGIC('P','O','O','L') || !pool->mem || pool->vp || pool->vmode ||
        pool->flags != (NVN_MEMORY_POOL_FLAGS_CPU_UNCACHED | NVN_MEMORY_POOL_FLAGS_GPU_CACHED))
        return B101_L_POOL;
    uintptr_t a = (uintptr_t)t->mem, base = (uintptr_t)pool->mem;
    if (!a || (a & 31) || pool->size > UINTPTR_MAX - base || len > pool->size || t->off < 0 ||
        (uint64_t)t->off > INT64_MAX - len || (uint64_t)t->off > pool->size - len ||
        a != base + (uint64_t)t->off || offset > UINT64_MAX - len) return B101_L_RANGE;
    if (sparse_tex(t) || nvn_sparse_address_pool(a, len)) return B101_L_SPARSE;
    if (vk_gpu_pending(a, len)) return B101_L_PENDING;
    if (vk_ubd_overlaps(a, len)) return B101_L_DEFERRED;
    if (cpu_storage_gpu_written(t)) return B101_L_ALIAS;
    const void *span = nvn_dirty_span(t->mem, len);
    if (!span) return B101_L_UNTRACKED;
    if (gen != vk_pool_gen()) return B101_L_POOL_CHANGED;
    const vkpool_t *p = vk_pool_of(a, len);
    if (!p || !p->serial || __atomic_load_n(&p->lazy, __ATOMIC_ACQUIRE)) return B101_L_UNAVAILABLE;
    if (__atomic_load_n(&p->has_inner, __ATOMIC_ACQUIRE)) return B101_L_NESTED;
    if (!bound || p->buf != bound || p->base != base || p->end != base + pool->size ||
        p->flags != (int)pool->flags || p->lo < base || p->lo > a || p->hi > p->end ||
        p->hi <= a || len > p->hi - a) return B101_L_BUFFER;
    if (offset < p->boff || offset - p->boff != a - p->lo) return B101_L_OFFSET;
    if (!!p->zero_copy == !!p->shadow) return B101_L_BACKING;
    if (p->shadow && (!p->synced || p->span != span || nvn_dirty_since_span(span, t->mem, len, p->stamp)))
        return B101_L_SHADOW_UNSYNCED;
    unsigned mode = p->shadow ? (p->noncoherent ? B101_L_COPY_NONCOHERENT : B101_L_COPY_COHERENT) :
                    (vk_quirk(VQ_ZC_FLUSH) ? B101_L_ZC_FLUSH_POLICY : B101_L_ZC_DIRECT);
    void *chunk = NULL;
    uint64_t relative = 0;
    if (!mtl_addr(a, len, &chunk, &relative) || !chunk || (uintptr_t)chunk != p->lo ||
        relative != a - p->lo) return B101_L_MAPPING;
    const uint8_t *mapped = (const uint8_t *)chunk + relative;
    uint64_t stamp = nvn_dirty_now();
    if (gen != vk_pool_gen() || nvn_dirty_span(mapped, len) != span || vk_gpu_pending(a, len) ||
        vk_ubd_overlaps(a, len)) return B101_L_CHANGED;
    static unsigned samples[2];
    unsigned slot = ticket == 2100;
    if (__atomic_load_n(&samples[slot], __ATOMIC_RELAXED) >= 24 ||
        __atomic_fetch_add(&samples[slot], 1, __ATOMIC_RELAXED) >= 24) return B101_L_LIMIT;
    unsigned value = boot101_rgba(mapped, len, stride, im->w, im->h, 0);
    if (!value || gen != vk_pool_gen() || nvn_dirty_span(mapped, len) != span ||
        nvn_dirty_since_span(span, mapped, len, stamp) || vk_gpu_pending(a, len) ||
        vk_ubd_overlaps(a, len) || im->gpu_w || im->wseq || im->novl ||
        __atomic_load_n(&p->has_inner, __ATOMIC_ACQUIRE)) return B101_L_CHANGED;
    *counts = value;
    return mode;
}

"""

PROTOTYPE = """uint64_t boot101_linear_window(void);
unsigned boot101_linear_at(const vkimg_t *im, uint64_t serial, uint64_t ticket, unsigned *counts,
                           uint16_t *slot, uint32_t *revision);
unsigned boot101_linear_recheck(unsigned slot, uint32_t revision, uint64_t ticket, unsigned counts);
"""

AT_VIEW = """static unsigned boot101_linear_current(const boot101_upload *u, uint64_t ticket) {
    if (!ticket || u->linear_ticket != ticket) return B101_L_OTHER_TICKET;
    if (!u->linear_up || u->linear_up != g_up_gen) return B101_L_OTHER_UPLOAD;
    if (u->linear_pool != vk_pool_gen()) return B101_L_POOL_CHANGED;
    return u->linear_code;
}

unsigned boot101_linear_at(const vkimg_t *im, uint64_t serial, uint64_t ticket, unsigned *counts,
                           uint16_t *slot, uint32_t *revision) {
    const boot101_upload *u = boot101_record(im, serial);
    if (im->gpu_w || im->wseq || im->lin_mem) return B101_L_GPU_OWNED;
    if (!u) return B101_L_NO_RECORD;
    if (!u->linear_code) return B101_L_NONE;
    if (u->linear_up != im->lin_gen) return B101_L_OTHER_UPLOAD;
    unsigned code = boot101_linear_current(u, ticket);
    if (!u->counts || code != u->linear_code) return code;
    if (!u->revision || u->revision > UINT32_MAX) return B101_L_CHANGED;
    *slot = (uint16_t)(u - boot101_uploads);
    *revision = (uint32_t)u->revision;
    *counts = u->counts;
    return u->linear_code;
}

// A memo or view can survive a split into a new upload command buffer.
unsigned boot101_linear_recheck(unsigned slot, uint32_t revision, uint64_t ticket, unsigned counts) {
    if (slot >= BOOT101_UPLOADS || !revision || !counts) return B101_L_CHANGED;
    const boot101_upload *u = &boot101_uploads[slot];
    if (u->revision != revision || __atomic_load_n(&boot101_revisions[slot], __ATOMIC_RELAXED) != revision ||
        !u->linear_code || u->counts != counts) return B101_L_CHANGED;
    return boot101_linear_current(u, ticket);
}

"""

OBSERVE = """    if (boot101_target(t)) {
        boot101_upload *u = boot101_begin_upload(im, t->serial);
        u->status = "linear";
        u->linear_up = g_up_gen;
        u->linear_pool = boot101_gen;
        u->linear_ticket = (uint16_t)boot101_ticket;
        u->linear_code = B101_L_OTHER_TICKET;
        if (boot101_ticket == 1800 || boot101_ticket == 2100)
            u->linear_code = (uint8_t)boot101_linear_sample(im, t, f, b, o, stride, len,
                boot101_gen, boot101_was_gpu, (unsigned)boot101_ticket, &u->counts);
    }"""

LINK = PROTOTYPE + """uint64_t boot101_linear_window(void) { return boot101_value_ticket(); }
static const char *boot101_linear_label(unsigned code) {
    static const char *const names[] = {
""" + LABELS + """    };
    return code < sizeof names / sizeof names[0] ? names[code] : " linear=unknown";
}

"""

SNAPSHOT = """    unsigned linear = 0, guest = 0;
    uint16_t slot = 0;
    uint32_t revision = 0;
    if (t->d.format == NVN_FORMAT_BGRA8 && (t->d.flags & NVN_TEXTURE_FLAGS_LINEAR) &&
        boot101_value_ticket()) {
        linear = vk_view_lv0 || vk_view_ly0 || g_fb_redirect ? B101_L_VIEW :
                 boot101_linear_at(im, t->serial, boot101_value_ticket(), &guest, &slot, &revision);
    }
"""


def change(source: str, anchor: str, replacement: str) -> str:
    if source.count(anchor) != 1:
        raise ValueError("run-values02 linear anchor mismatch: " + anchor[:48])
    return source.replace(anchor, replacement)


def textures(source: str) -> str:
    anchor = "    const char *status;\n} boot101_upload;"
    source = change(source, anchor, FIELDS + anchor)
    anchor = "    return u ? u->counts : 0;"
    source = change(source, anchor, "    return u && !u->linear_code ? u->counts : 0;")
    anchor = "extern uint64_t g_up_gen;\n"
    source = change(source, anchor, anchor + ENUM + PROTOTYPE +
                    "static int cpu_storage_gpu_written(const tex_t *t);\n" + CHECK + AT_VIEW)
    anchor = "    size_t stride = t->d.stride ? t->d.stride : (size_t)im->w * f->bpb; VkBuffer b; VkDeviceSize o;"
    source = change(source, anchor, """    uint64_t boot101_ticket = boot101_target(t) ? boot101_linear_window() : 0;
    uint32_t boot101_gen = boot101_ticket ? vk_pool_gen() : 0;
    int boot101_was_gpu = im->gpu_w;
""" + anchor)
    return change(source, '    if (boot101_target(t)) boot101_begin_upload(im, t->serial)->status = "linear";', OBSERVE)


def descriptors(source: str) -> str:
    anchor = "    uint8_t attachment, gpu_write, tracked, pkg_data, pkg_layout;"
    source = change(source, anchor, anchor + """
    uint8_t linear;
    uint16_t linear_slot;
    uint32_t linear_revision;""")
    anchor = "static boot101_image_info boot101_views[TVC];\n"
    source = change(source, anchor, anchor + ENUM + LINK)
    anchor = "    return (boot101_image_info){\n"
    source = change(source, anchor, SNAPSHOT + anchor +
                    "        .linear = (uint8_t)linear, .linear_slot = slot, .linear_revision = revision,\n")
    anchor = "                  boot101_upload_counts(im, t->serial) : 0"
    source = change(source, anchor, "                  (linear ? guest : boot101_upload_counts(im, t->serial)) : 0")
    source = change(source, 'tile_d=%u upload=%s",', 'tile_d=%u upload=%s%s",')
    anchor = 'i->upload ? i->upload : "unknown");'
    source = change(source, anchor, anchor[:-2] + ",\n            boot101_linear_label(linear));")
    anchor = "        int n = snprintf(image, sizeof image,"
    source = change(source, anchor, """        unsigned linear = i->linear;
        if (linear && i->counts)
            linear = boot101_linear_recheck(i->linear_slot, i->linear_revision, ticket, i->counts);
""" + anchor)
    source = change(source, "        unsigned c = i->counts;", "        unsigned c = linear == i->linear ? i->counts : 0;")
    source = change(source, '"cpu=upload_%s mip0_n=', '"cpu=%s mip0_n=')
    return change(source, '(c >> 28) ? "tracked" : "initial", c & 127u,',
                  'i->linear ? "linear_guest" : (c >> 28) ? "upload_tracked" : "upload_initial", c & 127u,')


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    if type(tree) is not dict:
        raise ValueError("expected run-values02 Android source mapping")
    for name, expected in PINS.items():
        data = tree.get(name)
        if type(data) is not bytes or sha256(data).hexdigest() != expected:
            raise ValueError(f"run-values02 {name} preimage mismatch")
    return {
        TEXTURES: textures(tree[TEXTURES].decode()).encode(),
        DESCRIPTORS: descriptors(tree[DESCRIPTORS].decode()).encode(),
    }
