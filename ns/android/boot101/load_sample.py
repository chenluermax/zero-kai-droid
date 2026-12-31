"""First sampled LOAD image over verified shared storage. Layer after load_texture."""

from hashlib import sha256

TEX = "gfx_vk_tex.c"
DESC = "gfx_vk_exec_descriptors.inc"
MARK = b"boot101 load-sample"
PRE = {
    TEX: "caab8ad01850f74a9d69ae74bc6500dadfe7813bebccd121682040fea48a3ae9",
    DESC: "9b62eb891e4de936d757c1d390b9ee60aed692c01bccaa56bc531b15c669d0f8",
}
POST = {TEX: "83da8c2bd08c361aecd36ffd1ec262c7101f4f327c37a19fe7146f9267f82797",
        DESC: "74fbe11ede66ef8692e4a935b9ddab95ba51d2a892bbd65c9bdf66103409d666"}

PROTO = b"""void boot101_sample_end(const tex_t *, vkimg_t *, int, uint64_t, uint64_t, uint32_t, const char *);
"""

SCOPE = PROTO + b"""uint32_t vk_pool_gen(void);
static const char *boot101_sample_scope(const dmsv_bind *b, const tex_t *t, const view_t *v,
                                        uint64_t gen, const boot101_resolution *r) {
    if (r->observed != 1 || r->hit || b->kind != RK_TEX || b->desc != RD_SAMPLED ||
        b->binding != 1 || b->reg || b->samp != RS_TEX || b->count != 1 ||
        b->dim != 1 || b->flags || r->tid <= 0) return "binding";
    if (r->sid <= 0 || !r->sampler || r->historical) return "sampler";
    if (r->tex != gen || gen != __atomic_load_n(&g_tex_gen, __ATOMIC_ACQUIRE) ||
        r->samp != __atomic_load_n(&g_samp_gen, __ATOMIC_ACQUIRE) ||
        r->pools != vk_pool_gen()) return "generation";
    if (t->set_swz || t->stencil || (v && (v->set_levels || v->set_layers || v->set_format ||
        v->set_target || v->set_swizzle || v->set_dsmode))) return "override";
    return NULL;
}

"""
ARM = b"""        const boot101_resolution *load = st == 1 && !storage && !vf && !g_fb_redirect &&
            boot101_collect && t->serial && t->d.format == NVN_FORMAT_RGBA16F &&
            t->d.width == 228 && t->d.height == 128 && t->d.flags == NVN_TEXTURE_FLAGS_IMAGE &&
            S.sh[0] && S.sh[1] && !S.sh[2] && !S.sh[3] && !S.sh[4] &&
            boot101_target_pair(S.sh[0]->key, S.sh[1]->key) ? boot101_collect : NULL;
        const char *load_reason = load ? boot101_sample_scope(b, t, v, boot101_gen, load) : NULL;
        if (load && !load_reason) boot101_sampling = t->serial;
"""
END = b"""        if (load) boot101_sample_end(t, im, !!ii->imageView, load->tex, load->samp,
                                      load->pools, load_reason);
"""

