#!/usr/bin/env python3
"""Bounded, root-owned BTC raw-response capture; preparation is not approval.

No default config, approved freeze or claim is supplied. Root must create a config
containing manifest_file, scientific_freeze_file and limits=LIMITS below. Paths
are relative to this directory and must remain within the existing study.
The separately reviewed approval needs status ROOT_APPROVED_BTC_007A_CAPTURE,
approved_one_shot=true, and files mapping relative paths to SHA256, including
this script, that config, the manifest and the scientific freeze. The scientific
freeze's own file pins are also checked. Pass the approval's SHA256 explicitly.

--preflight CONFIG APPROVAL APPROVAL_SHA256 is read-only and makes no request.
--run CONFIG APPROVAL APPROVAL_SHA256 consumes the one-shot claim and manages
one foreground child for at most120s. --verify adds RUN_DIR and reads evidence.
There is no resume/retry/replacement mode. Exact byte caps without confirmed EOF
fail conservatively. JSON is checked syntactically only; no prices are analyzed.
"""
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
DATA_ROOT = STUDY.parent
LIMITS = {
    "reads": 6, "total_bytes": 2_000_000, "body_bytes": 400_000,
    "seconds": 120, "spacing_s": 1.1, "min_free_bytes": 5_000_000_000,
    "capture_root_bytes": 5_000_000, "study_bytes": 25_000_000,
    "data_root_bytes": 250_000_000,
}
REQUESTS_SHA256 = "f15a83a6ab1a89a24078ca5b6a4b0878a14e7dc6fb6edfa6d4b7946693194697"
ORIGIN = "https://api.exchange.coinbase.com"
REDACT = {"set-cookie", "authorization", "proxy-authorization"}


def strict_json(data: bytes):
    def reject(value):
        raise ValueError("NONFINITE_JSON_CONSTANT:" + value)
    return json.loads(data, parse_constant=reject)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def stamp(clock=time) -> dict:
    mono, wall = clock.monotonic(), clock.time()
    return {"mono": mono, "wall": wall,
            "utc": datetime.datetime.fromtimestamp(wall, datetime.timezone.utc).isoformat()}


def sync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def mkdir_once(path: Path) -> None:
    path.mkdir()
    sync_dir(path)
    sync_dir(path.parent)


def save_once(path: Path, value) -> None:
    with path.open("xb") as handle:
        handle.write(canonical(value) + b"\n")
        handle.flush()
        os.fsync(handle.fileno())
    sync_dir(path.parent)


def append_receipt(folder: Path, receipt: dict) -> None:
    with (folder / "receipts.ndjson").open("ab") as handle:
        handle.write(canonical(receipt) + b"\n")
        handle.flush()
        os.fsync(handle.fileno())
    sync_dir(folder)


def tree_bytes(folder: Path) -> int:
    return sum(path.stat().st_size for path in folder.rglob("*") if path.is_file())


def elapsed(run: dict, clock=time) -> float:
    return max(clock.monotonic() - run["start_mono"], clock.time() - run["start_wall"])


def guard(run: dict, roots: tuple, reserve: int = 0, clock=time) -> None:
    capture_root, study, data_root = roots
    if shutil.disk_usage(data_root).free < LIMITS["min_free_bytes"] + reserve:
        raise RuntimeError("DISK_GUARD")
    if "expected_parent_pid" in run and os.getppid() != run["expected_parent_pid"]:
        raise RuntimeError("OWN_SUPERVISOR_LOST")
    for path, key in ((capture_root, "capture_root_bytes"), (study, "study_bytes"), (data_root, "data_root_bytes")):
        if tree_bytes(path) + reserve > LIMITS[key]:
            raise RuntimeError(key.upper() + "_GUARD")
    if elapsed(run, clock) >= LIMITS["seconds"]:
        raise RuntimeError("TIME_CAP")


def within_study(path: Path) -> Path:
    result = path.resolve()
    if not result.is_relative_to(STUDY):
        raise RuntimeError("PATH_OUTSIDE_STUDY")
    return result


def checked_files(folder: Path, files: dict) -> None:
    if not isinstance(files, dict) or not files:
        raise RuntimeError("EMPTY_FREEZE")
    for name, pin in files.items():
        path = within_study(folder / name)
        if not isinstance(pin, str) or digest(path.read_bytes()) != pin:
            raise RuntimeError("FREEZE_HASH_MISMATCH:" + name)


