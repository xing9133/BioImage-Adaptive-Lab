"""Explicit, auditable export of field-level automatic/manual measurements."""
import csv
import json
import math
from pathlib import Path
from engine import sha
from review_bundle import read_rows,load_field,verify_revision,csv_bytes

METRICS={
    "ihc":("total_cells","negative_n","weak_n","moderate_n","strong_n","negative_pct","weak_pct","moderate_pct","strong_pct","H_score"),
    "migration":("estimated_count","positive_area_px2","positive_area_percent"),
    "invasion":("estimated_count","positive_area_px2","positive_area_percent"),
    "nc":("n_nuclei","nuclear_mean","cytoplasmic_mean","pooled_NC","mean_cell_NC","SD_cell_NC","median_cell_NC","red_saturation_percent"),
}

def comparable(actual,expected):
    if expected is None:return actual in ("",None)
    try:return math.isclose(float(actual),float(expected),rel_tol=1e-10,abs_tol=1e-12)
    except (TypeError,ValueError):return False

def export_summary(run,source_by_folder,selection,destination):
    run=Path(run).resolve();destination=Path(destination)
    rows=read_rows(run/"summary.csv")
    prov=json.loads((run/"provenance.json").read_text(encoding="utf-8"))
    folders=[r["folder"] for r in rows]
    if len(folders)!=len(set(folders)) or not all(x.isdigit() for x in folders):raise ValueError("无效或重复视野")
    if set(selection)!=set(folders) or set(source_by_folder)!=set(folders):
        raise ValueError("必须明确选择每个视野的结果版本")
    out=[]
    for row in rows:
        f=row["folder"];rev=selection[f]
        p=Path(source_by_folder[f])
        if row["status"]!="OK":
            if rev is not None:raise ValueError("失败视野不能选人工修正版")
            out.append(dict(row,result_source="ERROR",manual_revision="",manual_audit_sha256=""))
            continue
        load_field(p,run,f)
        if rev is None:
            out.append(dict(row,result_source="AUTOMATIC",manual_revision="",manual_audit_sha256=""))
            continue
        path,a=verify_revision(run,f,rev,row,prov)
        if prov["algorithm"]=="ihc":
            expected={"mask.png","overlay.png","objects.csv","summary.csv","correction_source.py"}
            if set(a.get("output_sha256",{}))!=expected or any(sha(path/f)!=a["output_sha256"][f] for f in expected):raise ValueError("H-score修正文件已变更")
        records=read_rows(path/"summary.csv")
        if len(records)!=1 or records[0].get("status")!="MANUAL_CORRECTION":raise ValueError("修正版汇总无效")
        metrics=METRICS.get(prov["algorithm"])
        if not metrics:raise ValueError("此算法未定义人工修正汇总")
        r=records[0];m=a["metrics"]
        if any(k not in m or k not in r or not comparable(r[k],m[k]) for k in metrics):
            raise ValueError("修正版测量值与审计记录不一致")
        merged=dict(row)
        for k in metrics:
            merged["automatic_"+k]=row.get(k)
            merged[k]=r[k]
        # Different ROI definitions and zero-denominator cases remain explicit.
        if prov["algorithm"]=="nc":
            merged["n_valid_ratios"]=r.get("n_valid_ratios","")
            merged["invalid_ratio_ids"]=r.get("invalid_ratio_ids","")
        merged.update(result_source="MANUAL_CORRECTION",manual_revision=rev,manual_audit_sha256=sha(path/"audit.json"))
        out.append(merged)
    for r in out:
        r["algorithm"]=prov["algorithm"];r["algorithm_version"]=prov["version"]
        r["parent_summary_sha256"]=sha(run/"summary.csv")
    with destination.open("xb") as f:f.write(csv_bytes(out))
    return destination