STATE = PROTO + b"""extern const vkpool_t *boot101_load_pool(uint64_t address, uint64_t length);
extern uint64_t g_samp_gen;
enum { LS_BYTES = 237568, LS_PITCH = 1824, LS_USED = 233472 };
typedef struct {
    const vkimg_t *image;
    uint64_t serial, gen, samp, stamp, chunk, offset;
    uint32_t pools;
    VkBuffer buffer;
    const void *span;
    int enabled, first, fresh, existing, empty, initial, active, copied;
    const char *why;
} boot101_sample_state;
static _Thread_local boot101_sample_state boot101_sample;
static _Thread_local int boot101_sample_current;
static const char *boot101_sample_check(const tex_t *, const vkimg_t *, const vkfmt_t *, int);

// Little-endian RGBA16F. Ignore row padding. Reject nonfinite components,
// implausible alpha and data with no visible positive normal colour.
static const char *boot101_sample_pixels(const uint8_t *dst, size_t pitch, size_t slab) {
    if (!dst || pitch != LS_PITCH || slab != LS_USED) return "stage_size";
    int visible = 0;
    for (size_t i = 0; i < LS_USED; i += 8) {
        int lit = 0;
        for (unsigned j = 0; j < 8; j += 2) {
            unsigned v = dst[i+j] | ((unsigned)dst[i+j+1] << 8);
            if ((v & 0x7c00u) == 0x7c00u) return "nonfinite";
            if (j < 6) lit |= v >= 0x0400u && v < 0x7c00u;
            else {
                if (v > 0x3c00u && v != 0x8000u) return "alpha_range";
                visible |= lit && v >= 0x0400u && v <= 0x3c00u;
            }
        }
    }
    return visible ? NULL : "empty";
}

// Recheck every effective 16-byte run against the original block-linear
// mapping. The final 32 bytes per row are outside the image.
static const char *boot101_sample_compare(const uint8_t *src, const uint8_t *dst) {
    for (unsigned y = 0; y < 128; ++y)
        for (unsigned x = 0; x < LS_PITCH; x += 16) {
            uint64_t off = nvn_bl_offset(x, y, 0, 29 * 64, 128, 4, 0);
            if (off > LS_BYTES - 16 || memcmp(src + off, dst + y * LS_PITCH + x, 16))
                return "changed_bytes";
        }
    return NULL;
}

"""
CHECK = b"""static const char *boot101_sample_check(const tex_t *t, const vkimg_t *im,
                                        const vkfmt_t *f, int again) {
    boot101_sample_state *s = &boot101_sample;
    if (boot101_sampling != t->serial || s->serial != t->serial || s->image != im ||
        !boot101_sample_current || !vk_sub_open()) return "registration";
    if (s->gen != __atomic_load_n(&g_tex_gen, __ATOMIC_ACQUIRE) ||
        s->samp != __atomic_load_n(&g_samp_gen, __ATOMIC_ACQUIRE)) return "generation";
    if (s->pools != vk_pool_gen()) return "pool_changed";
    if (!s->first || s->existing) return "reuse";
    if (!s->fresh) return "occupied";
    if (!s->empty || im->packaged || im->pkg_sparse || packaged_tex(t)) return "tracked";
    if (!s->enabled) return "disabled";
    if (!s->initial || im->layout != VK_IMAGE_LAYOUT_GENERAL ||
        !(im->usage & VK_IMAGE_USAGE_TRANSFER_DST_BIT)) return "layout_state";
    if (!f || !boot101_load_target(t, im, f) || im->target != NVN_TEXTURE_TARGET_2D ||
        im->vtype != VK_IMAGE_VIEW_TYPE_2D || t->stencil || t->set_swz) return "description";
    if (im->rt_last || im->rt_frames || im->fb_twin || im->fb_wgen || im->bc_draw ||
        im->last_use || im->family_formats || im->family_closed) return "history";
    const char *mapped = boot101_load_mapping(t, im, NULL);
    if (strcmp(mapped, "endpoints")) return mapped;
    unsigned th, td;
    uint32_t row, rows, z, bpb;
    uint64_t base;
    if (nvn_deswizzle_geom(&t->d, 0, 0, &row, &rows, &z, &base, &th, &td, &bpb) ||
        base || row != LS_PITCH || rows != 128 || z != 1 || th != 4 || td || bpb != 8 ||
        nvn_tex_level_gobs(&t->d, 0) != 29) return "geometry";
    uint64_t a = (uintptr_t)t->mem, lo = (uintptr_t)t->pool->mem;
    const vkpool_t *p = boot101_load_pool(a, LS_BYTES);
    if (s->pools != vk_pool_gen()) return "pool_changed";
    if (!p) return "pool_unavailable";
    if (__atomic_load_n(&p->lazy, __ATOMIC_ACQUIRE)) return "lazy";
    if (__atomic_load_n(&p->has_inner, __ATOMIC_ACQUIRE)) return "nested";
    if (p->shadow || p->baseline) return "shadow";
    if (!p->zero_copy || !p->buf || !p->serial || p->left) return "backing";
    if (p->noncoherent || vk_quirk(VQ_ZC_FLUSH)) return "coherence";
    if (p->flags != (int)t->pool->flags || p->base != lo || p->end != lo + t->pool->size ||
        p->lo < lo || p->lo > a || p->hi > p->end || p->hi <= a || LS_BYTES > p->hi-a)
        return "pool_range";
    void *chunk = NULL;
    uint64_t off = 0;
    if (!mtl_addr(a, LS_BYTES, &chunk, &off) || (uintptr_t)chunk != p->lo ||
        off != a-p->lo || p->boff > UINT64_MAX - off - LS_BYTES) return "offset";
    const void *span = nvn_dirty_span(t->mem, LS_BYTES);
    if (!span || s->pools != vk_pool_gen()) return "span_changed";
    if (!again) {
        s->buffer = p->buf; s->chunk = p->serial; s->offset = p->boff + off; s->span = span;
    } else if (s->buffer != p->buf || s->chunk != p->serial || s->offset != p->boff + off ||
               s->span != span) return "rebound";
    if (nvn_dirty_since_span(span, t->mem, LS_BYTES, s->stamp)) return "dirty";
    if (s->pools != vk_pool_gen() || s->gen != __atomic_load_n(&g_tex_gen, __ATOMIC_ACQUIRE) ||
        s->samp != __atomic_load_n(&g_samp_gen, __ATOMIC_ACQUIRE)) return "changed";
    return NULL;
}

// The original first lookup has already prepared the image. Only a real
// view returned to this descriptor may take the existing one-shot upload.
void boot101_sample_end(const tex_t *t, vkimg_t *im, int view, uint64_t gen,
                        uint64_t samp, uint32_t pools, const char *why) {
    boot101_sample_state *s = &boot101_sample;
    int match = !why && im && im == s->image && t->serial == s->serial;
    int first = match && s->first;
    if (!why && (!match || !view || vk_view_fmt != VK_FORMAT_R16G16B16A16_SFLOAT ||
        vk_view_lv0 || vk_view_ly0 || vk_view_layers != 1 || vk_view_nlv != 1 ||
        !(vk_view_usage & VK_IMAGE_USAGE_SAMPLED_BIT))) why = "view";
    if (!why) {
        const vkfmt_t *f = vk_fmt(t->d.format);
        s->gen = gen; s->samp = samp; s->pools = pools;
        why = boot101_sample_check(t, im, f, 0);
        if (!why) {
            s->active = 1;
            s->why = "upload_failed";
            pkg_upload(im, t, f, 0, NULL);
            s->active = 0;
            why = s->copied ? "initial" : s->why;
        }
    }
    static unsigned seen[2];
    if (__atomic_load_n(&seen[first], __ATOMIC_RELAXED) < 16 &&
        __atomic_fetch_add(&seen[first], 1, __ATOMIC_RELAXED) < 16)
        VKLOG("boot101 load-sample frame=%llu first=%d fresh=%d existing=%d reason=%s seed=%d",
              (unsigned long long)g_tex_frame, first, match && s->fresh, match && s->existing,
              why, match && s->copied);
    *s = (boot101_sample_state){0};
}

"""

