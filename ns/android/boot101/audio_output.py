"""Restore the Android audio default in the frozen Facing front end."""

from hashlib import sha256


NAME = "front_android.c"
PREIMAGE = "01f512f1b602a5307dc6c2bd553b2c440e2faed9e28f6a4865acecb0a35b1db0"
POSTIMAGE = "e28bde533c1d20d7601c7e4bc15d2d78947ba2b67baad97ddceab122798f25e2"
ANCHOR = (
    b'    if (boot101_reset_settings() ||\n'
    b'        setenv("DM_ROOT", g_root, 1) || setenv("DM_LANG", "zh-Hant", 1) || '
    b'setenv("DM_AUDIO", "0", 1) ||\n'
    b'        boot101_private_dir(act->internalDataPath, "save", "DM_SAVE") ||\n'
)
FORCED_MUTE = b' setenv("DM_AUDIO", "0", 1) ||'


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("run-facing01 front_android.c preimage mismatch")
    if source.count(ANCHOR) != 1 or source.count(FORCED_MUTE) != 1:
        raise ValueError("Android audio startup anchor must be unique")
    revised = source.replace(ANCHOR, ANCHOR.replace(FORCED_MUTE, b"", 1), 1)
    if sha256(revised).hexdigest() != POSTIMAGE:
        raise ValueError("Android audio postimage mismatch")
    return {NAME: revised}
