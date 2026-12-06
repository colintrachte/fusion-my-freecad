#!/usr/bin/env python3
"""Offline validation entry point for the FreeCAD add-on package.

The checks themselves live in `tests/` as a pytest suite so they can fail
individually and assert on behaviour rather than on the text of the source. This
script stays as the documented one-command entry point.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from tools.build_addon_package import package_bytes, package_sources
from tools.validate_release_metadata import package_version

ROOT = Path(__file__).resolve().parent


def main() -> int:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", str(ROOT / "tests"), "-q"],
        cwd=str(ROOT),
        stdin=subprocess.DEVNULL,
    )
    if result.returncode != 0:
        return result.returncode

    total = sum(len(package_bytes(path)) for path in package_sources(development=True))
    version = package_version(ROOT)
    print(
        "VALID: self-contained add-on {}; {:.1f} MiB unpacked".format(version, total / 1024 / 1024)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
