"""Compare two trusted snapshots on identical input bytes; not an accuracy score."""
import json
import math
from pathlib import Path
import numpy as np
from PIL import Image
from engine import sha,write_csv
from registry import canonical,stamp
from proposals import proposal_record

METRICS={"nc":("n_nuclei","mean_cell_NC","nuclear_mean","cytoplasmic_mean","pooled_NC"),
         "migration":("estimated_count","positive_area_px2","positive_area_percent"),
         "invasion":("estimated_count","positive_area_px2","positive_area_percent")}

def dice(a,b):
    a=np.asarray(a,dtype=bool);b=np.asarray(b,dtype=bool)
    if a.shape!=b.shape:raise ValueError("Mask尺寸不一致")
    den=int(a.sum())+int(b.sum())
    return 2*int((a&b).sum())/den if den else None

def scalar(v):
    if v in ("",None):return None
    x=float(v)
    return x if math.isfinite(x) else None

def compare(registry,candidate,paths,destination,progress=lambda *args:None):
    baseline,proposal=proposal_record(registry,candidate)
    kind=proposal["kind"]
    paths=[Path(p).resolve(strict=True) for p in paths]
    if not paths:raise ValueError("请选择盲法校准视野")
    inputs=[sha(p) for p in paths]
    if len(set(inputs))!=len(inputs):raise ValueError("校准集有重复图片")
    dest=Path(destination).resolve();dest.mkdir(parents=True,exist_ok=True)
    a,ar=registry.run_trial(baseline,paths,dest/"baseline",lambda i,n,r:progress(i,2*n,r))
    b,br=registry.run_trial(candidate,paths,dest/"candidate",lambda i,n,r:progress(n+i,2*n,r))
    if len(ar)!=len(paths) or len(br)!=len(paths):raise RuntimeError("试运行不完整")
    rows=[]
    for i,(x,y,h) in enumerate(zip(ar,br,inputs)):
        if x.get("input_sha256")!=h or y.get("input_sha256")!=h or sha(paths[i])!=h:raise ValueError("试运行期间原图发生改变")
        r={"field":i+1,"input_sha256":h,"baseline_status":x["status"],"candidate_status":y["status"],"baseline_folder":x["folder"],"candidate_folder":y["folder"]}
        if x["status"]==y["status"]=="OK":
            for side,run,entry in (("baseline",a,x),("candidate",b,y)):
                for filename,key in (("mask.png","mask"),("objects.csv","objects")):
                    r[side+"_"+key+"_sha256"]=sha(run/entry["folder"]/filename)
            for k in METRICS[kind]:
                v,w=scalar(x.get(k)),scalar(y.get(k))
                r.update({"old_"+k:v,"new_"+k:w,"delta_"+k:w-v if v is not None and w is not None else None})
            with Image.open(a/x["folder"]/"mask.png") as im:old=np.asarray(im).copy()
            with Image.open(b/y["folder"]/"mask.png") as im:new=np.asarray(im).copy()
            if kind=="nc":
                r["nuclear_mask_dice"]=dice(old[:,:,0],new[:,:,0])
                r["cytoplasmic_mask_dice"]=dice(old[:,:,1],new[:,:,1])
            else:r["mask_dice"]=dice(old,new)
        rows.append(r)
    # Report location is independent from both trial runs.
    import uuid
    root=dest/("comparison-"+uuid.uuid4().hex);root.mkdir()
    write_csv(root/"comparison.csv",rows)
    manifest={"schema":1,"kind":kind,"baseline_package_id":baseline,"candidate_package_id":candidate,
              "created":stamp(),"complete":all(r["baseline_status"]==r["candidate_status"]=="OK" for r in rows),
              "accuracy_certified":False,"n_fields":len(rows),"input_sha256":inputs,
              "baseline_run":str(a),"candidate_run":str(b),
              "baseline_summary_sha256":sha(a/"summary.csv"),"candidate_summary_sha256":sha(b/"summary.csv"),
              "comparison_sha256":sha(root/"comparison.csv"),"proposal":proposal,
              "note":"Dice measures agreement between algorithms, not accuracy against ground truth."}
    (root/"comparison.json").write_bytes(canonical(manifest))
    return root,rows,a,b


def check_freeze_report(registry,pid,path):
    """Require an actual complete paired trial report, not a claim of biological accuracy."""
    from review_bundle import read_rows
    baseline,proposal=proposal_record(registry,pid)
    path=Path(path).resolve()
    if path.name!="comparison.json" or path.stat().st_size>2*1024*1024:
        raise ValueError("自适应候选须提供本地comparison.json报告")
    m=json.loads(path.read_text(encoding="utf-8"))
    if (m.get("schema")!=1 or m.get("candidate_package_id")!=pid or
        m.get("baseline_package_id")!=baseline or m.get("proposal")!=proposal or
        m.get("kind")!=proposal["kind"] or m.get("complete") is not True):
        raise ValueError("报告不是该候选版本的完整对照结果")
    if sha(path.parent/"comparison.csv")!=m["comparison_sha256"]:
        raise ValueError("对照表已变更")
    rows=read_rows(path.parent/"comparison.csv")
    inputs=m["input_sha256"]
    if not rows or len(rows)!=m["n_fields"] or len(rows)!=len(inputs) or len(set(inputs))!=len(inputs):
        raise ValueError("校准集记录不完整")
    for key,package in (("baseline",baseline),("candidate",pid)):
        run=Path(m[key+"_run"]).resolve()
        lock=json.loads((run.parent/"algorithm-lock.json").read_text(encoding="utf-8"))
        if lock.get("package_id")!=package or lock.get("purpose")!="candidate_trial":
            raise ValueError("试运行版本记录不一致")
        if sha(run/"summary.csv")!=m[key+"_summary_sha256"]:raise ValueError("试运行汇总已变更")
        summary=read_rows(run/"summary.csv")
        if [r.get("input_sha256") for r in summary]!=inputs or any(r["status"]!="OK" for r in summary):
            raise ValueError("试运行未全部成功")
    if any(r["baseline_status"]!="OK" or r["candidate_status"]!="OK" for r in rows):
        raise ValueError("存在失败视野")
    if [r["input_sha256"] for r in rows]!=inputs:raise ValueError("对照表图像顺序不一致")
    return m
