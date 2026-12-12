"""Conservative matching of frozen local packages; acquisition semantics are user-attested."""
import json
from pathlib import Path
from registry import environment
from algorithms.seed import rgb8

PROTOCOLS={
    "nc":"R=目的蛋白，G=鬼笔环肽，B=DAPI；850×850；采集、显示映射和像素尺度与算法验证条件一致",
    "migration":"结晶紫迁移；2048×1536；染色、倍率和像素尺度与算法验证条件一致",
    "invasion":"结晶紫侵袭；2048×1536；染色、倍率和像素尺度与算法验证条件一致",
    "ihc":"苏木精-DAB 40×肺组织历史条件；抗体定位、染色及像素尺度与算法验证条件一致"
}
SHAPES={"nc":(850,850,3),"migration":(1536,2048,3),"invasion":(1536,2048,3)}

def match_frozen(registry,kind,paths,confirmed=False):
    if kind not in PROTOCOLS:raise ValueError("未知实验类型")
    if confirmed is not True:raise ValueError("请确认实验类型、通道定义及成像条件")
    paths=[Path(p) for p in paths]
    if not paths:raise ValueError("请先导入图像")
    shapes=set()
    for p in paths:
        a=rgb8(p)
        if kind in SHAPES and a.shape!=SHAPES[kind]:
            raise ValueError("存在不兼容图像尺寸："+p.name)
        shapes.add(a.shape)
    if len(shapes)!=1:raise ValueError("同批图像尺寸不一致")
    candidates=[]
    rejected=[]
    env=environment()
    for item in registry.list():
        if item["kind"]!=kind or not item["trusted"] or not item["frozen"]:continue
        try:
            row=registry.get(item["id"])
            m=json.loads(row["manifest"])
            if m["environment"]!=env:
                rejected.append({"id":item["id"],"reason":"运行环境不同"});continue
            candidates.append({"id":item["id"],"version":m["version"],"name":m["name"],
                               "scope":m["scope"],"warning":m["warning"],"active":bool(item["active"])})
        except (ValueError,OSError,KeyError) as e:rejected.append({"id":item["id"],"reason":str(e)})
    candidates.sort(key=lambda x:(not x["active"],x["id"]))
    return {"kind":kind,"shape":list(next(iter(shapes))),"n_images":len(paths),"protocol":PROTOCOLS[kind],
            "candidates":candidates,"rejected":rejected,"accuracy_certified":False}
