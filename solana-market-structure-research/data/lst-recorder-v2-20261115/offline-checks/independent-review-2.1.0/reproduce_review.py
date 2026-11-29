#!/usr/bin/env python3
"""Reproduce two recorder 2.1.0 review fixtures with fake clocks and fake HTTP only.

Recovered from the inline audit executed on 2026-11-15. Creates a fresh temporary
directory; never runs the production recorder CLI or the full mocked test suite.
"""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import tempfile


SOURCE_HASHES = {
    "lst_recorder_v2_1_0.py": "70c72296f6ba51efa367cc056e9e7cce695d4a8952da74aeb6f90c4ea71472e7",
    "verify_run_v2_1_0.py": "7e38f7ce294463bedd256f530594af1c37fd5d9e88589a5bb633e58656322f15",
    "test_recorder_v2_1_0.py": "f9979f59b1b20ec16f449e8ec9695ea4fccb4a187e99e5c6fc5ccb18f31a1c69",
    "clock-coverage-calibration-rule-v2.md": "532e220942acd7a9d63cab30eca16ce319ce8728623b4191d348b4e2e54196b5",
    "clock-coverage-calibration-rule-v2.json": "7e7b92010a14a61ffb061088f1e66a75cb538b383aa41ebad4f32a2ef78f84ae",
    "pilot-dq-003-native.PROPOSED.md": "49f7409a0f8e640bff271be3819d39c1bea2f5819f33d7d255442c98f53d5054",
    "pilot-dq-003-native.PROPOSED.config.json": "27b6a639602ac5be7a65d1bb6e9e30164bd3d989d2981f10a4a62141ade32076",
}


def write_json(path: Path, value: object) -> None:
    with path.open("x") as handle:
        handle.write(json.dumps(value, indent=2, sort_keys=True) + "\n")


def reproduce(source_dir: Path) -> Path:
    for name, expected in SOURCE_HASHES.items():
        if hashlib.sha256((source_dir / name).read_bytes()).hexdigest() != expected:
            raise SystemExit(f"Source hash mismatch: {name}")

    helper = runpy.run_path(str(source_dir / "test_recorder_v2_1_0.py"), run_name="audit_fixture")
    recorder_module = helper["R"]

    class MissingClockSource(recorder_module.Recorder):
        def build_request(self, task):
            spec = super().build_request(task)
            if task["label"] == "clock_blocktime":
                self.clock_src["seq"] = -1
            return spec

    class SlowCalibrationSync(recorder_module.Recorder):
        def preflight(self):
            append = self.journal.append

            def delayed_append(record):
                written = append(record)
                if record["kind"] == "calibration":
                    self.clock.w.advance(125)
                return written

            self.journal.append = delayed_append
            return super().preflight()

    scratch = Path(tempfile.mkdtemp(prefix="lst-v2-1-0-review-reproduction-"))
    cases = []
    for name, recorder_class in (
        ("missing_clock_source", MissingClockSource),
        ("slow_calibration_sync", SlowCalibrationSync),
    ):
        reason, verifier, _, _ = helper["run_case"](
            name, str(scratch), recorder_cls=recorder_class
        )
        run_dir = scratch / name / "runs" / "r1"
        stopped = json.loads((run_dir / "STOPPED.json").read_text())
        verifier_path = scratch / name / "verifier-report.json"
        write_json(verifier_path, verifier)
        cases.append({
            "case": name,
            "run_dir": str(run_dir),
            "verifier_report": str(verifier_path),
            "reason": reason,
            "verdict": verifier["verdict"],
            "problems": verifier["problems"],
            "false_checks": [key for key, value in verifier["checks"].items() if not value],
            "reads": verifier["run"]["reads"],
            "collection_reads": verifier["run"]["collection_reads"],
            "elapsed_mono_s": stopped["elapsed_mono_s"],
            "total_elapsed_mono_s": stopped["total_elapsed_mono_s"],
        })

    report_path = scratch / "review-report.json"
    write_json(report_path, {
        "scope": "Two fake-clock, fake-HTTP fixtures only; no public requests or real sleep",
        "source_dir": str(source_dir),
        "source_sha256": SOURCE_HASHES,
        "cases": cases,
    })
    return report_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    print(reproduce(args.source_dir.resolve()))


if __name__ == "__main__":
    main()
