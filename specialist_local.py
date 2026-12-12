"""Run only explicitly installed application-owned specialists, never imported ZIP code."""
import json,uuid,base64,hashlib,zipfile,shutil
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from algorithms.seed import rgb8
from engine import sha,write_csv
from registry import canonical,stamp,environment
from external_protocol import decode_result,request
from review_bundle import read_rows,csv_bytes,clean_rows
from specialist_packages import SPECS
from physical_scale import validate_scale,scaled_fields
from specialists import (ihc_nuclear,ihc_dab_area,bodipy_droplets,fluorescence_mfi,filipin,
    tissue_dual,tandem_lc3,mitochondria_network,microglia_morphology,tissue_cell_dual)

INSTANCE_KINDS={'bodipy_droplets','ihc_nuclear','tissue_cell_dual'}
CHANNEL_KINDS={'tandem_lc3','tissue_dual'}

MODULES={m.__name__.split(".")[-1]:m for m in (ihc_nuclear,ihc_dab_area,bodipy_droplets,
    fluorescence_mfi,filipin,tissue_dual,tandem_lc3,mitochondria_network,microglia_morphology,tissue_cell_dual)}

def json_scalar(value):
    if isinstance(value,np.generic):return value.item()
    raise TypeError("仅允许数值型结果")

def execution_identity(kind):
    mod=MODULES[kind]
    base=Path(__file__).resolve().parent
    files=("specialist_local.py","physical_scale.py","external_protocol.py","engine.py","algorithms/seed.py",
           "specialist_packages.py","extension_review.py","registry.py")
    return dict(algorithm=kind,version=SPECS[kind]["version"],source_sha256=sha(mod.__file__),
                runtime_files={name:sha(base/name) for name in files},environment=environment())

def run_local(kind,paths,dest,params,progress=lambda *args:None,scale=None,freeze_id=None,required_identity=None):
    if kind not in MODULES:raise ValueError("仅允许已安装的固定专项算法")
    mod=MODULES[kind];spec=SPECS[kind]
    scale=validate_scale(scale)
    identity=execution_identity(kind)
    if required_identity is not None and identity!=required_identity:raise ValueError("当前安装源码或环境与冻结版本不一致；恢复原版本后再分析")
    if set(params)!=set(spec["params"]):raise ValueError("专项参数不完整")
    paths=[Path(p).resolve(strict=True) for p in paths]
    if not paths:raise ValueError("没有输入图片")
    source=Path(mod.__file__).read_bytes()
    root=Path(dest)/("specialist-"+uuid.uuid4().hex);root.mkdir(parents=True,exist_ok=False)
    snap=root/"source_snapshot";snap.mkdir()
    (snap/"algorithm.py").write_bytes(source)
    shutil.copyfile(__file__,snap/"specialist_local.py")
    meta=dict(schema=1,backend="installed_specialist",algorithm=kind,version=spec["version"],
              parameters=params,metrics=spec["metrics"],scope=spec["scope"],environment=environment(),
              source_sha256=sha(snap/"algorithm.py"),runner_sha256=sha(snap/"specialist_local.py"),
              created=stamp(),accuracy_certified=False,status="INCOMPLETE",expected_fields=len(paths),
              execution_identity=identity,physical_scale=scale,freeze_id=freeze_id)
    (root/"provenance.json").write_bytes(canonical(meta))
    rows=[]
    for i,p in enumerate(paths,1):
        folder=root/f"{i:03d}";folder.mkdir()
        row=dict(image=p.name,folder=folder.name,status="ERROR")
        try:
            h=sha(p);a=rgb8(p)
            # Reuse strict image and parameter contract, but do not execute supplied code.
            request(a,"",params)
            a.setflags(write=False)
            result=mod.analyze_instances(a,dict(params)) if kind in INSTANCE_KINDS else mod.analyze_channels(a,dict(params)) if kind in CHANNEL_KINDS else mod.analyze(a,dict(params))
            channels=result.get('channels')
            if kind in CHANNEL_KINDS and (channels is None or channels.shape!=(2,*a.shape[:2]) or channels.dtype!=np.int32 or np.any(channels<0)):
                raise ValueError('双通道标签无效')
            instances=result.get('instances')
            if kind in INSTANCE_KINDS:
                if instances is None or instances.shape!=a.shape[:2] or instances.dtype!=np.int32 or np.any(instances<0):raise ValueError('实例标签无效')
                ids=set(np.unique(instances))-{0};measured={x['id'] for x in result['objects']}
                if (kind!='tissue_cell_dual' and ids!=measured) or not measured<=ids:raise ValueError('实例ID与对象列表不匹配')
            m=result["mask"]
            if m.dtype!=np.uint8 or m.shape!=a.shape[:2]:raise ValueError("Mask格式不符")
            raw=json.dumps(dict(schema=1,summary=result["summary"],objects=result["objects"],
                mask=base64.b64encode(m.tobytes()).decode()),allow_nan=False,
                default=json_scalar).encode()
            summary,objects,mask=decode_result(raw,a.shape,spec["metrics"])
            if sha(p)!=h:raise ValueError("原图在运行时发生改变")
            overlay=a.copy()
            cv2.drawContours(overlay,cv2.findContours(mask,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0],-1,(0,230,130),2)
            Image.fromarray(mask).save(folder/"mask.png")
            Image.fromarray(overlay).save(folder/"overlay.png")
            objects=[dict(x,**scaled_fields(x,scale)) for x in objects]
            write_csv(folder/"objects.csv",objects)
            row.update(input_sha256=h,status="OK",**summary,**scaled_fields(summary,scale))
            for name,key in (("mask.png","mask_sha256"),("overlay.png","overlay_sha256"),("objects.csv","objects_sha256")):
                row[key]=sha(folder/name)
            if instances is not None:
                np.save(folder/"instances.npy",instances,allow_pickle=False)
                row["instances_sha256"]=sha(folder/"instances.npy")
            if channels is not None:
                np.save(folder/"channels.npy",channels,allow_pickle=False)
                row["channels_sha256"]=sha(folder/"channels.npy")
        except Exception as e:row["status"]="ERROR";row["error"]=str(e)[:2000]
        rows.append(row);write_csv(root/"summary.csv",rows);progress(i,len(paths),row)
    meta.update(status="COMPLETE" if all(x["status"]=="OK" for x in rows) else "PARTIAL",
                summary_sha256=sha(root/"summary.csv"))
    (root/"provenance.json").write_bytes(canonical(meta))
    return root,rows

