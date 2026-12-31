"""Bind-time snapshots of ready program generations in the pinned NVN recorder."""

from hashlib import sha256


PREIMAGE = "1d70fb307a51b7cf1458c5af05633e4db1b39c84fa9d8a2e87cea59d6e95436a"

POOL = """#ifdef __ANDROID__
typedef struct {
    prog_t view;
    uint8_t keys[6][8];
    uint32_t next;
} boot101_generation;

static boot101_generation boot101_pool[PK_CAP0];
static uint32_t boot101_heads[PK_NB], boot101_used;

static const prog_t *boot101_ready(const prog_t *live) {
    if (live->magic != MAGIC('P','R','O','G')) return live;
    unsigned count = live->nstage;
    if (!count || count > 6) return live;
    uint64_t serial = live->serial;
    if (!serial) return live;
    const pk_rec *record = pk_find(serial);
    if (!record || record->ok != (1u << count) - 1) return live;
    for (unsigned index = 0; index < 6; ++index)
        if (record->ctl[index]) return live;
    uint32_t bucket = serial & (PK_NB - 1);
    for (uint32_t link = boot101_heads[bucket]; link; link = boot101_pool[link - 1].next) {
        const boot101_generation *prior = &boot101_pool[link - 1];
        if (prior->view.serial != serial) continue;
        if (prior->view.nstage != count) return live;
        for (unsigned index = 0; index < count; ++index)
            if (memcmp(prior->keys[index], record->key[index], 8)) return live;
        return &prior->view;
    }
    if (boot101_used >= PK_CAP0) return live;
    for (unsigned index = 0; index < count; ++index) {
        unsigned value = 0;
        for (unsigned byte = 0; byte < 8; ++byte) value |= record->key[index][byte];
        if (!value) return live;
    }
    boot101_generation *entry = &boot101_pool[boot101_used];
    entry->view.magic = boot101_used;
    entry->view.serial = serial;
    entry->view.nstage = count;
    memcpy(entry->keys, record->key, sizeof entry->keys);
    entry->next = boot101_heads[bucket];
    boot101_heads[bucket] = ++boot101_used;
    return &entry->view;
}

static const prog_t *boot101_record(const prog_t *live) {
    if (!live || getenv("DM_NVN_SHDUMP")) return live;
    pthread_mutex_lock(&g_pk_mu);
    const prog_t *result = boot101_ready(live);
    pthread_mutex_unlock(&g_pk_mu);
    return result;
}
#endif

"""

READ = """#ifdef __ANDROID__
    unsigned slot = p->magic;
    if (slot < PK_CAP0 && p == &boot101_pool[slot].view) {
        memcpy(key, boot101_pool[slot].keys[st], 8);
        return 1;
    }
#endif
"""

BIND = """    const prog_t *binding = (const prog_t *)p;
#ifdef __ANDROID__
    binding = boot101_record(binding);
#endif
    *REC(c, OP_BIND_PROGRAM, p_bind_program) = (p_bind_program){binding, stages};"""


def change(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise ValueError("non-unique program binding anchor")
    return source.replace(anchor, replacement)


def apply(payload: bytes) -> bytes:
    if type(payload) is not bytes or sha256(payload).hexdigest() != PREIMAGE:
        raise ValueError("run-input01 hle_nvn.c preimage mismatch")
    source = payload.decode()
    anchor = "int prog_key(const prog_t *p, unsigned st, uint8_t key[8]) {\n"
    source = change(source, anchor, POOL + anchor)
    anchor = "    if (st >= p->nstage) return 0;\n"
    source = change(source, anchor, anchor + READ)
    anchor = "    *REC(c, OP_BIND_PROGRAM, p_bind_program) = (p_bind_program){(const prog_t *)p, stages};"
    return change(source, anchor, BIND).encode()
