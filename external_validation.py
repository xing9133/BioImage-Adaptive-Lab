"""Independent layer-level validation of complete locked external V2 runs."""
import json,math,uuid
from pathlib import Path
import numpy as np
from skimage.measure import regionprops
from engine import write_csv
from registry import canonical,stamp
from workspace_preview import sha,rgb8
from external_workspace import checked_run
from external_layer_view import load_layer
from validation import pixel_scores,point_scores,binary_mask,read_points,ref_path,seal_reference

def template(registry,project,run,sources,destination,role="holdout"):
    record,m,rows=checked_run(registry,project,run,sources)
    specs=record["manifest"].get("layers",{})
    if not specs or role not in ("calibration","holdout"):raise ValueError("需要V2结果及参考集角色")
    inputs=[r["input_sha256"] for r in rows]
    if role=="holdout" and set(inputs)&set(record["calibration_inputs"]):raise ValueError("留出集包含冻结校准图")
    fields=[]
    for r in rows:
        f=r["folder"];files={}
        for name,spec in specs.items():
            files[name+"_mask"]=f+"/"+name+"-mask.png"
            if spec["type"]=="instances":files[name+"_points"]=f+"/"+name+"-points.csv"
        fields.append(dict(folder=f,input_sha256=r["input_sha256"],files=files,sha256={k:"" for k in files}))
    data=dict(schema=1,freeze_id=record["freeze_id"],trial_sha256=sha(Path(run)/"trial.json"),role=role,
              reviewer="",protocol="",independent_of_predictions=False,held_out_from_tuning=False,
              point_tolerance_px=None,fields=fields)
    with Path(destination).open("xb") as f:f.write(canonical(data))
    return data

def score(registry,project,run,sources,reference,destination):
    record,m,rows=checked_run(registry,project,run,sources)
    specs=record["manifest"].get("layers",{})
    ref=Path(reference).resolve();data=json.loads(ref.read_text(encoding="utf-8-sig"))
    if not specs or data.get("schema")!=1 or data.get("freeze_id")!=record["freeze_id"] or data.get("trial_sha256")!=sha(Path(run)/"trial.json"):raise ValueError("参考集身份不一致")
    if data.get("role") not in ("holdout","calibration") or data.get("independent_of_predictions") is not True:raise ValueError("需要独立标注声明")
    if data["role"]=="holdout" and (data.get("held_out_from_tuning") is not True or set(record["calibration_inputs"])&{r["input_sha256"] for r in rows}):raise ValueError("留出集不可包含校准图")
    if any(not isinstance(data.get(k),str) or not data[k].strip() for k in ("reviewer","protocol")):raise ValueError("需要标注者和协议")
    if [(f["folder"],f["input_sha256"]) for f in data["fields"]]!=[(r["folder"],r["input_sha256"]) for r in rows]:raise ValueError("参考图像身份不符")
    tol=data.get("point_tolerance_px")
    if any(s["type"]=="instances" for s in specs.values()) and (type(tol) not in (int,float) or not math.isfinite(tol) or not 0<tol<=100):raise ValueError("请预设点匹配容差")
    results=[]
    expected={name+"_mask" for name in specs}|{name+"_points" for name,s in specs.items() if s["type"]=="instances"}
    for row,field in zip(rows,data["fields"]):
        f=row["folder"];source=Path(sources[f]);shape=rgb8(source).shape[:2]
        if sha(source)!=row["input_sha256"]:raise ValueError("原图已变化")
        if set(field["files"])!=expected or set(field["sha256"])!=expected:raise ValueError("参考文件清单不完整")
        files={k:ref_path(ref.parent,v) for k,v in field["files"].items()}
        if any(sha(p)!=field["sha256"][k] for k,p in files.items()):raise ValueError("参考标注未封存或已变化")
        out=dict(folder=f,input_sha256=row["input_sha256"])
        for name,spec in specs.items():
            z=load_layer(Path(run)/f,name,spec,row,shape)
            out.update({name+"_mask_"+k:v for k,v in pixel_scores(z>0,binary_mask(files[name+"_mask"],shape)).items()})
            if spec["type"]=="instances":
                pts=np.asarray([(r.centroid[1],r.centroid[0]) for r in regionprops(z)],float).reshape(-1,2)
                if len(pts)>3000:raise ValueError("当前对象匹配上限3000")
                out.update({name+"_points_"+k:v for k,v in point_scores(pts,read_points(files[name+"_points"],shape),tol).items()})
        results.append(out)
    dest=Path(destination)/("external-validation-"+uuid.uuid4().hex);dest.mkdir(parents=True,exist_ok=False)
    write_csv(dest/"field-scores.csv",results)
    means={}
    for k in results[0]:
        if k in ("folder","input_sha256"):continue
        v=[r[k] for r in results if r[k] is not None];means[k]=dict(mean=float(np.mean(v)) if v else None,n_defined=len(v))
    report=dict(schema=1,freeze_id=record["freeze_id"],trial_sha256=data["trial_sha256"],reference_sha256=sha(ref),
        role=data["role"],reviewer=data["reviewer"],protocol=data["protocol"],n_fields=len(results),means=means,
        field_scores_sha256=sha(dest/"field-scores.csv"),created=stamp(),accuracy_certified=False,
        limitations="Independent annotation attested by reviewer; layer foreground and centroid detection only. No instance contour matching, cross-layer associations or custom metric accuracy. Holdout hash exclusion is not patient-level independence.")
    (dest/"validation.json").write_bytes(canonical(report));(dest/"reference-manifest.json").write_bytes(canonical(data))
    return dest,report
