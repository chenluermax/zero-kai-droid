"""Derive only the texture clear layer selection from run-playcheck01."""

from hashlib import sha256


NAME = "gfx_vk_exec_copies.inc"
PREIMAGE = "9f68af9fff6d2ef3600a6b4e95321d2f6183aa8da82d136009829870a5ff4e72"
POSTIMAGE = "dd93dd9498e30b4564cd680b50b39ab93b720ff7695c81ce7d2b502ee1ba9c50"

ORIGINAL = b"""    VkCommandBuffer cb = vk_cmd(); vk_tex_prepare(cb, im); vk_img_barrier_all(cb); im->gpu_w = 1;
    VkImageSubresourceLayers l = sub_of(im, &c->view, c->has_view, c->r.zoffset);
    VkImageSubresourceRange rg = {l.aspectMask, l.mipLevel, 1, l.baseArrayLayer, im->layers > 1 ? (uint32_t)(c->r.depth ? c->r.depth : 1) : 1};
"""
REVISED = b"""    VkImageSubresourceLayers l = sub_of(im, &c->view, c->has_view, 0);
    uint32_t count = 1;
    if (l.mipLevel >= im->levels || l.mipLevel >= 32 || !im->layers || c->r.zoffset < 0 || c->r.depth < 0) {
        boot101_clear_value(c, im, NULL, 0, "range_skip"); return;
    }
    // A 3D view can address depth slices. Keep its existing handling separate from array layers.
    if (im->vtype != VK_IMAGE_VIEW_TYPE_3D) {
        // Match vk_tex_view_as on a plain image. A one-layer array is still an array.
        if (im->layers == 1 && (im->vtype == VK_IMAGE_VIEW_TYPE_1D || im->vtype == VK_IMAGE_VIEW_TYPE_2D))
            l.baseArrayLayer = 0;
        uint32_t available = l.baseArrayLayer < im->layers ? im->layers - l.baseArrayLayer : 0;
        if (c->has_view && c->view.set_layers && c->view.nlayers && c->view.nlayers < available)
            available = c->view.nlayers;
        uint32_t z = (uint32_t)c->r.zoffset;
        count = c->r.depth ? (uint32_t)c->r.depth : 1;
        if (z >= available || count > available - z) {
            boot101_clear_value(c, im, NULL, 0, "range_skip"); return;
        }
        l.baseArrayLayer += z;
    }
    VkImageSubresourceRange rg = {l.aspectMask, l.mipLevel, 1, l.baseArrayLayer, count};
    int masked = 0;
"""
MASK_TEST = b"""            if ((c->mask & have) != have && e && atoi(e)) {
                if (rg.layerCount == 1 && tex_clear_masked(cb, c, l)) { vk_img_barrier_all(cb); return; }
                boot101_clear_value(c, im, &l, rg.layerCount, rg.layerCount == 1 ? "masked_skip" : "layer_skip");
                VKRED_ONCE(178, "texture clear of channels %#x only: skipped", c->mask); vk_img_barrier_all(cb); return; }
        }
"""
BEFORE_TRANSFER = b"""            masked = (c->mask & have) != have && e && atoi(e);
        }
    }
    // A masked draw can use a 3D attachment slice, a transfer clear cannot.
    if (!masked && l.baseArrayLayer >= im->layers) {
        boot101_clear_value(c, im, NULL, 0, "range_skip"); return;
    }
    VkCommandBuffer cb = vk_cmd(); vk_tex_prepare(cb, im); vk_img_barrier_all(cb); im->gpu_w = 1;
    if (masked) {
        if (rg.layerCount == 1 && tex_clear_masked(cb, c, l)) { vk_img_barrier_all(cb); return; }
        boot101_clear_value(c, im, &l, rg.layerCount, rg.layerCount == 1 ? "masked_skip" : "layer_skip");
        VKRED_ONCE(178, "texture clear of channels %#x only: skipped", c->mask); vk_img_barrier_all(cb); return;
    }
    if (im->aspect & VK_IMAGE_ASPECT_COLOR_BIT) {
"""
REQUESTED = b"    uint32_t lv0 = c->has_view && c->view.set_levels ? c->view.base_level : 0, ly0 = c->has_view && c->view.set_layers ? c->view.min_layer : 0;\n"
BOUND = b"    uint32_t lv0 = vk_view_lv0, ly0 = vk_view_ly0;\n"


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("run-playcheck01 gfx_vk_exec_copies.inc preimage mismatch")
    revised = source
    for before, after in ((ORIGINAL, REVISED), (REQUESTED, BOUND), (MASK_TEST, BEFORE_TRANSFER)):
        if source.count(before) != 1:
            raise ValueError("texture clear anchors must be unique")
        revised = revised.replace(before, after, 1)
    if sha256(revised).hexdigest() != POSTIMAGE:
        raise ValueError("texture clear postimage mismatch")
    return {NAME: revised}
