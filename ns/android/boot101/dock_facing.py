"""Extend the existing full-pass facing comparison to the observed docked size."""

from hashlib import sha256


NAME = "gfx_vk_exec_draws.inc"
PREIMAGE = "bd78fb20ff505e592a6e75fac40c2999b13d39bd382cc3c26ac949e6b3bd24c6"
POSTIMAGE = "43a97a5cecfe730c384e49adbe10c55736791c60a48d3283c7c8c14b6074a0b1"
EDITS = (
    (
        b"if (S.pass_w != 1280 || S.pass_h != 720 || S.dnear != 0 || S.dfar != 1) return 0;",
        b"if (!((S.pass_w == 1280 && S.pass_h == 720) ||\n"
        b"          (S.pass_w == 1920 && S.pass_h == 1080)) || S.dnear != 0 || S.dfar != 1) return 0;",
    ),
    (b"w != 1280 || h != 720", b"w != S.pass_w || h != S.pass_h"),
    (
        b"sc.extent.width == 1280 && sc.extent.height == 720",
        b"sc.extent.width == S.pass_w && sc.extent.height == S.pass_h",
    ),
)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("Playcheck draw preimage mismatch")
    for original, updated in EDITS:
        if source.count(original) != 1:
            raise ValueError("ambiguous facing gate")
        source = source.replace(original, updated, 1)
    if sha256(source).hexdigest() != POSTIMAGE:
        raise ValueError("docked facing postimage mismatch")
    return {NAME: source}
