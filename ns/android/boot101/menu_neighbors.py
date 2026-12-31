"""Compare replay state around a missing vertex stage without changing a draw."""

from hashlib import sha256


NAME = "gfx_vk_exec_draws.inc"
PREIMAGE = "2e6e27112581ae80be2f20f31308b70e0f5c51a38da994b6c333379929ee2471"

OBSERVER = b"""
typedef struct {
    uint64_t vs, fs;
    unsigned ticket, count, format[4], stride[3], front, cull, depth, stencil, tex0, tex3;
} boot101_menu_row;

static void boot101_menu_emit(const char *role, const boot101_menu_row *row) {
    VKLOG("boot101 menu-row ticket=%u role=%s vs=%016llx fs=%016llx indices=%u "
          "formats=%u,%u,%u,%u strides=%u,%u,%u nvn_front=%u cull=%u depth=%u stencil=%u t0=%u t3=%u",
          row->ticket, role, (unsigned long long)row->vs, (unsigned long long)row->fs, row->count,
          row->format[0], row->format[1], row->format[2], row->format[3],
          row->stride[0], row->stride[1], row->stride[2], row->front, row->cull, row->depth,
          row->stencil, row->tex0, row->tex3);
}

static void boot101_menu_neighbor(const p_draw_idx *indices, int prepared) {
    static _Thread_local boot101_menu_row prior;
    static _Thread_local unsigned sampled, pending;
    if (!boot101_menu_active()) return;
    unsigned ticket = boot101_menu.ticket;
    if (sampled && ticket >= sampled && ticket - sampled < 300 && (!prepared || pending != ticket)) return;
    boot101_menu_row row = {
        .vs = S.sh[0] ? S.sh[0]->key : 0, .fs = S.sh[1] ? S.sh[1]->key : 0,
        .ticket = ticket, .count = indices ? (unsigned)indices->count : 0,
        .front = S.poly.front, .cull = S.poly.cull, .depth = S.ds.dt, .stencil = S.ds.st,
        .tex0 = S.tex[1][0] & 0xfffffu, .tex3 = S.tex[1][3] & 0xfffffu
    };
    for (unsigned slot = 0; slot < 4; ++slot) {
        va_st attr;
        memcpy(&attr, &S.vattr[slot], sizeof attr);
        row.format[slot] = attr.fmt;
        if (slot < 3) row.stride[slot] = S.vstream[slot].stride;
    }
    if (prepared) {
        if (pending == ticket) boot101_menu_emit("next_prepared", &row);
        pending = 0;
        prior = row;
    } else {
        if (prior.ticket == ticket) boot101_menu_emit("prior_prepared", &prior);
        boot101_menu_emit("skip_vs", &row);
        pending = sampled = ticket;
    }
}

"""

ENTRY = b"static int prepare_draw(int prim, int indexed, const p_draw_idx *facing_idx) {"
SKIP = b"if (!S.sh[0]) { g_vkst.skip_prog++; boot101_value_skip();"
READY = b"    g_vkst.draws++; if (++g_pass_draws"
EDITS = (
    (ENTRY, OBSERVER + ENTRY),
    (SKIP, SKIP + b" boot101_menu_neighbor(facing_idx, 0);"),
    (READY, b"    boot101_menu_neighbor(facing_idx, 1);\n" + READY),
)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("menu neighbor preimage mismatch")
    for anchor, body in EDITS:
        if source.count(anchor) != 1:
            raise ValueError("menu neighbor anchor mismatch")
        source = source.replace(anchor, body, 1)
    return {NAME: source}
