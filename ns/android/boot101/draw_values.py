"""Bounded replay observations for the locked onepad01 Android sources."""

from hashlib import sha256


PASSES = "gfx_vk_exec_passes.inc"
DRAWS = "gfx_vk_exec_draws.inc"
PIPELINES = "gfx_vk_exec_pipelines.inc"

PREIMAGES = {
    PASSES: "401e4e273ff74df6fd49692fbb8638d98f63e81f5265d21770f445c265f0da1a",
    DRAWS: "6a927ffbe738db31a73c7b1b157df4124504919722d3cc752c80f4b97a6dec85",
    PIPELINES: "454a9e2ffe55e20c486c5c5199f5d4fb27c059abbbf10d1989284ca9fbbf0bea",
}

VALUES = r"""
enum { BOOT101_VALUE_LIMIT = 24 };
typedef struct {
    unsigned pass, front, cull, discard, depth, stencil, outputs, checked;
    unsigned long long vertex, fragment;
    VkViewport viewport;
    VkRect2D scissor;
    struct {
        unsigned image, mask, blend, src, dst, op;
    } slots[8];
} boot101_value_row;

static _Thread_local struct {
    uint64_t draws, passes, skipped;
    unsigned bad, overflow, seen;
    boot101_value_row rows[BOOT101_VALUE_LIMIT];
    struct {
        unsigned valid, program, requested, mask, count, stages, missing, zero;
    } skips[4];
} boot101_values;

static uint64_t boot101_value_ticket(void) {
    if (!boot101_frame.active || boot101_frame.frame != g_tex_frame) return 0;
    uint64_t ticket = boot101_frame.previous + 1;
    return ticket == 1800 || ticket == 2100 ? ticket : 0;
}

static unsigned boot101_value_draw(void) {
    if (!boot101_value_ticket() || boot101_values.bad || boot101_values.overflow ||
        boot101_frame.draws != g_vkst.draws || boot101_frame.passes != g_vkst.passes ||
        boot101_frame.draws <= boot101_values.draws) return 0;
    uint64_t number = boot101_frame.draws - boot101_values.draws;
    return number <= BOOT101_VALUE_LIMIT ? (unsigned)number : 0;
}

static int boot101_target_pair(uint64_t vertex, uint64_t fragment) {
    return vertex == 0xe404f2c96f5a4db6ULL && fragment == 0x44760c2d97b3b772ULL;
}

static int boot101_skip_window(void) {
    return boot101_frame.previous == 604 && boot101_frame.frame == g_tex_frame;
}

static void boot101_skip_report(void) {
    if (!boot101_skip_window() || g_vkst.skip_prog < boot101_values.skipped ||
        boot101_values.seen != (g_vkst.skip_prog - boot101_values.skipped < 4 ?
                                g_vkst.skip_prog - boot101_values.skipped : 4)) {
        VKLOG("boot101 no-vs ticket=605 route=unknown");
        return;
    }
    VKLOG("boot101 no-vs ticket=605 observed=%u", boot101_values.seen);
    for (unsigned index = 0; index < boot101_values.seen; ++index) {
        const typeof(boot101_values.skips[0]) *entry = &boot101_values.skips[index];
        if (!entry->valid) {
            VKLOG("boot101 no-vs ticket=605 skip=%u bind=unknown", index + 1);
            continue;
        }
        VKLOG("boot101 no-vs ticket=605 skip=%u bind=observed program=%u requested=%#x mask=%#x "
              "slots=%u stages=%#x unmapped=%u zero=%u", index + 1, entry->program, entry->requested,
              entry->mask, entry->count, entry->stages, entry->missing, entry->zero);
    }
}

static void boot101_value_report(unsigned long long ticket, unsigned image) {
    unsigned count = boot101_value_draw();
    int empty = boot101_frame.draws == boot101_values.draws;
    if (!image || image > boot101_frame.count || ticket != boot101_value_ticket() ||
        boot101_values.bad || boot101_values.overflow ||
        (!empty && !count) || boot101_frame.passes < boot101_values.passes) {
        VKLOG("boot101 values ticket=%llu route=unknown overflow=%u", ticket, boot101_values.overflow);
        return;
    }
    const boot101_color *color = &boot101_frame.colors[image - 1];
    VKLOG("boot101 values ticket=%llu route=matched prepared=%u overflow=0 first_pair=%u later_write=%u later_clear=%u",
          ticket, count, color->first_pair, color->later_write, color->later_clear);
    for (unsigned index = 0; index < count; ++index) {
        const boot101_value_row *row = &boot101_values.rows[index];
        unsigned selected = 0, same = 0;
        for (unsigned slot = 0; slot < row->outputs; ++slot) {
            if (row->slots[slot].image == image) { selected = slot; same = 1; break; }
        }
        const typeof(row->slots[0]) *output = &row->slots[selected];
        VkViewport view = row->viewport;
        VkRect2D clip = row->scissor;
        VKLOG("boot101 prepared ticket=%llu draw=%u pass=%u vs=%016llx fs=%016llx pair=%d "
              "bindings=%s outputs=%u same=%u mask=%#x blend=%u src=%u dst=%u op=%u cull=%u front=%u discard=%u "
              "depth=%u stencil=%u scissor=%d,%d,%u,%u viewport=%.8g,%.8g,%.8g,%.8g,%.8g,%.8g",
              ticket, index + 1, row->pass, row->vertex, row->fragment, boot101_target_pair(row->vertex, row->fragment),
              row->checked ? "checked" : "unknown", row->outputs, same, output->mask, output->blend, output->src,
              output->dst, output->op, row->cull,
              row->front, row->discard, row->depth, row->stencil, clip.offset.x, clip.offset.y, clip.extent.width,
              clip.extent.height, view.x, view.y, view.width, view.height, view.minDepth, view.maxDepth);
    }
}
"""

