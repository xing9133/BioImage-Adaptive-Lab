"""Independent manual reference scoring. No automatic selection or scientific certification."""
import argparse
import csv
import json
import math
import uuid
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist
from engine import sha,write_csv
from registry import canonical,stamp
from comparison import check_freeze_report
from review_bundle import read_rows

def binary_mask(path,shape):
    with Image.open(path) as im:a=np.asarray(im).copy()
    if a.shape!=tuple(shape) or a.dtype!=np.uint8 or not np.isin(a,[0,255]).all():
        raise ValueError("标注必须为同尺寸8-bit二值PNG（0/255）")
    return a>0

def pixel_scores(pred,ref):
    if pred.shape!=ref.shape:raise ValueError("Mask形状不符")
    tp=int((pred&ref).sum());fp=int((pred&~ref).sum());fn=int((~pred&ref).sum())
    return dict(dice=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
                iou=tp/(tp+fp+fn) if tp+fp+fn else None,
                precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/(tp+fn) if tp+fn else None,
                area_error_px2=int(pred.sum())-int(ref.sum()))

def read_points(path,shape):
    rows=read_rows(path)
    pts=[]
    for r in rows:
        x,y=float(r["x"]),float(r["y"])
        if not(math.isfinite(x) and math.isfinite(y) and 0<=x<shape[1] and 0<=y<shape[0]):
            raise ValueError("计数坐标超出范围")
        pts.append((x,y))
    if len(set(pts))!=len(pts):raise ValueError("计数坐标重复")
    if len(pts)>3000:raise ValueError("单视野点数超过当前验证范围")
    return np.asarray(pts,dtype=float).reshape(-1,2)

def point_scores(pred,ref,tolerance):
    # Maximize number of one-to-one valid matches before minimizing total distance.
    n,m=len(pred),len(ref)
    if n and m:
        d=cdist(pred,ref)
        penalty=(min(n,m)+1)*(tolerance+1)
        i,j=linear_sum_assignment(np.where(d<=tolerance,d,penalty))
        tp=int((d[i,j]<=tolerance).sum())
    else:tp=0
    fp=n-tp;fn=m-tp
    return dict(tp=tp,fp=fp,fn=fn,count_error=n-m,
                precision=tp/n if n else None,recall=tp/m if m else None,
                f1=2*tp/(n+m) if n+m else None)

def reference_template(registry,pid,report,destination,role="holdout"):
    if role not in ("calibration","holdout"):raise ValueError("未知参考集类型")
    m=check_freeze_report(registry,pid,report)
    fields=[]
    for i,h in enumerate(m["input_sha256"],1):
        folder=f"{i:03d}"
        files={"nucleus":folder+"/nucleus.png","cytoplasm":folder+"/cytoplasm.png"} if m["kind"]=="nc" else {"mask":folder+"/mask.png","points":folder+"/points.csv"}
        fields.append({"input_sha256":h,"files":files,"sha256":{k:"" for k in files}})
    manifest={"schema":1,"kind":m["kind"],"role":role,"reviewer":"","protocol":"","independent_of_predictions":False,
              "point_tolerance_px":15 if m["kind"]!="nc" else None,"fields":fields}
    with Path(destination).open("xb") as f:f.write(canonical(manifest))
    return Path(destination)

def seal_reference(path,destination):
    """Hash supplied annotations. Attestation is by the user, not inferred by software."""
    path=Path(path).resolve();m=json.loads(path.read_text(encoding="utf-8-sig"))
    for field in m["fields"]:
        field["sha256"]={k:sha(ref_path(path.parent,v)) for k,v in field["files"].items()}
    with Path(destination).open("xb") as f:f.write(canonical(m))
    return Path(destination)

def ref_path(root,name):
    if not isinstance(name,str) or not name or "\\" in name:
        raise ValueError("标注路径须为相对POSIX路径")
    p=Path(name)
    if p.is_absolute() or ".." in p.parts or ":" in name:raise ValueError("标注路径越界")
    result=(root/p).resolve()
    if not result.is_relative_to(root.resolve()) or not result.is_file():raise ValueError("标注不存在或路径越界")
    return result

