"""Permit equivalent explicit thumbnail views at the Wait descriptor gate."""

from hashlib import sha256


NAME = "gfx_vk_exec_descriptors.inc"
PREIMAGE = "74fbe11ede66ef8692e4a935b9ddab95ba51d2a892bbd65c9bdf66103409d666"
POSTIMAGE = "3ed5a18e4a63f0f16697147253f78da2042454509610f44eb0605d0248ded130"
OLD = b"""    if (t->set_swz || t->stencil || (v && (v->set_levels || v->set_layers || v->set_format ||
        v->set_target || v->set_swizzle || v->set_dsmode))) return "override";
"""
NEW = b"""    if (t->d.target != NVN_TEXTURE_TARGET_2D || t->d.format != NVN_FORMAT_RGBA16F ||
        t->d.depth != 1 || t->d.levels != 1 || (unsigned)t->d.samples > 1 ||
        t->L.layers != 1 || t->stencil) return "override";
    if (t->set_swz && t->swz != (NVN_TEXTURE_SWIZZLE_R | (NVN_TEXTURE_SWIZZLE_G << 3) |
        (NVN_TEXTURE_SWIZZLE_B << 6) | (NVN_TEXTURE_SWIZZLE_A << 9))) return "override";
    if (v) {
        if ((v->set_levels && (v->base_level || v->nlevels > 1)) ||
            (v->set_layers && (v->min_layer || v->nlayers > 1)) ||
            (v->set_format && v->format != NVN_FORMAT_RGBA16F) ||
            (v->set_target && v->target != NVN_TEXTURE_TARGET_2D) || v->set_dsmode)
            return "override";
        if (v->set_swizzle && (v->swz[0] != NVN_TEXTURE_SWIZZLE_R ||
            v->swz[1] != NVN_TEXTURE_SWIZZLE_G || v->swz[2] != NVN_TEXTURE_SWIZZLE_B ||
            v->swz[3] != NVN_TEXTURE_SWIZZLE_A)) return "override";
    }
"""


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("run-wait02 descriptor preimage mismatch")
    if source.count(OLD) != 1:
        raise ValueError("ambiguous LOAD view guard")
    result = source.replace(OLD, NEW, 1)
    if sha256(result).hexdigest() != POSTIMAGE:
        raise ValueError("LOAD view postimage mismatch")
    return {NAME: result}
