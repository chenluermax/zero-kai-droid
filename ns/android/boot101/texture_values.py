"""Seed sampled OnePad BGRA8 first uses and observe the original upload and FS slot."""

from hashlib import sha256


DESCRIPTORS = "gfx_vk_exec_descriptors.inc"
TEXTURES = "gfx_vk_tex.c"
PINS = {
    DESCRIPTORS: "8aee308ad4287c1c794bd1bcac11e5ae89a015cfcbb9e5db0b6f060324f8024b",
    TEXTURES: "4937f190166fb28b3a276b0af984942a3cefb2d0da944fbc85dfd7412f2a06f0",
}

TARGET = """static int boot101_target(const tex_t *t) {
    unsigned w = t->d.width;
    return t->d.format == NVN_FORMAT_BGRA8 && w == t->d.height && (w == 64 || w == 512 || w == 1024);
}

"""

UPLOAD = TARGET + """// Snapshot only the CPU copy that is about to be recorded. No guest storage retained.
extern uint64_t g_tex_gen;
_Thread_local uint64_t boot101_sampling;
enum { BOOT101_UPLOADS = 256 };
typedef struct {
    uintptr_t image;
    uint64_t serial, gen, revision;
    unsigned counts;
    const char *status;
} boot101_upload;
static _Thread_local boot101_upload boot101_uploads[BOOT101_UPLOADS];
static uint64_t boot101_revisions[BOOT101_UPLOADS];

static unsigned boot101_bucket(const vkimg_t *im) {
    uintptr_t k = (uintptr_t)im >> 5;
    // Reserve half the slots for the measured format so other uploads cannot
    // evict its first-use diagnostic before the two observation windows.
    return (k ^ (k >> 8) ^ (k >> 16)) % (BOOT101_UPLOADS / 2) +
        (im->nvn_format == NVN_FORMAT_BGRA8 ? BOOT101_UPLOADS / 2 : 0);
}

// Invalidate even on an unsupported, failed or partial re-upload on another thread.
static boot101_upload *boot101_begin_upload(const vkimg_t *im, uint64_t serial) {
    unsigned k = boot101_bucket(im);
    boot101_upload *u = &boot101_uploads[k];
    *u = (boot101_upload){.image = (uintptr_t)im, .serial = serial, .status = "failed",
        .gen = __atomic_load_n(&g_tex_gen, __ATOMIC_RELAXED),
        .revision = __atomic_add_fetch(&boot101_revisions[k], 1, __ATOMIC_RELAXED)};
    return u;
}

// A new registration elsewhere need not discard the first-use record of a live
// BGRA8 image. Its slot is invalidated on image drop as well as on every upload.
static const boot101_upload *boot101_record(const vkimg_t *im, uint64_t serial) {
    unsigned k = boot101_bucket(im);
    const boot101_upload *u = &boot101_uploads[k];
    return serial && u->serial == serial && u->image == (uintptr_t)im &&
        (im->nvn_format == NVN_FORMAT_BGRA8 || u->gen == __atomic_load_n(&g_tex_gen, __ATOMIC_RELAXED)) &&
        u->revision == __atomic_load_n(&boot101_revisions[k], __ATOMIC_RELAXED) ? u : NULL;
}

unsigned boot101_upload_counts(const vkimg_t *im, uint64_t serial);
unsigned boot101_upload_counts(const vkimg_t *im, uint64_t serial) {
    const boot101_upload *u = boot101_record(im, serial);
    return u ? u->counts : 0;
}

const char *boot101_upload_status(const vkimg_t *im, uint64_t serial);
const char *boot101_upload_status(const vkimg_t *im, uint64_t serial) {
    const boot101_upload *u = boot101_record(im, serial);
    return u ? u->status : "unknown";
}

// Four 7-bit counts, then the tracked-upload flag. A valid grid has at least one point.
static unsigned boot101_rgba(const uint8_t *dst, size_t slab, size_t pitch, unsigned w, unsigned h, int tracked) {
    if (!dst || !w || !h || w > 16384 || h > 16384 || pitch != w * 4u || slab != pitch * h) return 0;
    unsigned nx = w < 8 ? w : 8, ny = h < 8 ? h : 8;
    unsigned rgb = 0, alpha = 0, opaque = 0;
    for (unsigned y = 0; y < ny; ++y) {
        unsigned row = ((2 * y + 1) * h) / (2 * ny);
        for (unsigned x = 0; x < nx; ++x) {
            unsigned col = ((2 * x + 1) * w) / (2 * nx);
            const uint8_t *p = dst + row * pitch + col * 4u;
            rgb += (p[0] | p[1] | p[2]) != 0;
            alpha += p[3] != 0;
            opaque += p[3] == 255;
        }
    }
    return nx * ny | (rgb << 7) | (alpha << 14) | (opaque << 21) | ((unsigned)!!tracked << 28);
}

"""

