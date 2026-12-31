"""Check the frozen source edit and synthetic sample boundaries without building Host."""

import argparse
import hashlib
from pathlib import Path
import subprocess

from present_stats import READBACK, SUMMARY, apply


CASES = b"""
static_assert(!lp_stats_wanted(0) && !lp_stats_wanted(599) && lp_stats_wanted(600));
static_assert(!lp_stats_wanted(601) && lp_stats_wanted(1200) && lp_stats_wanted(1800));
static_assert(lp_stats_wanted(2100) && !lp_stats_wanted(2099) && !lp_stats_wanted(2101));
constexpr uint8_t sample[] = {0,0,0,255, 0,0,0,0, 15,0,0,1, 0,16,0,0, 255,255,255,128};
constexpr lp_stats all = lp_stats_count(sample, 5);
static_assert(all.nonblack == 3 && all.visible == 2 && all.alpha == 3);
static_assert(all.luma_min == 0 && all.luma_max == 255);
constexpr lp_stats black = lp_stats_count(sample, 2);
static_assert(black.nonblack == 0 && black.visible == 0 && black.alpha == 1);
static_assert(black.luma_min == 0 && black.luma_max == 0);
constexpr lp_stats boundary = lp_stats_count(sample + 8, 2);
static_assert(boundary.nonblack == 2 && boundary.visible == 1 && boundary.alpha == 1);
static_assert(boundary.luma_min == 3 && boundary.luma_max == 11);
constexpr lp_stats empty = lp_stats_count(nullptr, 0);
static_assert(empty.nonblack == 0 && empty.visible == 0 && empty.alpha == 0);
static_assert(empty.luma_min == 0 && empty.luma_max == 0);
"""


def excerpt(payload, first, last):
    start = payload.index(first)
    return payload[start:payload.index(last, start + len(first))]


def check_source(original):
    patched = apply(original)
    assert type(patched) is bytes and patched != original and patched == apply(original)
    for wrong in (original + b" ", patched):
        try:
            apply(wrong)
        except ValueError as error:
            assert "frozen run-stable" in str(error)
        else:
            raise AssertionError("accepted wrong source")

    first = b"void dm_lat_probe_input("
    assert excerpt(patched, first, SUMMARY) == excerpt(original, first, b"static int lp_ready(")
    for first, last in (
        (b"static int lp_change(", b"static void lp_take("),
        (b"static int shot_wanted(", b"static pthread_mutex_t g_present_mu"),
        (b"static void *present_thread(", b"void dm_perf_frame("),
        (b"    extern void boot101_present(", b"    if (!im)"),
    ):
        assert excerpt(patched, first, last) == excerpt(original, first, last)

    first = b"    vk_img_barrier_all(cb);   // after everything submitted before on this queue"
    assert excerpt(patched, first, b"    lp_copy(cb,") == excerpt(original, first, b"    lp_copy(cb,")
    assert patched.count(b"vkQueueSubmit(") == original.count(b"vkQueueSubmit(")
    assert patched.count(b"vkWaitForFences(") == original.count(b"vkWaitForFences(")
    assert patched.count(b"pthread_create(") == original.count(b"pthread_create(")
    for setting in (b"getenv(", b"setenv(", b"fopen(", b"fwrite(", b"vkCmdCopyImageToBuffer("):
        assert patched.count(setting) == original.count(setting)

    copy = excerpt(patched, b"static void lp_copy(", b"static int lp_change(")
    assert copy.index(b"if (!stats) { static char was") < copy.index(b'getenv("DM_LAT_PROBE_BOX")')
    assert b"vkCmdBlitImage(cb, im->img," in copy
    assert copy.index(b"VK_PIPELINE_STAGE_HOST_BIT") < copy.index(b"g_lp_stats[k] =")
    assert b'if (waited != VK_SUCCESS) lp_stats_discard(k, "slot_fence_error");\n    lp_take(k);' in patched
    assert b"waited == VK_SUCCESS && reset == VK_SUCCESS && begun == VK_SUCCESS" in patched
    assert b'if (vkEndCommandBuffer(cb) != VK_SUCCESS) lp_stats_discard(k, "recording_failed");' in patched
    assert b'if (r) { lp_stats_discard(k, "submit_failed"); pthread_mutex_unlock' in patched
    assert b"lp_stats_take(k);\n    uint64_t t = g_lp.slot[k];" in patched
    return patched


def check_samples(patched):
    helper = excerpt(patched, SUMMARY, READBACK)
    assert helper == SUMMARY
    headers = b"#include <stdint.h>\n"
    command = ["/usr/bin/clang", "-Werror", "-fsyntax-only"]
    subprocess.run([*command, "-x", "c", "-std=c11", "-"], input=headers + helper, check=True)
    constexpr = helper.replace(b"static ", b"static constexpr ", 2)
    subprocess.run([*command, "-x", "c++", "-std=c++17", "-"], input=headers + constexpr + CASES, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("preimage", type=Path)
    args = parser.parse_args()
    patched = check_source(args.preimage.read_bytes())
    check_samples(patched)
    print(f"Source and sample checks passed. Derived SHA-256 {hashlib.sha256(patched).hexdigest()}")