def preflight(config_path: Path, approval_path: Path, approval_sha256: str) -> dict:
    config_path, approval_path = within_study(config_path), within_study(approval_path)
    if config_path.parent != HERE or approval_path.parent != HERE:
        raise RuntimeError("ROOT_CONFIG_AND_APPROVAL_REQUIRED_IN_CAPTURE_ROOT")
    approval_bytes = approval_path.read_bytes()
    if len(approval_sha256) != 64 or digest(approval_bytes) != approval_sha256:
        raise RuntimeError("APPROVAL_HASH_MISMATCH")
    approval = strict_json(approval_bytes)
    if approval.get("status") != "ROOT_APPROVED_BTC_007A_CAPTURE" or approval.get("approved_one_shot") is not True:
        raise RuntimeError("ROOT_REVIEWED_APPROVAL_REQUIRED")
    config = strict_json(config_path.read_bytes())
    if config.get("limits") != LIMITS:
        raise RuntimeError("LIMITS_CHANGED")
    manifest_path = within_study(HERE / config["manifest_file"])
    scientific_path = within_study(HERE / config["scientific_freeze_file"])
    required = {str(path.relative_to(STUDY)) for path in
                (Path(__file__).resolve(), config_path, manifest_path, scientific_path)}
    files = approval.get("files", {})
    covered = {str(within_study(HERE / name).relative_to(STUDY)) for name in files}
    if not required <= covered:
        raise RuntimeError("APPROVAL_MISSING_SCRIPT_CONFIG_MANIFEST_OR_SCIENTIFIC_FREEZE")
    checked_files(HERE, files)
    scientific = strict_json(scientific_path.read_bytes())
    checked_files(scientific_path.parent, scientific.get("files", {}))
    manifest = strict_json(manifest_path.read_bytes())
    if manifest.get("allowed_origins") != [ORIGIN]:
        raise RuntimeError("WRONG_ORIGIN")
    if digest(canonical(manifest.get("requests"))) != REQUESTS_SHA256 or len(manifest["requests"]) != LIMITS["reads"]:
        raise RuntimeError("EXACT_SIX_FROZEN_REQUEST_OBJECTS_REQUIRED")
    expected = {key: LIMITS[key] for key in ("reads", "total_bytes", "body_bytes", "seconds", "spacing_s")}
    if any(manifest.get("limits", {}).get(key) != value for key, value in expected.items()):
        raise RuntimeError("MANIFEST_CAPS_CHANGED")
    if manifest.get("limits", {}).get("retries") != 0:
        raise RuntimeError("RETRIES_FORBIDDEN")
    return {"manifest": manifest, "config_path": str(config_path), "approval_path": str(approval_path),
            "approval_sha256": approval_sha256, "config_sha256": digest(config_path.read_bytes()),
            "manifest_sha256": digest(manifest_path.read_bytes()),
            "scientific_freeze_sha256": digest(scientific_path.read_bytes()),
            "script_sha256": digest(Path(__file__).read_bytes())}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def capture(folder: Path, item: dict, index: int, run: dict, totals: dict,
            fetch, roots: tuple, clock=time) -> dict:
    receipt = {"index": index, "id": item["id"], "url": item["url"], "method": "GET",
               "status": None, "response_url": None, "headers": {}, "bytes": 0,
               "eof": False, "error": None, "json_parse_success": False,
               "body_file": f"raw/{index:02d}.body", "original_historical_receipt": False,
               "send_utc": None, "send_wall": None, "send_mono": None, "gap_start_s": None}
    save_once(folder / "intents" / f"{index:02d}.json", receipt)
    response, raw = None, folder / receipt["body_file"]
    try:
        with raw.open("xb") as handle:
            sync_dir(raw.parent)
            guard(run, roots, min(LIMITS["body_bytes"], LIMITS["total_bytes"] - totals["bytes"]) + 200_000, clock)
            if totals["last_start"] is not None:
                clock.sleep(max(0, totals["last_start"] + LIMITS["spacing_s"] - clock.monotonic()))
            guard(run, roots, 200_000, clock)
            if totals["reads"] >= LIMITS["reads"]:
                raise RuntimeError("READ_CAP")
            now = stamp(clock)
            receipt.update(send_utc=now["utc"], send_wall=now["wall"], send_mono=now["mono"])
            receipt["gap_start_s"] = None if totals["last_start"] is None else now["mono"] - totals["last_start"]
            totals["last_start"], totals["reads"] = now["mono"], totals["reads"] + 1
            response = fetch(item["url"], min(15, LIMITS["seconds"] - elapsed(run, clock)))
            receipt.update(status=response.code, response_url=response.geturl(),
                           headers={k.lower(): str(v)[:2048] for k, v in list(response.headers.items())[:64] if k.lower() not in REDACT},
                           redacted_header_names=[k.lower() for k in response.headers if k.lower() in REDACT])
            while True:
                guard(run, roots, 200_000, clock)
                limit = min(65_536, LIMITS["body_bytes"] - receipt["bytes"], LIMITS["total_bytes"] - totals["bytes"])
                if limit <= 0:
                    raise RuntimeError("BYTE_CAP_WITHOUT_CONFIRMED_EOF")
                chunk = response.read(limit)
                if not chunk:
                    receipt["eof"] = True
                    break
                if len(chunk) > limit:
                    raise RuntimeError("READER_EXCEEDED_REQUESTED_CAP")
                receipt["bytes"] += len(chunk)
                totals["bytes"] += len(chunk)
                handle.write(chunk)
                handle.flush()
                os.fsync(handle.fileno())
            handle.flush()
            os.fsync(handle.fileno())
        sync_dir(raw.parent)
        if receipt["status"] != 200 or receipt["response_url"] != item["url"]:
            raise RuntimeError("HTTP_OR_REDIRECT_FAILURE")
        strict_json(raw.read_bytes())
        receipt["json_parse_success"] = True
    except Exception as error:
        receipt["error"] = {"class": type(error).__name__, "message": str(error)[:300]}
    finally:
        if response is not None:
            try:
                response.close()
            except OSError as error:
                receipt["error"] = receipt["error"] or {"class": type(error).__name__, "message": str(error)[:300]}
        if raw.exists():
            with raw.open("rb") as handle:
                os.fsync(handle.fileno())
            sync_dir(raw.parent)
        now = stamp(clock)
        receipt.update(recv_utc=now["utc"], recv_wall=now["wall"], recv_mono=now["mono"],
                       saved_bytes=raw.stat().st_size if raw.exists() else 0,
                       raw_response_sha256=digest(raw.read_bytes()) if raw.exists() else None)
        receipt["accepted_raw_json"] = receipt["error"] is None and receipt["json_parse_success"] and receipt["saved_bytes"] == receipt["bytes"]
        append_receipt(folder, receipt)
    return receipt


