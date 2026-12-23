"""FloodShift Stage 00 CPU compatibility check, version 0.1.0."""
import importlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

VERSION = "0.1.0"


def main():
    mount = Path("/content/drive")
    root = mount / "MyDrive/My_Projects/Repositories/FloodShift"
    if not mount.is_mount() or Path(__file__).resolve() != root.resolve() / "01_environment/portability_tests/check_cpu.py":
        raise RuntimeError("Check the Drive mount and project path")
    if os.getenv("COLAB_TPU_ADDR") or os.getenv("COLAB_GPU", "0") not in ("", "0") or Path("/dev/nvidia0").exists():
        raise RuntimeError("Switch to a CPU runtime first")
    import torch
    if torch.cuda.is_available():
        raise RuntimeError("Switch to a CPU runtime first")

    run = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ_") + uuid4().hex[:10]
    folder = root / "11_verification/audit_reports/stage00" / run
    folder.mkdir(parents=True, exist_ok=False)
    report = {"version": VERSION, "run": run, "imports": {}, "errors": {}}

    def check(name, fn):
        try:
            fn()
        except Exception as exc:
            report["errors"][name] = type(exc).__name__
            print(name, type(exc).__name__)

    def load(name):
        module = importlib.import_module(name)
        report["imports"][name] = getattr(module, "__version__", "imported")

    for name in ("torch numpy pandas rasterio pyproj shapely geopandas matplotlib "
                 "scipy sklearn torchvision osgeo.gdal torchmetrics segmentation_models_pytorch").split():
        check(name, lambda: load(name))

    def raster():
        import numpy as np
        import rasterio
        from rasterio.io import MemoryFile
        from rasterio.transform import from_origin
        report["gdal"] = rasterio.__gdal_version__
        a = np.arange(6, dtype="uint8").reshape(2, 3)
        transform = from_origin(500000, 1000, 10, 10)
        with MemoryFile() as mem:
            with mem.open(driver="GTiff", width=3, height=2, count=1, dtype="uint8",
                          crs="EPSG:32643", transform=transform) as dst:
                dst.write(a, 1)
            with mem.open() as src:
                if src.shape != a.shape or src.transform != transform or src.crs.to_epsg() != 32643:
                    raise ValueError("Raster metadata mismatch")
                np.testing.assert_array_equal(src.read(1), a)
        report["raster"] = "pass"

    def projection():
        import pyproj
        import numpy as np
        report["proj"] = pyproj.proj_version_str
        xy = pyproj.Transformer.from_crs(4326, 32643, always_xy=True).transform(75, 0)
        np.testing.assert_allclose(xy, [500000, 0], atol=0.001, rtol=0)
        report["projection"] = "pass"

    def tensor():
        x = torch.ones((1, 1, 3, 3), device="cpu")
        y = torch.nn.functional.conv2d(x, torch.ones_like(x))
        if y.device.type != "cpu" or y.item() != 9:
            raise ValueError("Unexpected CPU result")
        report["tensor"] = "pass"

    for name, action in (("raster", raster), ("projection", projection), ("tensor", tensor)):
        check(name, action)
    optional = {"torchvision", "osgeo.gdal", "torchmetrics", "segmentation_models_pytorch"}
    report["required_pass"] = not (set(report["errors"]) - optional)
    path = folder / "compatibility.json"
    with path.open("x") as out:
        json.dump(report, out, indent=2)
    if json.loads(path.read_text()) != report:
        raise IOError("Readback failed")
    print("Required checks:", report["required_pass"], path.relative_to(root))


if __name__ == "__main__":
    main()
