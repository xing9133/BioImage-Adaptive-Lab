"""Opt-in, same-runner comparison of UI startup and display workload.
Synthetic images only; does not benchmark segmentation or claim end-user speed.
"""
import argparse,json,os,statistics,subprocess,sys
from pathlib import Path

BASE="36fdec1d1c13403fc32ac57dedc4029471268d01"
CHILD=r'''
import time
t=time.perf_counter()
import tempfile,resource,sys,json
from pathlib import Path
from unittest.mock import patch
import app
from PySide6.QtWidgets import QApplication
from registry import Registry
with tempfile.TemporaryDirectory() as temp:
    q=QApplication([])
    with patch("app.Registry",return_value=Registry(Path(temp)/"db")):w=app.Window()
    w.show();q.processEvents()
    startup=time.perf_counter()-t
    rss_start=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    modules_loaded=[k for k in ("scipy","skimage","cv2","specialist_local") if k in sys.modules]
    import numpy as np
    rng=np.random.default_rng(143)
    a=rng.integers(0,256,(1536,2048,3),dtype=np.uint8)
    m=rng.integers(0,2,(1536,2048),dtype=np.uint8)*255
    w.cached_original=a;w.cached_result=(a.copy(),m);w.result_kind="migration"
    w.mode.setCurrentIndex(w.mode.findData("mask"))
    q.processEvents()
    start=time.perf_counter()
    for opacity in range(10,100,5):
        w.opacity.setValue(opacity);q.processEvents()
    elapsed=time.perf_counter()-start
    rss_peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    w.close()
    print(json.dumps(dict(startup_s=startup,startup_peak_rss_kib=rss_start,mask_updates_s=elapsed,process_peak_rss_kib=rss_peak,loaded_compute_modules=modules_loaded)))
'''

def measure(root):
    env=os.environ.copy();env["QT_QPA_PLATFORM"]="offscreen"
    r=subprocess.run([sys.executable,"-c",CHILD],cwd=root,env=env,capture_output=True,text=True,timeout=120,check=True)
    return json.loads(r.stdout.strip().splitlines()[-1])

def main():
    p=argparse.ArgumentParser();p.add_argument("--baseline",type=Path,required=True);p.add_argument("--candidate",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    results={"baseline":[],"candidate":[]}
    for i in range(3):
        order=("baseline","candidate") if i%2==0 else ("candidate","baseline")
        for k in order:results[k].append(measure(getattr(a,k).resolve()))
    metrics=("startup_s","startup_peak_rss_kib","mask_updates_s","process_peak_rss_kib")
    medians={k:{m:statistics.median(r[m] for r in rs) for m in metrics} for k,rs in results.items()}
    report=dict(schema=1,baseline_commit=BASE,workload="Qt offscreen Window creation plus 18 opacity changes, one synthetic 2048x1536 RGB image and binary mask",
        python=sys.version,platform=sys.platform,raw=results,medians=medians,
        limitation="Linux runner process peak RSS, not Windows or EXE startup; no segmentation benchmark; filesystem and scheduler noise.")
    a.output.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