SKIP = r"""
static void boot101_value_skip(void) {
    if (!boot101_skip_window() || boot101_values.seen >= 4) return;
    typeof(boot101_values.skips[0]) *entry = &boot101_values.skips[boot101_values.seen++];
    *entry = (typeof(*entry)){0};
    if (!boot101_bind.observed || boot101_bind.frame != g_tex_frame || boot101_bind.after ||
        boot101_bind.program != (S.prog != NULL) || boot101_bind.count > 6) return;
    entry->valid = 1;
    entry->program = boot101_bind.program;
    entry->requested = boot101_bind.requested;
    entry->mask = boot101_bind.mask;
    entry->count = boot101_bind.count;
    for (unsigned slot = 0; slot < entry->count; ++slot) {
        int stage = boot101_bind.stages[slot];
        if (!boot101_bind.keys[slot]) ++entry->zero;
        else if (stage < 0 || stage >= 6) ++entry->missing;
        else entry->stages |= 1u << stage;
    }
}
"""

ALPHA = r"""
extern uint64_t g_tex_gen;
typedef struct {
    uintptr_t token;
    uint64_t generation;
    unsigned pass, slot, image, nvn, format, level, layer, layers;
    unsigned load, store, full, writes, clears, clear_mask, alpha_clears, last_full;
    float initial, last;
} boot101_attachment;

static _Thread_local struct {
    unsigned count, overflow;
    boot101_attachment entries[BOOT101_VALUE_LIMIT];
} boot101_alpha;

static int boot101_finite(float value) {
    uint32_t bits;
    memcpy(&bits, &value, sizeof bits);
    return (bits & 0x7f800000u) != 0x7f800000u;
}

static int boot101_alpha_format(unsigned format) {
    return format == VK_FORMAT_R16G16B16A16_UNORM || format == VK_FORMAT_B8G8R8A8_UNORM ||
           format == VK_FORMAT_R8G8B8A8_UNORM || format == VK_FORMAT_B8G8R8A8_SRGB ||
           format == VK_FORMAT_R8G8B8A8_SRGB;
}

static void boot101_alpha_begin(const boot101_color *color, unsigned slot) {
    if (!color || !boot101_value_ticket()) return;
    if (boot101_alpha.count >= BOOT101_VALUE_LIMIT || boot101_frame.passes <= boot101_values.passes ||
        boot101_frame.passes - boot101_values.passes > UINT32_MAX) {
        boot101_alpha.overflow = 1;
        return;
    }
    const vkimg_t *image = P_att[slot].im;
    boot101_attachment *entry = &boot101_alpha.entries[boot101_alpha.count++];
    *entry = (boot101_attachment){
        .token = (uintptr_t)image, .generation = __atomic_load_n(&g_tex_gen, __ATOMIC_RELAXED),
        .pass = (unsigned)(boot101_frame.passes - boot101_values.passes), .slot = slot,
        .image = (unsigned)(color - boot101_frame.colors) + 1,
        .nvn = (unsigned)image->nvn_format, .format = P_att[slot].fmt,
        .level = P_att[slot].lv, .layer = P_att[slot].ly, .layers = P_att[slot].layers,
        .load = (unsigned)P_ca[slot].loadOp, .store = (unsigned)P_ca[slot].storeOp,
        .full = !P_ri.renderArea.offset.x && !P_ri.renderArea.offset.y &&
                P_ri.renderArea.extent.width == P_att[slot].w && P_ri.renderArea.extent.height == P_att[slot].h &&
                P_ri.layerCount == P_att[slot].layers && !P_ca[slot].resolveImageView
    };
    if (entry->load == VK_ATTACHMENT_LOAD_OP_CLEAR && boot101_alpha_format(entry->format))
        entry->initial = P_ca[slot].clearValue.color.float32[3];
}

static boot101_attachment *boot101_alpha_slot(unsigned slot) {
    for (unsigned index = boot101_alpha.count; index; --index) {
        boot101_attachment *entry = &boot101_alpha.entries[index - 1];
        if (entry->pass != boot101_frame.passes - boot101_values.passes) break;
        if (entry->slot == slot && entry->token == (uintptr_t)P_att[slot].im) return entry;
    }
    return NULL;
}

static void boot101_alpha_clear(unsigned slot, unsigned mask, float alpha, VkRect2D rect) {
    if (!boot101_value_ticket() || !rect.extent.width || !rect.extent.height) return;
    boot101_attachment *entry = boot101_alpha_slot(slot);
    if (!entry) { boot101_alpha.overflow = 1; return; }
    if (entry->clears == UINT32_MAX) { boot101_alpha.overflow = 1; return; }
    ++entry->clears;
    entry->clear_mask |= mask & 15u;
    if (mask & 8u) {
        ++entry->alpha_clears;
        entry->last = alpha;
        entry->last_full = !rect.offset.x && !rect.offset.y && P_att[slot].layers == 1 &&
                           rect.extent.width == P_att[slot].w && rect.extent.height == P_att[slot].h;
    }
}

static const char *boot101_alpha_start(const boot101_attachment *entry) {
    if (entry->load == VK_ATTACHMENT_LOAD_OP_LOAD) return "load";
    if (entry->load != VK_ATTACHMENT_LOAD_OP_CLEAR) return "discard_or_other";
    if (!boot101_alpha_format(entry->format)) return "format";
    if (!boot101_finite(entry->initial)) return "nonfinite";
    return "clear";
}

static void boot101_alpha_report(unsigned long long ticket) {
    if (!boot101_value_ticket() || boot101_value_ticket() != ticket ||
        boot101_frame.draws != g_vkst.draws || boot101_frame.passes != g_vkst.passes ||
        boot101_frame.incomplete || boot101_values.bad || boot101_values.overflow || S.pass_open) {
        VKLOG("boot101 alpha ticket=%llu initial=unknown reason=frame_incomplete", ticket);
        return;
    }
    if (boot101_alpha.overflow || !boot101_alpha.count) {
        VKLOG("boot101 alpha ticket=%llu initial=unknown reason=%s", ticket,
              boot101_alpha.overflow ? "capacity_or_slot" : "no_attachment");
        return;
    }
    for (unsigned index = 0; index < boot101_alpha.count; ++index) {
        const boot101_attachment *entry = &boot101_alpha.entries[index];
        const char *reason = boot101_alpha_start(entry);
        char initial[32] = "unknown", last[32] = "none";
        if (!strcmp(reason, "clear")) snprintf(initial, sizeof initial, "%.9g", entry->initial);
        if (entry->alpha_clears) {
            if (!boot101_alpha_format(entry->format)) strcpy(last, "unknown_format");
            else if (!boot101_finite(entry->last)) strcpy(last, "unknown_nonfinite");
            else snprintf(last, sizeof last, "%.9g", entry->last);
        }
        VKLOG("boot101 alpha ticket=%llu pass=%u slot=%u image=%u nvn=%u vk=%u level=%u layer=%u layers=%u "
              "load=%u store=%u initial=%s reason=%s full=%u write_mask=%#x clears=%u clear_mask=%#x "
              "alpha_clears=%u last_clear_alpha=%s last_full=%u",
              ticket, entry->pass, entry->slot, entry->image, entry->nvn, entry->format,
              entry->level, entry->layer, entry->layers, entry->load, entry->store, initial, reason, entry->full,
              entry->writes, entry->clears, entry->clear_mask, entry->alpha_clears, last, entry->last_full);
    }
}
"""

