"""Derive the physical pad defaults and pause-menu controls from run-voice01."""

from hashlib import sha256


FRONT = "front_android.c"
PRESENT = "gfx_vk_present.c"
PREIMAGE = {
    FRONT: "18031e7cde68b82803438a5d9dc8a0f34993df2635102db87f977fc60ac284b4",
    PRESENT: "85913de7c907f692e31ea1dc24b4d9d6f19a6bc9116d97037f3a5d9c083083f0",
}
POSTIMAGE = {
    FRONT: "685e914887e94b4f6bb9a3f6c051e75a17614ae9e9b175d48382db4ece0f2b38",
    PRESENT: "915003b9bdb082a97691d6389915b5d290fc70831a1ef533a74d66cc53979e7b",
}

# Bits 14 and 15 are free in the ordinary menu state (overlay_layout.h).
# Zero keeps the original full-row touch feedback. Only pad focus uses halves.
FOCUS = """static _Atomic int g_menu_half;   // 0 touch, 1 Resume (right), 2 Exit (left)
static int g_menu_wait_up;   // input thread only, scoped to this menu opening
static void menu_reset_exit(void) {
    atomic_store(&g_menu_exit_armed, 0);
    atomic_store(&g_menu_half, 1);
}
"""

FOOTER = """    if (bit == DM_BTN_A && g_menu_wait_up) return;
    if (g_menu_ptr >= 0 && (bit == DM_BTN_A || bit == DM_BTN_LEFT || bit == DM_BTN_RIGHT)) return;
    if (item == OVM_RESUME && bit == DM_BTN_A && atomic_load(&g_menu_half) == 2) {
        menu_do(OVM_EXIT);
        return;
    }
    if (item == OVM_RESUME && (bit == DM_BTN_LEFT || bit == DM_BTN_RIGHT)) {
        int half = bit == DM_BTN_LEFT ? 2 : 1;
        if (atomic_exchange(&g_menu_half, half) != half) {
            atomic_store(&g_menu_exit_armed, 0);
            dm_haptics_android_tap();
            dm_overlay_redraw();
        }
        return;
    }
    if (bit == DM_BTN_UP || bit == DM_BTN_DOWN || bit == DM_BTN_L || bit == DM_BTN_R ||
        bit == DM_BTN_ZL || bit == DM_BTN_ZR) menu_reset_exit();
    else if (atomic_exchange(&g_menu_exit_armed, 0)) dm_overlay_redraw();
"""

PAD_EVENT = """// Require the arming key's release even on devices reporting duplicate zero-repeat downs.
static void menu_pad_event(int id, int key, int action, int repeat, uint64_t bit) {
    static int device, code;   // input thread only
    if (action == AKEY_EVENT_ACTION_UP && id == device && key == code) g_menu_wait_up = 0;
    if (action != AKEY_EVENT_ACTION_DOWN || repeat) return;
    menu_key(bit);
    if (bit == DM_BTN_A && !g_menu_wait_up && atomic_load(&g_menu_half) == 2 && dm_menu_exit_armed()) {
        g_menu_wait_up = 1; device = id; code = key;
    }
}
"""

HIGHLIGHT = """        int half = it == OVM_RESUME && row == sel ? (st >> 14 & 3) : 0;
        if (row == sel) {
            float mid = r[0] + rw / 2;
            cv_rrect(target, half == 1 ? mid : r[0], r[1] + rh * 0.08f,
                     half == 2 ? mid : r[0] + rw, r[1] + rh * 0.92f, rh * 0.14f,
                     half ? (half == 2 && (st >> 27 & 1) ? C_HOT : C_ACCENT) : C_HI);
        }"""

