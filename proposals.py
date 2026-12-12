"""Data-only parameter proposals. No external Python, eval or dynamic imports."""
import json
import math
import re
import tempfile
from pathlib import Path
from registry import SOURCE_FILES,build_bundle,digest,canonical,inspect_bundle,environment

# Deliberately conservative ranges for the existing image scales. No unit conversion.
TW={"purple_threshold":(1,100,int),"opening_kernel":(1,31,int),"closing_kernel":(1,31,int),
    "min_area":(10,5000,int),"min_sigma":(1,12,float),"max_sigma":(2,25,float),
    "num_sigma":(2,12,int),"log_threshold":(.01,.5,float),"overlap":(0,1,float),
    "center_intensity_max":(1,254,int),"local_contrast_min":(0,100,int),
    "min_distance":(0,30,int),"radius_factor":(0,1.5,float),"center_radius":(1,12,int),
    "ring_inner":(2,25,int),"ring_outer":(3,30,int)}
NC={"cytoplasm_strategy":(0,1,int),"dapi_sigma":(.5,12,float),"dapi_threshold":(1,254,int),"closing_radius":(1,15,int),
    "min_nucleus_area":(50,5000,int),"peak_distance":(2,60,int),"peak_height":(1,50,int),
    "green_sigma":(.5,20,float),"green_threshold":(1,254,int),"cytoplasm_inner":(1,25,int),
    "cytoplasm_outer":(2,100,int),"min_cytoplasm_area":(20,5000,int),"border":(0,30,int)}
SCHEMAS={"migration":TW,"invasion":TW,"nc":NC}
ROOT=Path(__file__).resolve().parent

def strict_object(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError("JSON含重复键")
        d[k]=v
    return d

def read_proposal(path):
    path=Path(path)
    if path.stat().st_size>32768:raise ValueError("提案文件过大")
    return json.loads(path.read_text(encoding="utf-8-sig"),object_pairs_hook=strict_object,
                      parse_constant=lambda s:(_ for _ in ()).throw(ValueError("禁止非有限数值")))

def validate_changes(kind,base,changes):
    if kind not in SCHEMAS:raise ValueError("目前只开放Transwell和核质比参数提案")
    schema=SCHEMAS[kind]
    if not isinstance(changes,dict) or not changes or not set(changes).issubset(schema):
        raise ValueError("包含未知参数或空变更")
    if set(base)!=set(schema):raise ValueError("基线参数与当前规范不兼容")
    out=dict(base)
    for key,v in changes.items():
        low,high,t=schema[key]
        if type(v) not in (int,float) or not low<=v<=high or not math.isfinite(v) or (t is int and type(v) is not int):
            raise ValueError("参数超出类型或范围："+key)
        out[key]=t(v)
    if kind=="nc":
        if out["cytoplasm_inner"]>=out["cytoplasm_outer"]:raise ValueError("胞质内外半径无效")
    else:
        if out["min_sigma"]>=out["max_sigma"]:raise ValueError("LoG尺度无效")
        if not out["center_radius"]<out["ring_inner"]<out["ring_outer"]:raise ValueError("局部环形区域无效")
        if any(out[k]%2==0 for k in ("opening_kernel","closing_kernel")):raise ValueError("形态学核必须为奇数")
    if out==base:raise ValueError("没有实际参数变更")
    return out

def source_for(kind,params,version):
    # Only append a literal dictionary with validated numeric values to trusted installed source.
    # All strings used here are generated locally or fixed algorithm IDs.
    source=(ROOT/"algorithms/seed.py").read_text(encoding="utf-8")
    return source+"\n# Locally generated, data-only parameter variant\n"+(
        "CATALOG["+repr(kind)+"] = dict(CATALOG["+repr(kind)+"], params="+repr(params)+", version="+repr(version)+")\n")

def make_proposal(registry,kind,changes,reason,base_id=None):
    base_id=base_id or registry.capture(kind)
    return dict(schema=1,kind=kind,base_package_id=base_id,changes=changes,reason=reason)

def register_proposal(registry,proposal):
    if not isinstance(proposal,dict) or set(proposal)!={"schema","kind","base_package_id","changes","reason"} or type(proposal["schema"]) is not int or proposal["schema"]!=1:
        raise ValueError("提案结构无效")
    kind=proposal["kind"]
    if not isinstance(kind,str) or kind not in SCHEMAS:raise ValueError("不支持的实验类型")
    reason=proposal["reason"]
    if not isinstance(reason,str) or not reason.strip() or len(reason)>4000:raise ValueError("需要简明的改进原因")
    baseline=registry.get(proposal["base_package_id"])
    if not baseline["trusted"] or baseline["kind"]!=kind:raise ValueError("基线必须为同类型可信本地算法")
    _,bm,bc=inspect_bundle(baseline["archive"])
    if bm["environment"]!=environment():raise ValueError("基线环境不一致")
    # Accept only current installed templates or their locally generated parameter variants.
    for name in SOURCE_FILES:
        if name=="algorithms/seed.py":continue
        if bc[name]!=(ROOT/name).read_bytes():raise ValueError("基线源码不是当前受控模板；旧版仍可独立复现")
    original=(ROOT/"algorithms/seed.py").read_bytes()
    variant=source_for(kind,bm["parameters"],bm["version"]).encode("utf-8")
    if bc["algorithms/seed.py"] not in (original,variant):
        raise ValueError("基线算法结构已变化，不能直接套用参数提案")
    params=validate_changes(kind,bm["parameters"],proposal["changes"])
    version="adaptive-"+digest(canonical({"base":baseline["id"],"parameters":params}))[:12]
    from algorithms.seed import CATALOG
    item=dict(CATALOG[kind],params=params,version=version)
    with tempfile.TemporaryDirectory(prefix="bioimage-proposal-") as tmp:
        tmp=Path(tmp)
        for name in SOURCE_FILES:
            dest=tmp/name;dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes((ROOT/name).read_bytes())
        (tmp/"algorithms/seed.py").write_bytes(source_for(kind,params,version).encode("utf-8"))
        blob=build_bundle(kind,item,tmp)
    # Trusted means locally constructed code, not scientific approval.
    pid=registry._register(blob,trusted=True)
    with registry.connect() as c:
        c.execute("CREATE TABLE IF NOT EXISTS proposals (id TEXT PRIMARY KEY, baseline TEXT NOT NULL, proposal TEXT NOT NULL)")
        c.execute("INSERT OR IGNORE INTO proposals VALUES(?,?,?)",(pid,baseline["id"],canonical(proposal).decode()))
    return pid

def proposal_record(registry,pid):
    with registry.connect() as c:
        c.execute("CREATE TABLE IF NOT EXISTS proposals (id TEXT PRIMARY KEY, baseline TEXT NOT NULL, proposal TEXT NOT NULL)")
        row=c.execute("SELECT baseline,proposal FROM proposals WHERE id=?",(pid,)).fetchone()
    if row is None:raise ValueError("未找到本地参数提案")
    return row["baseline"],json.loads(row["proposal"])

def template(registry,kind,base_id=None):
    if kind not in SCHEMAS:raise ValueError("不支持的类型")
    pid=base_id or registry.capture(kind)
    row=registry.get(pid)
    if not row["trusted"] or row["kind"]!=kind:raise ValueError("基线不可信或类型不匹配")
    return dict(schema=1,kind=kind,base_package_id=pid,changes={},reason="描述分割误差及改进理由")