LINK = r"""
static const char *boot101_alpha_source(const boot101_binding *fragment, unsigned pass,
                                        const boot101_attachment **source) {
    if (!fragment) return "no_fragment_binding";
    if (!boot101_texture_current(fragment)) return "texture_unverified";
    if (strcmp(fragment->texture, "real")) return "fallback";
    const boot101_resolution *resolved = &fragment->resolution;
    const boot101_image_info *image = &resolved->image;
    if (!image->view || image->tid != (unsigned)resolved->tid || image->gen != resolved->tex ||
        image->epoch != fragment->epoch) return "view_unverified";
    if (image->nlevels != 1 || image->nlayers != 1) return "multi_subresource";
    unsigned bucket = (image->tid * 2654435761u ^ 97u) % TVC;
    const typeof(g_tvc[0]) *view = &g_tvc[bucket];
    if (!view->im || view->v != image->view || view->epoch != image->epoch || view->gen != image->gen ||
        view->tid != resolved->tid || view->dim != 1 || view->arr || view->sc || view->lv0 != image->level ||
        view->ly0 != image->layer || view->nlv != 1 || view->nly != 1) return "view_cache";
    if (boot101_alpha.overflow) return "capacity_or_slot";
    const boot101_attachment *found = NULL;
    for (unsigned index = boot101_alpha.count; index; --index) {
        const boot101_attachment *entry = &boot101_alpha.entries[index - 1];
        if (entry->token != (uintptr_t)view->im) continue;
        if (entry->generation != image->gen) return "image_generation";
        if (entry->level != image->level || entry->layer != image->layer || entry->layers != 1)
            return "subresource";
        if (entry->pass >= pass) return "feedback";
        if (found && found->pass == entry->pass) return "multiple_slots";
        if (found) break;
        found = entry;
    }
    if (!found) return "no_prior_attachment";
    if (found->format != image->view_format || found->nvn != image->nvn) return "view_format";
    if (__atomic_load_n(&g_tex_gen, __ATOMIC_RELAXED) != image->gen) return "generation_changed";
    *source = found;
    return "matched";
}

static void boot101_alpha_sample(const boot101_binding *fragment, unsigned pass) {
    const boot101_attachment *source = NULL;
    const char *reason = boot101_alpha_source(fragment, pass, &source);
    unsigned long long ticket = boot101_value_ticket();
    unsigned draw = boot101_value_draw();
    if (source) {
        VKLOG("boot101 alpha-source ticket=%llu draw=%u pass=%u source_pass=%u slot=%u image=%u reason=matched",
              ticket, draw, pass, source->pass, source->slot, source->image);
    } else {
        VKLOG("boot101 alpha-source ticket=%llu draw=%u pass=%u source_pass=unknown reason=%s", ticket, draw, pass, reason);
    }
}
"""

