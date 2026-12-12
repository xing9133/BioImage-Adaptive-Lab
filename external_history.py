"""Select a previous immutable external freeze; never rewrite an existing project lock."""
from pathlib import Path
from registry import canonical,stamp
from workspace_preview import sha
from external_workspace import project_record
from external_freeze import get_frozen,lock_external,list_frozen

def history(registry,algorithm_id=None):
    rows=list_frozen(registry)
    return sorted((r for r in rows if algorithm_id is None or r["manifest"]["algorithm_id"]==algorithm_id),
                  key=lambda r:(r["manifest"]["algorithm_id"],r["created"],r["freeze_id"]),reverse=True)

def fork_previous(registry,original,destination,fid):
    original=Path(original).resolve();destination=Path(destination).resolve()
    old=project_record(registry,original);target=get_frozen(registry,fid)
    if old["manifest"]["algorithm_id"]!=target["manifest"]["algorithm_id"]:raise ValueError("回滚仅限同一算法ID")
    if old["freeze_id"]==fid:raise ValueError("请选择不同冻结版本")
    if destination==original or destination.is_relative_to(original) or original.is_relative_to(destination):raise ValueError("必须选择独立目录")
    destination.mkdir(parents=True,exist_ok=True)
    if any(destination.iterdir()):raise ValueError("回滚目录必须为空")
    old_hash=sha(original/"external-lock.json")
    lock_external(registry,fid,destination)
    audit=dict(schema=1,action="reanalysis_with_previous_freeze",source_freeze_id=old["freeze_id"],target_freeze_id=fid,
               source_lock_sha256=old_hash,created=stamp(),accuracy_certified=False)
    with (destination/"external-reanalysis.json").open("xb") as f:f.write(canonical(audit))
    if sha(original/"external-lock.json")!=old_hash:raise ValueError("原项目锁已改变，请核查新项目")
    return destination
