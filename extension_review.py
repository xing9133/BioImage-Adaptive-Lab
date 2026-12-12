"""Quarantine and inspect external algorithm source. Never import or execute it."""
import ast
import io
import json
import re
import zipfile
from pathlib import Path
from registry import canonical,digest,stamp

MAX_BYTES=1024*1024
FILES={"manifest.json","algorithm.py","README.md"}
SAFE_IMPORTS={"numpy","scipy","skimage","cv2","math"}
FLAG_CALLS={"eval","exec","compile","open","__import__","getattr","setattr","delattr","globals","locals","input","breakpoint"}
FLAG_ATTRS={"system","popen","spawn","fork","connect","urlopen","write","write_text","write_bytes","unlink","remove","rmdir","rmtree","load","save","imread","imwrite","fromfile","tofile","ctypes","__dict__","__class__","__subclasses__"}

def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError("重复JSON字段")
        out[k]=v
    return out

def inspect_external(blob):
    if len(blob)>MAX_BYTES:raise ValueError("扩展包过大")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        infos=z.infolist()
        if len(infos)!=len(FILES) or {i.filename for i in infos}!=FILES:raise ValueError("扩展包只接受规定的三个文件")
        if sum(i.file_size for i in infos)>MAX_BYTES or any(i.flag_bits&1 for i in infos):raise ValueError("扩展包大小或加密状态不支持")
        data={k:z.read(k) for k in FILES}
    m=json.loads(data["manifest.json"].decode("utf-8-sig"),object_pairs_hook=unique,
                 parse_constant=lambda s:(_ for _ in ()).throw(ValueError("非法数字")))
    expected={"schema","algorithm_id","name","version","input","metrics","dependencies","scope","source_sha256"}
    if not isinstance(m,dict) or type(m.get("schema")) is not int or m["schema"] not in (1,2):raise ValueError("扩展清单版本错误")
    if m["schema"]==2:expected.add("layers")
    if set(m)!=expected:raise ValueError("扩展清单格式错误")
    if m["schema"]==2:
        layers=m["layers"]
        if not isinstance(layers,dict) or not 1<=len(layers)<=4:raise ValueError("需声明1–4个独立标签层")
        for key,value in layers.items():
            if not re.fullmatch(r"[a-z][a-z0-9_]{0,31}",key) or not isinstance(value,dict) or set(value)!={"type","description"} or value["type"] not in ("binary","instances") or not isinstance(value["description"],str) or not 0<len(value["description"].strip())<=500:raise ValueError("标签层定义无效")
    if not isinstance(m["algorithm_id"],str) or not re.fullmatch(r"[a-z][a-z0-9_]{1,63}",m["algorithm_id"]):
        raise ValueError("算法ID无效")
    for k in ("name","version","scope"):
        if not isinstance(m[k],str) or not 0<len(m[k].strip())<=1000:raise ValueError("缺少文本："+k)
    if m["input"]!="rgb8_array_v1":raise ValueError("第一版接口仅规定RGB8数组输入")
    if not isinstance(m["metrics"],dict) or not 1<=len(m["metrics"])<=32:
        raise ValueError("需声明1–32个定量指标及单位")
    if any(not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,63}",k) or not isinstance(v,str) or not 0<len(v)<=80 for k,v in m["metrics"].items()):
        raise ValueError("指标名称或单位无效")
    if not isinstance(m["dependencies"],list) or len(m["dependencies"])>20 or any(not isinstance(s,str) or len(s)>120 for s in m["dependencies"]):
        raise ValueError("依赖声明无效")
    if digest(data["algorithm.py"])!=m["source_sha256"]:raise ValueError("源码SHA256不匹配")
    source=data["algorithm.py"].decode("utf-8-sig")
    if len(source)>100000:raise ValueError("源码超过静态审核范围")
    data["README.md"].decode("utf-8-sig")
    tree=ast.parse(source,filename="algorithm.py")
    nodes=list(ast.walk(tree))
    if len(nodes)>20000:raise ValueError("源码AST过大")
    imports=set();flags=[]
    def flag(node,reason):
        flags.append({"line":getattr(node,"lineno",0),"reason":reason})
    for node in nodes:
        if isinstance(node,ast.Import):
            for a in node.names:
                imports.add(a.name)
                if a.name.split(".")[0] not in SAFE_IMPORTS:flag(node,"需审核导入："+a.name)
        elif isinstance(node,ast.ImportFrom):
            name=node.module or "";imports.add(name)
            if node.level or name.split(".")[0] not in SAFE_IMPORTS:flag(node,"需审核导入："+name)
        elif isinstance(node,ast.Call):
            f=node.func
            if isinstance(f,ast.Name) and f.id in FLAG_CALLS:flag(node,"需审核调用："+f.id)
            if isinstance(f,ast.Attribute) and (f.attr in FLAG_ATTRS or f.attr.startswith("__")):flag(node,"需审核调用："+f.attr)
        elif isinstance(node,ast.Attribute) and node.attr.startswith("__"):flag(node,"需审核双下划线属性："+node.attr)
        elif isinstance(node,(ast.Global,ast.Nonlocal)):flag(node,"需审核全局状态")
    functions=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="analyze"]
    if len(functions)!=1:raise ValueError("必须声明唯一顶层 analyze(image, params)")
    args=functions[0].args
    if ([a.arg for a in args.posonlyargs+args.args]!=["image","params"] or args.vararg or args.kwarg or args.kwonlyargs or args.defaults):
        raise ValueError("analyze接口签名必须为(image, params)")
    for n in tree.body:
        if isinstance(n,ast.Expr) and not (isinstance(n.value,ast.Constant) and isinstance(n.value.value,str)):flag(n,"顶层表达式可能执行")
        if isinstance(n,(ast.For,ast.While,ast.With,ast.Try,ast.If)):flag(n,"顶层控制流可能执行")
        if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.decorator_list:flag(n,"装饰器可能执行")
    pid=digest(canonical({k:digest(v) for k,v in data.items()}))
    report={"schema":1,"id":pid,"manifest":m,"imports":sorted(imports),"flags":flags,
            "status":"QUARANTINED","execution_allowed":False,"security_certified":False,
            "note":"AST flags are incomplete review aids. No flags does not imply safe code. No executable promotion is available."}
    return report,source

