"""Derive a checked, direct ntx2d rectangle comparison after load_ui."""

from hashlib import sha256


DRAWS = "gfx_vk_exec_draws.inc"
XFB = "gfx_vk_exec_xfb.inc"
PREIMAGES = {
    DRAWS: "36a6d338ad503a1b1e8d0e4b2e09fc17c1cdf0786a1c93e863a4b4d21b998d70",
    XFB: "cb7823cf75e462e51e37703ab4846d4e8568b3b0de70a6d0b406b10c3ebb641d",
}
POSTIMAGES = {
    DRAWS: "7c71ac33b5ae3edadcfff141e70838a6a3df4667bf6bc7d83313b817027b18d5",
    XFB: "8355036f1761acf0f7eb946a18b738a1341d7f27160b31a6799f7d3db273a427",
}

PREPARE = b"static int prepare_draw(int prim, int indexed, const p_draw_idx *facing_idx) {"
DECL = b"""static int boot101_strip_trial(pkey *, const p_draw *, const VkBuffer *, unsigned,
                               VkCommandBuffer, VkPipelineLayout);

static int prepare_draw(int prim, int indexed, const p_draw_idx *facing_idx, const p_draw *array) {"""

# A candidate needs this draw's actual bindings. Run the existing binder once,
# after sets, before ticket snapshots. All other draws retain the original order.
BINDER = b"""static unsigned boot101_bind_vertices(const pkey *k, const VkBuffer *xvb,
                                      const VkDeviceSize *xvo, VkCommandBuffer cb) {
"""
EARLY = b"""    unsigned boot101_load_zero = 0;
    int strip = boot101_load_strip(&k, prim, indexed, facing_idx);
    if (strip) {
        boot101_load_zero = boot101_bind_vertices(&k, xvb, xvo, cb);
        if (boot101_strip_trial(&k, array, xvb, boot101_load_zero, cb, layout))
            facing_result = "trial_ccw";
    }
"""
LATE = b"""    if (!strip) boot101_load_zero = boot101_bind_vertices(&k, xvb, xvo, cb);
"""

DIRECT = b"""static const p_draw *boot101_strip_direct(const p_draw *d, int recorded) {
    return recorded && !d->ind && !d->mdi_cnt && !d->mdi_i && !d->mdi_max && !d->mdi_stride &&
        d->prim == NVN_DRAW_PRIMITIVE_TRIANGLE_STRIP && g_bc_slot < 0 && !g_tf_on &&
        !g_gs_split_mode && !g_gs_flushing ? d : NULL;
}

"""

