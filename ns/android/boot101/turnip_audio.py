"""Restore the Android audio default in the frozen Turnip front end."""

from hashlib import sha256


NAME = "front_android.c"
PREIMAGE = "70a3961e124c17287fc15d2217d8b6068ffd56e3926594624d497bf056d49b64"
POSTIMAGE = "18031e7cde68b82803438a5d9dc8a0f34993df2635102db87f977fc60ac284b4"
FORCED_MUTE = b' setenv("DM_AUDIO", "0", 1) ||'
ANCHOR = (
    b'    if (boot101_reset_settings() ||\n'
    b'        setenv("DM_ROOT", g_root, 1) || setenv("DM_LANG", "zh-Hant", 1) ||'
    + FORCED_MUTE
    + b'\n        setenv("DM_VK_DRIVER", "libvulkan.ad07xx.so", 1) ||\n'
    b'        boot101_private_dir(act->internalDataPath, "save", "DM_SAVE") ||\n'
)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("run-turnip01 front_android.c preimage mismatch")
    if source.count(ANCHOR) != 1 or source.count(FORCED_MUTE) != 1:
        raise ValueError("Turnip audio startup anchor must be unique")
    revised = source.replace(FORCED_MUTE, b"", 1)
    if sha256(revised).hexdigest() != POSTIMAGE:
        raise ValueError("Turnip audio postimage mismatch")
    return {NAME: revised}
