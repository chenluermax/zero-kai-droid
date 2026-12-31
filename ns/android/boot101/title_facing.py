"""Derive a narrow CCW comparison for the two indexed title draws."""

from hashlib import sha256


NAME = "gfx_vk_exec_draws.inc"
PREIMAGE = "b05f5a5a88eb47fe7d38846fda92beb28215273cd7d74ba5dba8e03549666482"
POSTIMAGE = "2e6e27112581ae80be2f20f31308b70e0f5c51a38da994b6c333379929ee2471"

GATE = b"""static int boot101_title_pair(const pkey *k) {
    return k->key[0] == UINT64_C(0x81ce775cd4efc853) && k->key[1] == UINT64_C(0x9614b895c9f5552a);
}

static const char *boot101_title_trial(pkey *k, const p_draw_idx *d, const VkBuffer *bridges) {
    if (!boot101_facing_indices(d) || (d->count != 12 && d->count != 96) ||
        k->topo != VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST || k->restart) return "geometry";
    if (g_front_ovr != -1 || g_no_cull || dbg_draw() || g_var_now || k->debug_mode ||
        k->gs_split || k->alt || g_tf_on || S.sh[2] || k->key[2] || k->dual || k->atest ||
        k->um[0] || k->um[1] || k->im[0] || k->im[1]) return "override";
    if (k->front || k->cull != VK_CULL_MODE_BACK_BIT || k->mode != NVN_POLYGON_MODE_FILL ||
        k->raster_discard || k->dt || k->st || k->clip_neg1) return "raster";
    if (k->ncol != 1 || k->cfmt[0] != VK_FORMAT_R16G16B16A16_UNORM ||
        k->wmask[0] != 7 || k->blend_en != 1 || k->bl[0].src != NVN_BLEND_FUNC_SRC_ALPHA ||
        k->bl[0].dst != NVN_BLEND_FUNC_ONE_MINUS_SRC_ALPHA ||
        k->bl[0].eq != NVN_BLEND_EQUATION_ADD) return "output";
    if (S.pass_w != 1920 || S.pass_h != 1080 || !boot101_facing_view()) return "viewport";
    VkRect2D sc = scissor_rect();
    if (sc.offset.x || sc.offset.y || sc.extent.width != 1920 || sc.extent.height != 1080)
        return "scissor";
    // Reflected locations 0..3. The ticket has no stream/stride trace for this VS.
    if (S.sh[0]->local[0] != 15 || S.sh[0]->local[1] || S.sh[0]->local[2] ||
        k->nattr != 4 || !k->nbind || k->nbind > 4) return "inputs";
    for (unsigned i = 0; i < 4; ++i) {
        unsigned b = k->attr[i].binding;
        if (k->attr[i].loc != i) return "layout";
        // A disabled auxiliary input can use the host default (0,0,0,1).
        if (i && b == 16 && !k->attr[i].off) continue;
        if (b >= 16 || bridges[b] || !S.vbuf[b].address || !S.vbuf[b].size ||
            S.vbuf[b].size > UINT64_MAX - S.vbuf[b].address) return "layout";
    }
    for (unsigned i = 0; i < k->nbind; ++i)
        if (k->bind[i].rate || k->bind[i].divisor) return "layout";
    k->front = 1;
    return "trial_ccw";
}

"""

SELECT = b"""    if (boot101_title_pair(k)) return boot101_title_trial(k, d, bridges);
"""

REPORT = b"""    if (boot101_title_pair(&k) && facing_idx && (facing_idx->count == 12 || facing_idx->count == 96)) {
        static unsigned boot101_title_seen;
        unsigned bit = 1u << (2u * (facing_idx->count == 96) + (facing_before != k.front));
        if (!(boot101_title_seen & bit)) {
            boot101_title_seen |= bit;
            VKLOG("boot101 title-ready frame=%llu count=%d result=%s front=%u,%u cull=%u depth=%u stencil=%u "
                  "size=%ux%u clip=%d,%d,%u,%u nvn_front=%u lower_left=%d flipy=%d sw_y=%u raw_h=%.9g "
                  "attrs=%u bindings=%u",
                  (unsigned long long)g_tex_frame, (int)facing_idx->count, facing_result,
                  facing_before, k.front, k.cull, k.dt, k.st, (unsigned)S.pass_w, (unsigned)S.pass_h,
                  value_clip.offset.x, value_clip.offset.y, value_clip.extent.width, value_clip.extent.height,
                  (unsigned)S.poly.front, !!g_lower_left, !!g_flipy, (unsigned)S.vp_sw[0][1] ^ 2u,
                  S.vp[0][3], k.nattr, k.nbind);
            for (unsigned i = 0; i < k.nattr && i < 4; ++i) {
                unsigned b = k.attr[i].binding;
                VKLOG("boot101 title-input frame=%llu count=%d loc=%u binding=%u vkfmt=%u offset=%u stride=%u divisor=%u",
                      (unsigned long long)g_tex_frame, (int)facing_idx->count, k.attr[i].loc, b,
                      k.attr[i].fmt, k.attr[i].off, b < 16 ? S.vstream[b].stride : 0u,
                      b < 16 ? S.vstream[b].divisor : 0u);
            }
        }
    }
"""

EDITS = (
    (b"static const char *boot101_facing_trial(", GATE),
    (b'    if (!boot101_target_pair(k->key[0], k->key[1])) return "other";', SELECT),
    (b"    if (boot101_target_pair(k.key[0], k.key[1])) {\n        static uint32_t boot101_ui_seen", REPORT),
)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("DisplayFix draw preimage mismatch")
    for anchor, insertion in EDITS:
        if source.count(anchor) != 1:
            raise ValueError("ambiguous title draw anchor")
        source = source.replace(anchor, insertion + anchor, 1)
    if sha256(source).hexdigest() != POSTIMAGE:
        raise ValueError("title draw postimage mismatch")
    return {NAME: source}
