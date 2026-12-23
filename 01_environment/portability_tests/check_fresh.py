"""Stage 00 v0.1.0. Recheck archived evidence in a user-reconnected CPU runtime."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

ANCHORS = {
    "20261223T175609Z_6aa45983ec": "169c9953fb02ded9fcb8197df243535cda71bf5bec1c412229e7de12307ae7c7",
    "20261223T180138Z_dc5e706b1a": "b67249b65c265efee88b9d786b04d422835c34e271f0ea7b7a81014ad546dc75",
}


def verified(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Hash mismatch: " + path.name)
    return data


def main():
    mount = Path("/content/drive")
    root = mount/"MyDrive/My_Projects/Repositories/FloodShift"
    scripts = root/"01_environment/portability_tests"
    if not mount.is_mount() or Path(__file__).resolve() != (scripts/"check_fresh.py").resolve():
        raise RuntimeError("Check Drive mount and script path")
    if os.getenv("COLAB_TPU_ADDR") or Path("/dev/nvidia0").exists():
        raise RuntimeError("Use CPU only")
    base = root/"11_verification/audit_reports/stage00"
    registry = root/"06_experiments/experiment_registry.jsonl"
    rows = list(map(json.loads, registry.read_bytes().splitlines()))
    for original, module in zip(ANCHORS, ("check_storage.py", "check_resume.py")):
        receipt = json.loads(verified(base/original/"receipt.json", ANCHORS[original]))
        if receipt not in rows or receipt["run_id"] != original:
            raise ValueError("Registry mismatch")
        verified(scripts/module, receipt["source_sha256"])
        files = {Path(p).name: verified(root/p, h) for p,h in receipt["artifacts"].items()}
    import check_resume as test
    from check_storage import ids, now, write, digest, uuid4
    if test.torch.cuda.is_available():
        raise RuntimeError("Use CPU only")
    test.torch.set_num_threads(1)
    test.torch.use_deterministic_algorithms(True)
    prior = ids(registry)
    start = now()
    run = start.strftime("%Y%m%dT%H%M%SZ_") + uuid4().hex[:10]
    out = base/run
    out.mkdir()
    errors = []
    try:
        with TemporaryDirectory() as tmp:
            work = Path(tmp)/original
            work.mkdir()
            for name, data in files.items():
                if name.endswith(".pt"):
                    write(work/name, data)
            try:
                test.recover(work, json.loads(files["hashes.json"]))
            finally:
                if (work/"comparison.json").exists():
                    write(out/"comparison.json", (work/"comparison.json").read_bytes())
    except Exception as exc:
        errors.append(type(exc).__name__)
        raise
    finally:
        end = now()
        record = dict(receipt, run_id=run, batch_id=run, scope="user_reconnected_cpu",
                      anchors=ANCHORS, versions=test.VERSIONS, source_sha256=digest(Path(__file__).read_bytes()),
                      recovery_sha256=test.SOURCE, start_utc=start.isoformat(), end_utc=end.isoformat(),
                      duration_seconds=(end-start).total_seconds(), errors=errors,
                      status="FAIL" if errors else "PASS",
                      artifacts={str(p.relative_to(root)):digest(p.read_bytes()) for p in out.iterdir()})
        line = test.encode(record)
        write(out/"receipt.json", line)
        test.require(ids(registry) == prior and run not in prior, "Registry changed")
        with registry.open("ab") as stream:
            stream.write(line)
        test.require(ids(registry) == prior | {run} and registry.read_bytes().endswith(line), "Registry readback")
        print(run, record["status"])


if __name__ == "__main__":
    main()
