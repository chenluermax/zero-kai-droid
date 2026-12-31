"""Select the app-local Turnip driver for the frozen Facing front end."""

from hashlib import sha256


NAME = "front_android.c"
PREIMAGE = "01f512f1b602a5307dc6c2bd553b2c440e2faed9e28f6a4865acecb0a35b1db0"
POSTIMAGE = "70a3961e124c17287fc15d2217d8b6068ffd56e3926594624d497bf056d49b64"
SETTINGS = (
    b'    if (boot101_reset_settings() ||\n'
    b'        setenv("DM_ROOT", g_root, 1) || setenv("DM_LANG", "zh-Hant", 1) || '
    b'setenv("DM_AUDIO", "0", 1) ||\n'
)
SAVE = b'        boot101_private_dir(act->internalDataPath, "save", "DM_SAVE") ||\n'
ANCHOR = SETTINGS + SAVE
DRIVER = b'        setenv("DM_VK_DRIVER", "libvulkan.ad07xx.so", 1) ||\n'


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("run-facing01 front_android.c preimage mismatch")
    if source.count(ANCHOR) != 1 or b'"DM_VK_DRIVER"' in source:
        raise ValueError("Turnip startup anchor missing, duplicated, or already configured")
    revised = source.replace(ANCHOR, SETTINGS + DRIVER + SAVE, 1)
    if sha256(revised).hexdigest() != POSTIMAGE:
        raise ValueError("Turnip front end postimage mismatch")
    return {NAME: revised}
