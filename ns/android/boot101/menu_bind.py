"""Derive bounded replay diagnostics for the locked run-displayfix01 Android tree."""

from hashlib import sha256


PASSES = "gfx_vk_exec_passes.inc"
PIPELINES = "gfx_vk_exec_pipelines.inc"
PREIMAGES = {
    PASSES: "27044115cf87fe821a58a1d30b707ceb383fa04fea0e7a4418d18c2c133eb1af",
    PIPELINES: "0e432c8bdc75d5229d34e0bead8a29b0edecf4c291d85ad5d26332a7f05221a8",
}
POSTIMAGES = {
    PASSES: "d9fa278d33976f08d0144c7b3975e46ec9d66cc87fdc957d2896435e110c2f81",
    PIPELINES: "90f0da0b68f2471ad4173736e486d690c3f949681e70d82bde03864b5a332db8",
}

MENU = r"""
// Each interval is open at the preceding 600-ticket boundary, closed at the next.
enum { MENU_START = 1200, MENU_END = 21600, MENU_SPAN = 600, MENU_EXAMPLES = 3 };
enum boot101_menu_reason {
    MENU_NO_BIND, MENU_NULL, MENU_MASK, MENU_UNMAPPED, MENU_NO_RECORD, MENU_ZERO,
    MENU_VS_NULL, MENU_NO_VS, MENU_LOST, MENU_REASONS
};
static const char *const boot101_menu_names[MENU_REASONS] = {
    "no_bind", "explicit_null", "masked", "unmapped", "no_record", "zero_key",
    "vs_null", "no_vs", "lost"
};
static _Thread_local struct {
    unsigned long long base, skips, binds, counts[MENU_REASONS], cleared;
    unsigned long long last, expected, clear_bind;
    unsigned ticket, last_ticket, clear_ticket, lost, bad;
    unsigned clear_program, clear_mask, clear_slots, clear_missed, clear_vs;
    unsigned long long frame_binds;
    const prog_t *bound;   // equality check only, never dereferenced or logged
} boot101_menu;
// Only the serial replay touches the process-wide output budget. No bind data is shared.
static struct {
    unsigned boundary, samples[MENU_REASONS];
} boot101_menu_budget;

static int boot101_menu_active(void) {
    return boot101_menu.ticket > MENU_START && boot101_menu.ticket <= MENU_END && !boot101_menu.bad &&
           boot101_menu.ticket == boot101_frame.previous + 1 && boot101_frame.frame == g_tex_frame;
}

static void boot101_menu_present(uint64_t number) {
    if (number < MENU_START || number > MENU_END || number <= boot101_menu_budget.boundary) return;
    typeof(boot101_menu) *m = &boot101_menu;
    if (number != MENU_START && (number != m->ticket || !boot101_menu_active() ||
        g_vkst.skip_prog < m->base || g_vkst.skip_prog - m->base != m->skips)) m->bad = 1;
    if (number % MENU_SPAN == 0) {
        unsigned end = (unsigned)number, start = end - MENU_SPAN + 1;
        boot101_menu_budget.boundary = end;
        if (number > MENU_START) {
            if (m->bad) {
                VKLOG("boot101 menu-bind window=%u start=%u end=%u route=unknown observed=%llu",
                      end / MENU_SPAN, start, end, m->skips);
            } else {
                VKLOG("boot101 menu-bind window=%u start=%u end=%u route=observed binds=%llu skips=%llu cleared=%llu "
                      "no_bind=%llu explicit_null=%llu masked=%llu unmapped=%llu no_record=%llu zero_key=%llu "
                      "vs_null=%llu no_vs=%llu lost=%llu",
                      end / MENU_SPAN, start, end, m->binds, m->skips, m->cleared, m->counts[MENU_NO_BIND],
                      m->counts[MENU_NULL], m->counts[MENU_MASK], m->counts[MENU_UNMAPPED], m->counts[MENU_NO_RECORD],
                      m->counts[MENU_ZERO], m->counts[MENU_VS_NULL], m->counts[MENU_NO_VS], m->counts[MENU_LOST]);
            }
        }
        *m = (typeof(*m)){0};
        if (number == MENU_END) return;
        m->base = g_vkst.skip_prog;
        // Observe occupancy at the boundary without carrying a key or bind from an older window.
        m->expected = S.sh[0] != NULL;
    }
    m->ticket = (unsigned)number + 1;
    m->frame_binds = 0;
    m->bound = NULL;
}

static void boot101_menu_bound(int missed, int got_vs) {
    typeof(boot101_menu) *m = &boot101_menu;
    ++m->binds;
    ++m->frame_binds;
    m->bound = S.prog;
    // A masked bind cannot explain the disappearance. A fresh VS write supersedes it.
    m->lost = !(boot101_bind.mask & 1) && !boot101_bind.before && !boot101_bind.after &&
              (m->lost || m->expected);
    m->expected = boot101_bind.after;
    if (boot101_bind.after || boot101_bind.before) {
        m->last = boot101_bind.after ? boot101_bind.after : boot101_bind.before;
        m->last_ticket = m->ticket;
        m->clear_ticket = boot101_bind.after ? 0 : m->ticket;
        m->clear_bind = boot101_bind.after ? 0 : m->binds;
        m->clear_program = m->clear_ticket ? boot101_bind.program : 0;
        m->clear_mask = m->clear_ticket ? boot101_bind.mask : 0;
        m->clear_slots = m->clear_ticket ? boot101_bind.count : 0;
        m->clear_missed = m->clear_ticket && missed;
        m->clear_vs = m->clear_ticket && got_vs;
    }
}

static void boot101_menu_skip(void) {
    typeof(boot101_menu) *m = &boot101_menu;
    const typeof(boot101_bind) empty = {0};
    const typeof(boot101_bind) *b = m->frame_binds ? &boot101_bind : &empty;
    ++m->skips;
    if (g_vkst.skip_prog <= m->base || g_vkst.skip_prog - m->base != m->skips ||
        (m->frame_binds && (!b->observed || b->frame != g_tex_frame || b->count > 6))) {
        m->bad = 1;
        return;
    }
    unsigned stages = 0, zero = 0, missing = 0;
    unsigned long long unknown_key = 0, vs_key = 0;
    for (unsigned i = 0; i < b->count; ++i) {
        int stage = b->stages[i];
        if (!b->keys[i]) ++zero;
        else if (stage < 0 || stage >= 6) {
            if (!missing) unknown_key = b->keys[i];
            ++missing;
        } else {
            stages |= 1u << stage;
            if (!stage) vs_key = b->keys[i];
        }
    }
    enum boot101_menu_reason reason;
    if (m->lost || m->expected || (m->frame_binds && m->bound != S.prog)) reason = MENU_LOST;
    else if (!m->frame_binds) reason = MENU_NO_BIND;
    else if (!(b->mask & 1)) reason = MENU_MASK;
    else if (!b->program) reason = MENU_NULL;
    else if (!b->count) reason = MENU_NO_RECORD;
    else if (vs_key) reason = MENU_VS_NULL;
    else if (missing) reason = MENU_UNMAPPED;
    else if (zero) reason = MENU_ZERO;
    else reason = MENU_NO_VS;

    // A later masked bind can leave an earlier clear in effect. Keep both observations.
    if (m->clear_ticket) ++m->cleared;
    ++m->counts[reason];
    // Keep a sample available for 3601..4200 even if a reason repeats on the title screen.
    unsigned limit = m->ticket <= 3600 ? 1 : m->ticket <= 4200 ? 2 : MENU_EXAMPLES;
    if (m->counts[reason] > 1 || boot101_menu_budget.samples[reason] >= limit) return;
    ++boot101_menu_budget.samples[reason];
    VKLOG("boot101 menu-bind window=%u ticket=%u skip=%llu reason=%s bind=%llu frame_binds=%llu "
          "program=%u live=%u requested=%#x mask=%#x slots=%u stages=%#x zero=%u unmapped=%u "
          "unmapped_key=%016llx vs_key=%016llx before=%016llx after=%016llx last=%016llx "
          "last_ticket=%u cleared=%u clear_ticket=%u clear_bind=%llu "
          "clear_program=%u clear_mask=%#x clear_slots=%u clear_missed=%u clear_vs=%u",
          (m->ticket - 1) / MENU_SPAN + 1,
          m->ticket, m->skips, boot101_menu_names[reason], m->frame_binds ? m->binds : 0ull,
          m->frame_binds, b->program, (unsigned)(S.prog != NULL), b->requested, b->mask, b->count,
          stages, zero, missing, unknown_key, vs_key, b->before, b->after, m->last, m->last_ticket,
          (unsigned)(m->clear_ticket != 0), m->clear_ticket, m->clear_bind,
          m->clear_program, m->clear_mask, m->clear_slots, m->clear_missed, m->clear_vs);
}

"""

