"""Observe LOAD candidates at the end of run-map01 draw preparation."""

from hashlib import sha256


NAME = "gfx_vk_exec_draws.inc"
PREIMAGE = "2902efee147cc6726a304e7f7d1ea4ad4499d0ffa118d7afb2b3011710c5f6bd"
POSTIMAGE = "36a6d338ad503a1b1e8d0e4b2e09fc17c1cdf0786a1c93e863a4b4d21b998d70"

HELPERS = b"""// Preparation cannot distinguish direct arrays from indirect/count draws.
// Observe the selected streams here, before any later vbuf_bound substitution.
static int boot101_load_strip(const pkey *k, int prim, int indexed, const p_draw_idx *idx) {
    return !indexed && !idx && prim == NVN_DRAW_PRIMITIVE_TRIANGLE_STRIP &&
        k->topo == VK_PRIMITIVE_TOPOLOGY_TRIANGLE_STRIP && !k->key[2] && !S.sh[2] &&
        k->key[0] == UINT64_C(0xdf171aeb178a4209) && k->key[1] == UINT64_C(0xff52068bc10377f8);
}

static const boot101_resolution *boot101_load_thumb(const pkey *k, VkPipelineLayout layout,
        int nsets, const VkDescriptorSet *sets, uint32_t ndofs, const uint32_t *dall) {
    static unsigned seen;
    if (__atomic_load_n(&seen, __ATOMIC_RELAXED) || g_x_nobc || k->raster_discard || (g_dbg_draw_live & 4) ||
        !layout || nsets != 2 || !sets[0] || !sets[1] || g_bc.gen != g_cmd_gen || g_bc_stale ||
        g_bc.lay != layout || g_bc.nsets != 2 || g_bc.sets[0] != sets[0] || g_bc.sets[1] != sets[1] ||
        g_bc.ndofs != ndofs || ndofs > sizeof g_bc.dofs / sizeof g_bc.dofs[0] ||
        memcmp(g_bc.dofs, dall, sizeof *dall * ndofs) || !S.sh[0] || S.sh[0]->set != 0 ||
        S.sh[0]->key != k->key[0] || !S.sh[1] || S.sh[1]->key != k->key[1]) return NULL;
    const boot101_binding *f = boot101_lookup(S.sh[1], 1, sets[1]);
    if (!f) return NULL;
    const boot101_resolution *r = &f->resolution;
    const boot101_image_info *i = &r->image;
    if (i->width != 228 || i->height != 128 || !i->view || i->gen != r->tex ||
        i->epoch != f->epoch || !r->tid || i->tid != (unsigned)r->tid ||
        !boot101_texture_current(f) || strcmp(f->texture, "real")) return NULL;
    return __atomic_exchange_n(&seen, 1u, __ATOMIC_RELAXED) ? NULL : r;
}

typedef struct {
    unsigned raw, stream, offset, raw_stride, binding, fmt, off, stride, rate, divisor;
    unsigned shared, source;
} boot101_load_attr;

enum { LOAD_ABSENT, LOAD_UNBOUND, LOAD_FORCED, LOAD_DISABLED, LOAD_NO_ADDRESS, LOAD_INVALID,
       LOAD_ZERO, LOAD_BRIDGE, LOAD_EMPTY, LOAD_WRAP, LOAD_SHORT, LOAD_POOL };

static boot101_load_attr boot101_load_input(const pkey *k, unsigned loc, const VkBuffer *bridges,
                                            unsigned zero) {
    va_st a;
    memcpy(&a, &S.vattr[loc], sizeof a);
    boot101_load_attr v = {.raw = a.fmt, .stream = a.stream, .offset = a.offset,
                           .raw_stride = a.stream < 16 ? S.vstream[a.stream].stride : 0u};
    unsigned i = 0;
    while (i < k->nattr && k->attr[i].loc != loc) ++i;
    if (i == k->nattr) return v;
    unsigned b = v.binding = k->attr[i].binding;
    v.fmt = k->attr[i].fmt;
    v.off = k->attr[i].off;
    for (unsigned j = 0; j < k->nattr; ++j)
        if (j != i && k->attr[j].binding == b) v.shared = 1;
    unsigned j = 0;
    while (j < k->nbind && k->bind[j].binding != b) ++j;
    v.source = LOAD_UNBOUND;
    if (j == k->nbind || b > 16) return v;
    v.stride = k->bind[j].stride;
    v.rate = k->bind[j].rate;
    v.divisor = k->bind[j].divisor;
    if (g_x_nobc || g_bc_stale || g_bc.gen != g_cmd_gen || (g_dbg_draw_live & 2) || !g_bc.vb[b]) return v;
    if (g_var_now == 5) v.source = LOAD_FORCED;
    else if (b == 16) v.source = !a.fmt ? LOAD_DISABLED :
        a.stream < 16 && !S.vbuf[a.stream].address ? LOAD_NO_ADDRESS : LOAD_INVALID;
    else if ((zero >> b) & 1u) v.source = LOAD_ZERO;
    else if (bridges[b]) v.source = LOAD_BRIDGE;
    else if (!S.vbuf[b].address) v.source = LOAD_NO_ADDRESS;
    else if (!S.vbuf[b].size) v.source = LOAD_EMPTY;
    else if (S.vbuf[b].size > UINT64_MAX - S.vbuf[b].address) v.source = LOAD_WRAP;
    else if (!loc && S.vbuf[b].size < (uint64_t)v.off + 12) v.source = LOAD_SHORT;
    else v.source = LOAD_POOL;
    return v;
}

static const char *boot101_load_position(const boot101_load_attr *p) {
    static const char *const reasons[] = {"absent", "unbound", "forced_zero", "disabled_default",
        "no_address", "invalid_default", "lookup_zero", "bridge", "empty", "wrap", "short_xyz"};
    if (p->source != LOAD_POOL) return reasons[p->source];
    if (p->raw != NVN_FORMAT_RGB32F || p->fmt != VK_FORMAT_R32G32B32_SFLOAT) return "format";
    if (p->stream || p->binding) return "stream";
    if (p->offset || p->off) return "offset";
    if (p->rate || p->divisor) return "instance";
    if (p->stride != 12) return "stride";
    return p->shared ? "shared" : "layout_only";
}

// Bound each class separately. No frame, buffer identity or content enters the signature.
static int boot101_load_first(unsigned strip, uint64_t signature) {
    static uint64_t seen[2][8];
    if (!signature) signature = 1;
    for (unsigned i = 0; i < 8; ++i) {
        uint64_t old = __atomic_load_n(&seen[strip][i], __ATOMIC_RELAXED);
        if (!old && __atomic_compare_exchange_n(&seen[strip][i], &old, signature, 0,
                                        __ATOMIC_RELAXED, __ATOMIC_RELAXED)) return 1;
        if (old == signature) return 0;
    }
    return 0;
}

static void boot101_load_note(const pkey *k, const p_draw_idx *idx, const VkBuffer *bridges,
        unsigned zero, unsigned before, const char *result, VkViewport vp, VkRect2D sc,
        unsigned strip, const boot101_resolution *thumb) {
    boot101_load_attr a[3];
    const unsigned loc[] = {0, 2, 3};
    for (unsigned i = 0; i < 3; ++i) a[i] = boot101_load_input(k, loc[i], bridges, zero);
    unsigned full = boot101_facing_view() && !vp.x && !vp.y && vp.width == S.pass_w &&
        vp.height == S.pass_h && vp.height > 0 && !sc.offset.x && !sc.offset.y &&
        sc.extent.width == S.pass_w && sc.extent.height == S.pass_h;
    const unsigned state[] = {S.sh[0]->local[0], S.sh[0]->local[1], S.sh[0]->local[2],
        k->nattr, k->nbind, S.pass_w, S.pass_h, full, before, k->front, k->cull, k->dt, k->st,
        k->raster_discard, k->wmask[0], k->blend_en, S.poly.front, !!g_lower_left, !!g_flipy,
        S.vp_sw[0][1], vp.height > 0, !!g_tf_on, !!g_dbg_draw_live, !!g_var_now,
        (unsigned)g_front_ovr, !!g_no_cull};
    if (!thumb && !boot101_load_first(strip, fnv(fnv(1469598103934665603ull, state, sizeof state),
                                                 a, sizeof a))) return;
    char attrs[3][176], texture[320] = "";
    for (unsigned i = 0; i < 3; ++i) {
        const boot101_load_attr *v = &a[i];
        snprintf(attrs[i], sizeof attrs[i], "%u,%u,%u,%u/%u,%u,%u,%u,%u,%u/%u,%u",
            v->raw, v->stream, v->offset, v->raw_stride, v->binding, v->fmt, v->off, v->stride,
            v->rate, v->divisor, v->shared, v->source);
    }
    if (thumb) {
        const boot101_image_info *i = &thumb->image;
        snprintf(texture, sizeof texture, " t0=real image=at_view w=228 h=128 nvn=%u vk=%u view_vk=%u "
            "mip=%u,%u layer=%u,%u attachment=%u gpu_write=%u tracked=%u sampler=%u gpu_pixels=unknown",
            i->nvn, i->format, i->view_format, i->level, i->nlevels, i->layer, i->nlayers,
            i->attachment, i->gpu_write, i->tracked, !!thumb->sampler);
    }
    VKLOG("boot101 load-ui frame=%llu kind=%s stage=prepared result=%s indices=%d area=unknown "
          "front=%u,%u cull=%u nvn_front=%u lower_left=%d flipy=%d sw_y=%u height=%.9g full=%u "
          "size=%ux%u depth=%u stencil=%u discard=%u mask=%u blend=%u tf=%d debug=%d override=%d nocull=%d "
          "local=%u,%u,%u attrs=%u bindings=%u position=%s a0=%s a2=%s a3=%s%s",
          (unsigned long long)g_tex_frame, thumb ? "thumb" : strip ? "strip" : "inputs",
          result, idx ? (int)idx->count : -1, before, k->front, k->cull, (unsigned)S.poly.front,
          !!g_lower_left, !!g_flipy, (unsigned)S.vp_sw[0][1] ^ 2u, vp.height, full, S.pass_w, S.pass_h,
          k->dt, k->st, k->raster_discard, k->wmask[0], k->blend_en, !!g_tf_on,
          !!(g_dbg_draw_live || g_var_now), g_front_ovr, !!g_no_cull,
          S.sh[0]->local[0], S.sh[0]->local[1], S.sh[0]->local[2],
          k->nattr, k->nbind, boot101_load_position(a), attrs[0], attrs[1], attrs[2],
          strip ? " direct=unknown first=unknown count=unknown" : texture);
}

"""

