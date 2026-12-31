"""Derive aggregate-only present sampling from the frozen run-stable source."""

import hashlib


PREIMAGE = "e694481e53ae450c589562d5273d179d28e3f06d56296ad3b2ba2b8133a39381"

SUMMARY = b"""
typedef struct {
    unsigned nonblack, visible, alpha, luma_min, luma_max;
} lp_stats;

static int lp_stats_wanted(uint64_t ticket) {
    return ticket == 600 || ticket == 1200 || ticket == 1800 || ticket == 2100;
}

static lp_stats lp_stats_count(const uint8_t *rgba, unsigned pixels) {
    lp_stats result = {0, 0, 0, pixels ? 255u : 0u, 0};
    for (unsigned index = 0; index < pixels; ++index, rgba += 4) {
        unsigned red = rgba[0], green = rgba[1], blue = rgba[2];
        unsigned luma = (54 * red + 183 * green + 19 * blue + 128) >> 8;
        result.nonblack += (red | green | blue) != 0;
        result.visible += red >= 16 || green >= 16 || blue >= 16;
        result.alpha += rgba[3] != 0;
        if (luma < result.luma_min) result.luma_min = luma;
        if (luma > result.luma_max) result.luma_max = luma;
    }
    return result;
}
"""

READBACK = b"""
typedef struct {
    uint64_t ticket;
    VkFormat source_format;
} lp_stats_slot;

static lp_stats_slot g_lp_stats[8];

static void lp_stats_missing(uint64_t ticket, VkFormat format, const char *reason) {
    VKLOG("boot101 present-stats ticket=%llu source_fmt=%d status=missing reason=%s",
          (unsigned long long)ticket, (int)format, reason);
}

static void lp_stats_discard(uint32_t slot, const char *reason) {
    lp_stats_slot sample = g_lp_stats[slot];
    g_lp_stats[slot].ticket = 0;
    if (sample.ticket) lp_stats_missing(sample.ticket, sample.source_format, reason);
}

static void lp_stats_take(uint32_t slot) {
    lp_stats_slot sample = g_lp_stats[slot];
    if (!sample.ticket) return;
    if (!g_lp.map) { lp_stats_discard(slot, "no_mapping"); return; }
    g_lp_stats[slot].ticket = 0;
    const uint8_t *rgba = g_lp.map + (size_t)LP_W * LP_H * 4 * slot;
    lp_stats result = lp_stats_count(rgba, LP_W * LP_H);
    VKLOG("boot101 present-stats ticket=%llu source_fmt=%d sample_fmt=RGBA8_UNORM status=sampled "
          "pixels=%u rgb_nonblack=%u rgb_ge16=%u luma_min=%u luma_max=%u alpha_nonzero=%u",
          (unsigned long long)sample.ticket, (int)sample.source_format, (unsigned)(LP_W * LP_H),
          result.nonblack, result.visible, result.luma_min, result.luma_max, result.alpha);
}

static int lp_stats_supported(const vkimg_t *image, int x, int y, int width, int height) {
    if (!image->img || image->layout != VK_IMAGE_LAYOUT_GENERAL || image->samples != 1 ||
        image->d != 1 || image->layers != 1 || image->aspect != VK_IMAGE_ASPECT_COLOR_BIT ||
        !(image->usage & VK_IMAGE_USAGE_TRANSFER_SRC_BIT) ||
        x < 0 || y < 0 || width <= 0 || height <= 0 ||
        (uint64_t)x + (unsigned)width > image->w || (uint64_t)y + (unsigned)height > image->h ||
        x > INT32_MAX - width || y > INT32_MAX - height)
        return 0;
    switch (image->fmt) {
    case VK_FORMAT_R8G8B8A8_UNORM:
    case VK_FORMAT_B8G8R8A8_UNORM:
    case VK_FORMAT_A8B8G8R8_UNORM_PACK32:
    case VK_FORMAT_R8G8B8A8_SRGB:
    case VK_FORMAT_B8G8R8A8_SRGB:
    case VK_FORMAT_A8B8G8R8_SRGB_PACK32:
        break;
    default:
        return 0;
    }
    VkFormatProperties source, destination;
    vkGetPhysicalDeviceFormatProperties(V.pd, image->fmt, &source);
    vkGetPhysicalDeviceFormatProperties(V.pd, VK_FORMAT_R8G8B8A8_UNORM, &destination);
    VkFormatFeatureFlags required = VK_FORMAT_FEATURE_BLIT_SRC_BIT | VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT;
    return (source.optimalTilingFeatures & required) == required &&
           (destination.optimalTilingFeatures & VK_FORMAT_FEATURE_BLIT_DST_BIT);
}
"""

