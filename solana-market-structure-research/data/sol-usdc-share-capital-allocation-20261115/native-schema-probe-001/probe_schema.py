#!/usr/bin/env python3
"""One-shot public JSON schema probe. No URLs are supplied by this script.

Live use requires a reviewed manifest and an approved freeze pinning this script,
the config and manifest. --mock-write-check uses local bytes in a fresh temp folder.
"""
import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = Path(__file__).resolve().parent
LIMITS = {"reads": 2, "total_bytes": 5_000_000, "body_bytes": 3_000_000,
          "seconds": 120, "spacing_s": 1.1, "min_free_bytes": 5_000_000_000,
          "study_bytes": 15_000_000}
REDACT = {"set-cookie", "authorization", "proxy-authorization"}


def utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save_once(path: Path, value: object) -> None:
    with path.open("xb") as handle:
        handle.write((json.dumps(value, indent=2, sort_keys=True) + "\n").encode())
        handle.flush()
        os.fsync(handle.fileno())
    sync_dir(path.parent)


def append_receipt(folder: Path, receipt: dict) -> None:
    with (folder / "receipts.ndjson").open("ab") as handle:
        handle.write((json.dumps(receipt, sort_keys=True) + "\n").encode())
        handle.flush()
        os.fsync(handle.fileno())
    sync_dir(folder)


def tree_bytes(folder: Path) -> int:
    return sum(path.stat().st_size for path in folder.rglob("*") if path.is_file())


def elapsed(run: dict) -> float:
    return max(time.monotonic() - run["start_mono"], time.time() - run["start_wall"])


def guard(run: dict, study: Path, reserve: int = 0) -> None:
    if shutil.disk_usage(study).free < LIMITS["min_free_bytes"]:
        raise RuntimeError("DISK_GUARD")
    if tree_bytes(study) + reserve > LIMITS["study_bytes"]:
        raise RuntimeError("STUDY_SIZE_GUARD")
    if elapsed(run) >= LIMITS["seconds"]:
        raise RuntimeError("TIME_CAP")


def kind(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    return "object" if isinstance(value, dict) else "array"


def shape(value: object, depth: int = 0) -> dict:
    result = {"type": kind(value)}
    if depth >= 5:
        return dict(result, depth_limited=True)
    if isinstance(value, dict):
        keys = sorted(value)
        result.update(key_count=len(keys), keys={key: shape(value[key], depth + 1) for key in keys[:64]}, omitted_keys=max(0, len(keys) - 64))
    elif isinstance(value, list):
        result.update(rows=len(value), item_types=sorted({kind(item) for item in value}))
        if value:
            result["first_item_shape"] = shape(value[0], depth + 1)
    return result


def timestamp(value: object) -> tuple | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
        for unit, divisor in (("seconds", 1), ("milliseconds", 1_000), ("microseconds", 1_000_000), ("nanoseconds", 1_000_000_000)):
            seconds = number / divisor
            if 946684800 <= seconds < 4102444800:
                return seconds, unit
    except (ValueError, TypeError):
        pass
    if isinstance(value, str):
        try:
            parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=datetime.timezone.utc)
            return parsed.timestamp(), "ISO8601 (UTC assumed when absent)"
        except ValueError:
            pass
    return None


