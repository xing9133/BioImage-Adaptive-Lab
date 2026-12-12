"""Immutable records for installed specialists. Never execute stored or imported source."""
import json,re,math
from pathlib import Path
from registry import canonical,digest,stamp
from engine import sha
from specialist_local import verify_local,execution_identity,run_local
from specialist_packages import SPECS
from physical_scale import validate_scale
from algorithms.seed import rgb8

def freeze_local(registry,root,note):
    if not isinstance(note,str) or not note.strip():raise ValueError("需填写人工审核意见")
    root=Path(root);m,rows=verify_local(root)
    if m.get("status")!="COMPLETE" or any(r["status"]!="OK" for r in rows) or not rows:
        raise ValueError("必须完整成功运行校准集")
    hashes=[r["input_sha256"] for r in rows]
    if len(set(hashes))!=len(hashes):raise ValueError("校准图片重复")
    kind=m["algorithm"];identity=execution_identity(kind)
    if m.get("execution_identity")!=identity or m["source_sha256"]!=identity["source_sha256"]:
        raise ValueError("旧运行或不同安装版本不能直接冻结，请重新校准运行")
    fields=dict(schema=1,identity=identity,parameters=m["parameters"],physical_scale=validate_scale(m.get("physical_scale")))
    fid=digest(canonical(fields))
    record=dict(fields,freeze_id=fid,note=note.strip(),created=stamp(),calibration_inputs=hashes,
                provenance_sha256=sha(root/"provenance.json"),summary_sha256=m["summary_sha256"],
                accuracy_certified=False)
    dest=registry.root/"local-specialist-frozen";dest.mkdir(exist_ok=True)
    with (dest/(fid+".json")).open("xb") as f:f.write(canonical(record))
    return fid

def get_local(registry,fid,compatible=True):
    if not isinstance(fid,str) or not re.fullmatch(r"[0-9a-f]{64}",fid):raise ValueError("无效冻结ID")
    p=registry.root/"local-specialist-frozen"/(fid+".json")
    record=json.loads(p.read_text(encoding="utf-8"))
    fields={k:record[k] for k in ("schema","identity","parameters","physical_scale")}
    if digest(canonical(fields))!=fid or record["freeze_id"]!=fid:raise ValueError("冻结记录已修改")
    kind=record["identity"]["algorithm"]
    if compatible and record["identity"]!=execution_identity(kind):raise ValueError("当前安装版本或依赖环境不匹配")
    return record

def list_local(registry,kind=None):
    result=[]
    for p in sorted((registry.root/"local-specialist-frozen").glob("*.json")):
        try:
            r=get_local(registry,p.stem,False)
            if kind is not None and r["identity"]["algorithm"]!=kind:continue
            r["compatible"]=r["identity"]==execution_identity(r["identity"]["algorithm"])
            result.append(r)
        except (OSError,ValueError,KeyError):continue
    return result

def lock_local(registry,fid,project):
    record=get_local(registry,fid)
    project=Path(project).resolve();project.mkdir(parents=True,exist_ok=True)
    if any((project/f).exists() for f in ("algorithm-lock.json","external-lock.json")):raise ValueError("项目已锁定其他执行后端")
    path=project/"specialist-lock.json"
    lock=dict(schema=1,kind=record["identity"]["algorithm"],freeze_id=fid,created=stamp())
    try:
        with path.open("xb") as f:f.write(canonical(lock))
    except FileExistsError:
        old=local_lock(registry,project)
        if old["freeze_id"]!=fid:raise ValueError("项目版本已锁定，必须新建重分析目录")
        return old
    return lock

def local_lock(registry,project):
    p=Path(project)
    if any((p/f).exists() for f in ("algorithm-lock.json","external-lock.json")):raise ValueError("项目锁冲突")
    lock=json.loads((p/"specialist-lock.json").read_text(encoding="utf-8"))
    r=get_local(registry,lock["freeze_id"])
    if lock["schema"]!=1 or lock["kind"]!=r["identity"]["algorithm"]:raise ValueError("项目锁无效")
    return lock

def run_locked_local(registry,project,paths,progress=lambda *args:None):
    lock=local_lock(registry,project);r=get_local(registry,lock["freeze_id"])
    return run_local(lock["kind"],paths,Path(project)/"runs",r["parameters"],progress,
                     scale=r["physical_scale"],freeze_id=r["freeze_id"],required_identity=r["identity"])
