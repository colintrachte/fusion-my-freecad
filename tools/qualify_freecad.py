"""Run the packaged FMF release through FreeCAD with disposable profiles."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

PROBE = Path(__file__).with_name("qualify_freecad.FCMacro")
FATAL_LOG = re.compile(
    r"Traceback \(most recent call last\)|Error calling Python override|"
    r"During initialization the error|Unhandled Base::Exception|"
    r"Access violation|Abnormal program termination|could not load the Qt platform plugin",
    re.IGNORECASE,
)


def run_probe(executable: Path, profile: Path, phase: str, timeout: int) -> dict:
    result_file = profile / f"{phase}.json"
    log_file = profile / f"{phase}.log"
    environment = {
        **os.environ,
        "FREECAD_USER_HOME": str(profile),
        "FREECAD_USER_DATA": str(profile),
        "FREECAD_USER_TEMP": str(profile),
        "FMF_QUALIFICATION_RESULT": str(result_file),
        "FMF_QUALIFICATION_PHASE": phase,
    }
    command = [
        str(executable),
        "--user-cfg",
        str(profile / "user.cfg"),
        "--system-cfg",
        str(profile / "system.cfg"),
        "--log-file",
        str(log_file),
        str(PROBE),
    ]
    try:
        with (profile / f"{phase}-console.log").open("wb") as stream:
            process = subprocess.run(
                command,
                cwd=profile,
                env=environment,
                stdout=stream,
                stderr=subprocess.STDOUT,
                timeout=timeout,
                check=False,
            )
        exit_code = process.returncode
    except subprocess.TimeoutExpired:
        exit_code = "timeout"
    if result_file.is_file():
        result = json.loads(result_file.read_text(encoding="utf-8"))
    else:
        result = {"passed": False, "error": "FreeCAD produced no probe result"}
    result["exitCode"] = exit_code
    result["fatalLog"] = (
        FATAL_LOG.findall(log_file.read_text(encoding="utf-8", errors="replace"))
        if log_file.is_file()
        else ["FreeCAD produced no log"]
    )
    result["passed"] = result.get("passed", False) and exit_code == 0 and not result["fatalLog"]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freecad", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--expect-version")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    executable = args.freecad.resolve(strict=True)
    archive = args.archive.resolve(strict=True)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="freecad-", dir=args.output_dir.resolve()))
    profile = run / "profile"
    profile.mkdir()
    report = {"archiveSha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "phases": {}}

    with ZipFile(archive) as package:
        if "FMF/InitGui.py" not in package.namelist():
            raise ValueError("The qualification archive must contain FMF/InitGui.py")
        package.extractall(profile / "Mod")
    report["phases"]["clean"] = run_probe(executable, profile, "clean", args.timeout)
    if report["phases"]["clean"]["passed"]:
        state_path = profile / "FMF-addon-state.json"
        baseline_path = profile / "FMF-Backups" / "baseline.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        sibling = run / "previous-profile"
        sibling.mkdir()
        original = sibling / "RibbonStructure.json"
        shutil.copyfile(profile / "RibbonUI_Data" / "RibbonStructure.json", original)
        before = original.read_bytes()
        state.update(packageVersion="0.0.0", backupRoot=str(sibling), ribbonHadExisting=True)
        baseline.update(backupRoot=str(sibling), ribbonHadExisting=True)
        state_path.write_text(json.dumps(state), encoding="utf-8")
        baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
        upgrade = run_probe(executable, profile, "upgrade", args.timeout)
        migrated = json.loads(state_path.read_text(encoding="utf-8"))
        sibling_unchanged = (
            list(sibling.iterdir()) == [original] and original.read_bytes() == before
        )
        backup = Path(migrated["backupRoot"]).resolve()
        copied_backup = backup / original.name
        restore_preserved = (
            backup.is_relative_to(profile / "FMF-Backups")
            and copied_backup.is_file()
            and copied_backup.read_bytes() == before
        )
        upgrade["siblingProfileUnchanged"] = sibling_unchanged
        upgrade["restoreBaselinePreserved"] = restore_preserved
        upgrade["passed"] = upgrade["passed"] and sibling_unchanged and restore_preserved
        report["phases"]["upgrade"] = upgrade

    for phase in report["phases"].values():
        if args.expect_version:
            phase["expectedVersion"] = args.expect_version
            phase["passed"] = phase["passed"] and phase.get("version") == args.expect_version
    report["passed"] = len(report["phases"]) == 2 and all(
        phase["passed"] for phase in report["phases"].values()
    )
    (run / "qualification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(run / "qualification.json")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
