"""Stage 00 private CPU replay v0.1.0. Expects verified files in a temporary folder."""
import json
import os
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
from hashlib import sha256

start = datetime.now(timezone.utc)
rid = start.strftime("%Y%m%dT%H%M%SZ_") + uuid4().hex[:10]
base = Path(__file__).parent
meta = json.loads((base/"meta.json").read_text())
folder = base/meta["run_id"]
report = dict(run_id=rid, stage="00", platform="Kaggle", device="cpu",
              start_utc=start.isoformat(), status="FAIL", source_run=folder.name,
              route="private notebook import", origin=meta, workload_type="infrastructure",
              wrapper_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
try:
    import check_resume as t
    if t.torch.cuda.is_available() or Path("/dev/nvidia0").exists() or os.getenv("TPU_NAME"):
        raise RuntimeError("Select CPU")
    t.torch.set_num_threads(1)
    t.torch.use_deterministic_algorithms(True)
    report["runtime"] = t.VERSIONS
    hashes = meta["hashes"]
    if t.SOURCE != meta["source"] or t.CONFIG != meta["config"]:
        raise ValueError("Source or configuration mismatch")
    if t.VERSIONS == meta["versions"]:
        t.recover(folder, hashes)
        report["status"] = "PASS"
    else:
        # Preserve strict recovery's version rule. This separate diagnostic never grants PASS.
        report["reason"] = "Runtime versions differ from Colab"
        fixture = t.load(folder/"fixture.pt", hashes["fixture.pt"])
        ref = t.load(folder/"reference.pt", hashes["reference.pt"])
        metrics = report["diagnostic"] = {}
        def compare(key, a, b):
            a, b = t.torch.as_tensor(a), t.torch.as_tensor(b)
            delta = (a-b).abs()
            metrics[key] = dict(max_abs=delta.max().item(),
                max_rel=(delta/b.abs().clamp_min(1e-6)).max().item(),
                close=t.torch.allclose(a, b, rtol=1e-5, atol=1e-6))
        for role in ("best.pt", "latest.pt"):
            ck = t.load(folder/role, hashes[role])
            t.require(ck["run"] == folder.name and ck["source"] == t.SOURCE and
                      ck["versions"] == meta["versions"] and ck["config"] == t.CONFIG
                      and ck["step"] == 2, "checkpoint identity")
            state = t.setup(999)
            model, opt, sch = state
            model.load_state_dict(ck["model"])
            compare(role, model(fixture[0]).detach(), ck["prediction"])
        sch.load_state_dict(ck["scheduler"])
        opt.load_state_dict(ck["optimizer"])
        t.random.setstate(ck["python_rng"])
        t.np.random.set_state(ck["numpy_rng"])
        t.torch.set_rng_state(ck["torch_rng"])
        actual = t.reference(state, fixture)
        for key in ("before", "after", "loss", "params"):
            compare(key, actual[key], ref[key])
        for key in ("epoch", "steps", "draws", "lr"):
            metrics[key] = dict(expected=ref[key], observed=actual[key], close=actual[key] == ref[key])
        if all(m["close"] for m in metrics.values()):
            report["status"] = "PARTIAL"
except Exception as exc:
    report["error"] = type(exc).__name__
    print(type(exc).__name__, str(exc)[:160])
finally:
    if (folder/"comparison.json").exists():
        report["comparison"] = json.loads((folder/"comparison.json").read_text())
    report["end_utc"] = datetime.now(timezone.utc).isoformat()
    path = Path("/kaggle/working")/f"stage00_{rid}.json"
    data = json.dumps(report, sort_keys=True, indent=2).encode()
    with path.open("xb") as f:
        f.write(data)
    if path.read_bytes() != data:
        raise IOError("Receipt mismatch")
    print(report["status"], path.name, sha256(data).hexdigest())