CPU = r"""
_Static_assert(sizeof(float) == 4 && sizeof(uintptr_t) == 8 &&
               __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__, "boot101 constant ABI");
int vk_gpu_pending(uint64_t addr, uint64_t size);
const void *nvn_dirty_span(const void *addr, size_t len);

static const char *boot101_cpu(const boot101_binding *binding, unsigned stage, const uint32_t *at,
                               float values[4]) {
    if (!binding) return "no_binding";
    if (!binding->constant) return "no_constant";
    if (strcmp(binding->constant, "bound")) return "zero_buffer";
    const set_memo_t *memo = g_smemo[stage];
    const vkshader_t *shader = S.sh[stage];
    if (!memo || binding->memo != memo) return "no_current_memo";
    if (!shader || memo->s != shader || memo->set != binding->set) return "set_mismatch";
    if (memo->epoch != g_set_epoch) return "submission";
    if (memo->ubo != g_ubo_gen[stage] || memo->bind != g_bind_gen[stage]) return "bind_generation";
    if (memo->ubd != g_ubd_gen) return "update_generation";
    if (memo->pool != vk_pool_gen()) return "pool_generation";
    if (memo->ncb != 1) return "constant_count";
    if (!shader->b || shader->nbind <= 0 || shader->nbind > 96 || memo->ci[0] >= shader->nbind)
        return "reflection_index";
    unsigned index = memo->ci[0];
    const dmsv_bind *reflection = &shader->b[index];
    if (reflection->kind != RK_CBUF || reflection->desc != RD_UBO || reflection->reg != (int)stage ||
        reflection->binding != stage + 1) return "reflection_slot";
    if (!memo->cd[0].buffer) return "no_buffer";
    const p_bind_buf *slot = &S.ubo[stage][stage];
    uint64_t bytes = stage ? 12 : 16;
    if (!slot->addr || slot->size < bytes || memo->cd[0].range < bytes) return "short_binding";
    if (slot->stage != (int)stage || slot->index != (int)stage) return "slot_mismatch";
    uint64_t span = slot->size < 65536 ? slot->size : 65536;
    uint64_t alignment = V.props.limits.minUniformBufferOffsetAlignment;
    if (slot->addr > UINTPTR_MAX - span) return "address_range";
    if (!alignment || (alignment & (alignment - 1))) return "invalid_alignment";
    if (slot->addr & 3u) return "misaligned";
    uint64_t offset = memo->cd[0].offset;
    unsigned position = memo->cpos[0];
    if (shader->dyn[index]) {
        if (position >= 96 || (int)position >= shader->ndyn || at[stage] > at[stage + 1] ||
            at[stage + 1] > g_bc.ndofs || position >= at[stage + 1] - at[stage]) return "dynamic_index";
        if (g_bc.dofs[at[stage] + position] != memo->dofs[position]) return "dynamic_offset";
        offset = memo->dofs[position];
    } else if (position != 0xff) return "static_position";
    if (nvn_sparse_address_pool(slot->addr, span)) return "sparse";
    const void *tracked = nvn_dirty_span((const void *)(uintptr_t)slot->addr, bytes);
    if (!tracked) return "untracked";
    if (vk_ubd_overlaps(slot->addr, span)) return "deferred";
    if (vk_gpu_pending(slot->addr, bytes)) return "gpu_pending";
    if (memo->pool != vk_pool_gen()) return "pool_changed";
    const vkpool_t *pool = vk_pool_of(slot->addr, 1);
    if (!pool || __atomic_load_n(&pool->lazy, __ATOMIC_ACQUIRE)) return "pool_unavailable";
    if (pool->buf != memo->cd[0].buffer) return "buffer_mismatch";
    if (pool->base > pool->lo || pool->hi > pool->end || pool->lo > slot->addr || pool->hi <= slot->addr ||
        span > pool->hi - slot->addr) return "chunk_bounds";
    if (offset < pool->boff || offset > UINT64_MAX - span) return "offset_range";
    if (__atomic_load_n(&pool->has_inner, __ATOMIC_ACQUIRE)) return "pool_alias";
    if (pool->flags & (NVN_MEMORY_POOL_FLAGS_VIRTUAL | NVN_MEMORY_POOL_FLAGS_PHYSICAL)) return "special_pool";
    if (pool->flags & NVN_MEMORY_POOL_FLAGS_CPU_NO_ACCESS) return "cpu_no_access";
    if (pool->flags & NVN_MEMORY_POOL_FLAGS_GPU_NO_ACCESS) return "gpu_no_access";
    if (pool->flags & NVN_MEMORY_POOL_FLAGS_SHADER_CODE) return "shader_pool";
    unsigned access = pool->flags & (NVN_MEMORY_POOL_FLAGS_CPU_UNCACHED | NVN_MEMORY_POOL_FLAGS_CPU_CACHED);
    if (access != NVN_MEMORY_POOL_FLAGS_CPU_UNCACHED && access != NVN_MEMORY_POOL_FLAGS_CPU_CACHED) return "cpu_mode";
    uint64_t relative = slot->addr - pool->lo;
    if ((relative | offset) & (alignment - 1)) return "misaligned";
    if (offset - pool->boff != relative) return "pool_offset";
    if (memo->cd[0].range != span) return "descriptor_range";
    void *mapping = NULL;
    uint64_t mapped_offset = 0;
    if (!mtl_addr(slot->addr, bytes, &mapping, &mapped_offset) || !mapping) return "no_mapping";
    if ((uintptr_t)mapping != pool->lo || mapped_offset != relative) return "mapping_mismatch";
    if (memo->pool != vk_pool_gen() || nvn_dirty_span((const void *)(uintptr_t)slot->addr, bytes) != tracked)
        return "span_changed";
    if (vk_gpu_pending(slot->addr, bytes)) return "pending_before";
    if (vk_ubd_overlaps(slot->addr, bytes)) return "update_before";
    vk_ubd_read(slot->addr, bytes, (uint8_t *)values);
    if (memo->pool != vk_pool_gen() || nvn_dirty_span((const void *)(uintptr_t)slot->addr, bytes) != tracked)
        return "changed_after";
    if (vk_gpu_pending(slot->addr, bytes)) return "pending_after";
    if (vk_ubd_overlaps(slot->addr, bytes)) return "update_after";
    for (unsigned component = 0; component < bytes / 4; ++component)
        if (!boot101_finite(values[component])) return "nonfinite";
    return "cpu";
}

static void boot101_cpu_report(const boot101_binding *binding, unsigned stage, const uint32_t *at) {
    float values[4] = {0};
    const char *status = boot101_cpu(binding, stage, at, values);
    unsigned long long ticket = boot101_value_ticket();
    unsigned draw = boot101_value_draw();
    if (strcmp(status, "cpu")) {
        const char *view = !strcmp(status, "misaligned") || !strcmp(status, "nonfinite") ? status :
                           !strcmp(status, "zero_buffer") || !strcmp(status, "short_binding") ? "missing" : "unknown";
        VKLOG("boot101 constant ticket=%llu draw=%u stage=%u reg=%u view=%s reason=%s", ticket, draw, stage, stage, view, status);
    } else if (stage) {
        VKLOG("boot101 constant ticket=%llu draw=%u stage=1 reg=1 view=cpu values=%.9g,%.9g,%.9g source=replay",
              ticket, draw, values[0], values[1], values[2]);
    } else {
        VKLOG("boot101 constant ticket=%llu draw=%u stage=0 reg=0 view=cpu values=%.9g,%.9g,%.9g,%.9g source=replay",
              ticket, draw, values[0], values[1], values[2], values[3]);
    }
}
"""

