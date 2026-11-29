#!/usr/bin/env python3
"""Injected local bytes, clock and process mocks; no HTTP or live approval."""
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).with_name("retrieve_btc.py")
spec = importlib.util.spec_from_file_location("btc_capture", SCRIPT)
btc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(btc)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now

    def time(self):
        return self.now + 1700000000

    def sleep(self, seconds):
        self.now += seconds


class Reply(io.BytesIO):
    def __init__(self, body=b'{"fixture":true}', code=200):
        super().__init__(body)
        self.code, self.headers = code, {"content-type": "application/json"}

    def geturl(self):
        return "mock://fixed"


class Checks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="btc-007a-mock-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.study = self.root / "study"
        self.capture_root = self.study / "capture"
        self.study.mkdir()
        self.capture_root.mkdir()
        self.folder = self.capture_root / "run-001"
        self.folder.mkdir()
        for name in ("raw", "intents"):
            (self.folder / name).mkdir()
        self.clock = Clock()
        self.identities = {key: "fixture" for key in ("approval_sha256", "config_sha256", "script_sha256", "manifest_sha256", "scientific_freeze_sha256")}
        self.run = dict(self.identities, start_mono=self.clock.monotonic(), start_wall=self.clock.time())
        self.manifest = {"requests": [{"id": f"mock-{i}", "url": "mock://fixed"} for i in range(6)]}
        self.roots = self.capture_root, self.study, self.root

    def perform(self, fetch):
        return btc.retrieve(self.folder, self.manifest, self.run, fetch, self.roots, self.clock)

    def receipts(self):
        return [json.loads(line) for line in (self.folder / "receipts.ndjson").read_bytes().splitlines()]

    def complete(self):
        btc.save_once(self.folder / "RUN.json", self.run)
        terminal = self.perform(lambda *_: Reply())
        btc.save_once(self.folder / "CONTROLLER_EXIT.json", dict(terminal, returncode=0))

    def test_success_and_spacing(self):
        sends = []
        def fetch(*_):
            sends.append(self.clock.monotonic())
            self.clock.sleep(0.01)
            return Reply()
        terminal = self.perform(fetch)
        self.assertEqual(terminal["reason"], "COMPLETED")
        self.assertEqual(terminal["reads"], 6)
        self.assertTrue(all(b - a >= 1.1 - 1e-9 for a, b in zip(sends, sends[1:])))
        self.assertEqual(len(self.receipts()), 6)
        self.assertTrue(all("recv_wall" in r and r["send_mono"] <= r["recv_mono"] for r in self.receipts()))

    def test_fsync_order_before_next_send(self):
        events, real_fsync, real_dirsync = [], btc.os.fsync, btc.sync_dir
        def fsync(fd):
            for name in ("raw/00.body", "receipts.ndjson"):
                path = self.folder / name
                if path.exists() and path.stat().st_ino == os.fstat(fd).st_ino:
                    events.append(name)
            real_fsync(fd)
        def dirsync(path):
            real_dirsync(path)
            if path in (self.folder, self.folder / "raw"):
                events.append("dir:" + path.name)
        calls = 0
        def fetch(*_):
            nonlocal calls
            calls += 1
            if calls == 2:
                body, receipt, directory = [max(i for i, e in enumerate(events) if e == s) for s in
                                            ("raw/00.body", "receipts.ndjson", "dir:run-001")]
                self.assertTrue(any(body < i < receipt for i, e in enumerate(events) if e == "dir:raw"))
                self.assertLess(receipt, directory)
            return Reply()
        with patch.object(btc.os, "fsync", fsync), patch.object(btc, "sync_dir", dirsync):
            self.assertEqual(self.perform(fetch)["reason"], "COMPLETED")

    def test_http_failure_no_retry(self):
        fetch = Mock(side_effect=lambda *_: Reply(b'{"error":"fixture"}', 500))
        self.assertEqual(self.perform(fetch)["reason"], "FIRST_RESPONSE_FAILURE")
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(self.receipts()[0]["status"], 500)
        self.assertTrue((self.folder / "raw/00.body").read_bytes())

    def test_redirect_no_follow(self):
        fetch = Mock(side_effect=lambda *_: Reply(b"redirect", 302))
        self.assertEqual(self.perform(fetch)["reason"], "FIRST_RESPONSE_FAILURE")
        self.assertEqual(fetch.call_count, 1)
        self.assertIsNone(btc.NoRedirect().redirect_request(None, None, 302, "Found", {}, "https://invalid.example"))

    def test_transport_failure(self):
        fetch = Mock(side_effect=OSError("mock transport failure"))
        self.assertEqual(self.perform(fetch)["reason"], "FIRST_RESPONSE_FAILURE")
        self.assertEqual(fetch.call_count, 1)
        self.assertFalse(self.receipts()[0]["eof"])

    def test_partial_read_preserved(self):
        class Partial(Reply):
            def read(self, n):
                if self.tell() > 0:
                    raise OSError("mock read interruption")
                return super().read(5)
        fetch = Mock(side_effect=lambda *_: Partial())
        self.assertEqual(self.perform(fetch)["reason"], "FIRST_RESPONSE_FAILURE")
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual((self.folder / "raw/00.body").read_bytes(), b'{"fix')
        self.assertEqual(self.receipts()[0]["raw_response_sha256"], btc.digest(b'{"fix'))

    def test_nonfinite_json(self):
        fetch = Mock(side_effect=lambda *_: Reply(b'{"fixture":NaN}'))
        self.assertEqual(self.perform(fetch)["reason"], "FIRST_RESPONSE_FAILURE")
        self.assertEqual(fetch.call_count, 1)
        self.assertFalse(self.receipts()[0]["json_parse_success"])

    def test_body_cap(self):
        fetch = Mock(return_value=Reply(b"x" * 11))
        with patch.dict(btc.LIMITS, body_bytes=10):
            self.assertEqual(self.perform(fetch)["reason"], "FIRST_RESPONSE_FAILURE")
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(self.receipts()[0]["saved_bytes"], 10)
        self.assertFalse(self.receipts()[0]["eof"])

    def test_total_cap(self):
        fetch = Mock(side_effect=lambda *_: Reply())
        with patch.dict(btc.LIMITS, body_bytes=50, total_bytes=33):
            terminal = self.perform(fetch)
        self.assertEqual(terminal["reason"], "FIRST_RESPONSE_FAILURE")
        self.assertEqual(terminal["bytes"], 33)
        self.assertEqual(fetch.call_count, 3)

    def test_pre_send_time_and_disk_guards(self):
        fetch = Mock()
        self.clock.sleep(120)
        self.assertEqual(self.perform(fetch)["reason"], "FIRST_RESPONSE_FAILURE")
        fetch.assert_not_called()
        with patch.object(btc.shutil, "disk_usage", return_value=type("Usage", (), {"free": 0})()):
            with self.assertRaisesRegex(RuntimeError, "DISK_GUARD"):
                btc.guard(self.run, self.roots, clock=self.clock)

    def test_acceptance_independent_gap_and_identities(self):
        self.complete()
        self.assertTrue(btc.verify_capture(self.folder, self.manifest, self.identities)["accepted"])
        bad = dict(self.identities, config_sha256="different")
        self.assertIn("RUN_IDENTITY_MISMATCH:config_sha256", btc.verify_capture(self.folder, self.manifest, bad)["problems"])
        recs = self.receipts()
        recs[1].update(send_mono=recs[0]["send_mono"] + 0.1, gap_start_s=1.1)
        (self.folder / "receipts.ndjson").write_bytes(b"".join(btc.canonical(r) + b"\n" for r in recs))
        problems = btc.verify_capture(self.folder, self.manifest, self.identities)["problems"]
        self.assertIn("ACTUAL_SPACING_OR_OVERLAP:1", problems)
        self.assertIn("REPORTED_GAP_MISMATCH:1", problems)

    def test_acceptance_recomputes_terminal_elapsed(self):
        self.complete()
        path = self.folder / "STOPPED.json"
        value = json.loads(path.read_text())
        value.update(end_mono=self.run["start_mono"] + 121, elapsed_mono_s=1)
        path.write_bytes(btc.canonical(value))
        problems = btc.verify_capture(self.folder, self.manifest, self.identities)["problems"]
        self.assertIn("STOPPED.json:MONOTONIC_ELAPSED_MISMATCH", problems)

    def test_cli_and_unapproved_hash_gates(self):
        before = (btc.HERE / "ONE_SHOT_CLAIM.json").exists()
        for mode in ("--preflight", "--run", "--worker"):
            args = [sys.executable, "-B", "-I", str(SCRIPT), mode, str(btc.HERE / "missing-mock.config.json"),
                    str(btc.HERE / "missing-mock.approval.json"), "0" * 64]
            if mode == "--worker":
                args.append(str(btc.HERE / "run-001"))
            result = subprocess.run(args, capture_output=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(b"Use --preflight", result.stderr)
        self.assertEqual((btc.HERE / "ONE_SHOT_CLAIM.json").exists(), before)
        config, approval = self.capture_root / "mock.config.json", self.capture_root / "mock.approval.json"
        config.write_text("{}")
        approval.write_text('{"approved_one_shot":false,"status":"UNAPPROVED_MOCK"}')
        with patch.object(btc, "HERE", self.capture_root), patch.object(btc, "STUDY", self.study):
            with self.assertRaisesRegex(RuntimeError, "APPROVAL_HASH_MISMATCH"):
                btc.preflight(config, approval, "0" * 64)
            with self.assertRaisesRegex(RuntimeError, "ROOT_REVIEWED_APPROVAL_REQUIRED"):
                btc.preflight(config, approval, btc.digest(approval.read_bytes()))

    def test_supervisor_timeout_owns_mock_child(self):
        other = self.capture_root / "supervisor-mock"
        other.mkdir()
        child = Mock(pid=12345)
        child.wait.side_effect = [subprocess.TimeoutExpired("mock-child", 120), -9]
        checked = dict(self.identities, manifest=self.manifest)
        with patch.object(btc, "HERE", other), patch.object(btc, "STUDY", self.study), patch.object(btc, "DATA_ROOT", self.root), \
             patch.object(btc, "preflight", return_value=checked), patch.object(btc.subprocess, "Popen", return_value=child) as popen:
            result = btc.supervise(other / "config", other / "approval", "fixture")
        child.kill.assert_called_once_with()
        self.assertEqual(child.wait.call_count, 2)
        self.assertLessEqual(child.wait.call_args_list[0].kwargs["timeout"], 120)
        self.assertFalse(result["accepted"])
        self.assertEqual(json.loads((other / "run-001/CONTROLLER_EXIT.json").read_text())["reason"], "EXTERNAL_TIMEOUT")
        self.assertEqual(popen.call_count, 1)

    def test_existing_claim_or_run_cannot_restart(self):
        checked = dict(self.identities, manifest=self.manifest)
        with patch.object(btc, "HERE", self.capture_root), patch.object(btc, "STUDY", self.study), patch.object(btc, "DATA_ROOT", self.root), \
             patch.object(btc, "preflight", return_value=checked), patch.object(btc.subprocess, "Popen") as popen:
            with self.assertRaisesRegex(RuntimeError, "RUN_DIRECTORY_ALREADY_EXISTS_NO_RESUME"):
                btc.supervise(self.capture_root / "config", self.capture_root / "approval", "fixture")
            fresh = self.capture_root / "claimed-mock"
            fresh.mkdir()
            (fresh / "ONE_SHOT_CLAIM.json").write_text("{}")
            with patch.object(btc, "HERE", fresh), self.assertRaises(FileExistsError):
                btc.supervise(fresh / "config", fresh / "approval", "fixture")
            popen.assert_not_called()


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Checks))
    print(json.dumps({"passed": result.wasSuccessful(), "checks": result.testsRun, "failures": len(result.failures),
                      "errors": len(result.errors), "network_GETs": 0, "local_injected_bytes_only": True,
                      "python_executable": sys.executable, "python_version": sys.version}, sort_keys=True))
    raise SystemExit(0 if result.wasSuccessful() else 1)