SNAP = b"""    if (boot101_sampling == t->serial && t->d.format == NVN_FORMAT_RGBA16F) {
        boot101_sample_state *s = &boot101_sample;
        s->serial = t->serial; s->image = im; s->first = first;
        s->existing = boot101_load_existing; s->fresh = unused;
        s->empty = content == TEX_CONTENT_NONE; s->initial = im->layout == VK_IMAGE_LAYOUT_UNDEFINED;
    }
"""
BEFORE = b"""            if (load_seed) {
                const char *why = !dst || !sb || lv || ly || blocks || copy || linear ||
                    slab != LS_USED || pitch != LS_PITCH || z != 1 ? "stage" :
                    boot101_sample_check(t, im, f, 1);
                if (why) { boot101_sample.why = why; free(blocks); free(copy); return 0; }
            }
"""
AFTER = b"""            if (load_seed) {
                const char *why = boot101_sample_pixels(dst, pitch, slab);
                if (!why) why = boot101_sample_check(t, im, f, 1);
                if (!why) why = boot101_sample_compare(mem, dst);
                if (!why) why = boot101_sample_check(t, im, f, 1);
                if (why) { boot101_sample.why = why; free(copy); return 0; }
            }
"""

# Reversible, exact edits. No second descriptor lookup or separate copy command.
def before(anchor, insert):
    return anchor, insert + anchor


