"""FloodShift 0.1.0: single-writer Stage 00 storage probe."""
import hashlib
import json
import os
import platform
import shutil
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo


def now():
    return datetime.now(timezone.utc)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, data):
    with path.open("xb") as out:
        out.write(data)
    if path.read_bytes() != data:
        raise IOError(path.name)


def ids(path):
    if not path.exists():
        return set()
    raw = path.read_bytes()
    if raw and not raw.endswith(b"\n"):
        raise ValueError("Incomplete registry")
    records = [json.loads(line) for line in raw.splitlines()]
    keys = {row["run_id"] for row in records}
    if len(keys) != len(records) or any(row["schema"] != 1 for row in records):
        raise ValueError("Duplicate or incompatible registry")
    return keys


def probe(root, scratch, host, versions):
    start = now()
    run = start.strftime("%Y%m%dT%H%M%SZ_") + uuid4().hex[:10]
    registry = root / "06_experiments/experiment_registry.jsonl"
    previous = ids(registry)
    folder = root / "11_verification/audit_reports/stage00" / run
    folder.mkdir(parents=True, exist_ok=False)
    artifacts = {}

    def save(name, obj):
        data = obj if isinstance(obj, bytes) else (json.dumps(obj, sort_keys=True)+"\n").encode()
        path = folder / name
        write(path, data)
        artifacts[str(path.relative_to(root))] = digest(data)
        return digest(data)

    config = save("config.json", dict(version="0.1.0", fixture="sentinel-v1", run=run))
    save("versions.json", versions)
    save("manifest.json", sorted(p.name for p in root.iterdir()
                                 if not p.name.startswith(".") and p.is_dir()))
    save("storage.json", dict(utc=start.isoformat(), ist=start.astimezone(
        ZoneInfo("Asia/Kolkata")).isoformat(), local_free_bytes=shutil.disk_usage(scratch).free,
        mount_free_bytes=shutil.disk_usage(root).free, account_quota="UNKNOWN",
        **host))
    data = ("FloodShift sentinel v1 " + run + "\n").encode()
    expected = dict(bytes=len(data), sha256=digest(data))
    save("expected.json", expected)
    path = folder / "sentinel.txt"
    with path.open("xb") as out:
        out.write(data)
    actual = path.read_bytes()
    observed = dict(bytes=len(actual), sha256=digest(actual))
    artifacts[str(path.relative_to(root))] = observed["sha256"]
    status = "PASS" if observed == expected else "FAIL"
    entries = []
    for name, result, want, got, evidence in [
        ("same_session", status, expected, observed, "sentinel.txt"),
        ("fresh_session", "UNVERIFIED", expected, None, "expected.json"),
        ("drive_quota", "UNVERIFIED", "account quota in bytes", "UNKNOWN", "storage.json")
    ]:
        entries.append(json.dumps(dict(check=name, status=result, expected=want,
            observed=got, timestamp=now().isoformat(), evidence=str((folder/evidence).relative_to(root)))))
    save("checks.jsonl", ("\n".join(entries)+"\n").encode())
    end = now()
    record = dict(schema=1, run_id=run, batch_id=run, stage="00", workload_type="infrastructure",
        platform=host["platform"], device="cpu", seed="N/A", fixture="sentinel-v1",
        source_sha256=digest(Path(__file__).read_bytes()), config_sha256=config,
        dataset_revision="N/A", split_id="N/A", start_utc=start.isoformat(),
        end_utc=end.isoformat(), duration_seconds=(end-start).total_seconds(),
        status=status, scope="same_session", artifacts=artifacts,
        errors=[] if status == "PASS" else ["sentinel mismatch"])
    line = (json.dumps(record, sort_keys=True)+"\n").encode()
    if ids(registry) != previous or run in previous:
        raise RuntimeError("Registry changed")
    write(folder / "receipt.json", line)
    with registry.open("ab") as out:
        out.write(line)
    if ids(registry) != previous | {run} or not registry.read_bytes().endswith(line):
        raise IOError("Registry readback failed")
    print(run, status, expected)
    if status != "PASS":
        raise IOError("Sentinel mismatch")


if __name__ == "__main__":
    mount = Path("/content/drive")
    root = mount / "MyDrive/My_Projects/Repositories/FloodShift"
    if not mount.is_mount() or Path(__file__).resolve() != root.resolve() / "01_environment/portability_tests/check_storage.py":
        raise RuntimeError("Check Drive mount and script location")
    import torch
    import psutil
    if torch.cuda.is_available() or os.getenv("COLAB_TPU_ADDR") or Path("/dev/nvidia0").exists():
        raise RuntimeError("Use CPU only")
    probe(root, Path("/content"), dict(platform="Colab", os=platform.system(),
          cpu_count=os.cpu_count(), available_ram_bytes=psutil.virtual_memory().available),
          dict(python=platform.python_version(), torch=torch.__version__, psutil=psutil.__version__))
