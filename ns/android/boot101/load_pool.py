"""Read-only pool identity for the first LOAD thumbnail sample on run-map01."""

from hashlib import sha256


NAME = "gfx_vk_core.c"
PREIMAGE = "f8e59e9ea645b2ff7c94fb6766d6e53588e44fb1e3cdfcb01330c149beaaec17"
POSTIMAGE = "4013a272861caf515b01e41a26014b492599d5ec19a915c939dba52cc54c4473"
ANCHOR = b"vkpool_t *vk_pool_of(uint64_t addr, uint64_t len) { return pool_find(addr, len, 1); }"
LOOKUP = b"""const vkpool_t *boot101_load_pool(uint64_t address, uint64_t length) {
    static _Thread_local vkpool_t snapshot;
    if (!address || !length || length > UINT64_MAX - address) return NULL;
    uint64_t limit = address + length;
    if (pthread_rwlock_rdlock(&g_pool_mu)) return NULL;
    const vkpool_t *match = NULL;
    for (int index = 0; index < g_npool; ++index) {
        const vkpool_t *entry = &g_pool[index];
        if (entry->hi <= address || entry->lo >= limit) continue;
        if (match || entry->lo > address || entry->hi < limit ||
            __atomic_load_n(&entry->lazy, __ATOMIC_ACQUIRE) || !entry->buf || !entry->serial ||
            entry->base > entry->lo || entry->end < entry->hi ||
            entry->boff > UINT64_MAX - (limit - entry->lo)) {
            match = NULL;
            break;
        }
        match = entry;
    }
    if (match) {
        snapshot = (vkpool_t){
            .lo = match->lo, .hi = match->hi, .base = match->base, .end = match->end,
            .buf = match->buf, .mem = match->mem, .ahb = match->ahb, .boff = match->boff,
            .serial = match->serial, .flags = match->flags, .zero_copy = match->zero_copy,
            .noncoherent = match->noncoherent, .shadow = match->shadow,
            .baseline = match->baseline, .left = match->left, .slab = match->slab, .slot = match->slot,
            .has_inner = __atomic_load_n(&match->has_inner, __ATOMIC_ACQUIRE)
        };
    }
    pthread_rwlock_unlock(&g_pool_mu);
    return match ? &snapshot : NULL;
}
"""


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("run-map01 core preimage mismatch")
    if source.count(ANCHOR) != 1:
        raise ValueError("ambiguous pool lookup anchor")
    result = source.replace(ANCHOR, LOOKUP + ANCHOR)
    if sha256(result).hexdigest() != POSTIMAGE:
        raise ValueError("read-only LOAD pool postimage mismatch")
    return {NAME: result}