def import_external(registry,path):
    path=Path(path)
    if path.stat().st_size>MAX_BYTES:raise ValueError("扩展包过大")
    blob=path.read_bytes()
    report,_=inspect_external(blob)
    root=registry.root/"external-quarantine";root.mkdir(exist_ok=True)
    target=root/(report["id"]+".zip")
    if target.exists():
        old,_=inspect_external(target.read_bytes())
        if old["id"]!=report["id"]:raise ValueError("隔离包完整性错误")
    else:
        with target.open("xb") as f:f.write(blob)
    return report

def list_external(registry):
    root=registry.root/"external-quarantine"
    result=[]
    for p in sorted(root.glob("*.zip")):
        try:
            report,_=inspect_external(p.read_bytes())
            if p.stem==report["id"]:result.append(report)
        except (OSError,ValueError,SyntaxError,zipfile.BadZipFile,RecursionError):continue
    return result

def get_external(registry,pid):
    if not isinstance(pid,str) or not re.fullmatch(r"[0-9a-f]{64}",pid):raise ValueError("扩展ID无效")
    p=registry.root/"external-quarantine"/(pid+".zip")
    if p.stat().st_size>MAX_BYTES:raise ValueError("隔离包过大")
    report,source=inspect_external(p.read_bytes())
    if report["id"]!=pid:raise ValueError("隔离包完整性错误")
    return report,source

def export_audit(registry,pid,destination,note):
    report,_=get_external(registry,pid)
    if not isinstance(note,str) or not note.strip():raise ValueError("请记录人工源码审核意见")
    report.update(review_note=note.strip(),reviewed_at=stamp())
    with Path(destination).open("xb") as f:f.write(canonical(report))
    return Path(destination)