REPORT = b"""    if (boot101_load_strip(&k, prim, indexed, facing_idx)) {
        boot101_load_note(&k, facing_idx, xvb, boot101_load_zero, facing_before, facing_result,
                          value_view, value_clip, 1, NULL);
    } else if (boot101_target_pair(k.key[0], k.key[1]) && !S.sh[2] && !k.key[2]) {
        if (!strcmp(facing_result, "inputs"))
            boot101_load_note(&k, facing_idx, xvb, boot101_load_zero, facing_before, facing_result,
                              value_view, value_clip, 0, NULL);
        const boot101_resolution *thumb = boot101_load_thumb(&k, layout, nsets, sets, ndofs, dall);
        if (thumb)
            boot101_load_note(&k, facing_idx, xvb, boot101_load_zero, facing_before, facing_result,
                              value_view, value_clip, 0, thumb);
    }
"""

EDITS = (
    (b"static int prepare_draw(", HELPERS),
    (b"    VkBuffer vbs[17];", b"    unsigned boot101_load_zero = 0;\n"),
    (b'VKRED_ONCE(51, "vertex buffer outside the memory pools");', b"boot101_load_zero |= 1u << b; "),
    (b"    (void)indexed;", REPORT),
)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("run-map01 draw preimage mismatch")
    for anchor, insertion in EDITS:
        if source.count(anchor) != 1:
            raise ValueError("ambiguous LOAD draw anchor")
        source = source.replace(anchor, insertion + anchor, 1)
    if sha256(source).hexdigest() != POSTIMAGE:
        raise ValueError("LOAD draw postimage mismatch")
    return {NAME: source}
