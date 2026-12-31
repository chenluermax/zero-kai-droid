"""Run the portable host tests at their original patch boundaries."""

import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from replay_host import MODULES, locked_source, stages


SUITES = {
    "display": ("graphics_probe",),
    "trace": ("present_stats", "draw_inputs"),
    "inputs": ("missing_vs", "program_binding", "texture_initial"),
    "onepad": ("draw_values", "vertex_values", "texture_values"),
    "values": ("clear_values", "facing_trial", "linear_values", "pass_stats"),
    "facing": ("turnip_driver", "audio_output"),
    "turnip": ("turnip_audio",),
    "voice": ("host_pad", "movie_convert"),
    "playcheck": ("dock_facing", "ui_facing", "clear_layer"),
    "displayfix": ("title_facing", "menu_bind"),
    "menu": ("map_program",),
    "map": ("wait_layout", "load_ui", "load_texture", "load_strip", "load_pool", "load_sample"),
    "wait": ("load_view", "load_history"),
    "thumb": ("movie_demand", "movie_tiles"),
}


def run(source, scratch):
    source = source.resolve(strict=True)
    phases = dict(stages(source))
    support = {}
    for row in Path(__file__).with_name("test-inputs.sha256").read_text().splitlines():
        digest, name = row.split("  ")
        path = Path("nxnative/dm") / name
        support[path] = locked_source(source, path, digest)
    finished = set()
    for phase, suites in SUITES.items():
        target = scratch / phase
        for path, payload in (support | phases[phase]).items():
            output = target / path
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("xb") as stream:
                stream.write(payload)
        host = target / "nxnative/dm"
        android = host / "android"
        nvn = host / "gfx/nvn"
        arguments = {
            "graphics_probe": [source, target],
            "present_stats": [android / "gfx_vk_present.c"],
            "missing_vs": [android / "gfx_vk_exec_draws.inc"],
            "program_binding": [nvn],
            "texture_initial": [host],
            "turnip_audio": [android, scratch / "facing/nxnative/dm/android"],
            "map_program": [nvn],
            "wait_layout": [nvn],
            "movie_demand": [host],
        }
        for name in suites:
            script = MODULES / f"test_{name}.py"
            command = [sys.executable, "-B", "-s", "-E", script, *arguments.get(name, [android])]
            result = subprocess.run(command, cwd=target, text=True, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, timeout=90)
            if result.returncode or "skipped=" in result.stdout or "Ran 0 tests" in result.stdout:
                sys.exit(f"{phase}/{name} failed:\n{result.stdout}")
            print(f"{phase}/{name}: OK", flush=True)
            finished.add(script)
    if finished != set(MODULES.glob("test_*.py")):
        sys.exit("test inventory mismatch")
    print(f"Passed {len(finished)} host suites")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="the upstream tree pinned by host-lock.json")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="zero-host-") as temporary:
        run(args.source, Path(temporary))