READY = b"""static int lp_ready(int stats_only) {
    static int stats_failed;
    if (g_lp.init) return !g_lp.bad;
    if (stats_only && stats_failed) return 0;
    g_lp.init = 1; g_lp.bad = 1;
    const VkDeviceSize budget = 4u << 20;
    VkImageCreateInfo ic = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, NULL, 0, VK_IMAGE_TYPE_2D, VK_FORMAT_R8G8B8A8_UNORM, {LP_W, LP_H, 1}, 1, 1, VK_SAMPLE_COUNT_1_BIT,
                            VK_IMAGE_TILING_OPTIMAL, VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT, VK_SHARING_MODE_EXCLUSIVE, 0, NULL, VK_IMAGE_LAYOUT_UNDEFINED};
    if (vkCreateImage(V.dev, &ic, NULL, &g_lp.img)) { g_lp.img = VK_NULL_HANDLE; goto failed; }
    VkMemoryRequirements rq; vkGetImageMemoryRequirements(V.dev, g_lp.img, &rq);
    uint32_t image_type = vk_mem_type(rq.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, 0);
    if (image_type == UINT32_MAX || (stats_only && rq.size > budget)) goto failed;
    VkMemoryAllocateInfo ai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, rq.size, image_type};
    if (vkAllocateMemory(V.dev, &ai, NULL, &g_lp.imem)) { g_lp.imem = VK_NULL_HANDLE; goto failed; }
    if (vkBindImageMemory(V.dev, g_lp.img, g_lp.imem, 0)) goto failed;
    VkBufferCreateInfo bc = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, NULL, 0, (VkDeviceSize)LP_W * LP_H * 4 * 8, VK_BUFFER_USAGE_TRANSFER_DST_BIT, VK_SHARING_MODE_EXCLUSIVE, 0, NULL};
    if (vkCreateBuffer(V.dev, &bc, NULL, &g_lp.buf)) { g_lp.buf = VK_NULL_HANDLE; goto failed; }
    VkMemoryRequirements bq; vkGetBufferMemoryRequirements(V.dev, g_lp.buf, &bq);
    uint32_t buffer_type = vk_mem_type(bq.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT, 0);
    if (buffer_type == UINT32_MAX || (stats_only && bq.size > budget - rq.size)) goto failed;
    VkMemoryAllocateInfo bi = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, bq.size, buffer_type};
    if (vkAllocateMemory(V.dev, &bi, NULL, &g_lp.bmem)) { g_lp.bmem = VK_NULL_HANDLE; goto failed; }
    if (vkBindBufferMemory(V.dev, g_lp.buf, g_lp.bmem, 0) ||
        vkMapMemory(V.dev, g_lp.bmem, 0, VK_WHOLE_SIZE, 0, (void **)&g_lp.map)) goto failed;
    g_lp.bad = 0;
    return 1;

failed:
    if (g_lp.buf) vkDestroyBuffer(V.dev, g_lp.buf, NULL);
    if (g_lp.bmem) vkFreeMemory(V.dev, g_lp.bmem, NULL);
    if (g_lp.img) vkDestroyImage(V.dev, g_lp.img, NULL);
    if (g_lp.imem) vkFreeMemory(V.dev, g_lp.imem, NULL);
    g_lp.buf = VK_NULL_HANDLE; g_lp.bmem = VK_NULL_HANDLE;
    g_lp.img = VK_NULL_HANDLE; g_lp.imem = VK_NULL_HANDLE;
    g_lp.map = NULL;
    if (stats_only) { stats_failed = 1; g_lp.init = 0; }
    return 0;
}

static int lp_probe_ready(void) {
    static int ring_attempted;
    if (!lp_ready(0)) return 0;
    if (!ring_attempted) {
        ring_attempted = 1;
        g_lp.ring = malloc((size_t)LP_W * LP_H * 4 * LP_RING);
        if (g_lp.ring) VKLOG("latency probe: on (%dx%d copies of each frame; a controller press starts a probe)", LP_W, LP_H);
    }
    return g_lp.ring != NULL;
}
"""

