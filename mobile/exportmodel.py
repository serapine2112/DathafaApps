import json
import os
from pathlib import Path
import sys
import shutil

os.environ.update(YOLO_AUTOINSTALL="false", YOLO_OFFLINE="1", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="2")
import onnx
from ultralytics import YOLO
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evidence import DETECTOR

out = ROOT / "mobile" / "assets"
out.mkdir(parents=True, exist_ok=True)
shutil.copyfile(ROOT / "model.pt", out / "model.pt")
try:
    model = YOLO(out / "model.pt")
    keys = {i:DETECTOR[n] for i,n in model.names.items() if n in DETECTOR}
    assert len(keys) == 5
    print(keys, flush=True)
    exported = model.export(format="onnx", imgsz=640, opset=17, simplify=False,
                            dynamic=False, nms=False, device="cpu", batch=1)
    graph = onnx.load(exported)
    onnx.checker.check_model(graph)
    dims = [s.dim_value for s in graph.graph.output[0].type.tensor_type.shape.dim]
    print("ONNX", dims, "IR", graph.ir_version)
    assert dims == [1, 4 + len(model.names), 8400]
    (out / "detector.json").write_text(json.dumps(keys),encoding="utf-8")
finally:
    (out / "model.pt").unlink(missing_ok=True)
