"""Check the single diagnostic change against the frozen replay source."""

from hashlib import sha256
from pathlib import Path
import sys


AFTER = "6a927ffbe738db31a73c7b1b157df4124504919722d3cc752c80f4b97a6dec85"


def verify(path: Path) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from missing_vs import apply

    original = path.read_bytes()
    old_message = b'"draw with a program whose shaders are not in the bundle: skipped"'
    prefix, match, suffix = original.partition(old_message)
    assert match and old_message not in suffix
    assert prefix.endswith(
        b'if (!S.sh[0]) { g_vkst.skip_prog++; if (g_vkst.skip_prog == 1) '
        b'boot101_first_skip(); VKRED_ONCE(50, '
    )
    assert suffix.startswith(b'); return 0; }\n')

    revised = apply(original)
    assert revised == prefix + b'"draw skipped: no vertex shader stage bound"' + suffix
    assert sha256(revised).hexdigest() == AFTER
    for invalid in (bytearray(original), original + b"\n", original + old_message, revised):
        try:
            apply(invalid)
        except ValueError:
            continue
        raise AssertionError("unlocked input accepted")

    print("frozen replay source: only the diagnostic literal changes")
    print("non-bytes, drift, duplicate text and re-application rejected")
    print(f"before {sha256(original).hexdigest()}")
    print(f"after  {sha256(revised).hexdigest()}")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not __debug__:
        raise SystemExit("test_missing_vs.py <run-input01 gfx_vk_exec_draws.inc> without -O")
    verify(Path(sys.argv[1]))
