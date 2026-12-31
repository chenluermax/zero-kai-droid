"""Bounded LOAD evidence for run-map01. No guest payload is read or uploaded."""

from hashlib import sha256


NAME = "gfx_vk_tex.c"
PREIMAGE = "1bb2814a67d3bac12661f9a8322d0e8dd499b476ee1f59985d34ad4af7dfade4"
POSTIMAGE = "caab8ad01850f74a9d69ae74bc6500dadfe7813bebccd121682040fea48a3ae9"
MARK = b"boot101 load-texture"

HELPERS = b"""// A storage descriptor and a sampled descriptor both request an ordinary
// view. Only the later descriptor snapshot sees the storage-write mark.
int nvn_flushed(const void *p, uint64_t n);
static int cpu_storage_gpu_written(const tex_t *t);
enum { LT_LOOKUP, LT_ATTACHMENT, LT_SAMPLE, LT_STORAGE, LT_OWNED, LT_KINDS };
typedef struct {
    uintptr_t image;
    uint64_t serial, frame, gen, revision;
    uint32_t pools;
    unsigned first, existing, fresh, gpu, attachment, alias, tracked, index, view;
    const char *plan, *mapping, *flush;
} boot101_load_state;
static _Thread_local boot101_load_state boot101_load;

static int boot101_load_target(const tex_t *t, const vkimg_t *im, const vkfmt_t *f) {
    const nvn_texdesc *d = &t->d;
    return d->width == 228 && d->height == 128 && d->format == NVN_FORMAT_RGBA16F &&
        d->flags == NVN_TEXTURE_FLAGS_IMAGE && d->target == NVN_TEXTURE_TARGET_2D &&
        d->depth == 1 && d->levels == 1 && (unsigned)d->samples <= 1 && !d->stride &&
        !d->pkg_block_h && !t->has_layout && !t->has_pkg_data && t->serial &&
        t->pool && im->pool == (uint64_t)(uintptr_t)t->pool &&
        t->pool->magic == MAGIC('P','O','O','L') &&
        t->pool->flags == (NVN_MEMORY_POOL_FLAGS_CPU_UNCACHED | NVN_MEMORY_POOL_FLAGS_GPU_CACHED) &&
        im->flags == d->flags && im->off == t->off && im->w == 228 && im->h == 128 &&
        im->d == 1 && im->layers == 1 && im->levels == 1 && im->samples == 1 &&
        im->nvn_format == d->format && im->fmt == VK_FORMAT_R16G16B16A16_SFLOAT &&
        im->aspect == VK_IMAGE_ASPECT_COLOR_BIT && f->vk == im->fmt && f->bpb == 8 &&
        f->bw == 1 && f->bh == 1 && !f->compressed && !f->dec && !f->depth && !f->stencil;
}

// Endpoints only. A whole-span mtl_addr miss across chunks may log addresses.
// Neither endpoint agreement nor a flush overlap proves content ownership.
static const char *boot101_load_mapping(const tex_t *t, const vkimg_t *im, const char **flush) {
    const pool_t *p = t->pool;
    const uint64_t n = 237568;
    if (im->size != (int64_t)n || t->L.size != n || t->L.layer_size != n || t->L.align != 512 ||
        t->L.layers != 1 || t->L.bpb != 8 || t->L.tileH != 4 || t->L.tileD) return "layout";
    uintptr_t a = (uintptr_t)t->mem, base = (uintptr_t)p->mem;
    if (!a || !base || (a & 511) || t->off < 0 || (t->off & 511) || p->size > UINTPTR_MAX - base ||
        n > p->size || (uint64_t)t->off > p->size - n || (uint64_t)t->off > INT64_MAX - n ||
        a != base + (uint64_t)t->off) return "range";
    if (p->vp || p->vmode || sparse_tex(t) || nvn_sparse_address_pool(a, n)) return "sparse";
    if (vk_gpu_pending(a, n)) return "pending";
    if (vk_ubd_overlaps(a, n)) return "deferred";
    if (im->novl || !im->pix || im->fb_on || im->bc_of || im->lin_mem) return "shared";
    if (im->gpu_w || im->wseq) return "owned";
    if (cpu_storage_gpu_written(t)) return "gpu_alias";
    if (!nvn_dirty_span(t->mem, n)) return "no_span";
    void *lo = NULL, *hi = NULL;
    uint64_t x = 0, y = 0;
    if (!mtl_addr(a, 1, &lo, &x) || !mtl_addr(a+n-1, 1, &hi, &y) || !lo || !hi)
        return "unmapped";
    if (lo != hi || (uintptr_t)lo < base || (uintptr_t)lo > a ||
        a - (uintptr_t)lo != x || y - x != n - 1 || y < x) return "split";
    *flush = nvn_flushed(t->mem, n) ? "overlap" : "none";
    return "endpoints";
}

static unsigned boot101_load_quota(unsigned kind, unsigned first) {
    static unsigned seen[LT_KINDS][2];
    unsigned *n = &seen[kind][first];
    if (__atomic_load_n(n, __ATOMIC_RELAXED) >= 8) return 0;
    unsigned k = __atomic_fetch_add(n, 1, __ATOMIC_RELAXED);
    return k < 8 ? k + 1 : 0;
}

static void boot101_load_emit(const boot101_load_state *s, unsigned kind) {
    static const char *const roles[] = {"lookup", "attachment_request", "sample_view",
                                        "storage_mark", "owned_view"};
    VKLOG("boot101 load-texture frame=%llu role=%s first=%u event=%u existing=%u fresh=%u "
          "gpu_before=%u attachment_before=%u alias=%u tracked=%u plan=%s mapping=%s "
          "flush=%s w=228 h=128 nvn=41 vk=97 flags=4 pool_flags=34 source=unverified seed=0",
          (unsigned long long)s->frame, roles[kind], s->first, s->index, s->existing, s->fresh,
          s->gpu, s->attachment, s->alias, s->tracked, s->plan, s->mapping, s->flush);
}

static void boot101_load_observe(const tex_t *t, const vkimg_t *im, const vkfmt_t *f,
                                 int first, int existing, int unused, int content, int prepare) {
    if (!boot101_load_target(t, im, f)) return;
    unsigned index = first ? boot101_load_quota(LT_LOOKUP, 1) : 0;
    if (first && !index) return;
    boot101_load_state *s = &boot101_load;
    *s = (boot101_load_state){
        .image = (uintptr_t)im, .serial = t->serial, .frame = g_tex_frame,
        .gen = __atomic_load_n(&g_tex_gen, __ATOMIC_RELAXED), .pools = vk_pool_gen(),
        .revision = __atomic_load_n(&boot101_revisions[boot101_bucket(im)], __ATOMIC_RELAXED),
        .first = !!first, .existing = !!existing, .fresh = !!unused, .index = index,
        .gpu = !!im->gpu_w, .attachment = !!im->wseq, .alias = !!im->novl, .tracked = !!im->packaged,
        .plan = content == TEX_CONTENT_TRACKED ? "tracked" : content == TEX_CONTENT_INITIAL ? "initial" :
                !first ? "reuse" : prepare && (im->usage & VK_IMAGE_USAGE_TRANSFER_DST_BIT) ?
                "prepare_zero" : "prepare",
        .mapping = "unchecked", .flush = "unchecked"
    };
    if (first) {
        s->mapping = boot101_load_mapping(t, im, &s->flush);
        if (s->pools != vk_pool_gen()) { s->mapping = "changed"; s->flush = "unchecked"; }
        boot101_load_emit(s, LT_LOOKUP);
    }
}

// Image identity is compared only within this lookup. Never re-resolve a
// cached descriptor or use the saved identity to access a released image.
static void boot101_load_edge(const vkimg_t *im, uint64_t serial, int descriptor, int attachment) {
    boot101_load_state *s = &boot101_load;
    if (!s->image) return;
    uintptr_t image = s->image;
    s->image = 0;
    if (!im || (uintptr_t)im != image || s->serial != serial || s->frame != g_tex_frame ||
        s->pools != vk_pool_gen() || s->gen != __atomic_load_n(&g_tex_gen, __ATOMIC_RELAXED) ||
        s->revision != __atomic_load_n(&boot101_revisions[boot101_bucket(im)], __ATOMIC_RELAXED) ||
        s->view != (unsigned)descriptor || im->fb_on || im->bc_of) return;
    if (!descriptor && !attachment) { s->view = 1; s->image = image; return; }
    unsigned kind = attachment ? LT_ATTACHMENT : s->gpu || s->attachment || im->wseq ? LT_OWNED :
                    im->gpu_w ? LT_STORAGE : LT_SAMPLE;
    if (boot101_load_quota(kind, s->first)) boot101_load_emit(s, kind);
}

"""