GUARD = """// Caller is inside the original first-use decision. Only a new sampled image
// may be seeded. The policy never promotes it to a tracked CPU writer.
static const char *boot101_seed_check(const tex_t *t, const vkfmt_t *f, const vkimg_t *im, int unused, int on) {
    if (!on) return "disabled";
    if (!boot101_target(t) || !t->serial || boot101_sampling != t->serial) return "not_sampled";
    if (im->gpu_w || im->wseq || im->packaged || im->lin_mem || im->fb_on || im->bc_of || im->flags) return "owned";
    if (!unused || im->novl || !im->pix || im->pool != (uint64_t)(uintptr_t)t->pool ||
        im->off != t->off || im->size <= 0 || (uint64_t)im->size != t->L.size) return "alias";
    const nvn_texdesc *d = &t->d;
    if (d->target != NVN_TEXTURE_TARGET_2D || d->depth != 1 || d->levels != 1 ||
        (unsigned)d->samples > 1 || d->flags || d->stride || d->pkg_block_h ||
        t->has_layout || t->has_pkg_data) return "description";
    if (f->compressed || f->dec || f->depth || f->stencil || f->bpb != 4 || f->bw != 1 || f->bh != 1 ||
        f->vk != VK_FORMAT_B8G8R8A8_UNORM || im->fmt != f->vk || im->nvn_format != d->format ||
        im->w != d->width || im->h != d->height || im->d != 1 || im->layers != 1 || im->levels != 1 ||
        im->samples != 1 || im->layout != VK_IMAGE_LAYOUT_UNDEFINED) return "image";
    const pool_t *pool = t->pool;
    if (!pool || pool->magic != MAGIC('P','O','O','L') || !pool->mem || !t->mem ||
        pool->vp || pool->vmode || sparse_tex(t)) return "pool";
    unsigned flags = pool->flags;
    if (flags != (NVN_MEMORY_POOL_FLAGS_GPU_CACHED | NVN_MEMORY_POOL_FLAGS_CPU_NO_ACCESS) &&
        flags != (NVN_MEMORY_POOL_FLAGS_GPU_CACHED | NVN_MEMORY_POOL_FLAGS_CPU_UNCACHED) &&
        flags != (NVN_MEMORY_POOL_FLAGS_GPU_CACHED | NVN_MEMORY_POOL_FLAGS_CPU_CACHED)) return "pool_flags";
    nvn_texlayout layout;
    nvn_tex_layout(d, &layout);
    uint64_t n = t->L.size;
    if (n != (uint64_t)d->width * d->height * 4 || layout.size != n || layout.layer_size != n ||
        t->L.layer_size != n || layout.layers != 1 || t->L.layers != 1 || layout.align != 512 ||
        t->L.align != layout.align || layout.bpb != 4 || t->L.bpb != 4 || t->L.tileH != layout.tileH ||
        t->L.tileD != layout.tileD) return "layout";
    uintptr_t start = (uintptr_t)t->mem, base = (uintptr_t)pool->mem;
    if (pool->size > UINTPTR_MAX - base || t->off < 0 || (t->off & 511) || (start & 511) ||
        (uint64_t)t->off > INT64_MAX - n || n > pool->size || (uint64_t)t->off > pool->size - n ||
        start != base + (uint64_t)t->off) return "range";
    if (!nvn_dirty_span(t->mem, n) || nvn_sparse_address_pool(start, n) ||
        !mtl_addr(start, n, NULL, NULL)) return "mapping";
    if (vk_ubd_overlaps(start, n) || vk_gpu_pending(start, n)) return "pending";
    if (cpu_storage_gpu_written(t)) return "gpu_alias";
    if (!mem_any(t->mem, n)) return "zero";
    return NULL;
}

"""