PREPARE = r"""        boot101_value_row *record = NULL;
        if (boot101_value_ticket()) {
            if (boot101_frame.draws <= boot101_values.draws || boot101_frame.draws != g_vkst.draws ||
                boot101_frame.passes != g_vkst.passes || boot101_frame.passes <= boot101_values.passes ||
                boot101_frame.passes - boot101_values.passes > UINT32_MAX || k.ncol > 8)
                boot101_values.bad = 1;
            else if (boot101_frame.draws - boot101_values.draws > BOOT101_VALUE_LIMIT) boot101_values.overflow = 1;
            unsigned number = boot101_value_draw();
            if (number) {
                record = &boot101_values.rows[number - 1];
                *record = (boot101_value_row){
                    .pass = (unsigned)(boot101_frame.passes - boot101_values.passes),
                    .front = k.front, .cull = k.cull, .discard = k.raster_discard, .depth = k.dt, .stencil = k.st,
                    .vertex = k.key[0], .fragment = k.key[1], .viewport = value_view, .scissor = value_clip
                };
            }
        }
"""

OBSERVE = r"""                        if (record && !record->checked && boot101_target_pair(k.key[0], k.key[1]) &&
                            g_bc.gen == g_cmd_gen && !g_bc_stale && g_bc.ndofs == ndofs &&
                            ndofs <= sizeof g_bc.dofs / sizeof g_bc.dofs[0] &&
                            !memcmp(g_bc.dofs, dall, sizeof *dall * ndofs)) {
                            record->checked = 1;
                            if (fragment) {
                                boot101_value_texture(fragment, boot101_value_ticket(), boot101_value_draw());
                            }
                            boot101_alpha_sample(fragment, record->pass);
                            boot101_cpu_report(vertex, 0, at);
                            boot101_cpu_report(fragment, 1, at);
                        }
"""

