"""Offline checks. Pass run-voice01/source/nxnative/dm/android as argv[1]."""

from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_pad as pad


class HostPadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = {name: (android / name).read_bytes() for name in (pad.FRONT, pad.PRESENT)}
        cls.changed = pad.apply(cls.tree)

    def test_scope(self):
        before = self.tree | {"overlay_layout.h": b"untouched"}
        source = before.copy()
        result = pad.apply(source)
        self.assertEqual(source, before)
        self.assertEqual(result.keys(), self.tree.keys())
        for name, data in result.items():
            self.assertEqual(sha256(data).hexdigest(), pad.POSTIMAGE[name])
            for old, new in reversed(pad.EDITS[name]):
                self.assertEqual(data.count(new.encode()), 1)
                data = data.replace(new.encode(), old.encode(), 1)
            self.assertEqual(data, self.tree[name])

    def test_locks(self):
        for bad in (None, {}, self.changed):
            with self.assertRaisesRegex(ValueError, "preimage"):
                pad.apply(bad)
        for name, original in self.tree.items():
            for bad in (None, bytearray(original), original + b" ", self.changed[name]):
                with self.assertRaisesRegex(ValueError, "preimage"):
                    pad.apply(self.tree | {name: bad})
            with patch.dict(pad.POSTIMAGE, {name: "0" * 64}), self.assertRaisesRegex(ValueError, "postimage"):
                pad.apply(self.tree)
            for old, _ in pad.EDITS[name]:
                for data in (original + old.encode(), original.replace(old.encode(), b"", 1)):
                    with self.subTest(name=name, anchor=old[:42]), patch.dict(
                            pad.PREIMAGE, {name: sha256(data).hexdigest()}), self.assertRaisesRegex(ValueError, "anchor"):
                        pad.apply(self.tree | {name: data})

    def test_unchanged_paths(self):
        old, new = self.tree[pad.FRONT], self.changed[pad.FRONT]
        for start, end in ((b"static void menu_exit(void)", b"static void menu_touch("),
                           (b"static void menu_close(void)", b"static void menu_sharp("),
                           (b"static int pad_labels(void)", b"static int32_t axis("),
                           (b"static void settings_load(void)", b"static void go_background("),
                           (b"g_menu_ptr = id; g_menu_row = row;", b"static void ed_key("),
                           (b"static void touch_event(", b"static void pad_mark_used(")):
            self.assertEqual(old[old.index(start):old.index(end)], new[new.index(start):new.index(end)])
        self.assertEqual(new.count(b'setenv("DM_PAD_LABEL", "1", 0)'), 1)
        self.assertLess(new.index(b"if (boot101_reset_settings()"), new.index(b'setenv("DM_PAD_LABEL"'))
        self.assertLess(new.index(b'setenv("DM_PAD_LABEL"'), new.index(b"    settings_load();"))
        self.assertIn(b"menu_pad_event(id, k, AKeyEvent_getAction(e), AKeyEvent_getRepeatCount(e), bit);", new)
        self.assertIn(b"menu_reset_exit(); g_menu_wait_up = 0;", new)
        self.assertIn(b"else { menu_reset_exit(); if (atomic_load(&g_menu)) dm_overlay_redraw(); }", new)

    def test_menu_behavior(self):
        front = self.changed[pad.FRONT].decode()
        present = self.changed[pad.PRESENT].decode()

        def part(start, end, source=front):
            i = source.index(start)
            return source[i:source.index(end, i)] + "\n"

        # Use real routing, layout, state packing, touch handling and paint geometry.
        # Keep the exit branch of menu_do and replace JNI and unrelated actions.
        keys = part("static int pad_labels(void)", "static int32_t axis(")
        codes = sorted(set(re.findall(r"AKEYCODE_\w+", keys)))
        code = STUBS + "enum {" + ",".join(codes) + "};\n" + keys
        code += part("static _Atomic int g_menu_hi =", "int dm_touch_passthrough(")
        code += part("static void menu_close(void)", "static void menu_sharp(")
        code += part("static void menu_sharp(", "static void ed_open(void);")
        code += part("static void menu_do(int item)", "    if (item == OVM_OVERLAY)")
        code += part("    else if (item == OVM_EXIT)", "    else if (item == OVM_LAN_ON)")
        code += part("    if (item >= 0 && item < OVM_N)", "// ---- the save manager")
        code += part("static void menu_pad_event(", "static int handle_event(")
        code += "static uint64_t external(uint64_t b, uint64_t prev, uint64_t presses) {\n"
        code += part("uint64_t down = (b & ~prev", " latched = 0;") + "return down; }\n"
        code += PAINT + part("        int half = it == OVM_RESUME", "        if (it == OVM_TAB)", present)
        code += "}\nstatic int defaults(void) { return " + part('setenv("DM_PAD_LABEL"', " ||") + "; }\n"
        code += CHECKS
        with TemporaryDirectory() as directory:
            program = Path(directory) / "menu-test"
            (Path(directory) / "android_profile.h").write_text(
                "#define DM_AOV_N 1\n#define DM_AOV_TABLET {0}\n#define DM_AOV_PHONE {0}\n")
            subprocess.run(["cc", "-std=gnu11", "-Werror", "-I", directory, "-I", android,
                            "-I", android.parent / "host", "-x", "c", "-", "-lm", "-o", program],
                           input=code.encode(), check=True)
            subprocess.run([program], env={"PATH": os.defpath}, check=True)