DECIDE = """    if (boot101_target(t) && !t->d.flags && !t->has_layout && !t->has_pkg_data) {
        const char *why = boot101_seed_check(t, f, im, unused, on);
        if (!why) return TEX_CONTENT_INITIAL;
        boot101_begin_upload(im, t->serial)->status = why;
        return TEX_CONTENT_NONE;
    }
"""

BEFORE_COPY = """            if (boot101_seed) {
                uintptr_t start = (uintptr_t)t->mem;
                if (!dst || slab != t->L.size || pitch != (size_t)w * 4 || !mem_any(dst, slab)) {
                    boot101_cpu->status = "empty_stage";
                    free(copy);
                    return 0;
                }
                if (im->gpu_w || im->wseq || im->novl || im->pkg_sparse || vk_ubd_overlaps(start, slab) ||
                    vk_gpu_pending(start, slab) || !boot101_span || vk_pool_gen() != boot101_pool_gen ||
                    nvn_dirty_since_span(boot101_span, t->mem, slab, boot101_stamp)) {
                    boot101_cpu->status = "changed";
                    free(copy);
                    return 0;
                }
            }
"""

SAMPLE = """            if (!lv && !ly && !since && !im->gpu_w && !im->pkg_sparse && !im->wseq &&
                !f->compressed && !f->dec && !f->depth && !f->stencil && bw == 1 && bh == 1 && bpb == 4 &&
                t->d.target == NVN_TEXTURE_TARGET_2D && !(t->d.flags & NVN_TEXTURE_FLAGS_SPARSE) &&
                (t->d.format == NVN_FORMAT_RGBA8 || t->d.format == NVN_FORMAT_RGBA8_SRGB ||
                 t->d.format == NVN_FORMAT_BGRA8) &&
                im->layers == 1 && im->samples == 1 && z == 1 && w == t->d.width && h == t->d.height)
                boot101_cpu->counts = boot101_rgba(dst, slab, pitch, w, h, track_writes);
"""

TYPES = """typedef struct {
    uint64_t epoch, gen;
    VkImageView view;
    unsigned tid, width, height, depth, layers, levels, nvn, format, view_format;
    unsigned level, nlevels, layer, nlayers, counts;
    uint64_t bytes;
    unsigned flags, pool_flags, stride, tile_h, tile_d;
    uint8_t attachment, gpu_write, tracked, pkg_data, pkg_layout;
    const char *upload;
} boot101_image_info;

typedef struct {
    uint64_t tex, samp;
    uint32_t pools;
    int tid, sid, sampler, historical, hit, observed;
    boot101_image_info image;
} boot101_resolution;
static _Thread_local boot101_resolution *boot101_collect;
static _Thread_local int boot101_reused;

"""

SAMPLER = """    if (boot101_collect) {
        boot101_collect->sid = sid;
        boot101_collect->sampler = !!s;
        boot101_collect->historical = !!seq;
    }
"""

VIEWS = """// Parallel to the original view table. Keep the original view creation observations
// on hits, including hits populated by another stage. Never follow a cached image pointer.
extern _Thread_local uint64_t boot101_sampling;
const char *boot101_upload_status(const vkimg_t *im, uint64_t serial);
unsigned boot101_upload_counts(const vkimg_t *im, uint64_t serial);
static boot101_image_info boot101_views[TVC];

static boot101_image_info boot101_view_info(int tid, const tex_t *t, const vkimg_t *im,
                                            VkImageView view, uint64_t gen) {
    if (!im || !view || gen != __atomic_load_n(&g_tex_gen, __ATOMIC_RELAXED)) return (boot101_image_info){0};
    return (boot101_image_info){
        .epoch = g_set_epoch, .gen = gen, .view = view, .tid = (unsigned)tid,
        .width = im->w, .height = im->h, .depth = im->d, .layers = im->layers, .levels = im->levels,
        .nvn = (unsigned)t->d.format, .format = (unsigned)im->fmt, .view_format = (unsigned)vk_view_fmt,
        .level = vk_view_lv0, .nlevels = vk_view_nlv, .layer = vk_view_ly0, .nlayers = vk_view_layers,
        .attachment = !!im->wseq, .gpu_write = !!im->gpu_w, .tracked = !!im->packaged,
        .pkg_data = !!t->has_pkg_data, .pkg_layout = !!t->has_layout,
        .flags = (unsigned)t->d.flags, .bytes = t->L.size, .stride = t->d.stride,
        .tile_h = t->L.tileH, .tile_d = t->L.tileD,
        .pool_flags = t->pool && im->pool == (uint64_t)(uintptr_t)t->pool &&
                      t->pool->magic == MAGIC('P','O','O','L') ? t->pool->flags : UINT32_MAX,
        .upload = boot101_upload_status(im, t->serial),
        .counts = !im->gpu_w && !im->wseq && !vk_view_lv0 && !vk_view_ly0 && !g_fb_redirect ?
                  boot101_upload_counts(im, t->serial) : 0
    };
}

"""