TRIAL = b"""uint64_t nvn_dirty_now(void);
int nvn_dirty_since_span(const void *, const void *, size_t, uint64_t);

enum boot101_strip_reason {
    B101_STRIP_OK, B101_STRIP_DIRECT, B101_STRIP_COUNT, B101_STRIP_OVERRIDE, B101_STRIP_RASTER,
    B101_STRIP_OUTPUT, B101_STRIP_VIEW, B101_STRIP_INPUTS, B101_STRIP_LAYOUT, B101_STRIP_BIND,
    B101_STRIP_RANGE, B101_STRIP_MAP, B101_STRIP_BACKING, B101_STRIP_BUSY, B101_STRIP_READ,
    B101_STRIP_FLOAT, B101_STRIP_CHANGED, B101_STRIP_COLOR, B101_STRIP_CLIP, B101_STRIP_SHAPE,
    B101_STRIP_WINDING, B101_STRIP_PIPE
};

static enum boot101_strip_reason boot101_strip_state(const pkey *k, const p_draw *d,
                                                     const VkBuffer *bridges, unsigned zero) {
    if (!d || d->ind || d->mdi_cnt || d->prim != NVN_DRAW_PRIMITIVE_TRIANGLE_STRIP ||
        k->topo != VK_PRIMITIVE_TOPOLOGY_TRIANGLE_STRIP || k->restart) return B101_STRIP_DIRECT;
    if (d->count != 4 || d->first < 0 || d->first > INT32_MAX - 3 || d->base_instance ||
        (d->instances != 0 && d->instances != 1)) return B101_STRIP_COUNT;
    if (!S.sh[0] || !S.sh[1] || S.sh[0]->stage != 0 || S.sh[1]->stage != 1 ||
        S.sh[0]->key != k->key[0] || S.sh[1]->key != k->key[1]) return B101_STRIP_INPUTS;
    if (g_front_ovr != -1 || g_no_cull || dbg_draw() || g_var_now || g_bis_on || g_bis_trace >= 0 ||
        k->debug_mode || k->gs_split || k->alt || g_tf_on || S.sh[2] || k->key[2] || S.sh[0]->xfb ||
        k->um[0] || k->um[1] || k->im[0] || k->im[1] || k->dual || k->atest) return B101_STRIP_OVERRIDE;
    if (k->front || k->cull != VK_CULL_MODE_BACK_BIT || k->mode != NVN_POLYGON_MODE_FILL ||
        k->raster_discard || k->dt || k->st || k->clip_neg1 || k->bias_en) return B101_STRIP_RASTER;
    if (k->ncol != 1 || k->wmask[0] != 7 || k->blend_en != 1 || k->samples != 1 ||
        k->a2c || k->logic_en || k->bl[0].src != NVN_BLEND_FUNC_SRC_ALPHA ||
        k->bl[0].dst != NVN_BLEND_FUNC_ONE_MINUS_SRC_ALPHA || k->bl[0].eq != NVN_BLEND_EQUATION_ADD ||
        (k->cfmt[0] != VK_FORMAT_R16G16B16A16_UNORM && k->cfmt[0] != VK_FORMAT_B8G8R8A8_UNORM))
        return B101_STRIP_OUTPUT;
    if (!boot101_facing_view() || g_bc.vp.x || g_bc.vp.y || g_bc.vp.width != S.pass_w ||
        g_bc.vp.height != S.pass_h || g_bc.vp.height <= 0 || g_bc.vp.minDepth || g_bc.vp.maxDepth != 1 ||
        g_bc.sc.offset.x || g_bc.sc.offset.y || g_bc.sc.extent.width != S.pass_w ||
        g_bc.sc.extent.height != S.pass_h) return B101_STRIP_VIEW;
    if (k->nattr != 2 || k->nbind != 2 || S.sh[0]->local[0] != 9 ||
        S.sh[0]->local[1] || S.sh[0]->local[2]) return B101_STRIP_INPUTS;
    if (zero || g_x_nobc || g_bc_stale || g_bc.gen != g_cmd_gen) return B101_STRIP_BIND;
    for (unsigned b = 0; b < 2; ++b) {
        unsigned loc = b ? 3 : 0, stride = b ? 16 : 12;
        va_st a;
        memcpy(&a, &S.vattr[loc], sizeof a);
        if (a.fmt != (b ? NVN_FORMAT_RGBA32F : NVN_FORMAT_RGB32F) || a.stream != b || a.offset ||
            k->attr[b].loc != loc || k->attr[b].binding != b || k->attr[b].off ||
            k->attr[b].fmt != (b ? VK_FORMAT_R32G32B32A32_SFLOAT : VK_FORMAT_R32G32B32_SFLOAT) ||
            k->bind[b].binding != b || k->bind[b].stride != stride || k->bind[b].rate ||
            k->bind[b].divisor || S.vstream[b].divisor || S.vstream[b].stride != stride)
            return B101_STRIP_LAYOUT;
        if (bridges[b] || !g_bc.vb[b] || g_bc.vb[b] == boot101_zero || (g_bc.vo[b] & 3))
            return B101_STRIP_BIND;
        // Includes the last element of both streams: vbuf_bound cannot pad either one.
        uint64_t base = S.vbuf[b].address, size = S.vbuf[b].size;
        if (!base || (base & 3) || size > UINTPTR_MAX - base ||
            ((uint64_t)d->first + 4) * stride > size) return B101_STRIP_RANGE;
    }
    return B101_STRIP_OK;
}

typedef struct {
    float v[2][4][4];
} boot101_strip_sample;

static enum boot101_strip_reason boot101_strip_read(const p_draw *d, uint32_t gen,
                                                    uint64_t stamp, boot101_strip_sample *out) {
    uint64_t at[2], lo[2];
    const void *span[2];
    for (unsigned b = 0; b < 2; ++b) {
        unsigned stride = b ? 16 : 12;
        uint64_t base = S.vbuf[b].address;
        if (gen != vk_pool_gen() ||
            boot101_vmap(base, S.vbuf[b].size, g_bc.vb[b], g_bc.vo[b], &lo[b])) return B101_STRIP_MAP;
        const vkpool_t *p = vk_pool_of(base, 1);
        if (!p || !p->serial || !p->zero_copy || p->shadow || p->lo != lo[b] ||
            p->buf != g_bc.vb[b]) return B101_STRIP_BACKING;
        at[b] = base + (uint64_t)d->first * stride;
        span[b] = nvn_dirty_span((const void *)(uintptr_t)at[b], 4 * stride);
        if (!span[b] || boot101_vbusy(at[b], 4 * stride)) return B101_STRIP_BUSY;
    }
    if (at[0] < at[1] + 64 && at[1] < at[0] + 48) return B101_STRIP_RANGE;
    for (unsigned b = 0; b < 2; ++b) {
        unsigned stride = b ? 16 : 12;
        VkFormat f = b ? VK_FORMAT_R32G32B32A32_SFLOAT : VK_FORMAT_R32G32B32_SFLOAT;
        for (unsigned i = 0; i < 4; ++i) {
            uint8_t data[16];
            if (boot101_vread(at[b] + i * stride, stride, data, gen, lo[b])) return B101_STRIP_READ;
            if (!boot101_vdecode(f, data, out->v[b][i])) return B101_STRIP_FLOAT;
        }
    }
    for (unsigned b = 0; b < 2; ++b) {
        const void *ptr = (const void *)(uintptr_t)at[b];
        unsigned len = b ? 64 : 48;
        if (nvn_dirty_span(ptr, len) != span[b] || nvn_dirty_since_span(span[b], ptr, len, stamp) ||
            boot101_vbusy(at[b], len)) return B101_STRIP_CHANGED;
    }
    return gen == vk_pool_gen() ? B101_STRIP_OK : B101_STRIP_CHANGED;
}

static enum boot101_strip_reason boot101_strip_shape(const boot101_strip_sample *s) {
    // ntx2d emits (I0.xyz,1). In a positive full viewport, framebuffer Y increases down.
    const float (*p)[4] = s->v[0];
    for (unsigned i = 0; i < 4; ++i) {
        for (unsigned j = 0; j < 3; ++j)
            if (s->v[1][i][j] != s->v[1][0][j]) return B101_STRIP_COLOR;
        if (p[i][0] < -1 || p[i][0] > 1 || p[i][1] < -1 || p[i][1] > 1 ||
            p[i][2] < 0 || p[i][2] > 1 || p[i][2] != p[0][2]) return B101_STRIP_CLIP;
    }
    // 1 and 2 share the diagonal. Require both adjacent axis edges and the opposite corner.
    unsigned axis = p[0][0] == p[1][0] ? 1 : 0, other = axis ^ 1u;
    if (p[0][other] != p[1][other] || p[0][axis] != p[2][axis] ||
        p[3][axis] != p[1][axis] || p[3][other] != p[2][other]) return B101_STRIP_SHAPE;
    for (unsigned j = 0; j < 2; ++j) {
        double pixels = ((double)p[3][j] - p[0][j]) * (j ? S.pass_h : S.pass_w) * 0.5;
        if (pixels > -1 && pixels < 1) return B101_STRIP_SHAPE;
    }
    double a = boot101_varea(p);
    double b = ((double)p[1][0] - p[2][0]) * ((double)p[3][1] - p[2][1]) -
               ((double)p[3][0] - p[2][0]) * ((double)p[1][1] - p[2][1]);
    return a < 0 && b < 0 ? B101_STRIP_OK : B101_STRIP_WINDING;
}

static enum boot101_strip_reason boot101_strip_select(pkey *k, const p_draw *d, const VkBuffer *bridges,
                                                       unsigned zero, VkCommandBuffer cb, VkPipelineLayout layout) {
    enum boot101_strip_reason why = boot101_strip_state(k, d, bridges, zero);
    if (why) return why;
    uint32_t gen = vk_pool_gen();
    uint64_t stamp = nvn_dirty_now();
    boot101_strip_sample a, b;
    why = boot101_strip_read(d, gen, stamp, &a);
    if (why) return why;
    why = boot101_strip_shape(&a);
    if (why) return why;
    // Keep the original pipeline bound while the CCW variant is pending or unavailable.
    pkey next;
    memcpy(&next, k, sizeof next);
    next.front = 1;
    VkPipeline p = graphics_pipeline(&next, layout);
    if (!p) return B101_STRIP_PIPE;
    if (boot101_strip_state(k, d, bridges, zero) || boot101_strip_read(d, gen, stamp, &b) ||
        memcmp(&a, &b, sizeof a)) return B101_STRIP_CHANGED;
    vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, p);
    S.bound_pipe = p;
    k->front = 1;
    return B101_STRIP_OK;
}

static int boot101_strip_trial(pkey *k, const p_draw *d, const VkBuffer *bridges, unsigned zero,
                               VkCommandBuffer cb, VkPipelineLayout layout) {
    static const char *const names[] = {"trial_ccw", "not_direct", "count", "override", "raster",
        "output", "viewport", "inputs", "layout", "binding", "range", "mapping", "backing", "busy",
        "read", "nonfinite", "changed", "color", "clip", "shape", "winding", "pipeline"};
    static unsigned seen;
    _Static_assert(sizeof names / sizeof names[0] == B101_STRIP_PIPE + 1 && B101_STRIP_PIPE < 32,
                   "load strip reasons");
    unsigned before = k->front;
    enum boot101_strip_reason why = boot101_strip_select(k, d, bridges, zero, cb, layout);
    unsigned bit = 1u << why;
    if (!(__atomic_load_n(&seen, __ATOMIC_RELAXED) & bit) &&
        !(__atomic_fetch_or(&seen, bit, __ATOMIC_RELAXED) & bit))
        VKLOG("boot101 load-strip frame=%llu result=%s direct=%u count=%d front=%u,%u cull=%u "
              "depth=%u stencil=%u size=%ux%u",
              (unsigned long long)g_tex_frame, names[why], (unsigned)!!d, d ? (int)d->count : -1,
              before, k->front, k->cull, k->dt, k->st, S.pass_w, S.pass_h);
    return why == B101_STRIP_OK;
}

"""


