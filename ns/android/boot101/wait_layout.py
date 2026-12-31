"""Restore the layout that the cached 1.0.1 basic selector omitted with its program."""

from hashlib import sha256


NAME = "hle_nvn.c"
PREIMAGE = "2f0e51071084ae38fab0b7e41bb7cf81592abba5d621fad8236b5de49200058b"
POSTIMAGE = "6827514aa5572938f66325d03c4e1287d2dfb5328b78224fb2f7d0478a4e456a"

STATE = b"""    unsigned step;
    unsigned buffers;
    unsigned verified;
    unsigned explicit_layout;
    size_t vertices;
} boot101_map;"""

RESET = b"""        step = 0;
        boot101_map.buffers = 0;
        boot101_map.verified = 0;
        boot101_map.explicit_layout = 0;
        boot101_map.vertices = 0;
        boot101_map.command = NULL;"""

TRACK = b"""    if (boot101_map.step && c == boot101_map.command) {
        if (op == OP_BIND_VATTR || op == OP_BIND_VSTREAM) boot101_map.explicit_layout = 1;
        if (op == OP_BIND_VBUF && boot101_map.buffers < 5) ++boot101_map.buffers;
    }
"""

SINGLE = b"NVN(nvnCommandBufferBindVertexBuffer, void, NVNcommandBuffer *c, int i, NVNbufferAddress a, size_t n) {"
OLD_SINGLE = SINGLE + b" NVNbufferRange r = {a, n}; h_nvnCommandBufferBindVertexBuffers(c, i, 1, &r); }"
BUFFER = b"""#ifdef __ANDROID__
static const vs_st boot101_wait_streams[] = {{12, 0}, {16, 0}, {8, 0}, {12, 0}};

static void boot101_wait_buffer(const NVNcommandBuffer *command, int slot, NVNbufferAddress address,
                                size_t bytes, uintptr_t caller) {
    static const unsigned sites[] = {0x605a4, 0x605ec, 0x60634, 0x6067c};
    unsigned index = boot101_map.verified;
    if (boot101_map.step != 6 || command != boot101_map.command || index >= 4 ||
        boot101_map.buffers != index + 1 || slot != (int)index ||
        caller - boot101_map.base != sites[index] || !address || (address & 3) ||
        bytes > UINT64_MAX - address) return;
    size_t stride = boot101_wait_streams[index].stride;
    size_t vertices = bytes / stride;
    if (bytes % stride || vertices < 4 || vertices > INT32_MAX ||
        (index && vertices != boot101_map.vertices)) return;
    boot101_map.vertices = vertices;
    ++boot101_map.verified;
}

static void boot101_wait_layout(NVNcommandBuffer *command) {
    static const va_st attributes[] = {
        {NVN_FORMAT_RGB32F, 0, 0}, {NVN_FORMAT_RGB32F, 0, 3},
        {NVN_FORMAT_RG32F, 0, 2}, {NVN_FORMAT_RGBA32F, 0, 1}
    };
    _Static_assert(sizeof attributes == 16 && sizeof boot101_wait_streams == 32, "basic input ABI");
    static const char *const results[] = {"restored", "explicit", "buffers", "ranges"};
    static _Thread_local unsigned seen[4];
    unsigned reason = boot101_map.explicit_layout ? 1 : boot101_map.buffers != 4 ? 2 :
                      boot101_map.verified != 4 ? 3 : 0;
    if (!reason) {
        p_bind_vattr *attrs = RECN(command, OP_BIND_VATTR, p_bind_vattr, st, 4);
        attrs->first = 0;
        attrs->n = 4;
        memcpy(attrs->st, attributes, sizeof attributes);
        p_bind_vstream *streams = RECN(command, OP_BIND_VSTREAM, p_bind_vstream, st, 4);
        streams->first = 0;
        streams->n = 4;
        memcpy(streams->st, boot101_wait_streams, sizeof boot101_wait_streams);
    }
    unsigned total = ++seen[reason];
    if (total <= 3 || (total <= 21600 && total % 600 == 0))
        LOG("[nvn] boot101 wait-layout result=%s total=%u frame=%llu buffers=%u verified=%u",
            results[reason], total, (unsigned long long)dm_nvn_frame_count(),
            boot101_map.buffers, boot101_map.verified);
}
#endif
"""
NEW_SINGLE = BUFFER + SINGLE + b"""
    NVNbufferRange range = {a, n};
    h_nvnCommandBufferBindVertexBuffers(c, i, 1, &range);
#ifdef __ANDROID__
    if (boot101_map.step == 6) boot101_wait_buffer(c, i, a, n, (uintptr_t)__builtin_return_address(0));
#endif
}"""
RECORD = b"    if (op == OP_DRAW || op == OP_DRAW_IDX || op == OP_DRAW_TF || op == OP_DISPATCH) {"
RESTORED = b"            *REC(command, OP_BIND_PROGRAM, p_bind_program) = (p_bind_program){basic, stages};"
EDITS = (
    (b"    unsigned step;\n} boot101_map;", STATE),
    (b"        step = 0;\n        boot101_map.command = NULL;", RESET),
    (RECORD, TRACK + RECORD),
    (OLD_SINGLE, NEW_SINGLE),
    (RESTORED, RESTORED + b"\n            boot101_wait_layout(command);"),
)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("Map NVN recorder preimage mismatch")
    for before, after in EDITS:
        if source.count(before) != 1:
            raise ValueError("ambiguous basic layout anchor")
        source = source.replace(before, after)
    if sha256(source).hexdigest() != POSTIMAGE:
        raise ValueError("basic layout postimage mismatch")
    return {NAME: source}
