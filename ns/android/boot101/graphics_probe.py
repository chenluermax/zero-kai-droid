"""Opt-in diagnostic edits on top of the locked Boot101 display overlay."""

import hashlib
import importlib.util
from pathlib import Path


OVERLAY_PIN = "a490a0174a2eed3ee65975618f2022176806ad210e284d6a5f9695693f05d8be"
PREIMAGES = {
    "gfx_vk_exec_pipelines.inc": "309dc4eb0c667163a898f83792532fce61b066f9c312d414e5925795cd283d6d",
    "gfx_vk_exec_passes.inc": "84d16b8995be5fd74722c3365f221adab1ab15521dc112d7d0710b7b4e85735a",
    "gfx_vk_exec_draws.inc": "b81ffbbc2b63c342460948336490c01573123da70e0db4df9161f8d3aa75e5a1",
    "gfx_vk_exec_copies.inc": "d397f3ed4b0e09cb0aca8149103577e3bde53023d04eb2c22fc69cfba3414aa1",
    "gfx_vk_present.c": "5627e6ea3dd4a40999220c7b1cc8409aff7bc103dca1d7715e69ac55c89af554",
}


BIND = r"""
static _Thread_local struct {
    uint64_t frame;
    unsigned observed, program, requested, mask, count;
    unsigned long long before, after, keys[6];
    int stages[6];
} boot101_bind;

static void boot101_first_skip(void) {
    if (!boot101_bind.observed) {
        VKLOG("boot101 first-skip bind=unknown program=%d", S.prog != NULL);
        return;
    }
    VKLOG("boot101 first-skip bind=%s program=%u requested=%#x mask=%#x slots=%u vs_before=%016llx vs_after=%016llx",
          boot101_bind.frame != g_tex_frame || boot101_bind.program != (S.prog != NULL) || boot101_bind.after
              ? "unknown" : "observed",
          boot101_bind.program, boot101_bind.requested, boot101_bind.mask, boot101_bind.count,
          boot101_bind.before, boot101_bind.after);
    for (unsigned slot = 0; slot < boot101_bind.count; ++slot)
        VKLOG("boot101 slot=%u key=%016llx stage=%d", slot, boot101_bind.keys[slot], boot101_bind.stages[slot]);
}

"""