EDITS = (
    (b"const char *boot101_upload_status(const vkimg_t *im, uint64_t serial);",
     b"static void boot101_load_edge(const vkimg_t *, uint64_t, int, int);\n"),
    (b"    const boot101_upload *u = boot101_record(im, serial);\n    return u ? u->status",
     b"    if (im->nvn_format == NVN_FORMAT_RGBA16F) boot101_load_edge(im, serial, 1, 0);\n"),
    (b"static vkimg_t *vk_tex_(const tex_t *t);", HELPERS),
    (b"    if (!t || !t->serial || t->magic != MAGIC('T', 'E', 'X', 0)) return NULL;",
     b"    if (boot101_load.image) boot101_load.image = 0;\n"),
    (b"    if (!im) {\n        if (keyed) unused = boot101_claim",
     b"    int boot101_load_existing = im != NULL;\n"),
    (b"    if (content == TEX_CONTENT_INITIAL) pkg_upload",
     b"    int boot101_load_prepare = first && im->layout != VK_IMAGE_LAYOUT_GENERAL;\n"),
    (b"    return im;\n}\n// Packaged textures give up",
     b"    if (t->d.format == NVN_FORMAT_RGBA16F && t->d.width == 228 && t->d.height == 128)\n"
     b"        boot101_load_observe(t, im, f, first, boot101_load_existing, unused, content, boot101_load_prepare);\n"),
    (b"    if (as_attachment) { im->wseq = ++g_wseq;",
     b"    if (boot101_load.image) boot101_load_edge(im, t->serial, 0, as_attachment);\n"),
)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("run-map01 texture preimage mismatch")
    for anchor, insert in EDITS:
        if source.count(anchor) != 1:
            raise ValueError("ambiguous LOAD texture anchor")
        source = source.replace(anchor, insert + anchor, 1)
    if source.count(MARK) != 1 or sha256(source).hexdigest() != POSTIMAGE:
        raise ValueError("LOAD texture postimage mismatch")
    return {NAME: source}
