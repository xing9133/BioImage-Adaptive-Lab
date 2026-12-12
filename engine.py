"""Batch executor. Built-in candidates only; no arbitrary plugin execution."""
import argparse, csv, hashlib, json, sys, uuid
from datetime import datetime, timezone
from pathlib import Path
from importlib.metadata import version
from PIL import Image
import numpy as np
from algorithms.seed import CATALOG, analyze

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def write_csv(path,rows):
    keys=list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        if keys:
            w=csv.DictWriter(f,fieldnames=keys); w.writeheader(); w.writerows(rows)

def run_batch(kind, paths, destination, progress=lambda *args:None):
    item=CATALOG[kind]
    root=Path(destination)/("run-"+datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8])
    root.mkdir(parents=True,exist_ok=False)
    src=Path(__file__).parent/"algorithms"
    sources={p.name:sha(p) for p in sorted(src.glob("*.py"))}
    deps={n:version(n) for n in ["numpy","scipy","scikit-image","opencv-python-headless","tifffile","Pillow","pandas"]}
    provenance={"algorithm":kind,"version":item["version"],"status":"candidate","parameters":item["params"],"sources_sha256":sources,"engine_sha256":sha(__file__),"dependencies":deps,"python":sys.version,"created":datetime.now(timezone.utc).isoformat()}
    (root/"provenance.json").write_text(json.dumps(provenance,ensure_ascii=False,indent=2),encoding="utf-8")
    snap=root/"source_snapshot"; snap.mkdir()
    (snap/"algorithms").mkdir()
    for p in sorted(src.glob("*.py")): (snap/"algorithms"/p.name).write_bytes(p.read_bytes())
    (snap/"engine.py").write_bytes(Path(__file__).read_bytes())
    rows=[]
    for i,p in enumerate(paths,1):
        p=Path(p); folder=root/f"{i:03d}"; folder.mkdir()
        row={"image":p.name,"folder":folder.name,"status":"OK"}
        try:
            row["input_sha256"]=sha(p)
            instances={}
            summary,objects,mask,overlay=analyze(kind,p,instance_output=instances)
            if instances: np.savez_compressed(folder/"instances.npz",**instances)
            Image.fromarray(mask).save(folder/"mask.png")
            Image.fromarray(overlay).save(folder/"overlay.png")
            write_csv(folder/"objects.csv",objects)
            row.update(summary)
        except Exception as e:
            row.update(status="ERROR",error=str(e))
        rows.append(row); progress(i,len(paths),row)
        write_csv(root/"summary.csv",rows)
    return root,rows

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("algorithm",choices=CATALOG); p.add_argument("output",type=Path); p.add_argument("images",nargs="+",type=Path)
    a=p.parse_args(); root,rows=run_batch(a.algorithm,a.images,a.output,lambda i,n,row:print(i,n,row["status"]))
    print(root); sys.exit(int(any(r["status"]!="OK" for r in rows)))
