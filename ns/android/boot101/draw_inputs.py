"""Optional final-draw evidence for the pinned DisplayTrace Android sources."""

import hashlib


PREIMAGES = {
    "gfx_vk_exec_descriptors.inc": "df1add9f7ff9827a436fac6faf9c6943dea4d4f46c74a568a904b042ac8a6c19",
    "gfx_vk_exec_draws.inc": "cd6b30a88b671e4be716fb15c62776ac71e5a9e673921410336ae8cf657b8703",
    "gfx_vk_exec_passes.inc": "9a76caae72c3c48fe146c04379420a254b0c33790c5503b7bd85bae32f22abd3",
}


INPUTS = """typedef struct {
    const char *tex0, *reason, *vs_cb0, *fs_cb1;
    unsigned valid, blend, src, dst, op, fmt, mip, layer, layers;
    unsigned dt, df, cull, stencil;
} boot101_inputs;

"""

REPORT = """            char details[320];
            const char *inputs = "inputs=unknown";
            const boot101_inputs *snapshot = &matched.inputs;
            if (matched.last == BOOT101_WRITE && snapshot->valid) {
                int length = snprintf(details, sizeof details,
                    "inputs=observed tex0=%s tex_reason=%s vs_cb0=%s fs_cb1=%s blend=%u src=%u dst=%u op=%u "
                    "fmt=%u mip=%u layer=%u layers=%u dt=%u df=%u cull=%u stencil=%u",
                    snapshot->tex0 ? snapshot->tex0 : "unknown", snapshot->reason ? snapshot->reason : "unknown",
                    snapshot->vs_cb0 ? snapshot->vs_cb0 : "unknown",
                    snapshot->fs_cb1 ? snapshot->fs_cb1 : "unknown", snapshot->blend, snapshot->src, snapshot->dst,
                    snapshot->op, snapshot->fmt, snapshot->mip, snapshot->layer, snapshot->layers,
                    snapshot->dt, snapshot->df, snapshot->cull, snapshot->stencil);
                if (length > 0 && (size_t)length < sizeof details) inputs = details;
            }
"""

EVIDENCE = """typedef struct {
    uint64_t epoch, key;
    VkDescriptorSetLayout layout;
    VkDescriptorSet set;
    int stage;
    const void *memo;
    const char *texture, *reason, *constant;
} boot101_binding;

static _Thread_local VkImageView boot101_dummy;
static _Thread_local const char *boot101_reason;
static _Thread_local const void *boot101_used[2];
static _Thread_local VkBuffer boot101_zero;
static _Thread_local boot101_binding boot101_history[32];
static _Thread_local unsigned boot101_next;

static const boot101_binding *boot101_lookup(const vkshader_t *shader, int stage, VkDescriptorSet set) {
    if (!shader || shader->stage != stage || shader->set != stage || !shader->dsl || !set) return NULL;
    for (unsigned age = 1; age <= 32; ++age) {
        const boot101_binding *entry = &boot101_history[(boot101_next - age) % 32];
        if (entry->epoch == g_set_epoch && entry->stage == stage && entry->key == shader->key &&
            entry->layout == shader->dsl && entry->set == set && entry->memo == boot101_used[stage]) return entry;
    }
    return NULL;
}

"""

CAPTURE = """    int boot101_track = (st == 0 && s->key == 0xe404f2c96f5a4db6ull) ||
                        (st == 1 && (s->key == 0x44760c2d97b3b772ull || s->key == 0x5295c34e7179442eull));
    boot101_binding boot101_entry = {.epoch = g_set_epoch, .stage = st, .key = s->key, .layout = s->dsl};
"""

TEXTURE = """            if (boot101_track && st == 1 && b->kind == RK_TEX && b->desc == RD_SAMPLED &&
                b->binding == 1 && b->reg == 0 && b->samp == RS_TEX && cnt == 1 && ii[nii].imageView) {
                int fallback = ii[nii].imageView == boot101_dummy;
                boot101_entry.texture = fallback ? "dummy" : "real";
                boot101_entry.reason = fallback ? boot101_reason : "na";
            }
"""

CONSTANT = """        if (boot101_track && b->kind == RK_CBUF && b->desc == RD_UBO && b->reg == st &&
            b->binding == st + 1 && bi[nw].buffer && bi[nw].range)
            boot101_entry.constant = bi[nw].buffer == boot101_zero ? "zero" : "bound";
"""

REMEMBER = """    if (boot101_track && set && boot101_entry.epoch == g_set_epoch) {
        boot101_entry.set = set;
        boot101_entry.memo = memo ? g_smemo[st] : NULL;
        boot101_used[st] = boot101_entry.memo;
        boot101_history[boot101_next++ % 32] = boot101_entry;
    }
"""

