"""Correct the missing vertex stage diagnostic in the frozen Android replay source."""

from hashlib import sha256


PREIMAGE = "aa8c825a2247bf651019428dacaf848923b4e4d6d279d44e78c605e439bad228"
OLD = b'VKRED_ONCE(50, "draw with a program whose shaders are not in the bundle: skipped")'
NEW = b'VKRED_ONCE(50, "draw skipped: no vertex shader stage bound")'


def apply(payload: bytes) -> bytes:
    """Replace only the diagnostic in run-input01's gfx_vk_exec_draws.inc."""
    if type(payload) is not bytes or sha256(payload).hexdigest() != PREIMAGE:
        raise ValueError("run-input01 gfx_vk_exec_draws.inc preimage mismatch")
    if payload.count(OLD) != 1:
        raise ValueError("non-unique missing vertex stage diagnostic")
    return payload.replace(OLD, NEW, 1)
