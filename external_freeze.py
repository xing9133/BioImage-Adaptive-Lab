"""External candidate freeze and reuse. Never promotes Python into the host registry."""
import json,re
from pathlib import Path
from registry import canonical,digest,stamp
from engine import sha
from review_bundle import read_rows
from extension_review import get_external
from external_runner import run_external,backend

def verify_trial(registry,pid,trial):
    trial=Path(trial).resolve()
    if trial.name!="trial.json":raise ValueError("请选择trial.json")
    m=json.loads(trial.read_text(encoding="utf-8"))
    report,_=get_external(registry,pid)
    if report["flags"]:raise ValueError("源码存在静态审核风险提示")
    if m.get("schema")!=1 or m.get("package_id")!=pid or m.get("manifest")!=report["manifest"] or m.get("status")!="COMPLETE":
        raise ValueError("试运行不完整或与算法包不符")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",m["runner_image_id"]):raise ValueError("镜像ID无效")
    if sha(trial.parent/"summary.csv")!=m["summary_sha256"]:raise ValueError("汇总已修改")
    rows=read_rows(trial.parent/"summary.csv")
    if not rows or len(rows)!=m["expected_fields"]:raise ValueError("试运行视野不完整")
    inputs=[]
    for i,r in enumerate(rows,1):
        if r["status"]!="OK" or int(r["field"])!=i or not re.fullmatch(r"[0-9a-f]{64}",r["input_sha256"]):
            raise ValueError("失败或不完整视野")
        inputs.append(r["input_sha256"])
        for file,key in (("mask.png","mask_sha256"),("overlay.png","overlay_sha256"),("objects.csv","objects_sha256")):
            if sha(trial.parent/f"{i:03d}"/file)!=r[key]:raise ValueError("试运行输出已修改："+file)
        for name in m["manifest"].get("layers",{}):
            if sha(trial.parent/f"{i:03d}"/("layer-"+name+".npy"))!=r["layer_"+name+"_sha256"]:raise ValueError("标签层已修改："+name)
    if len(inputs)!=len(set(inputs)):raise ValueError("校准集包含重复图像")
    return m,inputs

def freeze_external(registry,pid,trial,note):
    if not isinstance(note,str) or not note.strip():raise ValueError("需要人工审核意见")
    m,inputs=verify_trial(registry,pid,trial)
    _,image=backend(2) if m["manifest"].get("schema")==2 else backend()
    if image!=m["runner_image_id"]:raise ValueError("当前镜像与试运行镜像不同")
    identity={"schema":1,"package_id":pid,"runner_image_id":image,"params":m["params"],
              "manifest":m["manifest"]}
    fid=digest(canonical(identity))
    record=dict(identity,freeze_id=fid,created=stamp(),review_note=note.strip(),
                trial_sha256=sha(trial),summary_sha256=m["summary_sha256"],calibration_inputs=inputs,
                accuracy_certified=False,security_certified=False)
    root=registry.root/"external-frozen";root.mkdir(exist_ok=True)
    with (root/(fid+".json")).open("xb") as f:f.write(canonical(record))
    return fid

def get_frozen(registry,fid):
    if not isinstance(fid,str) or not re.fullmatch(r"[0-9a-f]{64}",fid):raise ValueError("无效冻结ID")
    p=registry.root/"external-frozen"/(fid+".json")
    r=json.loads(p.read_text(encoding="utf-8"))
    identity={k:r[k] for k in ("schema","package_id","runner_image_id","params","manifest")}
    if digest(canonical(identity))!=fid or r["freeze_id"]!=fid:raise ValueError("冻结记录不一致")
    report,_=get_external(registry,r["package_id"])
    if report["manifest"]!=r["manifest"] or report["flags"]:raise ValueError("冻结源码不再可用")
    return r

def list_frozen(registry,pid=None):
    rows=[]
    for p in sorted((registry.root/"external-frozen").glob("*.json")):
        try:
            r=get_frozen(registry,p.stem)
            if pid is None or r["package_id"]==pid:rows.append(r)
        except (OSError,ValueError,KeyError):continue
    return rows

def lock_external(registry,fid,project):
    record=get_frozen(registry,fid)
    project=Path(project).resolve();project.mkdir(parents=True,exist_ok=True)
    if any((project/f).exists() for f in ("algorithm-lock.json","specialist-lock.json")):raise ValueError("目录已被内置算法占用")
    path=project/"external-lock.json"
    lock={"schema":1,"freeze_id":fid,"created":stamp()}
    try:
        with path.open("x",encoding="utf-8") as f:json.dump(lock,f,ensure_ascii=False,indent=2)
    except FileExistsError:
        old=json.loads(path.read_text(encoding="utf-8"))
        if old.get("freeze_id")!=fid:raise ValueError("项目已锁定其他外部版本，请新建重分析目录")
        return old
    return lock

def run_frozen_external(registry,project,paths,progress=lambda *args:None):
    project=Path(project).resolve()
    if any((project/f).exists() for f in ("algorithm-lock.json","specialist-lock.json")):raise ValueError("项目锁冲突")
    lock=json.loads((project/"external-lock.json").read_text(encoding="utf-8"))
    if lock.get("schema")!=1:raise ValueError("项目锁无效")
    r=get_frozen(registry,lock["freeze_id"])
    return run_external(registry,r["package_id"],paths,project/"runs",r["params"],r["review_note"],
                        progress,required_image=r["runner_image_id"],freeze_id=r["freeze_id"])