def retrieve(folder: Path, manifest: dict, run: dict, fetch, roots: tuple, clock=time) -> dict:
    totals = {"reads": 0, "bytes": 0, "last_start": None}
    reason = "COMPLETED"
    for index, item in enumerate(manifest["requests"]):
        receipt = capture(folder, item, index, run, totals, fetch, roots, clock)
        if not receipt["accepted_raw_json"]:
            reason = "FIRST_RESPONSE_FAILURE"
            break
    now = stamp(clock)
    terminal = {"reason": reason, "reads": totals["reads"], "bytes": totals["bytes"],
                "elapsed_mono_s": now["mono"] - run["start_mono"], "elapsed_s": elapsed(run, clock),
                "end_mono": now["mono"], "end_wall": now["wall"], "utc": now["utc"],
                "no_retry": True, "financial_outcomes_computed": False}
    save_once(folder / "STOPPED.json", terminal)
    return terminal


def worker(config: Path, approval: Path, approval_sha256: str, folder: Path) -> None:
    checked = preflight(config, approval, approval_sha256)
    if folder.resolve() != HERE / "run-001":
        raise RuntimeError("FIXED_RUN_DIRECTORY_REQUIRED")
    run = strict_json((folder / "RUN.json").read_bytes())
    if os.getppid() != run["supervisor_pid"] or run["approval_sha256"] != approval_sha256:
        raise RuntimeError("OWN_SUPERVISOR_REQUIRED")
    run["expected_parent_pid"] = run["supervisor_pid"]
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    def fetch(url, timeout):
        request = urllib.request.Request(url, method="GET", headers={"Accept": "application/json", "Accept-Encoding": "identity", "User-Agent": "root-btc-007a-capture/1.0"})
        try:
            return opener.open(request, timeout=max(0.001, timeout))
        except urllib.error.HTTPError as error:
            return error
    retrieve(folder, checked["manifest"], run, fetch, (HERE, STUDY, DATA_ROOT))


