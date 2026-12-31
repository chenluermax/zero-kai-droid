"""Restore a redundant UI selection suppressed after the 1.0.1 command-list reset."""

from hashlib import sha256


NAME = "hle_nvn.c"
PREIMAGE = "8dab877ade8316e878e4afea37617fdfb34e1e10ca1a873e177799bf076015a0"
POSTIMAGE = "2f0e51071084ae38fab0b7e41bb7cf81592abba5d621fad8236b5de49200058b"

RESET = b"""
#ifdef __ANDROID__
static _Thread_local struct {
    const NVNcommandBuffer *command;
    uintptr_t base;
    unsigned step;
} boot101_map;

static void boot101_map_bind(const NVNcommandBuffer *command, const prog_t *program,
                             int stages, uintptr_t caller) {
    static const int masks[] = {0, 1, 8, 9, 16, 17};
    static const unsigned sites[] = {0x529e0, 0x529f4, 0x52a08, 0x52a1c, 0x52a30, 0x52a44};
    unsigned step = boot101_map.step;
    if (!program && !stages && command && CB(command)->recording) {
        step = 0;
        boot101_map.command = NULL;
        for (int index = 0; index < g_nmod; ++index) {
            const module_t *module = &g_mod[index];
            if (!module->base || caller - (uintptr_t)module->base != sites[0] ||
                strcmp(module->name, "main") ||
                strcmp(module->build_id, "ecdeeba2661303b11b0d3e246c86c994")) continue;
            boot101_map.command = command;
            boot101_map.base = (uintptr_t)module->base;
            break;
        }
    }
    if (program || !command || command != boot101_map.command || step >= 6 ||
        stages != masks[step] || caller - boot101_map.base != sites[step]) {
        boot101_map.command = NULL;
        boot101_map.step = 0;
        return;
    }
    boot101_map.step = step + 1;
}

static const prog_t *boot101_basic_snapshot(void) {
    static const uint8_t vertex[8] = {0xe4,0x04,0xf2,0xc9,0x6f,0x5a,0x4d,0xb6};
    static const uint8_t fragment[8] = {0x44,0x76,0x0c,0x2d,0x97,0xb3,0xb7,0x72};
    const prog_t *result = NULL;
    pthread_mutex_lock(&g_pk_mu);
    for (unsigned index = 0; index < boot101_used; ++index) {
        const boot101_generation *entry = &boot101_pool[index];
        if (entry->view.nstage != 2 || entry->view.magic != index || !entry->view.serial) continue;
        if ((!memcmp(entry->keys[0], vertex, 8) && !memcmp(entry->keys[1], fragment, 8)) ||
            (!memcmp(entry->keys[1], vertex, 8) && !memcmp(entry->keys[0], fragment, 8))) {
            result = &entry->view;
            break;
        }
    }
    pthread_mutex_unlock(&g_pk_mu);
    return result;
}
#endif
"""

RESTORE = b"""
#ifdef __ANDROID__
static void boot101_map_draw(NVNcommandBuffer *command, NVNdrawPrimitive prim, NVNindexType type,
                             int count, NVNbufferAddress buffer, int base_vertex, uintptr_t caller) {
    if (boot101_map.step != 6 || command != boot101_map.command) return;
    boot101_map.step = 0;
    boot101_map.command = NULL;
    static _Thread_local unsigned seen[4];
    static const char *const reasons[] = {"restored", "other_draw", "geometry", "no_snapshot"};
    unsigned reason = 0;
    if (caller - boot101_map.base != 0x606d0) reason = 1;
    else if (prim != NVN_DRAW_PRIMITIVE_TRIANGLES || type != NVN_INDEX_TYPE_UNSIGNED_INT ||
             count <= 0 || count % 6 || !buffer || (buffer & 3) || base_vertex ||
             buffer > UINT64_MAX - (uint64_t)count * 4) reason = 2;
    else {
        const prog_t *basic = boot101_basic_snapshot();
        if (basic) {
            int stages = NVN_SHADER_STAGE_VERTEX_BIT | NVN_SHADER_STAGE_FRAGMENT_BIT;
            *REC(command, OP_BIND_PROGRAM, p_bind_program) = (p_bind_program){basic, stages};
        } else reason = 3;
    }
    unsigned total = ++seen[reason];
    if (total <= 2 || (total <= 21600 && total % 600 == 0))
        LOG("[nvn] boot101 map-program result=%s total=%u frame=%llu prim=%d type=%d count=%d",
            reasons[reason], total, (unsigned long long)dm_nvn_frame_count(), (int)prim, (int)type, count);
}
#endif
"""

BEGIN = b"NVN(nvnCommandBufferBeginRecording, void, NVNcommandBuffer *c) {\n"
END = b"NVN(nvnCommandBufferEndRecording, NVNcommandHandle, NVNcommandBuffer *c) {\n"
COPY = b"NVN(nvnCommandBufferCopyCommands, void, NVNcommandBuffer *c, int n, const NVNcommandHandle *h) {\n"
RECORD = b"static void *rec(NVNcommandBuffer *c, uint32_t op, size_t payload) {\n"
BIND = b"    binding = boot101_record(binding);\n"
DRAW = b"NVN(nvnCommandBufferDrawElementsBaseVertex, void, NVNcommandBuffer *c, NVNdrawPrimitive pr, NVNindexType it, int n, NVNbufferAddress ib, int bv) {"
STOP = b"#ifdef __ANDROID__\n    boot101_map.command = NULL;\n    boot101_map.step = 0;\n#endif\n"
EDITS = (
    (BEGIN, RESET + BEGIN + STOP),
    (END, END + STOP),
    (COPY, COPY + STOP),
    (RECORD, RECORD + b"""#ifdef __ANDROID__
    if (op == OP_DRAW || op == OP_DRAW_IDX || op == OP_DRAW_TF || op == OP_DISPATCH) {
        boot101_map.command = NULL;
        boot101_map.step = 0;
    }
#endif
"""),
    (BIND, BIND + b"    boot101_map_bind(c, binding, stages, (uintptr_t)__builtin_return_address(0));\n"),
    (DRAW, RESTORE + DRAW + b"""
#ifdef __ANDROID__
    boot101_map_draw(c, pr, it, n, ib, bv, (uintptr_t)__builtin_return_address(0));
#endif
   """),
)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("Menu NVN recorder preimage mismatch")
    for anchor, replacement in EDITS:
        if source.count(anchor) != 1:
            raise ValueError("ambiguous map recorder anchor")
        source = source.replace(anchor, replacement, 1)
    if sha256(source).hexdigest() != POSTIMAGE:
        raise ValueError("map recorder postimage mismatch")
    return {NAME: source}
