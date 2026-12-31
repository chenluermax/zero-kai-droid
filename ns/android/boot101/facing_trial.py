"""Narrow CW/CCW comparison on the ValuesR2 replay sources. Never a global policy."""

from hashlib import sha256


DRAWS = "gfx_vk_exec_draws.inc"
XFB = "gfx_vk_exec_xfb.inc"
PREIMAGE = {
    DRAWS: "f5d8a56c3d6b4c907e8cc9d094019fa3bea98943ac22269f75a19335e1d36226",
    XFB: "7ac9b70c947355530e9c4cf4bb75fa75652af6f9bdc0e96dac34e95985853ac4",
}

GATE = r"""// ValuesR2 comparison. Only the direct indexed caller supplies a record.
static int boot101_facing_indices(const p_draw_idx *d) {
    return d && !d->ind && !d->mdi_cnt && d->prim == NVN_DRAW_PRIMITIVE_TRIANGLES &&
           d->itype == NVN_INDEX_TYPE_UNSIGNED_INT && d->count == 6 &&
           (d->instances == 0 || d->instances == 1) && d->ibuf && !(d->ibuf & 3) &&
           d->ibuf <= UINT64_MAX - 24;
}

// Predict set_dynamic from the current draw, never from the preceding g_bc.
static int boot101_facing_view(void) {
    if (S.pass_w != 1280 || S.pass_h != 720 || S.dnear != 0 || S.dfar != 1) return 0;
    float x = S.vp[0][0], y = S.vp[0][1], w = S.vp[0][2], h = S.vp[0][3];
    if (w == 0 && h == 0) { w = (float)S.pass_w; h = (float)S.pass_h; }
    if (g_lower_left && !g_flipy) { y = (float)S.pass_h - y; h = -h; }
    else if (!g_lower_left && g_flipy) { y += h; h = -h; }
    const uint8_t *sw = S.vp_sw[0];
    if (sw[0] || sw[1] > 1 || sw[2] || sw[3]) return 0;
    if (sw[1]) { y += h; h = -h; }
    if (x != 0 || y != 0 || w != 1280 || h != 720) return 0;
    VkRect2D sc = scissor_rect();
    return !sc.offset.x && !sc.offset.y && sc.extent.width == 1280 && sc.extent.height == 720;
}

static const char *boot101_facing_trial(pkey *k, const p_draw_idx *d, const VkBuffer *bridges) {
    if (!boot101_target_pair(k->key[0], k->key[1])) return "other";
    if (!boot101_facing_indices(d) || k->topo != VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST ||
        k->restart || bridges[0] || bridges[1] || bridges[2]) return "geometry";
    if (g_front_ovr != -1 || g_no_cull || dbg_draw() || g_var_now || k->debug_mode ||
        k->gs_split || k->alt || g_tf_on || S.sh[2] || k->key[2] ||
        k->um[0] || k->um[1] || k->im[0] || k->im[1] || k->dual || k->atest) return "override";
    if (k->front || k->cull != VK_CULL_MODE_BACK_BIT || k->mode != NVN_POLYGON_MODE_FILL ||
        k->raster_discard || k->dt || k->st || k->clip_neg1) return "raster";
    if (k->ncol != 1 || k->wmask[0] != 7 || k->blend_en != 1 ||
        k->bl[0].src != NVN_BLEND_FUNC_SRC_ALPHA || k->bl[0].eq != NVN_BLEND_EQUATION_ADD ||
        (k->cfmt[0] != VK_FORMAT_R16G16B16A16_UNORM && k->cfmt[0] != VK_FORMAT_B8G8R8A8_UNORM) ||
        (k->bl[0].dst != NVN_BLEND_FUNC_ONE_MINUS_SRC_ALPHA &&
         !(k->cfmt[0] == VK_FORMAT_R16G16B16A16_UNORM && k->bl[0].dst == NVN_BLEND_FUNC_ONE)))
        return "output";
    if (k->nattr != 3 || k->nbind != 3 || S.sh[0]->local[0] != 13 ||
        S.sh[0]->local[1] || S.sh[0]->local[2]) return "inputs";
    const unsigned loc[] = {0, 2, 3}, stream[] = {0, 2, 1}, stride[] = {12, 16, 8};
    const unsigned raw[] = {NVN_FORMAT_RGB32F, NVN_FORMAT_RG32F, NVN_FORMAT_RGBA32F};
    const unsigned fmt[] = {VK_FORMAT_R32G32B32_SFLOAT, VK_FORMAT_R32G32_SFLOAT, VK_FORMAT_R32G32B32A32_SFLOAT};
    for (unsigned i = 0; i < 3; ++i) {
        va_st a;
        memcpy(&a, &S.vattr[loc[i]], sizeof a);
        if (a.fmt != raw[i] || k->attr[i].loc != loc[i] || k->attr[i].binding != stream[i] ||
            k->attr[i].fmt != fmt[i] || k->attr[i].off || k->bind[i].binding != i ||
            k->bind[i].stride != stride[i] || k->bind[i].rate || k->bind[i].divisor ||
            !S.vbuf[i].address || S.vbuf[i].size < stride[i] ||
            S.vbuf[i].size > UINT64_MAX - S.vbuf[i].address) return "layout";
    }
    if (!boot101_facing_view()) return "viewport";
    k->front = 1;  // Host bool = CCW. Keep BACK and all other key fields.
    return "trial_ccw";
}

"""