HIT = """        if (boot101_collect) {
            const boot101_image_info *info = &boot101_views[ck];
            boot101_collect->hit = 1;
            if (info->epoch == g_set_epoch && info->gen == g_tvc[ck].gen &&
                info->gen == __atomic_load_n(&g_tex_gen, __ATOMIC_RELAXED) &&
                info->tid == (unsigned)tid && info->view == ii->imageView && ii->imageView)
                boot101_collect->image = *info;
        }
"""

FILL = """        if (ii->imageView) {
            boot101_image_info info = boot101_view_info(tid, t, im, ii->imageView, boot101_gen);
            if (!g_fb_redirect) boot101_views[ck] = info;
            if (boot101_collect) boot101_collect->image = info;
        }
"""

COLLECT = """                if (st == 1 && s->key == 0x44760c2d97b3b772ull && b->kind == RK_TEX &&
                    b->desc == RD_SAMPLED && b->binding == 1 && b->reg == 0 && b->samp == RS_TEX && cnt == 1) {
                    boot101_collect = &boot101_entry.resolution;
                    *boot101_collect = (boot101_resolution){.tex = gtex, .samp = gsamp, .pools = gpool,
                        .observed = !boot101_entry.resolution.observed ? 1 : -1};
                }
"""

REPORT = """
static unsigned boot101_texture_bit(uint64_t ticket, unsigned draw) {
    return (ticket == 1800 || ticket == 2100) && draw && draw <= 24 ? 1u << (draw - 1) : 0;
}

static int boot101_texture_current(const boot101_binding *fragment) {
    const boot101_resolution *r = &fragment->resolution;
    if (fragment->epoch != g_set_epoch || fragment->memo != boot101_used[1] ||
        r->observed != 1 || !fragment->texture || !fragment->reason ||
        r->tex != __atomic_load_n(&g_tex_gen, __ATOMIC_RELAXED) ||
        r->samp != __atomic_load_n(&g_samp_gen, __ATOMIC_ACQUIRE) || r->pools != vk_pool_gen()) return 0;
    if (!fragment->memo) return !boot101_reused;
    const set_memo_t *m = g_smemo[1];
    return m && fragment->memo == m && m->s == S.sh[1] && m->set == fragment->set &&
        m->epoch == fragment->epoch && m->bind == g_bind_gen[1] &&
        m->tex == r->tex && m->samp == r->samp && m->pool == r->pools;
}

static void boot101_value_texture(const boot101_binding *fragment, uint64_t ticket, unsigned draw) {
    static unsigned emitted[2];
    unsigned bit = boot101_texture_bit(ticket, draw);
    if (!bit || !fragment || !S.sh[0] || S.sh[0]->key != 0xe404f2c96f5a4db6ull ||
        !S.sh[1] || fragment->stage != 1 || fragment->key != 0x44760c2d97b3b772ull ||
        S.sh[1]->key != fragment->key || fragment->layout != S.sh[1]->dsl || !fragment->set) return;
    if (__atomic_fetch_or(&emitted[ticket == 2100], bit, __ATOMIC_RELAXED) & bit) return;
    if (!boot101_texture_current(fragment)) {
        VKLOG("boot101 texture ticket=%llu draw=%u texture=unknown", (unsigned long long)ticket, draw);
        return;
    }
    const boot101_resolution *r = &fragment->resolution;
    const boot101_image_info *i = &r->image;
    char image[576], upload[128], pool_flags[16];
    const char *detail = "image=unknown", *cpu = "cpu=unknown";
    if (i->view && i->gen == r->tex && i->epoch == fragment->epoch &&
        i->tid == (unsigned)r->tid && strcmp(fragment->texture, "real") == 0) {
        if (i->pool_flags != UINT32_MAX) snprintf(pool_flags, sizeof pool_flags, "%u", i->pool_flags);
        int n = snprintf(image, sizeof image,
            "image=at_view w=%u h=%u d=%u layers=%u levels=%u nvn=%u vk=%u view_vk=%u "
            "level=%u nlevels=%u layer=%u nlayers=%u attachment=%u gpu_write=%u tracked=%u pkg_data=%u pkg_layout=%u "
            "tex_flags=%u pool_flags=%s bytes=%llu stride=%u tile_h=%u tile_d=%u upload=%s",
            i->width, i->height, i->depth, i->layers, i->levels, i->nvn, i->format, i->view_format,
            i->level, i->nlevels, i->layer, i->nlayers, i->attachment, i->gpu_write, i->tracked,
            i->pkg_data, i->pkg_layout, i->flags, i->pool_flags != UINT32_MAX ? pool_flags : "unknown",
            (unsigned long long)i->bytes, i->stride, i->tile_h, i->tile_d, i->upload ? i->upload : "unknown");
        if (n > 0 && (size_t)n < sizeof image) detail = image;
        unsigned c = i->counts;
        if (c && detail == image) {
            n = snprintf(upload, sizeof upload, "cpu=upload_%s mip0_n=%u rgb_nz=%u alpha_nz=%u alpha_full=%u",
                         (c >> 28) ? "tracked" : "initial", c & 127u, (c >> 7) & 127u,
                         (c >> 14) & 127u, (c >> 21) & 127u);
            if (n > 0 && (size_t)n < sizeof upload) cpu = upload;
        }
    }
    VKLOG("boot101 texture ticket=%llu draw=%u texture=%s tex_reason=%s memo_hit=%d view_hit=%d "
          "tid=%d sid=%d pool=unknown sampler=%s historical=%d %s %s gpu_pixels=unknown",
          (unsigned long long)ticket, draw, fragment->texture, fragment->reason, boot101_reused, r->hit,
          r->tid, r->sid, r->sampler ? "resolved" : "dummy", r->historical, detail, cpu);
}
"""


