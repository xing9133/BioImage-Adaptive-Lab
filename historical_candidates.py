"""Register historical ChatGPT regression candidates, never automatically freeze.
Source evidence refers to the existing historical regression, not independent ground truth.
"""
import json
from pathlib import Path
from registry import canonical,stamp,digest
from workspace_preview import sha

REGRESSION_BLOBS={"algorithms/seed.py":"3284298e6bec72be5d73e55b73f50cd94497488b",
                  "algorithms/ihc_legacy.py":"5fc3d12550b566e3ede386a654d36e56fb3379bb"}
KINDS=("migration","invasion","nc")
def git_blob(path):
    import hashlib
    b=Path(path).read_bytes().replace(b"\r\n",b"\n")
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()

def register_history(registry):
    base=Path(__file__).resolve().parent
    # Refuse to attach historical evidence to a modified implementation.
    if any(git_blob(base/p)!=h for p,h in REGRESSION_BLOBS.items()):
        raise ValueError("历史回归源码身份不符；不得沿用旧证据")
    report=base/"docs/stage4-regression.md"
    records=[]
    for kind in KINDS:
        pid=registry.capture(kind);p=registry.get(pid);m=json.loads(p["manifest"])
        records.append(dict(kind=kind,package_id=pid,version=m["version"],source_sha256=m["files"],historical_fields=4,
            evidence_level="historical_real_image_regression_only",independent_reference_available=False,accuracy_certified=False,
            current_environment=m["environment"],historical_environment="local scikit-image 0.26, see report",
            parameters=m["parameters"],existing_frozen=bool(p["frozen"])))
    root=registry.root/"historical-evidence";root.mkdir(exist_ok=True)
    record=dict(schema=1,records=records,regression_report_sha256=sha(report),historical_git_blobs=REGRESSION_BLOBS,
                note="Historical output reproduction only. No independent reference labels. Registered candidates, no freeze or activation performed.")
    key=digest(canonical(record));p=root/(key+".json")
    if not p.exists():
        with p.open("xb") as f:f.write(canonical(record))
    elif p.read_bytes()!=canonical(record):raise ValueError("历史登记记录被修改")
    return records,p
