"""Keep winding consistent when the same UI quads are batched or clipped."""

from hashlib import sha256


NAME = "gfx_vk_exec_draws.inc"
PREIMAGE = "43a97a5cecfe730c384e49adbe10c55736791c60a48d3283c7c8c14b6074a0b1"
POSTIMAGE = "b05f5a5a88eb47fe7d38846fda92beb28215273cd7d74ba5dba8e03549666482"

EDITS = (
    (b"d->itype == NVN_INDEX_TYPE_UNSIGNED_INT && d->count == 6 &&",
     b"d->itype == NVN_INDEX_TYPE_UNSIGNED_INT && d->count > 0 && d->count % 6 == 0 &&"),
    (b"d->ibuf <= UINT64_MAX - 24;", b"d->ibuf <= UINT64_MAX - (uint64_t)d->count * 4;"),
    (b"return !sc.offset.x && !sc.offset.y && sc.extent.width == S.pass_w && sc.extent.height == S.pass_h;",
     b"return sc.offset.x >= 0 && sc.offset.y >= 0 && sc.extent.width && sc.extent.height &&\n"
     b"           (uint64_t)sc.offset.x + sc.extent.width <= S.pass_w &&\n"
     b"           (uint64_t)sc.offset.y + sc.extent.height <= S.pass_h;"),
)

REPORT = b"""    if (boot101_target_pair(k.key[0], k.key[1])) {
        static uint32_t boot101_ui_seen[3];
        unsigned size_class = S.pass_w == 1280 && S.pass_h == 720 ? 0 :
                              S.pass_w == 1920 && S.pass_h == 1080 ? 1 : 2;
        unsigned batch = facing_idx && facing_idx->count > 6;
        unsigned clipped = value_clip.extent.width != S.pass_w || value_clip.extent.height != S.pass_h;
        unsigned group = facing_before != k.front ? 0 : !strcmp(facing_result, "geometry") ? 1 :
                         !strcmp(facing_result, "viewport") ? 2 : !strcmp(facing_result, "output") ? 3 :
                         !strcmp(facing_result, "raster") ? 4 : 5;
        uint32_t bit = 1u << (group * 4 + batch * 2 + clipped);
        if (!(boot101_ui_seen[size_class] & bit)) {
            boot101_ui_seen[size_class] |= bit;
            VKLOG("boot101 ui-ready frame=%llu size=%ux%u result=%s count=%d clip=%d,%d,%u,%u "
                  "front=%u,%u cull=%u mask=%u blend=%u depth=%u stencil=%u",
                  (unsigned long long)g_tex_frame, (unsigned)S.pass_w, (unsigned)S.pass_h,
                  facing_result, facing_idx ? (int)facing_idx->count : 0, (int)value_clip.offset.x,
                  (int)value_clip.offset.y, (unsigned)value_clip.extent.width, (unsigned)value_clip.extent.height,
                  facing_before, (unsigned)k.front, (unsigned)k.cull, (unsigned)k.wmask[0],
                  (unsigned)k.blend_en, (unsigned)k.dt, (unsigned)k.st);
        }
    }
"""


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("docked draw preimage mismatch")
    anchor = b"    VkRect2D value_clip = g_bc.sc;\n"
    for original, updated in (*EDITS, (anchor, anchor + REPORT)):
        if source.count(original) != 1:
            raise ValueError("ambiguous UI draw anchor")
        source = source.replace(original, updated, 1)
    if sha256(source).hexdigest() != POSTIMAGE:
        raise ValueError("UI draw postimage mismatch")
    return {NAME: source}
