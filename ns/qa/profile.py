"""Validation shared by the Android manifest and archive readers."""

import re
import stat
from pathlib import Path


SHA256 = re.compile(r"[0-9a-f]{64}")


class CheckError(Exception):
    def __init__(self, code, location, detail, *, missing=False):
        super().__init__(detail)
        self.code = code
        self.location = str(location)
        self.missing = missing


def require(condition, code, location, detail):
    if not condition:
        raise CheckError(code, location, detail)


def checked_path(path, *, directory=False, code="invalid_path"):
    """Check every path component without following symlinks."""
    path = Path(path).absolute()
    require(".." not in path.parts, code, path, "parent traversal")
    for part in (*reversed(path.parents), path):
        try:
            mode = part.lstat().st_mode
        except FileNotFoundError as error:
            raise CheckError("missing_evidence", part, "path is absent", missing=True) from error
        expected_type = stat.S_ISDIR if directory or part != path else stat.S_ISREG
        require(expected_type(mode), code, part, "unexpected file type or symlink")
    return path
