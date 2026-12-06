"""Create a compact, deterministic FreeCAD add-on archive."""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fmf_common import RUNTIME_MODULES  # noqa: E402
from tools.check_repository_privacy import tracked_files  # noqa: E402
from tools.check_ribbon_transition_contract import (  # noqa: E402
    validate as validate_ribbon_transition,
)
from tools.validate_release_metadata import package_version  # noqa: E402

PACKAGE_NAME = "FMF"
PACKAGE_METADATA_FILES = (
    "package.xml",
    "LICENSE",
    "docs/legal/third-party-notices.md",
    "docs/history/changelog.md",
    "README.md",
    "docs/user-manual/installation.md",
    # The install guide tells users to recover with this macro after removing the
    # add-on, so it has to travel inside the archive.
    "tools/RestoreFMF.FCMacro",
)
PACKAGE_FILES = RUNTIME_MODULES + PACKAGE_METADATA_FILES
PACKAGE_DIRECTORIES = ("Resources", "bundled-addons")
BINARY_SUFFIXES = {".png", ".qm"}


def package_sources(*, development: bool = False) -> list[Path]:
    # A dev install builds this archive. Refuse to package the known Sketcher-exit
    # corruption even when the caller skipped the test suite.
    validate_ribbon_transition()
    paths = [ROOT / relative for relative in PACKAGE_FILES]
    for relative in PACKAGE_DIRECTORIES:
        directory = ROOT / relative
        if not directory.is_dir():
            raise FileNotFoundError(f"Required package directory is missing: {directory}")
        paths.extend(
            path
            for path in directory.rglob("*")
            if path.is_file()
            and "__pycache__" not in path.parts
            and path.suffix not in {".pyc", ".pyo"}
        )
    missing = [path for path in paths if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            "Required package files are missing: " + ", ".join(map(str, missing))
        )

    if not development:
        try:
            tracked = set(tracked_files(ROOT))
        except (OSError, subprocess.CalledProcessError) as error:
            raise RuntimeError(
                "Release builds require a Git checkout. Use --development for a local build."
            ) from error
        untracked = sorted(
            path.relative_to(ROOT).as_posix() for path in paths if path not in tracked
        )
        if untracked:
            raise RuntimeError(
                "Refusing to package untracked git files:\n  "
                + "\n  ".join(untracked[:10])
                + (f"\n  ...and {len(untracked) - 10} more" if len(untracked) > 10 else "")
                + "\nStage release assets, or use --development for a local build."
            )

    return sorted(set(paths), key=lambda path: path.relative_to(ROOT).as_posix())


def package_bytes(source: Path) -> bytes:
    """Return deterministic contents regardless of the checkout's line endings."""
    content = source.read_bytes()
    if source.suffix.lower() not in BINARY_SUFFIXES:
        content = content.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return content


def write_archive(output: Path, sources: list[Path]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    # Stored entries avoid platform-specific zlib output, making the release
    # byte-for-byte reproducible across Windows, macOS, and Linux.
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        for source in sources:
            relative = source.relative_to(ROOT).as_posix()
            info = zipfile.ZipInfo(f"{PACKAGE_NAME}/{relative}", date_time=(2026, 8, 1, 0, 0, 0))
            info.create_system = 3
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, package_bytes(source))


def verify_archive(output: Path, sources: list[Path]) -> None:
    expected = {f"{PACKAGE_NAME}/{path.relative_to(ROOT).as_posix()}" for path in sources}
    with zipfile.ZipFile(output) as archive:
        actual = set(archive.namelist())
        if actual != expected:
            raise RuntimeError(f"Archive contents differ from package inputs: {actual ^ expected}")
        bad = archive.testzip()
        if bad:
            raise RuntimeError(f"Archive CRC check failed for {bad}")
        required = {
            f"{PACKAGE_NAME}/InitGui.py",
            f"{PACKAGE_NAME}/package.xml",
            f"{PACKAGE_NAME}/bundled-addons/FreeCAD-Ribbon/InitGui.py",
            f"{PACKAGE_NAME}/bundled-addons/SearchBar/InitGui.py",
        }
        if not required.issubset(actual):
            raise RuntimeError("Archive is missing one or more FreeCAD runtime entry points")


def build(output_dir: Path, *, development: bool = False) -> Path:
    version = package_version(ROOT)
    sources = package_sources(development=development)
    output = output_dir.resolve() / f"{PACKAGE_NAME}-{version}.zip"
    checksum = output.with_suffix(output.suffix + ".sha256")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        staged = Path(temp) / output.name
        write_archive(staged, sources)
        verify_archive(staged, sources)
        digest = hashlib.sha256(staged.read_bytes()).hexdigest()
        staged_checksum = Path(temp) / checksum.name
        staged_checksum.write_text(f"{digest}  {output.name}\n", encoding="ascii")
        staged.replace(output)
        staged_checksum.replace(checksum)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--development", action="store_true", help="Allow unstaged package assets")
    parser.add_argument("--print-path", action="store_true", help="Print only the built ZIP path")
    args = parser.parse_args()
    output = build(args.output_dir, development=args.development)
    if args.print_path:
        print(output)
    else:
        print(f"Created {output} ({output.stat().st_size / 1024 / 1024:.2f} MiB).")
        checksum = output.with_suffix(output.suffix + ".sha256")
        print(f"SHA-256: {checksum.read_text(encoding='ascii').split()[0]}")


if __name__ == "__main__":
    main()