def verify_capture(folder: Path, manifest: dict, identities: dict) -> dict:
    problems, recs = [], []
    run = strict_json((folder / "RUN.json").read_bytes())
    for key in ("approval_sha256", "config_sha256", "script_sha256", "manifest_sha256", "scientific_freeze_sha256"):
        if key not in identities or run.get(key) != identities[key]:
            problems.append("RUN_IDENTITY_MISMATCH:" + key)
    try:
        recs = [strict_json(line) for line in (folder / "receipts.ndjson").read_bytes().splitlines() if line.strip()]
    except (OSError, ValueError) as error:
        problems.append("RECEIPTS_UNREADABLE:" + type(error).__name__)
    if len(recs) != LIMITS["reads"]:
        problems.append("NOT_EXACTLY_SIX_RECEIPTS")
    total, previous = 0, None
    for index, receipt in enumerate(recs):
        if index >= len(manifest["requests"]):
            problems.append("EXTRA_RECEIPT")
            break
        item = manifest["requests"][index]
        want = {"index": index, "id": item["id"], "url": item["url"], "method": "GET", "status": 200,
                "response_url": item["url"], "eof": True, "error": None, "json_parse_success": True,
                "accepted_raw_json": True, "body_file": f"raw/{index:02d}.body"}
        if any(receipt.get(key) != value for key, value in want.items()):
            problems.append(f"RECEIPT_FIELDS:{index}")
        raw = folder / f"raw/{index:02d}.body"
        try:
            body = raw.read_bytes()
            size = len(body)
            if not size == receipt.get("bytes") == receipt.get("saved_bytes") or digest(body) != receipt.get("raw_response_sha256"):
                problems.append(f"BODY_IDENTITY:{index}")
            strict_json(body)
            total += size
            if size > LIMITS["body_bytes"]:
                problems.append(f"BODY_CAP:{index}")
        except (OSError, ValueError) as error:
            problems.append(f"BODY_UNREADABLE:{index}:{type(error).__name__}")
        numeric = [receipt.get(key) for key in ("send_mono", "recv_mono", "send_wall", "recv_wall")]
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in numeric):
            problems.append(f"TIMESTAMPS:{index}")
            continue
        send, recv = numeric[:2]
        if not run["start_mono"] <= send <= recv <= run["start_mono"] + LIMITS["seconds"]:
            problems.append(f"MONOTONIC_BOUNDS:{index}")
        if previous is not None:
            gap = send - previous["send_mono"]
            if gap < LIMITS["spacing_s"] - 1e-9 or send < previous["recv_mono"]:
                problems.append(f"ACTUAL_SPACING_OR_OVERLAP:{index}")
            if not isinstance(receipt.get("gap_start_s"), (int, float)) or abs(receipt["gap_start_s"] - gap) > 1e-6:
                problems.append(f"REPORTED_GAP_MISMATCH:{index}")
        previous = receipt
    if total > LIMITS["total_bytes"]:
        problems.append("TOTAL_BYTE_CAP")
    previous_terminal = None
    for filename in ("STOPPED.json", "CONTROLLER_EXIT.json"):
        try:
            value = strict_json((folder / filename).read_bytes())
            end, reported = value.get("end_mono"), value.get("elapsed_mono_s")
            valid_times = all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
                              for x in (end, reported))
            if valid_times:
                actual = end - run["start_mono"]
                if not 0 <= actual <= LIMITS["seconds"] or abs(actual - reported) > 1e-6:
                    problems.append(filename + ":MONOTONIC_ELAPSED_MISMATCH")
                if previous is not None and end < previous["recv_mono"]:
                    problems.append(filename + ":BEFORE_LAST_RECEIPT")
                if previous_terminal is not None and end < previous_terminal:
                    problems.append(filename + ":BEFORE_WORKER_TERMINAL")
                previous_terminal = end
            else:
                problems.append(filename + ":INVALID_MONOTONIC_TIMES")
            if value.get("reason") != "COMPLETED" or not valid_times:
                problems.append(filename + ":NOT_COMPLETED_WITHIN_CAP")
            if filename == "STOPPED.json" and (value.get("reads") != LIMITS["reads"] or value.get("bytes") != total):
                problems.append("TERMINAL_COUNTS")
            if filename == "CONTROLLER_EXIT.json" and value.get("returncode") != 0:
                problems.append("CHILD_EXIT")
        except (OSError, ValueError):
            problems.append(filename + ":MISSING_OR_INVALID")
    return {"accepted": not problems, "problems": problems, "reads": len(recs), "bytes": total,
            "monotonic_timestamps_recomputed": True, "gap_field_alone_trusted": False,
            "financial_outcomes_computed": False}


