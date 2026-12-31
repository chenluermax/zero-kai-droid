"""Bounded ClearTexture observations for the frozen run-values02 replay."""

from hashlib import sha256


COPIES = "gfx_vk_exec_copies.inc"
PREIMAGES = {COPIES: "55b8d82571413b756b96826747c492b68a0f2c8631a276bbcc1836d343ba5100"}

OBSERVE = r"""static unsigned boot101_clear_sequence(uint64_t ticket) {
    static unsigned counts[2];
    unsigned *counter = &counts[ticket == 2100];
    unsigned seen = __atomic_load_n(counter, __ATOMIC_RELAXED);
    while (seen <= BOOT101_VALUE_LIMIT) {
        if (__atomic_compare_exchange_n(counter, &seen, seen + 1, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED))
            return seen + 1;
    }
    return 0;
}

static unsigned boot101_clear_image(const vkimg_t *image, const boot101_color *colors, unsigned count) {
    if (!image || image == &g_s0_image || !image->img || count > BOOT101_CAP) return 0;
    for (unsigned index = 0; index < count; ++index)
        if (colors[index].image == image->img) return index + 1;
    return 0;
}

static void boot101_clear_value(const p_clear_tex *command, const vkimg_t *image,
                                const VkImageSubresourceLayers *sub, unsigned layers, const char *branch) {
    unsigned long long ticket = boot101_value_ticket();
    if (!ticket) return;
    unsigned sequence = boot101_clear_sequence(ticket);
    if (!sequence) return;
    if (sequence > BOOT101_VALUE_LIMIT) {
        VKLOG("boot101 clear-texture ticket=%llu overflow=1 image=unknown", ticket);
        return;
    }
    char number[16] = "unknown", order[80] = "after_pass=unknown after_draw=unknown";
    char range[84] = "level=unknown layer=unknown layers=unknown", alpha[32] = "unknown";
    if (!boot101_frame.incomplete && !boot101_values.bad && !boot101_values.overflow &&
        !boot101_alpha.overflow && !S.pass_open && boot101_frame.passes == g_vkst.passes &&
        boot101_frame.draws == g_vkst.draws && boot101_frame.passes >= boot101_values.passes &&
        boot101_frame.draws >= boot101_values.draws) {
        unsigned slot = boot101_clear_image(image, boot101_frame.colors, boot101_frame.count);
        if (slot) snprintf(number, sizeof number, "%u", slot);
        snprintf(order, sizeof order, "after_pass=%llu after_draw=%llu",
                 (unsigned long long)(boot101_frame.passes - boot101_values.passes),
                 (unsigned long long)(boot101_frame.draws - boot101_values.draws));
    }
    if (sub) snprintf(range, sizeof range, "level=%u layer=%u layers=%u",
                      (unsigned)sub->mipLevel, (unsigned)sub->baseArrayLayer, layers);
    if (command->is_uint) snprintf(alpha, sizeof alpha, "%u", (unsigned)command->c.u[3]);
    else if (boot101_finite(command->c.f[3])) snprintf(alpha, sizeof alpha, "%.9g", (double)command->c.f[3]);
    else strcpy(alpha, "unknown_nonfinite");
    VKLOG("boot101 clear-texture ticket=%llu seq=%u image=%s %s branch=%s mask=0x%x "
          "offset=%d,%d,%d extent=%d,%d,%d %s type=%s clear_a=%s",
          ticket, sequence, number, order, branch, (unsigned)command->mask,
          command->r.xoffset, command->r.yoffset, command->r.zoffset,
          command->r.width, command->r.height, command->r.depth, range,
          command->is_uint ? "uint" : "float", alpha);
}

"""

MASKED = "static int tex_clear_masked(VkCommandBuffer cb, const p_clear_tex *c, VkImageSubresourceLayers l) {"
EMPTY = "if (x1 <= x0 || y1 <= y0) return 1;"
END_MASKED = "    return 1;\n}\nenum { CF_MIRROR_X"
MISSING = "vkimg_t *im = vk_tex(c->tex); if (!im) return;"
SKIP = '                VKRED_ONCE(178, "texture clear of channels %#x only: skipped", c->mask);'
WHOLE = "        vkCmdClearColorImage(cb, im->img, VK_IMAGE_LAYOUT_GENERAL, &v, 1, &rg);\n        boot101_note(im, BOOT101_CLEAR);"
DEPTH = "vkCmdClearDepthStencilImage(cb, im->img, VK_IMAGE_LAYOUT_GENERAL, &v, 1, &rg); }"

EDITS = (
    (MASKED, OBSERVE + MASKED),
    (EMPTY, 'if (x1 <= x0 || y1 <= y0) { boot101_clear_value(c, im, &l, 1, "masked_empty"); return 1; }'),
    (END_MASKED, '    boot101_clear_value(c, im, &l, 1, "masked_draw");\n' + END_MASKED),
    (MISSING, 'vkimg_t *im = vk_tex(c->tex); if (!im) { boot101_clear_value(c, NULL, NULL, 0, "no_image"); return; }'),
    (SKIP, '                boot101_clear_value(c, im, &l, rg.layerCount, rg.layerCount == 1 ? "masked_skip" : "layer_skip");\n' + SKIP),
    (WHOLE, WHOLE + '\n        boot101_clear_value(c, im, &l, rg.layerCount, "whole_color");'),
    (DEPTH, DEPTH[:-2] + ' boot101_clear_value(c, im, &l, rg.layerCount, "depth_stencil"); }'),
)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    payload = tree.get(COPIES)
    if type(payload) is not bytes or sha256(payload).hexdigest() != PREIMAGES[COPIES]:
        raise ValueError("run-values02 copies preimage mismatch")
    source = payload.decode()
    for anchor, replacement in EDITS:
        if source.count(anchor) != 1:
            raise ValueError("run-values02 copies anchor mismatch")
        source = source.replace(anchor, replacement, 1)
    return {COPIES: source.encode()}
