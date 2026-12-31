"""Synthetic Android manifest fixture."""

import json

from candidate_manifest import ANDROID_URI, RESOURCE_IDS


def mock_dump(tree):
    def emit(node, indent):
        tag, attrs, children = node
        yield " " * indent + f"E: {tag} (line=1)"
        for android, name, value in attrs:
            attribute = ("android:" if android else "") + name
            if android and name in RESOURCE_IDS:
                attribute += f"(0x{RESOURCE_IDS[name]:08x})"
            display = hex(value[1]) if isinstance(value, tuple) else json.dumps(value, ensure_ascii=False)
            yield " " * (indent + 2) + f"A: {attribute}={display}"
        for child in children:
            yield from emit(child, indent + 4)

    return ("\n".join([f"N: android={ANDROID_URI} (line=1)", *emit(tree, 2)]) + "\n").encode()
