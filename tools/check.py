"""Offline source checks. No network, SDK installation, game inputs or device required."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def verify_host():
    modules = ROOT / "ns/android/boot101"
    expected = set()
    for row in Path(__file__).with_name("host-modules.sha256").read_text().splitlines():
        digest, relative = row.split("  ")
        path = ROOT / relative
        if path.parent != modules or path.is_symlink() or sha256(path.read_bytes()).hexdigest() != digest:
            sys.exit(f"Frozen host module mismatch: {relative}")
        expected.add(path)
    if expected != {path for path in modules.glob("*.py") if not path.name.startswith("test_")}:
        sys.exit("Frozen module inventory mismatch")
    for path in (ROOT / "ns").rglob("*.py"):
        compile(path.read_bytes(), str(path.relative_to(ROOT)), "exec")
    print(f"Verified {len(expected)} host modules and Python syntax.", flush=True)
    subprocess.run([sys.executable, "-IB", "ns/android/boot101_package/test_turnip_assets.py"],
                   cwd=ROOT, check=True)


if __name__ == "__main__":
    verify_host()
