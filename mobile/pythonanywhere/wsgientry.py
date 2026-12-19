import os
from pathlib import Path
import runpy
import sys


os.environ.pop("API_TOKEN", None)
ROOT = Path(__file__).resolve().parent
application = None
if (not globals().get('_starting_candidate') and not os.environ.get('DATHAFA_SMOKE_TEST_DIR')
        and (ROOT.parents[1]/'publish.json').is_file()):
    try:
        loader = runpy.run_path(str(ROOT/'upgrade_support.py'))
        application = loader['pending_release'](ROOT)
    except Exception as exc:
        print('Pembaruan batal. Mempertahankan versi aktif.',type(exc).__name__,file=sys.stderr)

if application is None:
    sys.path[:0] = [str(ROOT / "lib"), str(ROOT / "mobile"), str(ROOT)]
    os.environ["DATHAFA_DATA_DIR"] = os.environ.pop("DATHAFA_SMOKE_TEST_DIR", "") or str(ROOT.parents[2] / "DathafaApps-data")
    from teamserver import create_app
    application = create_app()

    @application.after_request
    def release_header(response):
        response.headers['X-Dathafa-Release'] = ROOT.name
        return response