OUTPUT = r"""                if (record) {
                    if (color->draw == boot101_frame.draws || !(color->events & BOOT101_TARGET)) {
                        boot101_values.bad = 1;
                    } else {
                        unsigned output = record->outputs++;
                        record->slots[output].image = (unsigned)(color - boot101_frame.colors) + 1;
                        record->slots[output].mask = k.wmask[slot];
                        boot101_attachment *attachment = boot101_alpha_slot(slot);
                        if (attachment) attachment->writes |= k.wmask[slot];
                        else boot101_alpha.overflow = 1;
                        record->slots[output].blend = color->inputs.blend;
                        record->slots[output].src = color->inputs.src;
                        record->slots[output].dst = color->inputs.dst;
                        record->slots[output].op = color->inputs.op;
                        if (color->first_pair) color->later_write = 1;
                        else if (boot101_target_pair(k.key[0], k.key[1])) color->first_pair = boot101_value_draw();
                    }
                }
"""

UNCHECKED = r"""        if (record && !record->checked && boot101_target_pair(k.key[0], k.key[1]) && boot101_value_draw()) {
            const char *reason = !record->outputs ? "no_color_candidate" :
                                 (g_dbg_draw_live & 4) ? "binding_disabled" :
                                 !layout || nsets < 2 || g_bc.lay != layout || g_bc.nsets != (uint32_t)nsets ? "layout" :
                                 g_bc.sets[0] != sets[0] || g_bc.sets[1] != sets[1] ? "bound_sets" :
                                 g_bc.gen != g_cmd_gen || g_bc_stale ? "stale_state" :
                                 !S.sh[0] || !S.sh[1] || S.sh[0]->key != k.key[0] || S.sh[1]->key != k.key[1] ?
                                     "shader_changed" : "offset_list";
            for (unsigned stage = 0; stage < 2; ++stage)
                VKLOG("boot101 constant ticket=%llu draw=%u stage=%u reg=%u view=unknown reason=%s",
                      (unsigned long long)boot101_value_ticket(), boot101_value_draw(), stage, stage, reason);
        }
"""