def validate_reference(registry,pid,report,reference,destination):
    report=Path(report).resolve();reference=Path(reference).resolve()
    m=check_freeze_report(registry,pid,report)
    r=json.loads(reference.read_text(encoding="utf-8-sig"))
    if r.get("schema")!=1 or r.get("kind")!=m["kind"] or r.get("role") not in ("calibration","holdout"):
        raise ValueError("参考集规范或类型不符")
    if not isinstance(r.get("reviewer"),str) or not r["reviewer"].strip() or not isinstance(r.get("protocol"),str) or not r["protocol"].strip():
        raise ValueError("需记录标注者及预先确定的标注规则")
    if r.get("independent_of_predictions") is not True:
        raise ValueError("需人工确认标注独立于待比较算法；自动Mask不得冒充人工真值")
    fields=r["fields"]
    if len(fields)!=m["n_fields"] or [f["input_sha256"] for f in fields]!=m["input_sha256"]:
        raise ValueError("参考集与对照原图的哈希顺序不匹配")
    kind=m["kind"]
    shape=(850,850) if kind=="nc" else (1536,2048)
    if kind!="nc":
        tol=r.get("point_tolerance_px")
        if type(tol) not in (int,float) or not math.isfinite(tol) or not 1<=tol<=50:raise ValueError("预设点匹配容差无效")
    rows=[]
    comparisons=read_rows(report.parent/"comparison.csv")
    expected={"nucleus","cytoplasm"} if kind=="nc" else {"mask","points"}
    for i,(field,cr) in enumerate(zip(fields,comparisons),1):
        if set(field["files"])!=expected or set(field["sha256"])!=expected:raise ValueError("人工标注文件清单不完整")
        refs={k:ref_path(reference.parent,v) for k,v in field["files"].items()}
        if any(sha(p)!=field["sha256"][k] for k,p in refs.items()):raise ValueError("人工标注已改变或未封存")
        if kind=="nc":
            n=binary_mask(refs["nucleus"],shape);c=binary_mask(refs["cytoplasm"],shape)
            if (n&c).any():raise ValueError("人工核与胞质标注重叠")
        else:
            mask=binary_mask(refs["mask"],shape);points=read_points(refs["points"],shape)
        row={"field":i,"input_sha256":field["input_sha256"]}
        for side in ("baseline","candidate"):
            folder=Path(m[side+"_run"])/cr[side+"_folder"]
            with Image.open(folder/"mask.png") as im:p=np.asarray(im).copy()
            if sha(folder/"mask.png")!=cr.get(side+"_mask_sha256") or sha(folder/"objects.csv")!=cr.get(side+"_objects_sha256"):
                raise ValueError("对照输出已改变或缺少新版校验记录，请重跑对照")
            if kind=="nc":
                if p.shape!=(*shape,3) or not np.isin(p,[0,255]).all():raise ValueError("预测Mask格式无效")
                for region,pr,truth in (("nucleus",p[:,:,0]>0,n),("cytoplasm",p[:,:,1]>0,c)):
                    for k,v in pixel_scores(pr,truth).items():row[side+"_"+region+"_"+k]=v
            else:
                if p.shape!=shape or not np.isin(p,[0,255]).all():raise ValueError("预测Mask格式无效")
                for k,v in pixel_scores(p>0,mask).items():row[side+"_mask_"+k]=v
                for k,v in point_scores(read_points(folder/"objects.csv",shape),points,tol).items():row[side+"_points_"+k]=v
        rows.append(row)
    root=Path(destination)/("reference-validation-"+uuid.uuid4().hex);root.mkdir(parents=True,exist_ok=False)
    write_csv(root/"field-scores.csv",rows)
    keys=[k for k in rows[0] if k not in ("field","input_sha256")]
    means={}
    for k in keys:
        v=[x[k] for x in rows if x[k] is not None]
        means[k]={"mean":float(np.mean(v)) if v else None,"n_defined":len(v)}
    result={"schema":1,"kind":kind,"role":r["role"],"reviewer":r["reviewer"],"protocol":r["protocol"],
            "baseline_package_id":m["baseline_package_id"],"candidate_package_id":pid,"n_fields":len(rows),
            "reference_sha256":sha(reference),"comparison_sha256":sha(report),"field_scores_sha256":sha(root/"field-scores.csv"),
            "created":stamp(),"means":means,"accuracy_certified":False,
            "limitations":"User-attested reference; mask overlap only for N/C, no per-cell pairing or N/C ratio accuracy. Holdout independence from earlier tuning is not automatically established."}
    (root/"validation.json").write_bytes(canonical(result))
    (root/"reference-manifest.json").write_bytes(canonical(r))
    return root,result

def main():
    from registry import Registry
    p=argparse.ArgumentParser();p.add_argument("--registry",type=Path)
    sub=p.add_subparsers(dest="cmd",required=True)
    s=sub.add_parser("template");s.add_argument("pid");s.add_argument("report");s.add_argument("output");s.add_argument("--role",choices=["calibration","holdout"],default="holdout")
    s=sub.add_parser("seal");s.add_argument("reference");s.add_argument("output")
    s=sub.add_parser("score");s.add_argument("pid");s.add_argument("report");s.add_argument("reference");s.add_argument("output")
    a=p.parse_args()
    if a.cmd=="seal":print(seal_reference(a.reference,a.output))
    elif a.cmd=="template":print(reference_template(Registry(a.registry),a.pid,a.report,a.output,a.role))
    else:print(validate_reference(Registry(a.registry),a.pid,a.report,a.reference,a.output)[0])
if __name__=="__main__":main()