def edits(draws: bytes):
    start = draws.index(b"    // vertex buffers\n")
    end = draws.index(b"    if (boot101_load_strip(&k,", start)
    original = draws[start:end]
    binder = BINDER + original.replace(b"k.nbind", b"k->nbind").replace(b"k.bind", b"k->bind")
    binder += b"    return boot101_load_zero;\n}\n\n"
    ticket = b"    if (boot101_frame.active) {"
    declaration = b"static void draw(const p_draw *d);"
    definition = b"static void draw(const p_draw *d) {"
    worker = b"static void boot101_arrays(const p_draw *d, int recorded)"
    arrays = b"prepare_draw(prim == 7 ? 4 : prim, prim == 7, NULL)"
    indexed = b"prepare_draw(prim == 7 ? 4 : prim, 1, xib ? NULL : d)"
    return {
        DRAWS: [(original, LATE), (PREPARE, binder + DECL), (ticket, EARLY + ticket)],
        XFB: [
            (declaration, worker + b";\n" + definition + b" boot101_arrays(d, 1); }"),
            (b"g_bc_slot = i; draw(&d);", b"g_bc_slot = i; boot101_arrays(&d, 0);"),
            (b"if (d.count) draw(&d);", b"if (d.count) boot101_arrays(&d, 0);"),
            (b"else draw(&e->u.d);", b"else boot101_arrays(&e->u.d, 0);"),
            (definition + b"\n", DIRECT + TRIAL + worker + b" {\n"),
            (arrays, arrays[:-1] + b", boot101_strip_direct(d, recorded))"),
            (indexed, indexed[:-1] + b", NULL)"),
        ],
    }


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    for name, digest in PREIMAGES.items():
        data = tree.get(name) if type(tree) is dict else None
        if type(data) is not bytes or sha256(data).hexdigest() != digest:
            raise ValueError(f"load-strip preimage mismatch: {name}")
    result = {}
    for name, changes in edits(tree[DRAWS]).items():
        data = tree[name]
        for old, new in changes:
            if data.count(old) != 1:
                raise ValueError(f"ambiguous load-strip anchor: {name}")
            data = data.replace(old, new, 1)
        if sha256(data).hexdigest() != POSTIMAGES[name]:
            raise ValueError(f"load-strip postimage mismatch: {name}")
        result[name] = data
    return result