OBSERVE = """                color->inputs = (boot101_inputs){0};
                if (color->draw != boot101_frame.draws) {
                    boot101_inputs *snapshot = &color->inputs;
                    snapshot->valid = 1;
                    snapshot->blend = (k.blend_en >> slot) & 1u;
                    snapshot->src = (unsigned)bfac(k.bl[slot].src);
                    snapshot->dst = (unsigned)bfac(k.bl[slot].dst);
                    snapshot->op = (unsigned)bop(k.bl[slot].eq);
                    snapshot->fmt = P_att[slot].fmt;
                    snapshot->mip = P_att[slot].lv;
                    snapshot->layer = P_att[slot].ly;
                    snapshot->layers = P_att[slot].layers;
                    snapshot->dt = k.dt;
                    snapshot->df = k.df;
                    snapshot->cull = k.cull;
                    snapshot->stencil = k.st;
                    if (!(g_dbg_draw_live & 4) && layout && nsets >= 2 && g_bc.lay == layout &&
                        g_bc.nsets == (uint32_t)nsets && g_bc.sets[0] == sets[0] && g_bc.sets[1] == sets[1] &&
                        S.sh[0] && S.sh[0]->key == k.key[0] && S.sh[1]->key == k.key[1]) {
                        const boot101_binding *vertex = boot101_lookup(S.sh[0], 0, sets[0]);
                        const boot101_binding *fragment = boot101_lookup(S.sh[1], 1, sets[1]);
                        if (vertex) snapshot->vs_cb0 = vertex->constant;
                        if (fragment) {
                            snapshot->fs_cb1 = fragment->constant;
                            snapshot->tex0 = fragment->texture;
                            snapshot->reason = fragment->reason;
                        }
                    }
                }
"""


def replace_once(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise ValueError(f"expected one source anchor {anchor!r}")
    return text.replace(anchor, replacement)


def descriptors(text):
    anchor = "static int tex_desc_for("
    text = replace_once(text, anchor, EVIDENCE + anchor)
    anchor = "num = f && f->is_int ? (f->is_sint ? 2 : 1) : 0;"
    text = replace_once(text, anchor, anchor + """
        boot101_dummy = ii->imageView;
        boot101_reason = !tid ? "zero_id" : g_var_now == 3 ? "unknown" : !t ? "unregistered" : "no_view";""")
    anchor = "*bi = (VkDescriptorBufferInfo){vk_zero_buffer(), 0, 65536};"
    text = replace_once(text, anchor, anchor + " boot101_zero = bi->buffer;")
    anchor = "    VkDescriptorBufferInfo cbd[CBD_MAX]; int have_cbd = 0;"
    text = replace_once(text, anchor, "    boot101_dummy = VK_NULL_HANDLE;\n    boot101_zero = VK_NULL_HANDLE;\n" + anchor)
    anchor = "            return g_smemo[st]->set;"
    text = replace_once(text, anchor, "            if (st == 0 || st == 1) boot101_used[st] = g_smemo[st];\n" + anchor)
    anchor = "    VkWriteDescriptorSet w[96];"
    text = replace_once(text, anchor, CAPTURE + anchor)
    anchor = "            wr->pImageInfo = &ii[nii]; nii += (uint32_t)cnt; wr->descriptorCount = (uint32_t)cnt; wr->descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;"
    text = replace_once(text, anchor, TEXTURE + anchor)
    anchor = "        wr->pBufferInfo = &bi[nw];"
    text = replace_once(text, anchor, CONSTANT + anchor)
    anchor = "    return set;\n"
    return replace_once(text, anchor, REMEMBER + anchor)


def draws(text):
    start = text.index("    if (boot101_frame.active) {")
    end = text.index("    if (var == 1) { vkCmdSetDepthBias", start)
    anchor = "                color->draw = boot101_frame.draws;"
    observation = replace_once(text[start:end], anchor, OBSERVE + anchor)
    scissor = "!g_bc.sc.extent.width || !g_bc.sc.extent.height"
    saved = f"    unsigned boot101_empty = boot101_frame.active && ({scissor});\n"
    observation = replace_once(observation, scissor, "boot101_empty")
    anchor = "    // vertex buffers\n"
    return replace_once(text[:start] + saved + text[end:], anchor, observation + anchor)


def passes(text):
    anchor = "typedef struct {\n    VkImage image;\n    uint64_t draw;"
    text = replace_once(text, anchor, INPUTS + anchor)
    text = replace_once(text, "} boot101_color;", "    boot101_inputs inputs;\n} boot101_color;")
    anchor = '            VKLOG("boot101 present=%llu target_same='
    text = replace_once(text, anchor, REPORT + anchor)
    text = replace_once(text, 'last=%s %s",', 'last=%s %s %s",')
    return replace_once(text, "last, candidate);", "last, candidate, inputs);")


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    for name, digest in PREIMAGES.items():
        if name not in tree or hashlib.sha256(tree[name]).hexdigest() != digest:
            raise ValueError(f"DisplayTrace preimage mismatch: {name}")
    changes = {}
    for section, transform in (("descriptors", descriptors), ("draws", draws), ("passes", passes)):
        name = f"gfx_vk_exec_{section}.inc"
        changes[name] = transform(tree[name].decode()).encode()
    return changes
