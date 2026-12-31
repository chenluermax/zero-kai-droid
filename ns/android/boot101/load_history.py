"""Byte history for the guarded first LOAD sample on run-wait02."""

from hashlib import sha256


NAME = "gfx_vk_tex.c"
PREIMAGE = "83da8c2bd08c361aecd36ffd1ec262c7101f4f327c37a19fe7146f9267f82797"
POSTIMAGE = "4d496c31711d9cf941b2e123f74c8827efa29a38bba9e7ab63e3e00a07eda849"

HISTORY = b"""enum { BOOT101_HISTORY_CAP = 32768 };
typedef struct { uintptr_t begin, end; } boot101_interval;
static boot101_interval boot101_intervals[BOOT101_HISTORY_CAP];
static unsigned boot101_history_count;

static unsigned boot101_remember(uintptr_t start, uint64_t bytes, int inspect) {
    unsigned index = boot101_history_count;
    if (index >= BOOT101_HISTORY_CAP || !start || !bytes || bytes > UINTPTR_MAX - start) {
        boot101_history_count = BOOT101_HISTORY_CAP + 1;
        return 0;
    }
    uintptr_t end = start + bytes;
    boot101_intervals[index] = (boot101_interval){start, end};
    boot101_history_count = index + 1;
    if (!inspect) return 0;
    for (unsigned prior = 0; prior < index; ++prior) {
        const boot101_interval *range = &boot101_intervals[prior];
        if (range->begin < end && start < range->end) return 0;
    }
    return index + 1;
}

static int boot101_history_current(unsigned claim) {
    if (!claim || claim > BOOT101_HISTORY_CAP || pthread_mutex_lock(&g_img_mu)) return 0;
    int current = claim == boot101_history_count;
    pthread_mutex_unlock(&g_img_mu);
    return current;
}

static int boot101_load_identity(const tex_t *texture) {
    const unsigned identity = NVN_TEXTURE_SWIZZLE_R | (NVN_TEXTURE_SWIZZLE_G << 3) |
                              (NVN_TEXTURE_SWIZZLE_B << 6) | (NVN_TEXTURE_SWIZZLE_A << 9);
    return !texture->set_swz || texture->swz == identity;
}

static int boot101_history_candidate(const tex_t *texture) {
    return texture->serial && boot101_sampling == texture->serial && texture->pool &&
           texture->d.format == NVN_FORMAT_RGBA16F && texture->d.width == 228 &&
           texture->d.height == 128 && texture->d.flags == NVN_TEXTURE_FLAGS_IMAGE &&
           texture->L.size == LS_BYTES;
}

"""

CLAIM = b"        if (keyed) unused = boot101_claim((uintptr_t)t->mem, t->L.size);"
RECORD = b"""
        if (keyed || t->mem)
            load_claim = boot101_remember((uintptr_t)t->mem, t->L.size, boot101_history_candidate(t));"""
SNAPSHOT = b"        s->existing = boot101_load_existing; s->fresh = unused;"
FRESH = b"""        s->existing = boot101_load_existing;
        s->claim = load_claim;
        s->fresh = boot101_history_candidate(t) ? first && !s->existing && load_claim != 0 : unused;"""
CHECK = b'    if (!s->fresh) return "occupied";'
SWIZZLE = b'im->vtype != VK_IMAGE_VIEW_TYPE_2D || t->stencil || t->set_swz) return "description";'
EDITS = (
    (b"    uint32_t pools;\n    VkBuffer buffer;", b"    uint32_t pools, claim;\n    VkBuffer buffer;"),
    (b"static uint64_t boot101_seen[1024];", HISTORY + b"static uint64_t boot101_seen[1024];"),
    (b"    int boot101_load_existing = im != NULL;", b"    unsigned load_claim = 0;\n    int boot101_load_existing = im != NULL;"),
    (CLAIM, CLAIM + RECORD),
    (SNAPSHOT, FRESH),
    (CHECK, CHECK + b'\n    if (!boot101_history_current(s->claim)) return "history";'),
    (SWIZZLE, SWIZZLE.replace(b"t->set_swz", b"!boot101_load_identity(t)")),
)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    payload = tree.get(NAME) if isinstance(tree, dict) else None
    if type(payload) is not bytes or sha256(payload).hexdigest() != PREIMAGE:
        raise ValueError("run-wait02 gfx_vk_tex.c preimage mismatch")
    for before, after in EDITS:
        if payload.count(before) != 1:
            raise ValueError("LOAD history anchor mismatch")
        payload = payload.replace(before, after, 1)
    if sha256(payload).hexdigest() != POSTIMAGE:
        raise ValueError("LOAD history postimage mismatch")
    return {NAME: payload}
