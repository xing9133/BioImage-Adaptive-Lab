"""Explicit selection and verification of external correction revisions."""
import re,json
from pathlib import Path
import numpy as np
from PIL import Image
from registry import canonical,digest
from workspace_preview import sha,rgb8
from external_workspace import checked_run
from external_correction import validate_rules,measure,measure_objects,same_objects
from external_layer_view import load_layer
from result_selection import comparable
from review_bundle import read_rows,csv_bytes

def checked_revision(run,record,row,source,revision):
    folder=row["folder"]
    if not isinstance(revision,str) or not re.fullmatch(r"field-"+re.escape(folder)+r"-[0-9a-f]{32}",revision):raise ValueError("无效修正版ID")
    base=(Path(run)/"external-corrections").resolve();p=(base/revision).resolve()
    if p.parent!=base or p.name!=revision:raise ValueError("修正版路径无效")
    a=json.loads((p/"audit.json").read_text(encoding="utf-8"))
    if a.get("schema")!=1 or a.get("freeze_id")!=record["freeze_id"] or a.get("folder")!=folder or a.get("input_sha256")!=row["input_sha256"] or a.get("automatic_row_sha256")!=digest(canonical(row)) or a.get("trial_sha256")!=sha(Path(run)/"trial.json"):
        raise ValueError("人工修正版与父运行不一致")
    specs=record["manifest"]["layers"]
    expected={"mask.png","overlay.png","summary.csv","rules.json","measurement_source.py"}|{"layer-"+k+".npy" for k in specs}
    if "objects.csv" in a["output_sha256"]:expected.add("objects.csv")
    if set(a["output_sha256"])!=expected or any(sha(p/f)!=a["output_sha256"][f] for f in expected):raise ValueError("人工修正文件已改变")
    if sha(p/"rules.json")!=a["rule_sha256"]:raise ValueError("重算规则不一致")
    rules=validate_rules(json.loads((p/"rules.json").read_text(encoding="utf-8")),record)
    image=rgb8(source)
    if sha(source)!=row["input_sha256"]:raise ValueError("原图已变更")
    layers={k:load_layer(p,k,s,{"layer_"+k+"_sha256":a["output_sha256"]["layer-"+k+".npy"]},image.shape[:2]) for k,s in specs.items()}
    auto_layers={k:load_layer(Path(run)/folder,k,s,row,image.shape[:2]) for k,s in specs.items()}
    automatic,auto_mask=measure(image,auto_layers,rules)
    values,mask=measure(image,layers,rules)
    if not same_objects(read_rows(Path(run)/folder/"objects.csv"),measure_objects(image,auto_layers,rules)):raise ValueError("自动对象重算不一致")
    if rules["schema"]==2:
        if "objects.csv" not in expected or not same_objects(read_rows(p/"objects.csv"),measure_objects(image,layers,rules)):raise ValueError("人工对象重算不一致")
    elif "objects.csv" in expected:raise ValueError("规则版本与对象文件不一致")
    with Image.open(p/"mask.png") as im:stored=np.asarray(im).copy()
    with Image.open(Path(run)/folder/"mask.png") as im:original=np.asarray(im).copy()
    if not np.array_equal(mask,stored) or not np.array_equal(auto_mask,original):raise ValueError("Mask重算不一致")
    if set(a["metrics"])!=set(values) or set(a["automatic_metrics"])!=set(values) or any(not comparable(a["metrics"][k],v) or not comparable(a["automatic_metrics"][k],automatic[k]) or not comparable(row.get("metric_"+k),automatic[k]) for k,v in values.items()):raise ValueError("重算指标不一致")
    records=read_rows(p/"summary.csv")
    if len(records)!=1 or records[0].get("status")!="MANUAL_CORRECTION" or set(records[0])!={"status",*("metric_"+k for k in values)} or any(not comparable(records[0].get("metric_"+k),v) for k,v in values.items()):raise ValueError("人工汇总不一致")
    return p,a,values

def revisions(run,record,row,source):
    items=[]
    for p in sorted((Path(run)/"external-corrections").glob("field-"+row["folder"]+"-*")):
        try:
            _,a,_=checked_revision(run,record,row,source,p.name)
            items.append(dict(id=p.name,created=a["created"],reason=a["reason"]))
        except (ValueError,OSError,KeyError,TypeError):continue
    return items

def export_selected(registry,project,run,sources,selection,destination):
    record,m,rows=checked_run(registry,project,run,sources)
    if set(selection)!={r["folder"] for r in rows}:raise ValueError("须明确选择每个视野")
    output=[]
    for r in rows:
        rev=selection[r["folder"]];row=dict(r,result_source="EXTERNAL_FROZEN",manual_revision="",manual_audit_sha256="",
             algorithm_id=m["manifest"]["algorithm_id"],algorithm_version=m["manifest"]["version"],freeze_id=record["freeze_id"],
             package_id=record["package_id"],runner_image_id=record["runner_image_id"],parameter_sha256=digest(canonical(record["params"])))
        if rev is not None:
            p,a,values=checked_revision(run,record,r,sources[r["folder"]],rev)
            for k,v in values.items():row["automatic_metric_"+k]=r["metric_"+k];row["metric_"+k]=v
            for k in ("mask","overlay",*("layer_"+k for k in record["manifest"]["layers"])):
                key=k+"_sha256";file=k+".png" if k in ("mask","overlay") else "layer-"+k[6:]+".npy"
                row["automatic_"+key]=r[key];row[key]=a["output_sha256"][file]
            if "objects.csv" in a["output_sha256"]:row["automatic_objects_sha256"]=r["objects_sha256"];row["objects_sha256"]=a["output_sha256"]["objects.csv"]
            row.update(result_source="MANUAL_CORRECTION",manual_revision=rev,manual_audit_sha256=sha(p/"audit.json"))
        output.append(row)
    # Different rule definitions within the same output are not silently accepted.
    selected_rules={json.loads((Path(run)/"external-corrections"/r["manual_revision"]/"audit.json").read_text(encoding="utf-8"))["rule_sha256"] for r in output if r["manual_revision"]}
    if len(selected_rules)>1:raise ValueError("人工修正版使用不同重算规则，请统一审核")
    checked_run(registry,project,run,sources)
    with Path(destination).open("xb") as f:f.write(csv_bytes(output))
    return Path(destination)