def replace_once(source: str, anchor: str, replacement: str) -> str:
    if source.count(anchor) != 1:
        raise ValueError(f"missing or ambiguous draw values anchor {anchor!r}")
    return source.replace(anchor, replacement, 1)


def passes(source: str) -> str:
    source = replace_once(source, "    boot101_inputs inputs;",
                          "    unsigned first_pair, later_write, later_clear;\n    boot101_inputs inputs;")
    sample = "static int boot101_sample(uint64_t number)"
    source = replace_once(source, sample, VALUES + ALPHA + "\n" + sample)
    source = replace_once(source, "        boot101_note(P_att[slot].im, BOOT101_TARGET | clear);",
                          "        boot101_alpha_begin(boot101_note(P_att[slot].im, BOOT101_TARGET | clear), slot);")
    anchor = "    if (r.extent.width && r.extent.height) boot101_note(P_att[0].im, BOOT101_CLEAR);"
    source = replace_once(source, anchor, anchor + "\n    boot101_alpha_clear(0, c->mask, c->rgba[3], r);")
    anchor = "boot101_note(P_att[c->index].im, BOOT101_CLEAR); }"
    source = replace_once(source, anchor, anchor + "\n    boot101_alpha_clear((unsigned)c->index, 15u, c->rgba[3], r.rect);")
    source = replace_once(source, "number == 1800 || number == 2400",
                          "number == 1800 || number == 2100 || number == 2400")
    source = replace_once(source, "    color->events |= events;",
                          "    if ((events & BOOT101_CLEAR) && color->first_pair) color->later_clear = 1;\n"
                          "    color->events |= events;")
    source = replace_once(source, "    if (boot101_sample(number)) {",
                          "    if (number == 605) boot101_skip_report();\n"
                          "    if (number == 1800 || number == 2100) boot101_alpha_report(number);\n"
                          "    if (boot101_sample(number)) {\n        unsigned image = 0;")
    source = replace_once(source, "source->img == color->image) matched = *color;",
                          "source->img == color->image) { matched = *color; image = index + 1; }")
    source = replace_once(source, '            VKLOG("boot101 present=%llu route=unknown"',
                          "            if (number == 1800 || number == 2100) boot101_value_report(number, 0);\n"
                          '            VKLOG("boot101 present=%llu route=unknown"')
    source = replace_once(source, "            const char *last = matched.last",
                          "            if (number == 1800 || number == 2100)\n"
                          "                boot101_value_report(number, matched.events & BOOT101_TARGET ? image : 0);\n"
                          "            const char *last = matched.last")
    return replace_once(source, "    boot101_frame.previous = number;",
                        "    if (number == 604) {\n"
                        "        boot101_values.seen = 0;\n"
                        "        boot101_values.skipped = g_vkst.skip_prog;\n"
                        "    }\n"
                        "    if (number == 1799 || number == 2099) {\n"
                        "        boot101_alpha.count = boot101_alpha.overflow = 0;\n"
                        "        boot101_values.draws = g_vkst.draws;\n"
                        "        boot101_values.passes = g_vkst.passes;\n"
                        "        boot101_values.bad = !source || !source->img;\n"
                        "        boot101_values.overflow = 0;\n"
                        "    }\n"
                        "    boot101_frame.previous = number;")