PRESENT = b"void boot101_present(uint64_t number, const vkimg_t *source) {\n"
SKIP = b"static void boot101_value_skip(void) {\n"
TRACK = b"    int track_binding = !g_vkst.skip_prog || boot101_skip_window();\n"
BOUND = b"        boot101_bind.observed = 1;\n"
EDITS = {
    PASSES: (
        (PRESENT, b"static void boot101_menu_present(uint64_t number);\n" + PRESENT
         + b"    boot101_menu_present(number);\n"),
    ),
    PIPELINES: (
        (SKIP, MENU.encode() + SKIP + b"    if (boot101_menu_active()) boot101_menu_skip();\n"),
        (TRACK, b"    int menu_binding = boot101_menu_active();\n"
         + b"    int track_binding = !g_vkst.skip_prog || boot101_skip_window() || menu_binding;\n"),
        (BOUND, BOUND + b"        if (menu_binding) boot101_menu_bound(missed, got_vs);\n"),
    ),
}


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    """Return only the two checked replacements, leaving the source tree untouched."""
    result = {}
    for name, digest in PREIMAGES.items():
        source = tree.get(name) if type(tree) is dict else None
        if type(source) is not bytes or sha256(source).hexdigest() != digest:
            raise ValueError(f"run-displayfix01 {name} preimage mismatch")
        for anchor, replacement in EDITS[name]:
            if source.count(anchor) != 1:
                raise ValueError(f"{name} menu bind anchor not unique")
            source = source.replace(anchor, replacement, 1)
        if sha256(source).hexdigest() != POSTIMAGES[name]:
            raise ValueError(f"{name} menu bind postimage mismatch")
        result[name] = source
    return result
