"""Paired development comparison of one frozen external algorithm and one reviewed candidate."""
import math,uuid
from pathlib import Path
import numpy as np
from PIL import Image
from registry import canonical,stamp
from workspace_preview import sha,rgb8
from engine import write_csv
from review_bundle import read_rows
from external_freeze import get_frozen,verify_trial
from extension_review import get_external,list_external
from external_runner import run_external
from external_layer_view import load_layer
from comparison import dice,scalar

def compatible(parent,candidate):
    return (parent["algorithm_id"]==candidate["algorithm_id"] and parent["version"]!=candidate["version"]
            and parent["source_sha256"]!=candidate["source_sha256"] and parent["metrics"]==candidate["metrics"])

def candidates(registry,freeze_id):
    r=get_frozen(registry,freeze_id)
    return [x for x in list_external(registry) if not x["flags"] and compatible(r["manifest"],x["manifest"])]

def compare_external(registry,freeze_id,pid,paths,destination,params,note,progress=lambda *args:None):
    if not isinstance(note,str) or not note.strip():raise ValueError("需要源码、指标定义及主Mask语义审核意见")
    parent=get_frozen(registry,freeze_id);report,_=get_external(registry,pid)
    if report["flags"] or not compatible(parent["manifest"],report["manifest"]):raise ValueError("候选与父版本不兼容")
    paths=[Path(p).resolve(strict=True) for p in paths]
    inputs=[sha(p) for p in paths]
    if not inputs or len(inputs)!=len(set(inputs)):raise ValueError("请选择不重复的开发图像")
    root=Path(destination).resolve()/("external-comparison-"+uuid.uuid4().hex);root.mkdir(parents=True)
    old,ar=run_external(registry,parent["package_id"],paths,root/"baseline",parent["params"],parent["review_note"],
                        lambda i,n,r:progress(i,2*n,r),required_image=parent["runner_image_id"],freeze_id=freeze_id)
    # Fail closed: retain failed run, no comparison output or accuracy claim.
    am,ai=verify_trial(registry,parent["package_id"],old/"trial.json")
    if ai!=inputs or [sha(p) for p in paths]!=inputs:raise ValueError("父运行原图变化")
    new,br=run_external(registry,pid,paths,root/"candidate",params,note,lambda i,n,r:progress(n+i,2*n,r))
    bm,bi=verify_trial(registry,pid,new/"trial.json")
    if bi!=inputs or [sha(p) for p in paths]!=inputs:raise ValueError("候选运行原图变化")
    # Read verified outputs, not cached worker return values.
    ar=read_rows(old/"summary.csv");br=read_rows(new/"summary.csv")
    common={k:v for k,v in am["manifest"].get("layers",{}).items() if bm["manifest"].get("layers",{}).get(k)==v}
    rows=[]
    for i,(a,b,p,h) in enumerate(zip(ar,br,paths,inputs),1):
        f=f"{i:03d}";shape=rgb8(p).shape[:2]
        if sha(p)!=h:raise ValueError("比较期间原图发生变化")
        row=dict(field=i,input_sha256=h)
        for key in parent["manifest"]["metrics"]:
            x,y=scalar(a["metric_"+key]),scalar(b["metric_"+key])
            row.update({"old_"+key:x,"new_"+key:y,"delta_"+key:y-x if x is not None and y is not None else None})
        with Image.open(old/f/"mask.png") as im:x=np.asarray(im).copy()
        with Image.open(new/f/"mask.png") as im:y=np.asarray(im).copy()
        if x.shape!=shape or y.shape!=shape:raise ValueError("主Mask尺寸错误")
        row["primary_mask_agreement_dice"]=dice(x>0,y>0)
        for k,spec in common.items():
            x=load_layer(old/f,k,spec,a,shape);y=load_layer(new/f,k,spec,b,shape)
            row["layer_"+k+"_foreground_agreement_dice"]=dice(x>0,y>0)
        rows.append(row)
    # Verify again before publishing a complete report.
    if verify_trial(registry,parent["package_id"],old/"trial.json")!=(am,ai) or verify_trial(registry,pid,new/"trial.json")!=(bm,bi) or [sha(p) for p in paths]!=inputs:
        raise ValueError("对照结果发生变化")
    write_csv(root/"comparison.csv",rows)
    m=dict(schema=1,role="development_comparison",created=stamp(),freeze_id=freeze_id,candidate_package_id=pid,
           baseline_manifest=am["manifest"],candidate_manifest=bm["manifest"],baseline_params=am["params"],candidate_params=bm["params"],
           baseline_image=am["runner_image_id"],candidate_image=bm["runner_image_id"],review_note=note.strip(),
           baseline_trial_sha256=sha(old/"trial.json"),candidate_trial_sha256=sha(new/"trial.json"),
           baseline_run=str(old.relative_to(root)),candidate_run=str(new.relative_to(root)),input_sha256=inputs,
           comparison_sha256=sha(root/"comparison.csv"),common_layers=common,n_fields=len(rows),complete=True,
           accuracy_certified=False,automatic_promotion=False,
           note="Agreement between two algorithms, not ground truth. Layer foreground Dice is not instance matching. Different runtime/parameters may contribute. Metric semantics require human review. Do not reuse these development fields as an independent holdout after tuning.")
    (root/"comparison.json").write_bytes(canonical(m))
    return root,rows,old,new