STUBS = r"""
#include <assert.h>
#include <stdatomic.h>
#include <string.h>
#include "overlay_layout.h"
_Static_assert(OVM_ROWS <= 31, "highlight row overflow");
_Static_assert(((3 << 14) & (OVT_ST | OVE_ST | OVS_ST)) == 0, "panel bits overlap");
static _Atomic int g_menu, g_tx_on, g_edit, g_lan_ver, g_fps_ver, g_set_labels = -1;
static _Atomic int g_set_opacity = 50, g_set_sharp, g_set_display, g_set_fps, g_set_sr;
static _Atomic int g_set_overlay, g_set_rumble, g_menu_t, g_menu_reveal_until;
static int exits, redraws;
static void menu_exit(void) { exits++; }
static void dm_overlay_redraw(void) { redraws++; }
static void ed_key(uint64_t bit) { assert(0); }
static void sp_key(uint64_t bit) { assert(0); }
static void settings_save(void) {}
static void dm_haptics_android_tap(void) {}
static void dm_haptics_suspend(int a, int b) {}
static void hold_sync(void) {}
static void ed_cancel(void) {}
static void sp_back(void) {}
static void lan_refresh(void) {}
static int dm_lan_kick(int n) { return 0; }
static int dm_lan_on(void) { return 0; }
static int dm_opmode(void) { return 0; }
int dm_menu_lan_available(void) { return 0; }
int dm_menu_external_size_available(void) { return 0; }
int dm_menu_audio_available(void) { return 0; }
int dm_menu_btn_available(void) { return 1; }
int dm_menu_mode_available(void) { return 1; }
int dm_overlay_layout(void) { return 0; }
float dm_overlay_scale(void) { return 1; }
static int ctl_at(float x, float y, float w, float h) { return -1; }
#define LOG(...) ((void)0)
enum { AKEY_EVENT_ACTION_DOWN, AKEY_EVENT_ACTION_UP };
enum { AMOTION_EVENT_ACTION_DOWN, AMOTION_EVENT_ACTION_UP, AMOTION_EVENT_ACTION_MOVE,
       AMOTION_EVENT_ACTION_CANCEL, AMOTION_EVENT_ACTION_POINTER_DOWN, AMOTION_EVENT_ACTION_POINTER_UP,
       AMOTION_EVENT_ACTION_POINTER_INDEX_SHIFT = 8, AMOTION_EVENT_ACTION_MASK = 255 };
typedef struct { int action; float x, y; } AInputEvent;
#define AMotionEvent_getAction(e) ((e)->action)
#define AMotionEvent_getPointerId(e, k) 0
#define AMotionEvent_getPointerCount(e) 1
#define AMotionEvent_getX(e, k) ((e)->x)
#define AMotionEvent_getY(e, k) ((e)->y)
"""

PAINT = r"""
enum { C_ACCENT, C_HOT, C_HI };
static float left, right;
static int color;
static void cv_rrect(int target, float x0, float y0, float x1, float y1, float radius, int ink) {
    left = x0; right = x1; color = ink;
}
static void paint(int st) {
    int it = OVM_RESUME, row = OVM_ROWS - 1, sel = ov_menu_state_hi(st), target = 0;
    float rw = 400, rh = 40, r[] = {10, 10};
    left = right = -1;
"""