COPY_PREFIX = b"""    g_lp.slot[k] = 0;
    int probe_on = atomic_load(&g_lp.on);
    int stats = lp_stats_wanted(ticket);
    if (stats && probe_on) {
        lp_stats_missing(ticket, im->fmt, "latency_probe_active");
        stats = 0;
    }
    if (stats) {
        if (!recording_ready) {
            lp_stats_missing(ticket, im->fmt, "recording_unavailable");
            return;
        }
        if (!lp_stats_supported(im, cx, cy, cw, ch)) {
            lp_stats_missing(ticket, im->fmt, "unsupported_source_or_crop");
            return;
        }
        if (!lp_ready(1)) {
            lp_stats_missing(ticket, im->fmt, "readback_unavailable");
            return;
        }
    } else if (!probe_on || !ticket || !lp_probe_ready()) return;
    if (!stats) { static char was[64];"""


def edit(payload, before, after):
    if payload.count(before) != 1:
        raise ValueError(f"expected one present source anchor: {before[:80]!r}")
    return payload.replace(before, after, 1)


def apply(payload: bytes) -> bytes:
    if hashlib.sha256(payload).hexdigest() != PREIMAGE:
        raise ValueError("gfx_vk_present.c differs from the frozen run-stable preimage")
    start = b"static int lp_ready(void) {"
    end = b"static void lp_copy("
    lower = payload.index(start)
    upper = payload.index(end, lower)
    payload = edit(payload, payload[lower:upper], SUMMARY + READBACK + READY)
    payload = edit(payload, b"int ch, uint64_t ticket) {   // after the frame's blit",
                   b"int ch, uint64_t ticket, int recording_ready) {   // after the frame's blit")
    payload = edit(payload,
                   b"    g_lp.slot[k] = 0;\n    if (!g_lp.on || !ticket || !lp_ready()) return;\n"
                   b"    { static char was[64];", COPY_PREFIX)
    payload = edit(payload, b"    g_lp.slot[k] = ticket;\n",
                   b"    if (stats) g_lp_stats[k] = (lp_stats_slot){ticket, im->fmt};\n"
                   b"    else g_lp.slot[k] = ticket;\n")
    payload = edit(payload, b"    uint64_t t = g_lp.slot[k]; g_lp.slot[k] = 0;\n",
                   b"    lp_stats_take(k);\n    uint64_t t = g_lp.slot[k]; g_lp.slot[k] = 0;\n")
    payload = edit(payload, b"    if (vkWaitForFences(V.dev, 1, &g_pfence[k], 1, wt) == VK_TIMEOUT) return;\n",
                   b"    VkResult waited = vkWaitForFences(V.dev, 1, &g_pfence[k], 1, wt);\n"
                   b"    if (waited == VK_TIMEOUT) return;\n"
                   b'    if (waited != VK_SUCCESS) lp_stats_discard(k, "slot_fence_error");\n')
    payload = edit(payload, b"    vkResetFences(V.dev, 1, &g_pfence[k]);\n",
                   b"    VkResult reset = vkResetFences(V.dev, 1, &g_pfence[k]);\n")
    payload = edit(payload, b"VkCommandBufferBeginInfo bi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, NULL, VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT}; vkBeginCommandBuffer(cb, &bi);\n",
                   b"VkCommandBufferBeginInfo bi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, NULL, VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};\n"
                   b"    VkResult begun = vkBeginCommandBuffer(cb, &bi);\n")
    payload = edit(payload, b"    lp_copy(cb, k, im, cx, cy, cw, ch, period >= 0 ? ticket : 0);\n    vkEndCommandBuffer(cb);\n",
                   b"    lp_copy(cb, k, im, cx, cy, cw, ch, period >= 0 ? ticket : 0,\n"
                   b"            waited == VK_SUCCESS && reset == VK_SUCCESS && begun == VK_SUCCESS);\n"
                   b'    if (vkEndCommandBuffer(cb) != VK_SUCCESS) lp_stats_discard(k, "recording_failed");\n')
    return edit(payload,
                b'    if (r) { pthread_mutex_unlock(&g_vk_queue_mu); VKRED_ONCE(91, "present submit failed (%d)", r); return; }\n',
                b'    if (r) { lp_stats_discard(k, "submit_failed"); pthread_mutex_unlock(&g_vk_queue_mu); VKRED_ONCE(91, "present submit failed (%d)", r); return; }\n')
