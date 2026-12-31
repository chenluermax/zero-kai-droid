"""Select the frozen Android movie converter's NEON path for 1080p BT.709 limited RGBA."""

from hashlib import sha256


NAME = "movie_avc.c"
PREIMAGE = "27d3aafd3199a95160fbda6919488956d61dbe931ffb8c2713630dae8c0e402f"
POSTIMAGE = "1b9201aecc0cd31d7b181ac449fd8d04780e0eb10dc5c855685167baed054fb7"
SELECTION = (
    b"    static int fast = -1; if (fast < 0) { const char *e = getenv(\"DM_MOVIE_FAST\"); fast = e && !strcmp(e, \"1\"); }\n"
)
REVISED_SELECTION = (
    b"    enum { FAST_UNCHECKED = -1, FAST_OFF, FAST_ON, FAST_AUTO };\n"
    b"    static int fast_mode = FAST_UNCHECKED;\n"
    b"    if (fast_mode == FAST_UNCHECKED) {\n"
    b"        const char *e = getenv(\"DM_MOVIE_FAST\");\n"
    b"        fast_mode = !e ? FAST_AUTO : !strcmp(e, \"1\") ? FAST_ON : FAST_OFF;\n"
    b"    }\n"
    b"    const int fast = fast_mode == FAST_ON ||\n"
    b"        (fast_mode == FAST_AUTO && pw == 1920 && ph == 1080 &&\n"
    b"         w == 1920 && h == 1080 && standard == 1 && !full);\n"
)
VECTOR_COMMENT = (
    b"        // 16 pixels a step with the same integer arithmetic as the loop below (bit-exact): MMBN Legacy Collection Vol. 1's launcher converts a 1080p picture\n"
    b"        // every frame, which the scalar loop took 9.9 ms for on an Odin 2's mid cores at their Standard-mode clock. Only under DM_MOVIE_FAST=1 (that game's profile)\n"
)
REVISED_VECTOR_COMMENT = (
    b"        // Each vector iteration handles 16 pixels with the same integer arithmetic as the scalar loop.\n"
)


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    source = tree.get(NAME) if type(tree) is dict else None
    if type(source) is not bytes or sha256(source).hexdigest() != PREIMAGE:
        raise ValueError("run-voice01 movie_avc.c preimage mismatch")
    if source.count(SELECTION) != 1 or source.count(VECTOR_COMMENT) != 1:
        raise ValueError("movie conversion anchors must be unique")
    revised = source.replace(SELECTION, REVISED_SELECTION, 1)
    revised = revised.replace(VECTOR_COMMENT, REVISED_VECTOR_COMMENT, 1)
    if sha256(revised).hexdigest() != POSTIMAGE:
        raise ValueError("movie conversion postimage mismatch")
    return {NAME: revised}
