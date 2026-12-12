"""Read-only result adapter for locked external algorithms. No host execution."""
import io,json,zipfile,hashlib
from pathlib import Path
from PIL import Image
from registry import canonical
from workspace_preview import sha,rgb8
from external_freeze import get_frozen,verify_trial
from extension_review import get_external
from review_bundle import read_rows,csv_bytes

KIND="__external_frozen__"

def project_record(registry,project):
    root=Path(project)
    if any((root/f).exists() for f in ("algorithm-lock.json","specialist-lock.json")):
        raise ValueError("项目锁冲突")
    lock=json.loads((root/"external-lock.json").read_text(encoding="utf-8"))
    if lock.get("schema")!=1:raise ValueError("无效外部项目锁")
    return get_frozen(registry,lock["freeze_id"])

def workspace_rows(rows):
    return [dict(r,folder=f"{i:03d}") for i,r in enumerate(rows,1)]

def checked_run(registry,project,run,sources):
    record=project_record(registry,project)
    run=Path(run).resolve()
    if run.parent!=(Path(project)/"runs").resolve():raise ValueError("运行不属于锁定项目")
    m,_=verify_trial(registry,record["package_id"],run/"trial.json")
    if m.get("freeze_id")!=record["freeze_id"] or m["runner_image_id"]!=record["runner_image_id"] or m["params"]!=record["params"]:
        raise ValueError("运行身份与冻结版本不一致")
    rows=workspace_rows(read_rows(run/"summary.csv"))
    if set(sources)!={r["folder"] for r in rows}:raise ValueError("原图映射不完整")
    for r in rows:
        if sha(sources[r["folder"]])!=r["input_sha256"]:raise ValueError("原图已变化")
    return record,m,rows

def export_results(registry,project,run,sources,destination):
    record,m,rows=checked_run(registry,project,run,sources)
    for r in rows:
        r.update(result_source="EXTERNAL_FROZEN",algorithm_id=m["manifest"]["algorithm_id"],
                 algorithm_version=m["manifest"]["version"],freeze_id=record["freeze_id"],
                 package_id=record["package_id"],runner_image_id=record["runner_image_id"],
                 parameter_sha256=hashlib.sha256(canonical(record["params"])).hexdigest())
    with Path(destination).open("xb") as f:f.write(csv_bytes(rows))
    return Path(destination)

def export_review(registry,project,run,sources,folder,destination,question):
    record,m,rows=checked_run(registry,project,run,sources)
    row=next((r for r in rows if r["folder"]==folder),None)
    if row is None:raise ValueError("视野不匹配")
    source=Path(sources[folder]);a=rgb8(source)
    if sha(source)!=row["input_sha256"]:raise ValueError("原图读取期间变化")
    buf=io.BytesIO();Image.fromarray(a).save(buf,format="PNG")
    report,_=get_external(registry,record["package_id"])
    with zipfile.ZipFile(registry.root/"external-quarantine"/(record["package_id"]+".zip")) as z:code=z.read("algorithm.py")
    if hashlib.sha256(code).hexdigest()!=report["manifest"]["source_sha256"]:raise ValueError("源码字节已变化")
    # Explicit local export only; preserve RGB pixel values, no original filename/metadata.
    fields={k:v for k,v in row.items() if k!="image"}
    identity={k:record[k] for k in ("freeze_id","package_id","runner_image_id","params","manifest")}
    files={"field.png":buf.getvalue(),"algorithm.py":code,
           "identity.json":canonical(identity),"result.json":canonical(fields),
           "REQUEST.txt":("请核查原图与预测Mask、轮廓、对象表及源码。不要依据预期组间差异修改算法。需要改进时生成新的候选ZIP，不覆盖冻结版本。\n"+question).encode("utf-8")}
    for name in ("mask.png","overlay.png","objects.csv"):
        files[name]=(Path(run)/folder/name).read_bytes()
        if hashlib.sha256(files[name]).hexdigest()!=row[name.split(".")[0]+"_sha256"]:raise ValueError("复核文件读取期间变化")
    for name in m["manifest"].get("layers",{}):
        file="layer-"+name+".npy";files[file]=(Path(run)/folder/file).read_bytes()
        if hashlib.sha256(files[file]).hexdigest()!=row["layer_"+name+"_sha256"]:raise ValueError("标签层读取期间变化")
    files["files-sha256.json"]=canonical({k:hashlib.sha256(v).hexdigest() for k,v in files.items()})
    with Path(destination).open("xb") as f:
        with zipfile.ZipFile(f,"w",zipfile.ZIP_DEFLATED) as z:
            for k,v in files.items():z.writestr(k,v)
    return Path(destination)