ROUTE = r"""
enum { BOOT101_TARGET = 1, BOOT101_WRITE = 2, BOOT101_CLEAR = 4, BOOT101_CAP = 32 };
typedef struct {
    VkImage image;
    uint64_t draw;
    unsigned events, last, mask, width, height, scissor_empty;
    unsigned long long vertex, fragment;
} boot101_color;

static _Thread_local struct {
    uint64_t previous, frame, draws, passes;
    unsigned active, incomplete, count;
    boot101_color colors[BOOT101_CAP];
} boot101_frame;

static int boot101_sample(uint64_t number) {
    return number == 3 || number == 600 || number == 1800 || number == 2400 || number == 3600;
}

static boot101_color *boot101_note(const vkimg_t *image, unsigned events) {
    if (!boot101_frame.active || image == &g_s0_image) return NULL;
    if (!image || !image->img) { boot101_frame.incomplete = 1; return NULL; }
    unsigned index = 0;
    while (index < boot101_frame.count && boot101_frame.colors[index].image != image->img) ++index;
    if (index == BOOT101_CAP) { boot101_frame.incomplete = 1; return NULL; }
    boot101_color *color = &boot101_frame.colors[index];
    if (index == boot101_frame.count) {
        *color = (boot101_color){.image = image->img};
        ++boot101_frame.count;
    }
    color->events |= events;
    if (events & BOOT101_CLEAR) color->last = BOOT101_CLEAR;
    if (events & BOOT101_WRITE) color->last = BOOT101_WRITE;
    return color;
}

static void boot101_pass(void) {
    if (!boot101_frame.active) return;
    ++boot101_frame.passes;
    for (unsigned slot = 0; slot < P_ri.colorAttachmentCount && slot < 8; ++slot) {
        if (!P_ca[slot].imageView) continue;
        if (P_ca[slot].resolveImageView) boot101_frame.incomplete = 1;
        unsigned clear = P_ca[slot].loadOp == VK_ATTACHMENT_LOAD_OP_CLEAR ? BOOT101_CLEAR : 0;
        boot101_note(P_att[slot].im, BOOT101_TARGET | clear);
    }
}

void boot101_present(uint64_t number, const vkimg_t *source);
void boot101_present(uint64_t number, const vkimg_t *source) {
    if (boot101_sample(number)) {
        unsigned any = 0;
        boot101_color matched = {0};
        for (unsigned index = 0; index < boot101_frame.count; ++index) {
            const boot101_color *color = &boot101_frame.colors[index];
            any |= color->events;
            if (source && source->img == color->image) matched = *color;
        }
        if (!boot101_frame.active || boot101_frame.previous + 1 != number || boot101_frame.frame != g_tex_frame ||
            boot101_frame.incomplete || boot101_frame.draws != g_vkst.draws || boot101_frame.passes != g_vkst.passes ||
            S.pass_open || !source || !source->img || source->layout != VK_IMAGE_LAYOUT_GENERAL || !(any & BOOT101_TARGET)) {
            VKLOG("boot101 present=%llu route=unknown", (unsigned long long)number);
        } else {
            const char *last = matched.last == BOOT101_WRITE ? "candidate" :
                               matched.last == BOOT101_CLEAR ? "clear" : "unknown";
            char candidate[160] = "candidate=unknown";
            if (matched.events & BOOT101_WRITE)
                snprintf(candidate, sizeof candidate, "vs=%016llx fs=%016llx wmask=%#x pass_size=%ux%u scissor_empty=%u",
                         matched.vertex, matched.fragment, matched.mask, matched.width, matched.height, matched.scissor_empty);
            VKLOG("boot101 present=%llu target_same=%d write_any=%d write_same=%d clear_any=%d clear_same=%d last=%s %s",
                  (unsigned long long)number, !!(matched.events & BOOT101_TARGET), !!(any & BOOT101_WRITE),
                  !!(matched.events & BOOT101_WRITE), !!(any & BOOT101_CLEAR), !!(matched.events & BOOT101_CLEAR),
                  last, candidate);
        }
    }
    boot101_frame.active = boot101_sample(number + 1) && !S.pass_open && source && source->layout == VK_IMAGE_LAYOUT_GENERAL;
    boot101_frame.previous = number;
    boot101_frame.frame = g_tex_frame + 1;
    boot101_frame.count = boot101_frame.incomplete = 0;
    boot101_frame.draws = g_vkst.draws;
    boot101_frame.passes = g_vkst.passes;
}

"""

DRAW = """    if (boot101_frame.active) {
        ++boot101_frame.draws;
        if (k.debug_mode & 5u) boot101_frame.incomplete = 1;
        if (!k.raster_discard && S.sh[1]) {
            for (unsigned slot = 0; slot < k.ncol && slot < 8; ++slot) {
                if (!k.wmask[slot] || !P_ca[slot].imageView) continue;
                boot101_color *color = boot101_note(P_att[slot].im, BOOT101_WRITE);
                if (!color) continue;
                if (color->draw == boot101_frame.draws && color->mask != k.wmask[slot]) boot101_frame.incomplete = 1;
                color->draw = boot101_frame.draws;
                color->vertex = k.key[0];
                color->fragment = k.key[1];
                color->mask = k.wmask[slot];
                color->width = S.pass_w;
                color->height = S.pass_h;
                color->scissor_empty = !g_bc.sc.extent.width || !g_bc.sc.extent.height;
            }
        }
    }
"""