EDITS = {
    DESC: (
        before(b"static int tex_desc_for(int st,", SCOPE),
        before(b"        vkimg_t *im = NULL; ii->imageView = vf ?", ARM),
        before(b"        boot101_sampling = 0;", END),
    ),
    TEX: (
        before(b"static size_t pkg_upload_(vkimg_t *im, const tex_t *t, const vkfmt_t *f, int track_writes, const uint64_t *since) {", STATE),
        before(b"    boot101_upload *boot101_cpu = boot101_begin_upload(im, t->serial);",
               b"    int load_seed = boot101_sample.active && boot101_sample.image == im && !track_writes && !since;\n"),
        before(b"    const uint8_t *mem = t->mem; uint8_t *copy = NULL;",
               b"    if (load_seed) {\n"
               b"        const char *why = boot101_sample_check(t, im, f, 1);\n"
               b"        if (why) { boot101_sample.why = why; return 0; }\n"
               b"    }\n"),
        before(b"            if (linear) {   // linear storage: rows", BEFORE),
        before(b"            VkBufferImageCopy r = {so, 0, 0, {im->aspect &", AFTER),
        before(b'            boot101_cpu->status = track_writes ? "tracked" : "initial";',
               b"            if (load_seed) boot101_sample.copied = 1;\n"),
        (b'    *flush = nvn_flushed(t->mem, n) ?', b'    if (flush) *flush = nvn_flushed(t->mem, n) ?'),
        (b"source=unverified seed=0", b"lookup_source=unverified lookup_seed=0"),
        before(b"static vkimg_t *vk_tex_(const tex_t *t);", CHECK),
        before(b"    if (boot101_load.image) boot101_load.image = 0;",
               b"    if (boot101_sampling && t && t->d.format == NVN_FORMAT_RGBA16F)\n"
               b"        boot101_sample = (boot101_sample_state){.stamp = nvn_dirty_now()};\n"),
        before(b"    int boot101_load_prepare = first && im->layout != VK_IMAGE_LAYOUT_GENERAL;", SNAP),
        before(b"    if (boot101_target(t) && !t->d.flags && !t->has_layout && !t->has_pkg_data) {",
               b"    if (boot101_sampling == t->serial && t->d.format == NVN_FORMAT_RGBA16F) boot101_sample.enabled = on;\n"),
        before(b"    int ok = r && r->ok; if (ok) t_treg = *r;",
               b"    boot101_sample_current = r && r->ok && r == &g_treg[tid].cur && (!job || r->seq < job);\n"),
    ),
}


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    result = {}
    for name, digest in PRE.items():
        value = tree.get(name) if type(tree) is dict else None
        if type(value) is not bytes or sha256(value).hexdigest() != digest:
            raise ValueError("LOAD sample preimage mismatch: " + name)
        for old, new in EDITS[name]:
            if value.count(old) != 1:
                raise ValueError("ambiguous LOAD sample anchor: " + name)
            value = value.replace(old, new, 1)
        if value.count(MARK) != int(name == TEX) or sha256(value).hexdigest() != POST[name]:
            raise ValueError("LOAD sample postimage mismatch: " + name)
        result[name] = value
    return result