def supervise(config: Path, approval: Path, approval_sha256: str) -> dict:
    start = stamp()
    checked = preflight(config, approval, approval_sha256)
    run = {"start_utc": start["utc"], "start_mono": start["mono"], "start_wall": start["wall"],
           "supervisor_pid": os.getpid(), "timeout_s": LIMITS["seconds"],
           "python_executable": sys.executable, "python_version": sys.version,
           "approval_sha256": approval_sha256, "config_sha256": checked["config_sha256"], "script_sha256": checked["script_sha256"],
           "manifest_sha256": checked["manifest_sha256"], "scientific_freeze_sha256": checked["scientific_freeze_sha256"]}
    guard(run, (HERE, STUDY, DATA_ROOT), LIMITS["total_bytes"] + 1_000_000)
    folder = HERE / "run-001"
    if folder.exists():
        raise RuntimeError("RUN_DIRECTORY_ALREADY_EXISTS_NO_RESUME")
    save_once(HERE / "ONE_SHOT_CLAIM.json", run)
    mkdir_once(folder)
    mkdir_once(folder / "raw")
    mkdir_once(folder / "intents")
    save_once(folder / "RUN.json", run)
    child = None
    reason, code, controller_error = "CONTROLLER_FAILURE", None, None
    try:
        child = subprocess.Popen([sys.executable, "-B", "-I", str(Path(__file__).resolve()), "--worker", str(config), str(approval), approval_sha256, str(folder)])
        code = child.wait(timeout=max(0, LIMITS["seconds"] - elapsed(run)))
        reason = "COMPLETED" if code == 0 else "CHILD_FAILURE"
    except subprocess.TimeoutExpired:
        child.kill()
        code = child.wait()
        reason = "EXTERNAL_TIMEOUT"
    except BaseException as error:
        if child is not None and child.poll() is None:
            child.kill()
            code = child.wait()
        controller_error = {"class": type(error).__name__, "message": str(error)[:300]}
    finally:
        now = stamp()
        controller = {"reason": reason, "child_pid": None if child is None else child.pid,
                      "returncode": code, "elapsed_mono_s": now["mono"] - run["start_mono"],
                      "elapsed_s": elapsed(run), "end_mono": now["mono"], "end_wall": now["wall"],
                      "utc": now["utc"], "own_child_only": True, "partial_evidence_preserved": True, "no_retry": True,
                      "error": controller_error}
        save_once(folder / "CONTROLLER_EXIT.json", controller)
        if not (folder / "STOPPED.json").exists():
            save_once(folder / "STOPPED.json", dict(controller, reads=None, bytes=None,
                      interrupted_attempts_not_reconstructed=True))
    acceptance = verify_capture(folder, checked["manifest"], checked)
    save_once(folder / "CAPTURE_ACCEPTANCE.json", acceptance)
    return acceptance


def main(argv: list) -> None:
    if len(argv) == 5 and argv[1] in ("--preflight", "--run"):
        config, approval, pin = Path(argv[2]).resolve(), Path(argv[3]).resolve(), argv[4]
        if argv[1] == "--preflight":
            checked = preflight(config, approval, pin)
            print(json.dumps({"preflight_passed": True, "network_GETs": 0,
                              "script_sha256": checked["script_sha256"], "runtime": sys.version,
                              "python_executable": sys.executable}, sort_keys=True))
        else:
            result = supervise(config, approval, pin)
            print(json.dumps(result, sort_keys=True))
            if not result["accepted"]:
                raise SystemExit(1)
    elif len(argv) == 6 and argv[1] == "--worker":
        worker(Path(argv[2]).resolve(), Path(argv[3]).resolve(), argv[4], Path(argv[5]).resolve())
    elif len(argv) == 6 and argv[1] == "--verify":
        checked = preflight(Path(argv[2]).resolve(), Path(argv[3]).resolve(), argv[4])
        folder = Path(argv[5]).resolve()
        if folder != HERE / "run-001":
            raise RuntimeError("FIXED_RUN_DIRECTORY_REQUIRED")
        result = verify_capture(folder, checked["manifest"], checked)
        print(json.dumps(result, sort_keys=True))
        if not result["accepted"]:
            raise SystemExit(1)
    else:
        raise SystemExit("Use --preflight CONFIG APPROVAL SHA256, --run CONFIG APPROVAL SHA256, or --verify CONFIG APPROVAL SHA256 RUN_DIR")


if __name__ == "__main__":
    main(sys.argv)