CHECKS = r"""
static void bottom(void) {
    g_menu = 1; g_menu_hi = -1; g_menu_tab = 0;
    menu_reset_exit();
    menu_key(DM_BTN_UP);
    assert(ov_menu_state_hi(dm_menu_state()) == OVM_ROWS - 1 && !dm_menu_exit_armed());
    paint(dm_menu_state());
    assert(left == 210 && right == 410 && color == C_ACCENT);
}
static void a(int down, int repeat) {
    menu_pad_event(7, AKEYCODE_BUTTON_A, down ? AKEY_EVENT_ACTION_DOWN : AKEY_EVENT_ACTION_UP,
                   repeat, key_bit(AKEYCODE_BUTTON_A));
}
static void tap(float fraction) {
    float p[4], r[4];
    ov_menu_rect(1920, 1080, p);
    ov_menu_rowrect(p, OVM_VIEW_ROWS - 1, r);
    AInputEvent e = {AMOTION_EVENT_ACTION_DOWN, r[0] + r[2] * fraction, r[1] + r[3] / 2};
    menu_touch(&e, 1920, 1080);
    paint(dm_menu_state());
    assert(left == 10 && right == 410 && color == C_HI);
    e.action = AMOTION_EVENT_ACTION_UP;
    menu_touch(&e, 1920, 1080);
}
int main(void) {
    assert(!defaults() && pad_labels() == 1);
    int face[] = {AKEYCODE_BUTTON_A, AKEYCODE_BUTTON_B, AKEYCODE_BUTTON_X, AKEYCODE_BUTTON_Y};
    for (int mode = -1; mode <= 1; mode++) {
        g_set_labels = mode;
        for (int i = 0; i < 4; i++)
            assert(key_bit(face[i]) == (1u << (i ^ (mode == 0))));
        assert(key_bit(AKEYCODE_DPAD_UP) == DM_BTN_UP);
    }
    g_set_labels = -1;
    bottom(); a(1, 0); a(0, 0); assert(!g_menu && !exits);
    bottom();
    int resume = dm_menu_state(), before = redraws;
    menu_key(DM_BTN_LEFT);
    int selected = dm_menu_state();
    assert(redraws > before && ov_menu_raster_key(resume, 0) != ov_menu_raster_key(selected, 0));
    assert((selected ^ resume) == (3 << 14));
    paint(selected); assert(left == 10 && right == 210 && color == C_ACCENT);
    a(1, 0);
    assert(dm_menu_exit_armed() && (dm_menu_state() ^ selected) == (1 << 27));
    paint(dm_menu_state()); assert(left == 10 && right == 210 && color == C_HOT);
    for (int i = 0; i < 30; i++) { a(1, i); a(1, 0); }
    menu_pad_event(8, AKEYCODE_BUTTON_A, AKEY_EVENT_ACTION_UP, 0, DM_BTN_A);
    a(1, 0); assert(!exits);
    a(0, 0); a(1, 1); assert(!exits);
    a(1, 0); a(1, 0); a(0, 0); assert(exits == 1);
    assert(!external(DM_BTN_A, 0, 0));
    assert(external(DM_BTN_A, DM_BTN_A, DM_BTN_A) == DM_BTN_A);
    assert(!external(DM_BTN_A, DM_BTN_A, 0));
    bottom(); menu_key(DM_BTN_LEFT); a(1, 0);
    menu_key(DM_BTN_A); assert(exits == 1);
    menu_key(DM_BTN_RIGHT); a(1, 0); assert(g_menu && !dm_menu_exit_armed());
    menu_key(DM_BTN_LEFT); a(1, 0); assert(!dm_menu_exit_armed());
    a(0, 0); a(1, 0); a(0, 0); assert(dm_menu_exit_armed() && exits == 1);
    int cancel[] = {DM_BTN_RIGHT, DM_BTN_UP, DM_BTN_DOWN, DM_BTN_L, DM_BTN_R,
                    DM_BTN_ZL, DM_BTN_ZR, DM_BTN_B, DM_BTN_PLUS};
    for (int i = 0; i < sizeof cancel / sizeof *cancel; i++) {
        bottom(); menu_key(DM_BTN_LEFT); a(1, 0); a(0, 0); assert(dm_menu_exit_armed());
        menu_key(cancel[i]); assert(!dm_menu_exit_armed() && exits == 1);
        if (cancel[i] == DM_BTN_B || cancel[i] == DM_BTN_PLUS) { assert(!g_menu); continue; }
        if (cancel[i] == DM_BTN_UP) menu_key(DM_BTN_DOWN);
        if (cancel[i] == DM_BTN_DOWN) menu_key(DM_BTN_UP);
        paint(dm_menu_state()); assert(left == 210 && right == 410);
        menu_key(DM_BTN_A); assert(!g_menu && exits == 1);
    }
    bottom(); menu_key(DM_BTN_LEFT); a(1, 0); a(0, 0);
    menu_reset_exit(); assert(!dm_menu_exit_armed());
    menu_key(DM_BTN_A); assert(!g_menu && exits == 1);
    bottom(); menu_key(DM_BTN_LEFT); a(1, 0); a(0, 0);
    tap(0.25f); assert(dm_menu_exit_armed() && exits == 1);
    tap(0.25f); assert(exits == 2);
    bottom(); tap(0.25f); tap(0.75f); assert(!g_menu && !dm_menu_exit_armed() && exits == 2);
    bottom(); tap(0.25f); menu_key(DM_BTN_UP); menu_key(DM_BTN_LEFT);
    a(1, 0); a(0, 0); assert(dm_menu_exit_armed() && exits == 2);
    return 0;
}
"""


if __name__ == "__main__":
    android = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