def schema_only(value: object) -> dict:
    arrays, times = {}, {}
    def walk(item, location="$", field=""):
        if field.lower() in {"date", "time", "timestamp", "updatedat", "updated_at"}:
            parsed = timestamp(item)
            stat = times.setdefault(location, {"observations": 0, "unparsed": 0, "min_epoch_s": None, "max_epoch_s": None, "units": set()})
            stat["observations"] += 1
            if parsed is None:
                stat["unparsed"] += 1
            else:
                seconds, unit = parsed
                stat["units"].add(unit)
                stat["min_epoch_s"] = seconds if stat["min_epoch_s"] is None else min(stat["min_epoch_s"], seconds)
                stat["max_epoch_s"] = seconds if stat["max_epoch_s"] is None else max(stat["max_epoch_s"], seconds)
        if isinstance(item, dict):
            for key, child in item.items():
                walk(child, location + "." + key, key)
        elif isinstance(item, list):
            stat = arrays.setdefault(location, {"arrays": 0, "min_rows": len(item), "max_rows": len(item)})
            stat["arrays"] += 1
            stat["min_rows"] = min(stat["min_rows"], len(item))
            stat["max_rows"] = max(stat["max_rows"], len(item))
            for child in item:
                walk(child, location + "[]")
    walk(value)
    for stat in times.values():
        stat["units"] = sorted(stat["units"])
        for key in ("min_epoch_s", "max_epoch_s"):
            seconds = stat[key]
            stat[key.replace("epoch_s", "utc")] = None if seconds is None else datetime.datetime.fromtimestamp(seconds, datetime.timezone.utc).isoformat()
    return {"shape": shape(value), "array_row_counts": arrays, "timestamp_coverage": times,
            "timestamp_qualification": "Syntactic field-name/unit interpretation only; not source semantics or historical release-time evidence"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def preflight(config_path: Path, freeze_path: Path) -> dict:
    freeze = json.loads(freeze_path.read_text())
    if freeze.get("approved_one_shot") is not True:
        raise RuntimeError("ROOT_REVIEWED_FREEZE_REQUIRED")
    config = json.loads(config_path.read_text())
    manifest_path = HERE / config["manifest_file"]
    required = {Path(__file__).name, str(config_path.relative_to(HERE)), str(manifest_path.relative_to(HERE))}
    if not required <= set(freeze["files"]):
        raise RuntimeError("FREEZE_MISSING_SCRIPT_CONFIG_OR_MANIFEST")
    for name, digest in freeze["files"].items():
        file = (HERE / name).resolve()
        if not file.is_relative_to(HERE) or sha(file.read_bytes()) != digest:
            raise RuntimeError("FREEZE_HASH_MISMATCH")
    if config["limits"] != LIMITS:
        raise RuntimeError("LIMITS_CHANGED")
    manifest = json.loads(manifest_path.read_text())
    if not 1 <= len(manifest["requests"]) <= LIMITS["reads"]:
        raise RuntimeError("VERIFIED_EXACT_URLS_REQUIRED")
    if len({row["id"] for row in manifest["requests"]}) != len(manifest["requests"]):
        raise RuntimeError("DUPLICATE_REQUEST_ID")
    for row in manifest["requests"]:
        url = urllib.parse.urlsplit(row["url"])
        if url.scheme != "https" or url.username or url.password or url.fragment or url.port not in (None, 443):
            raise RuntimeError("PUBLIC_HTTPS_ONLY")
        if "https://" + url.netloc not in manifest["allowed_origins"]:
            raise RuntimeError("ORIGIN_NOT_REVIEWED")
        if any(key.lower() in {"api_key", "apikey", "authorization", "access_token", "signature"} for key in urllib.parse.parse_qs(url.query)):
            raise RuntimeError("AUTH_URL_FORBIDDEN")
    return manifest


def capture(folder: Path, item: dict, index: int, run: dict, totals: dict, fetch, study: Path) -> tuple:
    receipt = {"index": index, "id": item["id"], "url": item["url"], "method": "GET", "status": None,
               "headers": {}, "bytes": 0, "eof": False, "error": None, "json_parse_success": False,
               "body_file": f"raw/{index:02d}.body", "original_historical_receipt": False}
    save_once(folder / "intents" / f"{index:02d}.json", receipt)
    response, summary = None, None
    raw = folder / receipt["body_file"]
    try:
        with raw.open("xb") as handle:
            guard(run, study, min(LIMITS["body_bytes"], LIMITS["total_bytes"] - totals["bytes"]) + 1_100_000)
            if totals["last_start"] is not None:
                time.sleep(max(0, totals["last_start"] + LIMITS["spacing_s"] - time.monotonic()))
            if elapsed(run) >= LIMITS["seconds"] or totals["reads"] >= LIMITS["reads"]:
                raise RuntimeError("FINAL_PRESEND_CAP")
            receipt.update(send_utc=utc(), send_wall=time.time(), send_mono=time.monotonic())
            receipt["gap_start_s"] = None if totals["last_start"] is None else receipt["send_mono"] - totals["last_start"]
            totals["last_start"] = receipt["send_mono"]
            totals["reads"] += 1
            response = fetch(item["url"], min(15, LIMITS["seconds"] - elapsed(run)))
            receipt.update(status=response.code, response_url=response.geturl(), headers={k.lower(): v for k, v in response.headers.items() if k.lower() not in REDACT},
                           redacted_header_names=[k.lower() for k in response.headers if k.lower() in REDACT])
            while True:
                if elapsed(run) >= LIMITS["seconds"]:
                    raise RuntimeError("TIME_CAP_DURING_BODY")
                limit = min(65_536, LIMITS["body_bytes"] - receipt["bytes"], LIMITS["total_bytes"] - totals["bytes"])
                if limit <= 0:
                    raise RuntimeError("BODY_OR_TOTAL_CAP_REACHED_WITHOUT_EOF")
                chunk = response.read(limit)
                if not chunk:
                    receipt["eof"] = True
                    break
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
        value = json.loads(raw.read_bytes())
        receipt["json_parse_success"] = True
        summary = schema_only(value)
        if len(json.dumps(summary).encode()) > 500_000:
            raise RuntimeError("SCHEMA_SUMMARY_SIZE_CAP")
    except Exception as error:
        receipt["error"] = {"class": type(error).__name__, "message": str(error)[:300]}
    finally:
        if response is not None:
            response.close()
        if raw.exists():
            with raw.open("rb") as handle:
                os.fsync(handle.fileno())
            sync_dir(raw.parent)
        receipt.update(recv_utc=utc(), recv_mono=time.monotonic(), saved_bytes=raw.stat().st_size if raw.exists() else 0,
                       raw_response_sha256=sha(raw.read_bytes()) if raw.exists() else None)
        receipt["accepted_schema"] = receipt["error"] is None and receipt["json_parse_success"] and receipt["saved_bytes"] == receipt["bytes"]
        append_receipt(folder, receipt)
    return receipt, summary


def worker(config: Path, freeze: Path, folder: Path) -> None:
    manifest = preflight(config, freeze)
    run = json.loads((folder / "RUN.json").read_text())
    if os.getppid() != run["supervisor_pid"]:
        raise RuntimeError("OWN_SUPERVISOR_REQUIRED")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    def fetch(url, timeout):
        request = urllib.request.Request(url, method="GET", headers={"Accept": "application/json", "Accept-Encoding": "identity", "User-Agent": "native-schema-probe/1.0"})
        try:
            return opener.open(request, timeout=max(0.001, timeout))
        except urllib.error.HTTPError as error:
            return error
    totals = {"reads": 0, "bytes": 0, "last_start": None}
    summaries, reason = [], "COMPLETED"
    for index, item in enumerate(manifest["requests"]):
        receipt, summary = capture(folder, item, index, run, totals, fetch, HERE.parent)
        if not receipt["accepted_schema"]:
            reason = "FIRST_RESPONSE_FAILURE"
            break
        summaries.append({"id": item["id"], "schema": summary})
    save_once(folder / "schema-summary.json", {"source_schema_only": True, "financial_values_summarized": False, "responses": summaries})
    save_once(folder / "STOPPED.json", {"reason": reason, "reads": totals["reads"], "bytes": totals["bytes"], "elapsed_s": elapsed(run), "utc": utc(), "no_retry": True})


def supervise(config: Path, freeze: Path) -> None:
    preflight(config, freeze)
    run = {"start_utc": utc(), "start_mono": time.monotonic(), "start_wall": time.time(), "supervisor_pid": os.getpid(), "timeout_s": LIMITS["seconds"]}
    guard(run, HERE.parent)
    save_once(HERE / "ONE_SHOT_CLAIM.json", run)
    folder = HERE / "run-001"
    folder.mkdir()
    (folder / "raw").mkdir()
    (folder / "intents").mkdir()
    save_once(folder / "RUN.json", run)
    child = subprocess.Popen([sys.executable, "-B", "-I", str(Path(__file__).resolve()), "--worker", str(config), str(freeze), str(folder)])
    try:
        code = child.wait(timeout=max(0, LIMITS["seconds"] - elapsed(run)))
        save_once(folder / "CONTROLLER_EXIT.json", {"child_pid": child.pid, "returncode": code, "elapsed_s": elapsed(run), "utc": utc()})
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()
        save_once(folder / "EXTERNAL_TIMEOUT.json", {"child_pid": child.pid, "elapsed_s": elapsed(run), "utc": utc(), "partial_evidence_preserved": True, "no_retry": True})


def mock_write_check() -> None:
    folder = Path(tempfile.mkdtemp(prefix="native-schema-probe-mock-"))
    (folder / "raw").mkdir()
    (folder / "intents").mkdir()
    run = {"start_mono": time.monotonic(), "start_wall": time.time()}
    totals = {"reads": 0, "bytes": 0, "last_start": None}
    class Reply(io.BytesIO):
        code, headers = 200, {"content-type": "application/json"}
        def geturl(self):
            return "mock://local-bytes"
    item = {"id": "local-mock", "url": "mock://local-bytes"}
    valid = b'{"rows":[{"date":1704067200,"measurement":"DO_NOT_REPORT_VALUE"}]}'
    first, summary = capture(folder, item, 0, run, totals, lambda *_: Reply(valid), folder)
    second, _ = capture(folder, item, 1, run, totals, lambda *_: Reply(b"not json"), folder)
    mock_config, mock_freeze = folder / "mock-config.json", folder / "unapproved-freeze.json"
    save_once(mock_config, {})
    save_once(mock_freeze, {"approved_one_shot": False})
    command = [sys.executable, "-B", "-I", str(Path(__file__).resolve()), "--worker", str(mock_config), str(mock_freeze), str(folder)]
    child = subprocess.run(command, capture_output=True, text=True, timeout=10)
    worker_cli_pass = child.returncode != 0 and "ROOT_REVIEWED_FREEZE_REQUIRED" in child.stderr and "Use --mock-write-check" not in child.stderr
    checks = {"valid_json_parse": first["json_parse_success"] is True, "invalid_json_distinct_from_raw_capture": second["json_parse_success"] is False and second["raw_response_sha256"] == sha(b"not json"),
              "raw_readback_hash": first["raw_response_sha256"] == sha(valid), "two_durable_receipts": len((folder / "receipts.ndjson").read_text().splitlines()) == 2,
              "non_timestamp_value_not_in_schema": "DO_NOT_REPORT_VALUE" not in json.dumps(summary), "local_bytes_only": True,
              "exact_worker_argv_reaches_preflight_not_usage": worker_cli_pass}
    report = {"checks": checks, "passed": all(checks.values()), "scratch_dir": str(folder), "network_GETs": 0, "source_schema_only": True,
              "worker_cli_check": {"argv": command, "script_argv_length": 5, "returncode": child.returncode, "stderr_last_line": child.stderr.strip().splitlines()[-1], "network_GETs": 0}}
    save_once(folder / "mock-report.json", report)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    if sys.argv[1:] == ["--mock-write-check"]:
        mock_write_check()
    elif len(sys.argv) == 5 and sys.argv[1] == "--worker":
        worker(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), Path(sys.argv[4]).resolve())
    elif len(sys.argv) == 4 and sys.argv[1] == "--run":
        supervise(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    else:
        raise SystemExit("Use --mock-write-check, or after root freeze: --run CONFIG FREEZE")
