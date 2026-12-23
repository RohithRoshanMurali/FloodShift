"""Stage 00 synthetic CPU recovery, v0.1.0. Run once per new test."""
import io
import json
import platform
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
import torch
from torch import nn
from check_storage import digest, ids, now, uuid4, write

VERSION = "0.1.0"
SEED = 42
CONFIG = dict(seed=SEED, fixture="toy6-v1", split="synthetic-fixed", version=VERSION,
              rtol=1e-5, atol=1e-6, relative_floor=1e-6, steps=2)
SOURCE = digest(Path(__file__).read_bytes())
VERSIONS = dict(torch=str(torch.__version__), numpy=str(np.__version__), python=platform.python_version())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encode(obj):
    return (json.dumps(obj, sort_keys=True) + "\n").encode()


def save(path, obj):
    stream = io.BytesIO()
    torch.save(obj, stream)
    data = stream.getvalue()
    write(path, data)
    return digest(data)


def load(path, expected):
    data = path.read_bytes()
    require(digest(data) == expected, path.name)
    return torch.load(io.BytesIO(data), map_location="cpu", weights_only=True)


def network(channels=6):
    return nn.Sequential(nn.Conv2d(channels, 4, 3, padding=1), nn.ReLU(), nn.Conv2d(4, 3, 1)).cpu().float()