def insert(source: str, anchor: str, before: str = "", after: str = "") -> str:
    if source.count(anchor) != 1:
        raise ValueError(f"texture evidence anchor mismatch: {anchor[:48]}")
    return source.replace(anchor, before + anchor + after)


def descriptors(source: str) -> str:
    source = insert(source, "static VkSampler samp_for(", before=TYPES)
    source = insert(source, "    return s ? s : vk_dummy_sampler();", before=SAMPLER)
    source = insert(source, "    const char *texture, *reason, *constant;", after="\n    boot101_resolution resolution;")
    source = insert(source, "static int tex_desc_for(", before=VIEWS)
    source = insert(source, "    int tid = (int)(h & 0xfffff); const view_t *v = NULL; const tex_t *t = NULL;",
                    after="\n    if (boot101_collect) boot101_collect->tid = tid;")
    source = insert(source, "        return g_tvc[ck].num;", before=HIT)
    source = insert(source, "    if (tid && g_var_now != 3 && vk_tex_by_id(tid, &v, &t) && t) {",
                    before="    uint64_t boot101_gen = __atomic_load_n(&g_tex_gen, __ATOMIC_RELAXED);\n")
    source = insert(source, "        vkimg_t *im = NULL; ii->imageView = vf ?",
                    before="        boot101_sampling = !storage && !g_fb_redirect && t->d.format == NVN_FORMAT_BGRA8 ? t->serial : 0;\n")
    source = insert(source, "if (storage && im) im->gpu_w = 1;", after="\n        boot101_sampling = 0;")
    source = insert(source, "        if (ii->imageView && !g_fb_redirect) { g_tvc[ck].epoch", before=FILL)
    source = insert(source, "    boot101_dummy = VK_NULL_HANDLE;", after="\n    if (st == 1) boot101_reused = 0;")
    source = insert(source, "            return g_smemo[st]->set; }", before="            if (st == 1) boot101_reused = 1;\n")
    source = insert(source, "                int num = tex_desc_for(st, b, h, &ii[nii + k], 0);",
                    before=COLLECT, after="\n                boot101_collect = NULL;")
    return source + REPORT


