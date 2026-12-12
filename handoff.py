"""Bind AI review proposals to the exact locally executed source snapshot."""
import json
from pathlib import Path
from registry import inspect_bundle,environment,SOURCE_FILES
from engine import sha
from proposals import SCHEMAS,ROOT,source_for,template

def compatible_template(registry,run,prov):
    """Return proposal template and reason; never substitute a different baseline."""
    kind=prov["algorithm"]
    if kind not in SCHEMAS:return None,"当前实验未开放受控提案"
    run=Path(run).resolve()
    lock=run.parent/"algorithm-lock.json"
    if lock.is_file():
        record=json.loads(lock.read_text(encoding="utf-8"))
        if record.get("kind")!=kind:raise ValueError("试运行/项目锁类型不一致")
        ids=[record["package_id"]]
    else:
        ids=[p["id"] for p in registry.list() if p["kind"]==kind and p["trusted"]]
        installed=registry.capture(kind)
        if installed not in ids:ids.append(installed)
    for pid in ids:
        row=registry.get(pid)
        if not row["trusted"] or row["kind"]!=kind:continue
        _,m,contents=inspect_bundle(row["archive"])
        if m["version"]!=prov["version"] or m["parameters"]!=prov["parameters"]:continue
        if m["environment"]!=environment() or m["environment"]["dependencies"]!=prov["dependencies"]:continue
        if any(sha(run/"source_snapshot"/name)!=m["files"][name] for name in SOURCE_FILES):continue
        # Legacy snapshots can still be reviewed, but cannot be reinterpreted by a new template.
        current=True
        for name in SOURCE_FILES:
            if name=="algorithms/seed.py":
                expected=((ROOT/name).read_bytes(),source_for(kind,m["parameters"],m["version"]).encode("utf-8"))
                current &= contents[name] in expected
            else:current &= contents[name]==(ROOT/name).read_bytes()
        if not current:return None,"历史源码与当前受控模板不同；仅导出复核资料，不生成错配提案"
        return template(registry,kind,pid),"已匹配实际运行源码"
    return None,"未找到与本次运行完全一致的可信算法包；仅导出复核资料"

def parameter_spec(kind):
    return {key:{"min":lo,"max":hi,"type":"integer" if t is int else "number"}
            for key,(lo,hi,t) in SCHEMAS[kind].items()}