def setup(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    model = network()
    opt = torch.optim.AdamW(model.parameters(), lr=0.01)
    return model, opt, torch.optim.lr_scheduler.StepLR(opt, step_size=1, gamma=0.5)


def masked(z, y):
    if not (y != 255).any():
        return None
    return nn.functional.cross_entropy(z, y, ignore_index=255)


def update(state, x, y):
    model, opt, scheduler = state
    require(x.device.type == "cpu" and x.dtype == torch.float32, "input")
    old = nn.utils.parameters_to_vector(model.parameters()).detach().clone()
    opt.zero_grad(set_to_none=True)
    z = model(x)
    require(z.shape == (1, 3, 16, 16), "logit dimensions")
    loss = masked(z, y)
    require(loss is not None and torch.isfinite(loss), "loss")
    loss.backward()
    grad = torch.cat([p.grad.flatten() for p in model.parameters()])
    require(torch.isfinite(grad).all() and grad.abs().max() > 0, "gradient")
    opt.step()
    scheduler.step()
    params = nn.utils.parameters_to_vector(model.parameters()).detach()
    require(torch.isfinite(params).all() and not torch.equal(old, params), "update")
    require(all(v.device.type == "cpu" for s in opt.state.values()
                for v in s.values() if torch.is_tensor(v)), "optimizer device")
    return loss.item()


def reference(state, fixture):
    model, opt, sch = state
    x, y, nxt, labels = fixture
    draws = [random.random(), float(np.random.rand()), torch.rand(1).item()]
    before = model(x).detach()
    lr = opt.param_groups[0]["lr"]
    loss = update(state, nxt, labels)
    return dict(before=before, after=model(x).detach(), loss=loss, draws=draws,
                params=nn.utils.parameters_to_vector(model.parameters()).detach(),
                lr=[lr, opt.param_groups[0]["lr"]], epoch=sch.last_epoch,
                steps=[int(v["step"].item()) for v in opt.state.values()])


def prepare(folder):
    state = setup(SEED)
    model, opt, sch = state
    require(network(4)(torch.zeros(1, 4, 16, 16)).shape == (1, 3, 16, 16), "four channels")
    x = torch.randn(1, 6, 16, 16)
    y = torch.tensor([0, 1, 2, 255]).repeat(64).reshape(1, 16, 16)
    fixture = (x, y, torch.randn_like(x), y.roll(1, 2))
    z = model(x).detach()
    changed = z.clone()
    changed[:, 0][y == 255] = 100
    require(torch.equal(masked(z, y), masked(changed, y)), "ignore mask")
    require(masked(z, torch.full_like(y, 255)) is None, "empty mask")
    hashes = {"fixture.pt": save(folder/"fixture.pt", fixture)}
    best, history = float("inf"), []
    for step in (1, 2):
        loss = update(state, x, y)
        val = masked(model(fixture[2]), fixture[3]).item()
        require(np.isfinite(val), "synthetic validation")
        history.append([loss, val])
        improved = val < best
        best = min(best, val)
        rng = np.random.get_state()
        payload = dict(model=model.state_dict(), optimizer=opt.state_dict(), scheduler=sch.state_dict(),
                       scaler="N/A", step=step, best=best, history=history, seed=SEED,
                       config=CONFIG, run=folder.name, versions=VERSIONS, source=SOURCE,
                       python_rng=random.getstate(), torch_rng=torch.get_rng_state(),
                       numpy_rng=(rng[0], rng[1].tolist(), *rng[2:]), prediction=model(x).detach())
        name = f"step{step}.pt"
        hashes[name] = save(folder/name, payload)
        if improved:
            best_name = name
    for role, name in (("best.pt", best_name), ("latest.pt", "step2.pt")):
        write(folder/role, (folder/name).read_bytes())
        hashes[role] = hashes[name]
    hashes["reference.pt"] = save(folder/"reference.pt", reference(state, fixture))
    return hashes


def recover(folder, hashes):
    fixture = load(folder/"fixture.pt", hashes["fixture.pt"])
    ref = load(folder/"reference.pt", hashes["reference.pt"])
    metrics = {}
    def compare(key, actual, expected):
        a, b = torch.as_tensor(actual), torch.as_tensor(expected)
        delta = (a-b).abs()
        metrics[key] = dict(max_abs=delta.max().item(),
                            max_rel=(delta/b.abs().clamp_min(1e-6)).max().item(),
                            close=torch.allclose(a, b, rtol=1e-5, atol=1e-6))
    for role in ("best.pt", "latest.pt"):
        ck = load(folder/role, hashes[role])
        require(ck["source"] == SOURCE and ck["versions"] == VERSIONS and
                ck["config"] == CONFIG and ck["run"] == folder.name, "identity")
        state = setup(999)
        model, opt, sch = state
        model.load_state_dict(ck["model"])
        compare(role, model(fixture[0]).detach(), ck["prediction"])
        metrics[role]["step"] = ck["step"]
        if role == "best.pt":
            best_step = ck["step"]
    require(ck["step"] == 2 and best_step == 1 + int(np.argmin([v for _, v in ck["history"]])), "step")
    sch.load_state_dict(ck["scheduler"])
    opt.load_state_dict(ck["optimizer"])
    random.setstate(ck["python_rng"])
    np.random.set_state(ck["numpy_rng"])
    torch.set_rng_state(ck["torch_rng"])
    actual = reference(state, fixture)
    for key in ("before", "after", "loss", "params"):
        compare(key, actual[key], ref[key])
    for key in ("epoch", "steps", "draws", "lr"):
        metrics[key] = dict(expected=ref[key], observed=actual[key], close=actual[key] == ref[key])
    write(folder/"comparison.json", encode(metrics))
    require(all(m["close"] for m in metrics.values()), "comparison failed")


def main():
    mount = Path("/content/drive")
    root = mount/"MyDrive/My_Projects/Repositories/FloodShift"
    require(mount.is_mount() and Path(__file__).resolve() == root.resolve() /
            "01_environment/portability_tests/check_resume.py", "Drive path")
    require(not torch.cuda.is_available() and not Path("/dev/nvidia0").exists(), "CPU required")
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    base = root/"11_verification/audit_reports/stage00"
    sentinel = base/"20261223T175609Z_6aa45983ec/sentinel.txt"
    require(digest(sentinel.read_bytes()) == "ebfe1ef80d132601a23f104605683ad5d73f685013cc1d2bef1fbb368689d0d9", "sentinel")
    if len(sys.argv) > 1:
        recover(base/sys.argv[1], json.loads(sys.argv[2]))
        return
    registry = root/"06_experiments/experiment_registry.jsonl"
    prior = ids(registry)
    start = now()
    run = start.strftime("%Y%m%dT%H%M%SZ_") + uuid4().hex[:10]
    folder = base/run
    folder.mkdir()
    write(folder/"config.json", encode(CONFIG))
    errors = []
    try:
        hashes = prepare(folder)
        write(folder/"hashes.json", encode(hashes))
        subprocess.run([sys.executable, __file__, run, json.dumps(hashes)], check=True, timeout=120)
    except Exception as exc:
        errors.append(type(exc).__name__)
        raise
    finally:
        end = now()
        record = dict(schema=1, run_id=run, batch_id=run, stage="00", platform="Colab",
                      workload_type="infrastructure", scope="fresh_process", device="cpu",
                      seed=SEED, source_sha256=SOURCE, config_sha256=digest(encode(CONFIG)),
                      dataset_revision="N/A", split_id="synthetic-fixed", fixture=CONFIG["fixture"],
                      start_utc=start.isoformat(), end_utc=end.isoformat(), versions=VERSIONS,
                      duration_seconds=(end-start).total_seconds(), errors=errors,
                      status="FAIL" if errors else "PASS",
                      artifacts={str(p.relative_to(root)):digest(p.read_bytes()) for p in folder.iterdir()})
        line = encode(record)
        write(folder/"receipt.json", line)
        require(ids(registry) == prior and run not in prior, "registry changed")
        with registry.open("ab") as out:
            out.write(line)
        require(ids(registry) == prior | {run}, "registry readback")
        print(run, record["status"])


if __name__ == "__main__":
    main()
