"""Offline host and guide checks. No network, game inputs or device required."""

import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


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


def verify_guide(android_jar):
    guide = ROOT / "ns/android/guide"
    subprocess.run([sys.executable, "-B", "-s", "-E", "-m", "unittest", "discover",
                    "-s", "ns/android/guide/tests", "-p", "test_*.py"], cwd=ROOT, check=True)
    compiler = ["javac", "-proc:none", "--release", "8", "-encoding", "UTF-8", "-Xlint:all", "-Werror"]
    with TemporaryDirectory(prefix="zero-guide-") as temporary:
        tests = Path(temporary) / "tests"
        sources = [guide / f"Guide{name}.java" for name in ("Book", "Route", "Navigation", "Zoom")]
        cases = sorted((guide / "tests").glob("Guide*Test.java"))
        subprocess.run([*compiler, "-d", tests, *sources, *cases], check=True)
        for case in cases:
            subprocess.run(["java", "-Xmx96m", "-cp", tests, f"org.nx2a.guide.{case.stem}"], check=True)
        if android_jar is not None:
            classes = Path(temporary) / "android"
            subprocess.run([*compiler, "-classpath", android_jar.resolve(strict=True), "-d", classes,
                            *sorted(guide.glob("Guide*.java"))], check=True)
            print("Android reader compilation: OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--android-jar", type=Path, help="also compile against SDK 34 android.jar")
    args = parser.parse_args()
    verify_host()
    verify_guide(args.android_jar)