DRIVER = '        setenv("DM_VK_DRIVER", "libvulkan.ad07xx.so", 1) ||'
ROW = "    int hi = atomic_load(&g_menu_hi), tab = atomic_load(&g_menu_tab), item = hi >= 0 ? ov_menu_item(tab, hi) : -1;"
EDITS = {
    FRONT: (
        (DRIVER, DRIVER + '\n        setenv("DM_PAD_LABEL", "1", 0) ||'),
        ("static void on_pause(ANativeActivity *a) { (void)a; go_background();",
         "static void menu_reset_exit(void);\n"
         "static void on_pause(ANativeActivity *a) { (void)a; menu_reset_exit(); go_background();"),
        ("if (focused) { immersive(a); unbuffered(a); }",
         "if (focused) { immersive(a); unbuffered(a); } else { menu_reset_exit(); if (atomic_load(&g_menu)) dm_overlay_redraw(); }"),
        ("int dm_menu_exit_armed(void) {", FOCUS + "int dm_menu_exit_armed(void) {"),
        ("if (tab == OVM_TAB_LAN && !dm_lan_on()) atomic_store(&g_menu_tab, tab = 0);",
         "if (tab == OVM_TAB_LAN && !dm_lan_on()) { menu_reset_exit(); atomic_store(&g_menu_tab, tab = 0); }"),
        ("           low | pad_labels() << 28",
         "           (hi == OVM_ROWS ? atomic_load(&g_menu_half) << 14 : 0) | low | pad_labels() << 28"),
        ("    atomic_store(&g_menu_hi, hi); atomic_store(&g_menu_scroll, 0);",
         "    menu_reset_exit(); g_menu_wait_up = 0;\n    atomic_store(&g_menu_hi, hi); atomic_store(&g_menu_scroll, 0);"),
        ("        if (g_menu_ptr >= 0) return;\n        {   // an armed Exit game",
         "        if (g_menu_ptr >= 0) return;\n"
         "        if (atomic_exchange(&g_menu_half, 0) == 2) { atomic_store(&g_menu_exit_armed, 0); dm_overlay_redraw(); }\n"
         "        {   // an armed Exit game"),
        ("    atomic_store(&g_menu_exit_armed, 0);   // any key takes an armed Exit game back to plain (up/down/L/R never reach menu_do)",
         "    // Handle the footer before disarming so a second Exit press reaches menu_do."),
        (ROW, ROW + "\n" + FOOTER.rstrip()),
        ("static int handle_event(AInputEvent *e) {", PAD_EVENT + "static int handle_event(AInputEvent *e) {"),
        ("if (down && AKeyEvent_getRepeatCount(e) == 0) menu_key(bit);",
         "menu_pad_event(id, k, AKeyEvent_getAction(e), AKeyEvent_getRepeatCount(e), bit);"),
        # externalInput publishes buttons and then latches edges. Sampling between
        # the two stores must not deliver A once via level and again via presses.
        ("uint64_t down = (b & ~prev) | presses;", "uint64_t down = (b & ~prev & ~(uint64_t)DM_BTN_A) | presses;"),
    ),
    PRESENT: (
        ("        if (row == sel) cv_rrect(target, r[0], r[1] + rh * 0.08f, r[0] + rw, r[1] + rh * 0.92f, rh * 0.14f, C_HI);",
         HIGHLIGHT),
        ('const char *x = dm_menu_exit_armed() ? TR("Exit game?",',
         'int armed = st >> 27 & 1;\n            const char *x = armed ? TR("Exit game?",'),
        ("cy, x, is, dm_menu_exit_armed() ? C_ACCENT : C_WHITE);",
         "cy, x, is, half == 2 ? C_BG : armed ? C_ACCENT : C_WHITE);"),
        ("cy, w, is, C_ACCENT);", "cy, w, is, half == 1 ? C_BG : half ? C_WHITE : C_ACCENT);"),
    ),
}


def _edit(name: str, source: bytes) -> bytes:
    for before, after in EDITS[name]:
        anchor = before.encode()
        if source.count(anchor) != 1:
            raise ValueError(f"{name} anchor not unique: {before[:55]}")
        source = source.replace(anchor, after.encode(), 1)
    return source


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    result = {}
    for name in (FRONT, PRESENT):
        source = tree.get(name) if type(tree) is dict else None
        if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE[name]:
            raise ValueError(f"run-voice01 {name} preimage mismatch")
        revised = _edit(name, source)
        if sha256(revised).hexdigest() != POSTIMAGE[name]:
            raise ValueError(f"{name} postimage mismatch")
        result[name] = revised
    return result