def pipelines(source: str) -> str:
    anchor = "static void bind_program(const p_bind_program *bp) {"
    source = replace_once(source, anchor, SKIP + "\n" + anchor + "\n"
                          "    int track_binding = !g_vkst.skip_prog || boot101_skip_window();")
    if source.count("if (!g_vkst.skip_prog) {") != 2:
        raise ValueError("binding observation boundaries changed")
    source = source.replace("if (!g_vkst.skip_prog) {", "if (track_binding) {")
    return replace_once(source, "!g_vkst.skip_prog && boot101_bind.count", "track_binding && boot101_bind.count")


def draws(source: str) -> str:
    anchor = "static int prepare_draw(int prim, int indexed) {"
    source = replace_once(source, anchor, LINK + CPU + "\n" + anchor)
    source = replace_once(source, "g_vkst.skip_prog++; if (g_vkst.skip_prog == 1)",
                          "g_vkst.skip_prog++; boot101_value_skip(); if (g_vkst.skip_prog == 1)")
    source = replace_once(source, "    unsigned boot101_empty =",
                          "    VkViewport value_view = g_bc.vp;\n    VkRect2D value_clip = g_bc.sc;\n"
                          "    unsigned boot101_empty =")
    source = replace_once(source, "        ++boot101_frame.draws;", "        ++boot101_frame.draws;\n" + PREPARE.rstrip())
    anchor = "                        if (vertex) snapshot->vs_cb0 = vertex->constant;"
    source = replace_once(source, anchor, OBSERVE + anchor)
    anchor = "    }\n    // vertex buffers"
    source = replace_once(source, anchor, UNCHECKED + anchor)
    anchor = "                color->draw = boot101_frame.draws;"
    return replace_once(source, anchor, OUTPUT + anchor)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    for name, digest in PREIMAGES.items():
        payload = tree.get(name)
        if type(payload) is not bytes or sha256(payload).hexdigest() != digest:
            raise ValueError(f"run-onepad01 {name} preimage mismatch")
    transforms = {PASSES: passes, DRAWS: draws, PIPELINES: pipelines}
    return {name: transform(tree[name].decode()).encode() for name, transform in transforms.items()}