def textures(source: str) -> str:
    signature = "static size_t pkg_upload_(vkimg_t *im, const tex_t *t, const vkfmt_t *f, int track_writes, const uint64_t *since) {"
    source = insert(source, signature, before=UPLOAD + """static int mem_any(const uint8_t *, uint64_t);
uint32_t vk_pool_gen(void);
int vk_gpu_pending(uint64_t, uint64_t);
""", after="""
    boot101_upload *boot101_cpu = boot101_begin_upload(im, t->serial);
    int boot101_seed = !track_writes && !t->d.flags && boot101_target(t) && !t->has_layout && !t->has_pkg_data;
    uint32_t boot101_pool_gen = boot101_seed ? vk_pool_gen() : 0;
    uint64_t boot101_stamp = boot101_seed ? nvn_dirty_now() : 0;
    const void *boot101_span = boot101_seed ? nvn_dirty_span(t->mem, t->L.size) : NULL;""")
    source = insert(source, "    const uint8_t *mem = t->mem; uint8_t *copy = NULL;",
                    before="""    if (boot101_seed && (!boot101_span || im->gpu_w || im->wseq || im->novl ||
        vk_pool_gen() != boot101_pool_gen || vk_ubd_overlaps((uintptr_t)t->mem, t->L.size) ||
        vk_gpu_pending((uintptr_t)t->mem, t->L.size))) {
        boot101_cpu->status = "changed";
        return 0;
    }
""")
    source = insert(source, "            VkBufferImageCopy r = {so, 0, 0, {im->aspect & VK_IMAGE_ASPECT_COLOR_BIT ?",
                    before=BEFORE_COPY + SAMPLE)
    source = insert(source, "            vkCmdCopyBufferToImage(cb, sb, im->img, VK_IMAGE_LAYOUT_GENERAL, 1, &r);",
                    after='\n            boot101_cpu->status = track_writes ? "tracked" : "initial";')
    source = insert(source, "    vkCmdCopyBufferToImage(cb, b, im->img, VK_IMAGE_LAYOUT_GENERAL, 1, &r);",
                    after='\n    if (boot101_target(t)) boot101_begin_upload(im, t->serial)->status = "linear";')
    source = insert(source, "    vk_lrz_forget(im); if (im->lin_mem)",
                    before="    __atomic_add_fetch(&boot101_revisions[boot101_bucket(im)], 1, __ATOMIC_RELAXED);\n")
    source = insert(source, "    if (t->mem && lin_copy(im, t, f)) return im;",
                    before="""    if (first && boot101_target(t))
        boot101_begin_upload(im, t->serial)->status = !t->mem ? "no_memory" :
            t->d.flags ? "tex_flags" : "metadata";
""")
    # Only the internal first-use function needs to see the already selected image.
    for suffix in (";", " {"):
        anchor = "static int cpu_content_tex(const tex_t *t, const vkfmt_t *f, int unused)" + suffix
        if source.count(anchor) != 1:
            raise ValueError("cpu_content_tex signature mismatch")
        source = source.replace(anchor, anchor.replace("int unused)", "int unused, const vkimg_t *im)"))
    source = insert(source, "        else if (first) content = cpu_content_tex(t, f, unused && !im->gpu_w", after=", im")
    source = insert(source, "static int boot101_initial(const tex_t *texture) {", before=GUARD)
    return insert(source, "    if (!on || !t->pool || t->has_layout || t->d.samples > 1) return 0;", before=DECIDE)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    if type(tree) is not dict:
        raise ValueError("expected Android source mapping")
    for name, digest in PINS.items():
        data = tree.get(name)
        if type(data) is not bytes or sha256(data).hexdigest() != digest:
            raise ValueError(f"run-onepad01 {name} preimage mismatch")
    return {
        DESCRIPTORS: descriptors(tree[DESCRIPTORS].decode()).encode(),
        TEXTURES: textures(tree[TEXTURES].decode()).encode(),
    }
