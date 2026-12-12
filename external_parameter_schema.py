"""Optional, declarative external parameter form. Never executes code from a schema."""
import re,math
from pathlib import Path
from external_protocol import parse_json

def validate_schema(data,manifest):
    if not isinstance(data,dict) or set(data)!={"schema","source_sha256","fields"} or type(data["schema"]) is not int or data["schema"]!=1 or data["source_sha256"]!=manifest["source_sha256"]:
        raise ValueError("参数表与候选源码不匹配")
    fields=data["fields"]
    if not isinstance(fields,dict) or len(fields)>64:raise ValueError("参数字段超限")
    def valid_number(v,kind):
        return type(v) in (int,float) and abs(v)<=1e15 and math.isfinite(v) and (kind!="integer" or type(v) is int)
    for key,f in fields.items():
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,63}",key) or not isinstance(f,dict) or set(f)!={"label","unit","description","type","min","max","default"}:
            raise ValueError("参数定义格式错误")
        if f["type"] not in ("integer","number"):raise ValueError("参数仅支持整数或有限数值")
        for name in ("label","unit","description"):
            if not isinstance(f[name],str) or len(f[name])>500 or (name!="unit" and not f[name].strip()):raise ValueError("参数说明无效")
        if not all(valid_number(f[k],f["type"]) for k in ("min","max")) or f["min"]>f["max"]:raise ValueError("参数范围无效")
        if f["default"] is not None and (not valid_number(f["default"],f["type"]) or not f["min"]<=f["default"]<=f["max"]):
            raise ValueError("参数默认值不符合范围")
    return fields

def load_schema(path,manifest):
    path=Path(path)
    if path.stat().st_size>128*1024:raise ValueError("参数表超过128KiB")
    return validate_schema(parse_json(path.read_text(encoding="utf-8-sig")),manifest)

def values(fields,raw):
    if set(fields)!=set(raw):raise ValueError("参数不完整")
    out={}
    for k,f in fields.items():
        s=raw[k].strip()
        if not s:raise ValueError("缺少校准值："+f["label"])
        v=int(s) if f["type"]=="integer" else float(s)
        if not math.isfinite(v) or not f["min"]<=v<=f["max"]:raise ValueError("超出校准范围："+f["label"])
        out[k]=v
    return out