def verify_local(root):
    root=Path(root)
    m=json.loads((root/"provenance.json").read_text(encoding="utf-8"))
    if m["backend"]!="installed_specialist" or m["algorithm"] not in MODULES:raise ValueError("不支持的运行记录")
    if sha(root/"summary.csv")!=m["summary_sha256"]:raise ValueError("汇总文件已修改")
    for f,key in (("algorithm.py","source_sha256"),("specialist_local.py","runner_sha256")):
        if sha(root/"source_snapshot"/f)!=m[key]:raise ValueError("源码记录已修改")
    rows=read_rows(root/"summary.csv")
    if len(rows)!=m["expected_fields"]:raise ValueError("运行不完整")
    for i,row in enumerate(rows,1):
        if row["folder"]!=f"{i:03d}":raise ValueError("视野目录错配")
        if row["status"]=="OK":
            for f,key in (("mask.png","mask_sha256"),("overlay.png","overlay_sha256"),("objects.csv","objects_sha256")):
                if sha(root/row["folder"]/f)!=row[key]:raise ValueError("结果文件已修改")
            if row.get("instances_sha256") and sha(root/row["folder"]/"instances.npy")!=row["instances_sha256"]:raise ValueError("实例标签已修改")
            if row.get("channels_sha256") and sha(root/row["folder"]/"channels.npy")!=row["channels_sha256"]:raise ValueError("双通道标签已修改")
    return m,rows

def export_local_summary(root,paths,destination):
    m,rows=verify_local(root)
    if len(paths)!=len(rows):raise ValueError("图片数量不一致")
    for p,row in zip(paths,rows):
        if row["status"]=="OK" and sha(p)!=row["input_sha256"]:raise ValueError("原图已变更")
        row.update(algorithm=m["algorithm"],algorithm_version=m["version"],result_source="LOCAL_FROZEN" if m.get("freeze_id") else "LOCAL_CANDIDATE",
                   freeze_id=m.get("freeze_id"),um_per_px=(m.get("physical_scale") or {}).get("um_per_px"),
                   source_sha256=m["source_sha256"],parameter_sha256=hashlib.sha256(canonical(m["parameters"])).hexdigest())
    with Path(destination).open("xb") as f:f.write(csv_bytes(rows))
    return Path(destination)

def export_local_review(source,root,folder,destination,question=""):
    source=Path(source);root=Path(root);m,rows=verify_local(root)
    selected=[r for r in rows if r["folder"]==folder and r["status"]=="OK"]
    if len(selected)!=1 or sha(source)!=selected[0]["input_sha256"]:raise ValueError("原图或结果不匹配")
    if source.suffix.lower() not in (".png",".jpg",".jpeg",".tif",".tiff",".bmp",".webp"):raise ValueError("原图格式无效")
    raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=selected[0]["input_sha256"]:raise ValueError("原图已变更")
    files={"original/field"+source.suffix.lower():raw,"automatic/summary.csv":csv_bytes(clean_rows(selected)),
           "automatic/provenance.json":canonical(m),"source/algorithm.py":(root/"source_snapshot"/"algorithm.py").read_bytes(),
           "source/specialist_local.py":(root/"source_snapshot"/"specialist_local.py").read_bytes()}
    for f in ("mask.png","overlay.png","objects.csv"):files["automatic/"+f]=(root/folder/f).read_bytes()
    if selected[0].get("instances_sha256"):files["automatic/instances.npy"]=(root/folder/"instances.npy").read_bytes()
    if selected[0].get("channels_sha256"):files["automatic/channels.npy"]=(root/folder/"channels.npy").read_bytes()
    files["REVIEW_REQUEST.txt"]=("请依据原图、Mask、源码、参数及逐对象数据复核分割与测量，不按组间趋势调参。"
        "若需要修改源码，按外部算法包规范返回候选源码，必须隔离验证；本地不会自动覆盖内置算法。"
        "本包单视野、未经准确性认证，原图可能含显微镜元数据。\n"+question).encode()
    files["review-manifest.json"]=canonical(dict(schema=1,kind=m["algorithm"],source_sha256=selected[0]["input_sha256"],
        files_sha256={k:hashlib.sha256(v).hexdigest() for k,v in files.items()}))
    with Path(destination).open("xb") as f:
        with zipfile.ZipFile(f,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for k,v in files.items():z.writestr(k,v)
    return Path(destination)
