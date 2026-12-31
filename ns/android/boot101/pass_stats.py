"""Derive a bounded pass-end RGB and alpha probe from the frozen R2 source."""

from hashlib import sha256


NAME = "gfx_vk_exec_passes.inc"
PREIMAGE = "d3a1307da43f43754d2f87dd01fa25497acb546e0f680599796f2c6025e50609"
PRESENT = "void boot101_present(uint64_t number, const vkimg_t *source) {\n"
END = "else vkCmdEndRendering(vk_cmd()); bc_draw_back();"

HELPERS = r"""
enum {
    BOOT101_PASS_GRID = 4,
    BOOT101_PASS_POINTS = BOOT101_PASS_GRID * BOOT101_PASS_GRID,
    BOOT101_PASS_W = 1280,
    BOOT101_PASS_H = 720,
    BOOT101_PASS_TEXEL = 8,
    BOOT101_PASS_PAYLOAD = BOOT101_PASS_POINTS * BOOT101_PASS_TEXEL,
    BOOT101_PASS_BYTES = BOOT101_PASS_PAYLOAD + 4,
    BOOT101_PASS_THRESHOLD = 15 * 257
};
typedef struct {
    unsigned rgb_nonzero, rgb_over15, alpha_nonzero, alpha_over15;
} boot101_pass_counts;

static unsigned boot101_pass_u16(const uint8_t *bytes) {
    return (unsigned)bytes[0] | (unsigned)bytes[1] << 8;
}

static boot101_pass_counts boot101_pass_count(const uint8_t *bytes) {
    boot101_pass_counts counts = {0, 0, 0, 0};
    for (unsigned point = 0; point < BOOT101_PASS_POINTS; ++point, bytes += BOOT101_PASS_TEXEL) {
        unsigned red = boot101_pass_u16(bytes);
        unsigned green = boot101_pass_u16(bytes + 2);
        unsigned blue = boot101_pass_u16(bytes + 4);
        unsigned alpha = boot101_pass_u16(bytes + 6);
        counts.rgb_nonzero += red || green || blue;
        counts.rgb_over15 += red > BOOT101_PASS_THRESHOLD || green > BOOT101_PASS_THRESHOLD ||
                             blue > BOOT101_PASS_THRESHOLD;
        counts.alpha_nonzero += alpha != 0;
        counts.alpha_over15 += alpha > BOOT101_PASS_THRESHOLD;
    }
    return counts;
}

static VkBufferImageCopy boot101_pass_region(unsigned point) {
    unsigned column = point % BOOT101_PASS_GRID, row = point / BOOT101_PASS_GRID;
    return (VkBufferImageCopy){
        point * BOOT101_PASS_TEXEL, 0, 0, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1},
        {(int32_t)((2 * column + 1) * BOOT101_PASS_W / (2 * BOOT101_PASS_GRID)),
         (int32_t)((2 * row + 1) * BOOT101_PASS_H / (2 * BOOT101_PASS_GRID)), 0},
        {1, 1, 1}
    };
}

enum boot101_pass_state { BOOT101_PASS_PENDING, BOOT101_PASS_UNPROVEN, BOOT101_PASS_SAMPLED };

static enum boot101_pass_state boot101_pass_completion(uint64_t fence, uint64_t done,
                                                         const uint8_t *bytes) {
    if (!fence || done < fence) return BOOT101_PASS_PENDING;
    if (bytes && bytes[BOOT101_PASS_PAYLOAD] == 0xa5 && bytes[BOOT101_PASS_PAYLOAD + 1] == 0xa5 &&
        bytes[BOOT101_PASS_PAYLOAD + 2] == 0xa5 && bytes[BOOT101_PASS_PAYLOAD + 3] == 0xa5)
        return BOOT101_PASS_SAMPLED;
    return BOOT101_PASS_UNPROVEN;
}

typedef struct {
    VkBuffer buffer;
    VkDeviceMemory memory;
    void *map;
    uint64_t fence;
    unsigned attempted, image;
} boot101_pass_readback;

static _Thread_local boot101_pass_readback boot101_pass_readbacks[2];

static int boot101_pass_index(uint64_t ticket) {
    return ticket == 1800 ? 0 : ticket == 2100 ? 1 : -1;
}

static void boot101_pass_unknown(uint64_t ticket, unsigned image, const char *reason) {
    VKLOG("boot101 pass-stats ticket=%llu pass=3 slot=0 image=%u status=unknown reason=%s",
          (unsigned long long)ticket, image, reason);
}

static void boot101_pass_release(boot101_pass_readback *readback) {
    if (readback->buffer) vkDestroyBuffer(V.dev, readback->buffer, NULL);
    // Freeing a mapped allocation also unmaps it, as in the original pass dump.
    if (readback->memory) vkFreeMemory(V.dev, readback->memory, NULL);
    readback->map = NULL;
    readback->buffer = VK_NULL_HANDLE;
    readback->memory = VK_NULL_HANDLE;
    readback->fence = 0;
}

static int boot101_pass_buffer(boot101_pass_readback *readback) {
    VkBufferCreateInfo info = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, NULL, 0, BOOT101_PASS_BYTES,
                               VK_BUFFER_USAGE_TRANSFER_DST_BIT, VK_SHARING_MODE_EXCLUSIVE, 0, NULL};
    VkBuffer buffer = VK_NULL_HANDLE;
    if (vkCreateBuffer(V.dev, &info, NULL, &buffer) != VK_SUCCESS) return 0;
    readback->buffer = buffer;
    VkMemoryRequirements requirements;
    vkGetBufferMemoryRequirements(V.dev, readback->buffer, &requirements);
    uint32_t memory_type = vk_mem_type(requirements.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT |
                                       VK_MEMORY_PROPERTY_HOST_COHERENT_BIT, 0);
    if (memory_type == UINT32_MAX || requirements.size < BOOT101_PASS_BYTES || requirements.size > 65536) return 0;
    VkMemoryAllocateInfo allocation = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, requirements.size, memory_type};
    VkDeviceMemory memory = VK_NULL_HANDLE;
    if (vkAllocateMemory(V.dev, &allocation, NULL, &memory) != VK_SUCCESS) return 0;
    readback->memory = memory;
    if (vkBindBufferMemory(V.dev, readback->buffer, memory, 0) != VK_SUCCESS) return 0;
    void *map = NULL;
    if (vkMapMemory(V.dev, readback->memory, 0, BOOT101_PASS_BYTES, 0, &map) != VK_SUCCESS) return 0;
    readback->map = map;
    memset((uint8_t *)map + BOOT101_PASS_PAYLOAD, 0, 4);
    return 1;
}

static void boot101_pass_stats_present(uint64_t number) {
    if (!boot101_pass_readbacks[0].fence && !boot101_pass_readbacks[1].fence &&
        boot101_pass_index(number) < 0) return;
    uint64_t done = vk_fence_done();
    for (unsigned index = 0; index < 2; ++index) {
        uint64_t ticket = index == 0 ? 1800 : 2100;
        boot101_pass_readback *readback = &boot101_pass_readbacks[index];
        enum boot101_pass_state state = boot101_pass_completion(readback->fence, done, readback->map);
        if (state == BOOT101_PASS_SAMPLED) {
            boot101_pass_counts counts = boot101_pass_count(readback->map);
            VKLOG("boot101 pass-stats ticket=%llu pass=3 slot=0 image=%u source_fmt=%d status=sampled "
                  "points=%u rgb_nonzero=%u rgb_over15=%u alpha_nonzero=%u alpha_over15=%u",
                  (unsigned long long)ticket, readback->image, VK_FORMAT_R16G16B16A16_UNORM,
                  (unsigned)BOOT101_PASS_POINTS, counts.rgb_nonzero, counts.rgb_over15,
                  counts.alpha_nonzero, counts.alpha_over15);
        } else if (state == BOOT101_PASS_UNPROVEN) {
            boot101_pass_unknown(ticket, readback->image, "submission_unproven");
        } else if (ticket == number) {
            if (!readback->attempted) {
                readback->attempted = 1;
                boot101_pass_unknown(ticket, 0, "no_verified_pass3");
            } else if (readback->fence) {
                VKLOG("boot101 pass-stats ticket=%llu pass=3 slot=0 image=%u status=pending",
                      (unsigned long long)ticket, readback->image);
            }
        }
        if (state != BOOT101_PASS_PENDING) boot101_pass_release(readback);
    }
}

static int boot101_pass_source(const boot101_attachment *entry, const vkimg_t *image) {
    if (!entry || !image || image == &g_s0_image || !image->img || !entry->image ||
        entry->image > boot101_frame.count || boot101_frame.colors[entry->image - 1].image != image->img ||
        entry->generation != __atomic_load_n(&g_tex_gen, __ATOMIC_RELAXED) ||
        entry->pass != 3 || entry->slot || !entry->full || entry->level || entry->layer ||
        entry->layers != 1 || entry->store != VK_ATTACHMENT_STORE_OP_STORE ||
        entry->format != VK_FORMAT_R16G16B16A16_UNORM || image->fmt != VK_FORMAT_R16G16B16A16_UNORM ||
        image->layout != VK_IMAGE_LAYOUT_GENERAL || image->vtype != VK_IMAGE_VIEW_TYPE_2D ||
        image->aspect != VK_IMAGE_ASPECT_COLOR_BIT || image->w != BOOT101_PASS_W || image->h != BOOT101_PASS_H ||
        image->d != 1 || image->levels != 1 || image->layers != 1 || image->samples != VK_SAMPLE_COUNT_1_BIT ||
        image->bc_of || image->bc_draw || (image->cflags & VK_IMAGE_CREATE_SPARSE_BINDING_BIT) ||
        !(image->usage & VK_IMAGE_USAGE_TRANSFER_SRC_BIT)) return 0;
    VkFormatProperties properties;
    vkGetPhysicalDeviceFormatProperties(V.pd, image->fmt, &properties);
    return (properties.optimalTilingFeatures & VK_FORMAT_FEATURE_TRANSFER_SRC_BIT) != 0;
}

static void boot101_pass_stats_end(void) {
    uint64_t ticket = boot101_value_ticket();
    int index = boot101_pass_index(ticket);
    if (index < 0 || boot101_frame.passes < boot101_values.passes ||
        boot101_frame.passes - boot101_values.passes != 3) return;
    boot101_pass_readback *readback = &boot101_pass_readbacks[index];
    if (readback->attempted) return;
    readback->attempted = 1;
    const boot101_attachment *entry = boot101_alpha_slot(0);
    const vkimg_t *image = P_att[0].im;
    if (boot101_frame.incomplete || boot101_values.bad || boot101_values.overflow || boot101_alpha.overflow ||
        boot101_frame.passes != g_vkst.passes || !vk_sub_open() || !P_ri.colorAttachmentCount ||
        P_ri.flags || P_ri.viewMask || !P_ca[0].imageView || P_ca[0].resolveImageView ||
        P_att[0].lv || P_att[0].ly || P_att[0].layers != 1 || P_att[0].fmt != VK_FORMAT_R16G16B16A16_UNORM ||
        P_ca[0].imageLayout != VK_IMAGE_LAYOUT_GENERAL || P_ca[0].storeOp != VK_ATTACHMENT_STORE_OP_STORE ||
        !boot101_pass_source(entry, image)) {
        boot101_pass_unknown(ticket, 0, "source_unverified");
        return;
    }
    readback->image = entry->image;
    VkImage source = boot101_frame.colors[entry->image - 1].image;
    uint64_t last = mtl_last_fence();
    if (last == UINT64_MAX || !boot101_pass_buffer(readback)) {
        boot101_pass_release(readback);
        boot101_pass_unknown(ticket, readback->image, "readback_unavailable");
        return;
    }
    if (entry->generation != __atomic_load_n(&g_tex_gen, __ATOMIC_RELAXED)) {
        boot101_pass_release(readback);
        boot101_pass_unknown(ticket, readback->image, "generation_changed");
        return;
    }
    // This replay owns the open submission. The final fence also covers its earlier split parts.
    readback->fence = last + 1;
    VkCommandBuffer command = vk_cmd();
    VkImageMemoryBarrier image_barrier = {VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, NULL,
        VK_ACCESS_MEMORY_WRITE_BIT, VK_ACCESS_TRANSFER_READ_BIT, VK_IMAGE_LAYOUT_GENERAL, VK_IMAGE_LAYOUT_GENERAL,
        VK_QUEUE_FAMILY_IGNORED, VK_QUEUE_FAMILY_IGNORED, source, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
                         0, 0, NULL, 0, NULL, 1, &image_barrier);
    VkBufferImageCopy regions[BOOT101_PASS_POINTS];
    for (unsigned point = 0; point < BOOT101_PASS_POINTS; ++point) regions[point] = boot101_pass_region(point);
    vkCmdCopyImageToBuffer(command, source, VK_IMAGE_LAYOUT_GENERAL, readback->buffer, BOOT101_PASS_POINTS, regions);
    // A discarded command buffer can still advance the submission fence.
    vkCmdFillBuffer(command, readback->buffer, BOOT101_PASS_PAYLOAD, 4, 0xa5a5a5a5u);
    VkBufferMemoryBarrier host_barrier = {VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER, NULL,
        VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_HOST_READ_BIT, VK_QUEUE_FAMILY_IGNORED, VK_QUEUE_FAMILY_IGNORED,
        readback->buffer, 0, BOOT101_PASS_BYTES};
    image_barrier.srcAccessMask = VK_ACCESS_TRANSFER_READ_BIT;
    image_barrier.dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT;
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TRANSFER_BIT,
                         VK_PIPELINE_STAGE_ALL_COMMANDS_BIT | VK_PIPELINE_STAGE_HOST_BIT,
                         0, 0, NULL, 1, &host_barrier, 1, &image_barrier);
}

"""


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    payload = tree.get(NAME) if type(tree) is dict else None
    if type(payload) is not bytes or sha256(payload).hexdigest() != PREIMAGE:
        raise ValueError("run-values02 pass statistics preimage mismatch")
    source = payload.decode()
    if source.count(PRESENT) != 1 or source.count(END) != 1:
        raise ValueError("pass statistics anchors must be unique")
    source = source.replace(PRESENT, HELPERS + PRESENT + "    boot101_pass_stats_present(number);\n", 1)
    return {NAME: source.replace(END, "else vkCmdEndRendering(vk_cmd()); boot101_pass_stats_end(); bc_draw_back();", 1).encode()}
