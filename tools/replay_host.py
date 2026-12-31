"""Recreate the tested Android host source changes without game or device access."""

import argparse
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "ns/android/boot101"
sys.path.insert(0, str(MODULES))
import graphics_probe
import overlay


PHASES = (
    ("inputs", ("draw_inputs", "present_stats")),
    ("onepad", ("program_binding", "missing_vs", "texture_initial")),
    ("values", ("draw_values", "vertex_values", "texture_values")),
    ("facing", ("clear_values", "facing_trial", "linear_values", "pass_stats")),
    ("turnip", ("turnip_driver",)),
    ("voice", ("turnip_audio",)),
    ("playcheck", ("host_pad", "movie_convert")),
    ("displayfix", ("dock_facing", "ui_facing", "clear_layer")),
    ("menu", ("title_facing", "menu_bind", "menu_neighbors")),
    ("map", ("map_program",)),
    ("wait", ("wait_layout", "load_ui", "load_texture", "load_strip", "load_pool", "load_sample")),
    ("thumb", ("load_view", "load_history")),
    ("movie", ("movie_demand", "movie_tiles")),
)
SINGLE = {
    "present_stats": "gfx_vk_present.c",
    "program_binding": "hle_nvn.c",
    "missing_vs": "gfx_vk_exec_draws.inc",
    "texture_initial": "gfx_vk_tex.c",
}


def locked_source(root, relative, digest):
    path = root / relative
    if not path.is_relative_to(root) or path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f"expected a regular upstream file: {relative}")
    payload = path.read_bytes()
    if sha256(payload).hexdigest() != digest:
        raise ValueError(f"unexpected upstream revision or line endings: {relative}")
    return payload


def stages(source):
    source = source.resolve(strict=True)
    pins = json.loads((ROOT / "host-lock.json").read_text(encoding="utf-8"))["files"]
    paths = {Path(key).name: Path(key) for key in pins}
    if len(paths) != len(pins) or not all(path.is_relative_to(overlay.PREFIX) for path in paths.values()):
        raise ValueError("ambiguous host manifest")
    tree = {name: locked_source(source, path, pins[path.as_posix()]["source"])
            for name, path in paths.items()}

    def snapshot():
        return {path: tree[name] for name, path in paths.items()}

    for phase, module in (("display", overlay), ("trace", graphics_probe)):
        for path, (_, after) in module.revised_sources(source).items():
            if paths.get(path.name) != path:
                raise ValueError(f"unexpected change in {phase}: {path}")
            tree[path.name] = after
        yield phase, snapshot()

    for phase, modules in PHASES:
        for name in modules:
            apply = import_module(name).apply
            target = SINGLE.get(name)
            edits = {target: apply(tree[target])} if target else apply(tree.copy())
            if not edits or not edits.keys() <= tree.keys():
                raise ValueError(f"unexpected change in {name}")
            tree.update(edits)
        if phase == "movie":
            for path, payload in snapshot().items():
                if sha256(payload).hexdigest() != pins[path.as_posix()]["patched"]:
                    raise ValueError(f"final source mismatch: {path}")
        yield phase, snapshot()


def export(source, output):
    source = source.resolve(strict=True)
    if output is not None:
        output = output.resolve()
        if output.is_relative_to(source) or output.is_relative_to(ROOT):
            raise ValueError("choose a fresh directory outside both source trees")
    for phase, files in stages(source):
        print(f"{phase}: OK")
    if output is not None:
        output.mkdir(mode=0o700)
        for path, payload in files.items():
            target = output / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(payload)
    print(f"Verified {len(files)} host files. No APK, game data or device involved.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="pristine nx2android checkout root")
    parser.add_argument("--output", type=Path, help="new directory for just the changed sources")
    args = parser.parse_args()
    try:
        export(args.source, args.output)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