SELECT = """    const unsigned facing_before = k.front;
    const char *facing_result = boot101_facing_trial(&k, indexed ? facing_idx : NULL, xvb);
"""

REPORT = r"""                if (boot101_target_pair(k.key[0], k.key[1])) {
                    const uint8_t *sw = S.vp_sw[0];
                    VKLOG("boot101 facing ticket=%llu draw=%u result=%s nvn_front=%u nvn_cull=%u "
                          "lower_left=%d flipy=%d override=%d nocull=%d swizzle=%u,%u,%u,%u "
                          "raw_h=%.9g height=%.9g before=%s after=%s cull=%u",
                          (unsigned long long)boot101_value_ticket(), number, facing_result,
                          (unsigned)S.poly.front, (unsigned)S.poly.cull, !!g_lower_left, !!g_flipy,
                          g_front_ovr, g_no_cull, (unsigned)sw[0], (unsigned)sw[1] ^ 2u,
                          (unsigned)sw[2] ^ 4u, (unsigned)sw[3] ^ 6u, S.vp[0][3], value_view.height,
                          facing_before ? "ccw" : "cw", k.front ? "ccw" : "cw", k.cull);
                }
"""

SECOND = r"""        if (!loc && !converted && count == 6 && inst == 1 && boot101_facing_indices(idx)) {
            uint32_t tail[3];
            float pos[3][4];
            const char *err = failure;
            if (!err && (a.fmt != NVN_FORMAT_RGB32F || f != VK_FORMAT_R32G32B32_SFLOAT)) err = "position_format";
            if (!err) err = boot101_vindices(idx, tail, gen, 3);
            if (!err) err = boot101_vfetch(a, f, tail, g_bc.ib, pos, gen);
            if (err) {
                VKLOG("boot101 triangle2 ticket=%llu draw=%u cpu_xy_area2=unknown reason=%s", ticket, draw_no, err);
            } else {
                VKLOG("boot101 triangle2 ticket=%llu draw=%u cpu_xy_area2=%.17g", ticket, draw_no, boot101_varea(pos));
            }
        }
"""


def _once(source: str, anchor: str, replacement: str) -> str:
    if source.count(anchor) != 1:
        raise ValueError("ValuesR2 facing anchor mismatch")
    return source.replace(anchor, replacement)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    for name, digest in PREIMAGE.items():
        data = tree.get(name) if type(tree) is dict else None
        if type(data) is not bytes or sha256(data).hexdigest() != digest:
            raise ValueError(f"ValuesR2 {name} preimage mismatch")
    draws, xfb = tree[DRAWS].decode(), tree[XFB].decode()
    draws = _once(draws, "static int prepare_draw(int prim, int indexed) {",
                  GATE + "static int prepare_draw(int prim, int indexed, const p_draw_idx *facing_idx) {")
    anchor = "    if (g_tracing) {\n        VKLOG(\"  pipeline: topology"
    draws = _once(draws, anchor, SELECT + anchor)
    anchor = "                record = &boot101_values.rows[number - 1];"
    draws = _once(draws, anchor, REPORT + anchor)
    xfb = _once(xfb, "prepare_draw(prim == 7 ? 4 : prim, prim == 7)",
                "prepare_draw(prim == 7 ? 4 : prim, prim == 7, NULL)")
    xfb = _once(xfb, "prepare_draw(prim == 7 ? 4 : prim, 1)",
                "prepare_draw(prim == 7 ? 4 : prim, 1, xib ? NULL : d)")
    anchor = "boot101_vindices(const p_draw_idx *d, uint32_t id[3], uint32_t gen"
    xfb = _once(xfb, anchor + ") {", anchor + ", unsigned first) {")
    anchor = "    unsigned width = 1u << d->itype;"
    xfb = _once(xfb, anchor, '    if (first > (unsigned)d->count - 3) return "index_range";\n' + anchor)
    xfb = _once(xfb, "boot101_vread(d->ibuf, 3 * width, indices, gen, lo)",
                "boot101_vread(d->ibuf + (uint64_t)first * width, 3 * width, indices, gen, lo)")
    xfb = _once(xfb, "boot101_vindices(idx, id, gen)", "boot101_vindices(idx, id, gen, 0)")
    anchor = "        if (failure) {\n            VKLOG(BOOT101_VROW"
    xfb = _once(xfb, anchor, SECOND + anchor)
    return {DRAWS: draws.encode(), XFB: xfb.encode()}
