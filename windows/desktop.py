import os
import sys
import threading
import ctypes
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.environ.update(
    HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", YOLO_OFFLINE="1",
    YOLO_AUTOINSTALL="false", MPLBACKEND="Agg", TOKENIZERS_PARALLELISM="false",
    OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="2", OMP_NUM_THREADS="2",
)
state = Path(os.environ["LOCALAPPDATA"]) / "DathafaApps"
for variable, folder in (("YOLO_CONFIG_DIR", "yolo"), ("MPLCONFIGDIR", "matplotlib")):
    target = state / folder
    target.mkdir(parents=True, exist_ok=True)
    os.environ[variable] = str(target)


def monitor_launcher():

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    handle = kernel.OpenProcess(0x00100000, False, os.getppid())
    if handle and kernel.WaitForSingleObject(handle, 0xFFFFFFFF) == 0:
        os._exit(0)


if __name__ == "__main__":
    threading.Thread(target=monitor_launcher, daemon=True).start()
    from waitress import create_server
    from app import app

    server = create_server(app, host="127.0.0.1", port=0)
    print("DATHAFA_PORT=" + str(server.effective_port), flush=True)
    server.run()