def adapt(name, text, replace):
    def before(anchor, extra):
        return replace(text, anchor, extra + anchor)

    def after(anchor, extra):
        return replace(text, anchor, anchor + extra)

    if name == "gfx_vk_exec_pipelines.inc":
        text = before("static void bind_program(", BIND)
        text = before("    vkshader_t *prev_vs =", """    if (!g_vkst.skip_prog) {
        boot101_bind.observed = 0;
        boot101_bind.frame = g_tex_frame;
        boot101_bind.program = bp->prog != NULL;
        boot101_bind.requested = (unsigned)bp->stages;
        boot101_bind.mask = mask;
        boot101_bind.before = S.sh[0] ? S.sh[0]->key : 0;
        boot101_bind.count = 0;
    }
""")
        text = before("        if (kk && st < 0) {", """        if (!g_vkst.skip_prog && boot101_bind.count < 6) {
            boot101_bind.keys[boot101_bind.count] = kk;
            boot101_bind.stages[boot101_bind.count++] = st;
        }
""")
        return before("    S.prog_ok = S.sh[0] || S.sh[5];", """    if (!g_vkst.skip_prog) {
        boot101_bind.after = S.sh[0] ? S.sh[0]->key : 0;
        boot101_bind.observed = 1;
    }
""")
    if name == "gfx_vk_exec_passes.inc":
        text = before("static int pass_commit(void) {", "static void boot101_pass(void);\n")
        text = after("    pruned_color_commit();\n", "    boot101_pass();\n")
        text = before("static void lin_back(void) {", ROUTE)
        text = after("    vkCmdDraw(cb, 3, 1, 0, 0);\n",
                     "    if (r.extent.width && r.extent.height) boot101_note(P_att[0].im, BOOT101_CLEAR);\n")
        return after("vkCmdClearAttachments(vk_cmd(), 1, &a, 1, &r); fb_wrote(P_att[c->index].im);",
                     " boot101_note(P_att[c->index].im, BOOT101_CLEAR);")
    if name == "gfx_vk_exec_draws.inc":
        text = after("g_vkst.skip_prog++;", " if (g_vkst.skip_prog == 1) boot101_first_skip();")
        return after("    set_dynamic(cb);\n", DRAW)
    if name == "gfx_vk_exec_copies.inc":
        text = after("    vkCmdPushConstants(cb, g_mc.pl, VK_SHADER_STAGE_FRAGMENT_BIT, 0, 16, rgba);\n"
                     "    vkCmdDraw(cb, 3, 1, 0, 0);\n", "    boot101_note(im, BOOT101_CLEAR);\n")
        return after("        vkCmdClearColorImage(cb, im->img, VK_IMAGE_LAYOUT_GENERAL, &v, 1, &rg);\n",
                     "        boot101_note(im, BOOT101_CLEAR);\n")
    if name == "gfx_vk_present.c":
        return after("    vkimg_t *im = vk_tex(t);\n",
                     "    extern void boot101_present(uint64_t number, const vkimg_t *source);\n"
                     "    boot101_present(n, im);\n")
    raise ValueError(name)


def revised_sources(source):
    path = Path(__file__).resolve().with_name("overlay.py")
    if path.resolve(strict=True) != path or hashlib.sha256(path.read_bytes()).hexdigest() != OVERLAY_PIN:
        raise ValueError("display overlay drift")
    spec = importlib.util.spec_from_file_location("boot101_display", path)
    overlay = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(overlay)
    edits = overlay.revised_sources(source)
    for name, digest in PREIMAGES.items():
        relative = overlay.PREFIX / "android" / name
        original = source / relative
        if original.resolve(strict=True) != original or not original.is_file() or relative in edits:
            raise ValueError(f"invalid graphics preimage: {relative}")
        raw = original.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"graphics preimage drift: {relative}")
        updated = adapt(name, raw.decode("utf-8"), overlay.replace)
        edits[relative] = raw, updated.encode("utf-8")
    return edits
