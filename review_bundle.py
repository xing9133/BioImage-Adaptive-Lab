"""Local-only review handoff. No network access, no executable import."""
import csv
import hashlib
import io
import json
import tempfile
import os
import zipfile
from datetime import datetime,timezone
from pathlib import Path
from engine import sha

AUTO_FILES=("mask.png","overlay.png","objects.csv","instances.npz")
MANUAL_FILES=("mask.png","overlay.png","objects.csv","instances.npz","summary.csv","audit.json","correction_source.py","nc_instances.py")
SOURCE_FILES=("engine.py","algorithms/__init__.py","algorithms/seed.py","algorithms/ihc_legacy.py")

def read_rows(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def csv_bytes(rows):
    buf=io.StringIO(newline="")
    keys=list(dict.fromkeys(k for r in rows for k in r))
    if keys:
        w=csv.DictWriter(buf,fieldnames=keys);w.writeheader();w.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")

def clean_rows(rows):
    return [{k:v for k,v in r.items() if k not in ("image","path","source_path")} for r in rows]

def load_field(source,run,folder):
    source=Path(source);run=Path(run).resolve();folder=str(folder)
    if not folder.isdigit():raise ValueError("无效视野编号")
    rows=[r for r in read_rows(run/"summary.csv") if r["folder"]==folder]
    if len(rows)!=1 or rows[0]["status"]!="OK":raise ValueError("仅支持成功的自动结果")
    row=rows[0]
    if sha(source)!=row["input_sha256"]:raise ValueError("原图已变更，请重新分析")
    prov=json.loads((run/"provenance.json").read_text(encoding="utf-8"))
    if prov["algorithm"] not in ("nc","migration","invasion","ihc"):raise ValueError("未知算法")
    return row,prov

def list_revisions(run,folder):
    run=Path(run).resolve();folder=str(folder)
    if not folder.isdigit():raise ValueError("无效视野编号")
    out=[]
    for p in sorted((run/"manual-corrections").glob("field-"+folder+"-*")):
        if not p.is_dir() or p.is_symlink():continue
        try:
            a=json.loads((p/"audit.json").read_text(encoding="utf-8"))
            if a["source_folder"]!=folder:continue
            out.append(dict(id=p.name,created=a["created"],reason=a["reviewer_reason"]))
        except (OSError,ValueError,KeyError):continue
    return out

def verify_revision(run,folder,revision,row,prov):
    run=Path(run).resolve()
    if not isinstance(revision,str) or not revision.startswith("field-"+folder+"-") or Path(revision).name!=revision:
        raise ValueError("修正版编号无效")
    path=run/"manual-corrections"/revision
    if path.is_symlink() or not path.is_dir():raise ValueError("修正版不存在")
    a=json.loads((path/"audit.json").read_text(encoding="utf-8"))
    if a["source_folder"]!=folder or a["input_sha256"]!=row["input_sha256"] or a["kind"]!=prov["algorithm"]:
        raise ValueError("修正版与自动结果不匹配")
    allowed={"provenance.json","summary.csv",*[folder+"/"+f for f in AUTO_FILES]}
    if row.get("instances_sha256"):allowed.add(folder+"/instances.npy")
    if row.get("channels_sha256"):allowed.add(folder+"/channels.npy")
    raw_hashes=a["automatic_files_sha256"]
    hashes={name.replace("\\","/"):h for name,h in raw_hashes.items()}
    if len(hashes)!=len(raw_hashes):raise ValueError("重复的父文件路径")
    required={"provenance.json","summary.csv",folder+"/mask.png",folder+"/objects.csv",folder+"/overlay.png"}
    if prov["algorithm"]=="nc":required.add(folder+"/instances.npz")
    if row.get("instances_sha256"):required.add(folder+"/instances.npy")
    if row.get("channels_sha256"):required.add(folder+"/channels.npy")
    if not required.issubset(hashes) or not set(hashes).issubset(allowed):raise ValueError("修正版父文件记录无效")
    for name,h in hashes.items():
        if sha(run/name)!=h:raise ValueError("父自动结果已变更")
    return path,a

def export_review(source,run,folder,destination,question="",revision=None,registry=None):
    source=Path(source);run=Path(run).resolve();folder=str(folder);destination=Path(destination)
    row,prov=load_field(source,run,folder)
    original_ext=source.suffix.lower()
    if original_ext not in (".tif",".tiff",".png",".jpg",".jpeg",".webp",".bmp"):
        raise ValueError("不支持的原始图片格式")
    files={}
    def add(name,data):
        if name in files:raise ValueError("重复文件")
        files[name]=data
    def copy(name,path):
        p=Path(path)
        if p.is_symlink() or not p.is_file():raise ValueError("复核文件缺失或不支持符号链接："+name)
        add(name,p.read_bytes())
    copy("original/field"+original_ext,source)
    if hashlib.sha256(files["original/field"+original_ext]).hexdigest()!=row["input_sha256"]:raise ValueError("原图在导出时发生变化")
    add("automatic/summary.csv",csv_bytes(clean_rows([row])))
    add("automatic/provenance.json",json.dumps(prov,ensure_ascii=False,indent=2).encode())
    for f in AUTO_FILES:
        p=run/folder/f
        if f=="instances.npz" and not p.exists():continue
        copy("automatic/"+f,p)
    for f in SOURCE_FILES:
        p=run/"source_snapshot"/f
        expected=prov["engine_sha256"] if f=="engine.py" else prov["sources_sha256"][Path(f).name]
        copy("source/"+f,p)
        if hashlib.sha256(files["source/"+f]).hexdigest()!=expected:raise ValueError("算法源码快照校验失败")
    if revision:
        p,a=verify_revision(run,folder,revision,row,prov)
        if prov["algorithm"]=="ihc":
            expected={"mask.png","overlay.png","objects.csv","summary.csv","correction_source.py"}
            if set(a.get("output_sha256",{}))!=expected or any(sha(p/f)!=a["output_sha256"][f] for f in expected):raise ValueError("H-score修正文件已变更")
        for f in MANUAL_FILES:
            fp=p/f
            if f in ("instances.npz","nc_instances.py") and not fp.exists():continue
            if f=="summary.csv":add("manual/"+f,csv_bytes(clean_rows(read_rows(fp))))
            else:copy("manual/"+f,fp)
    prompt=(
        "请复核此科研图像的定量准确性。先核对原图、分割Mask、识别轮廓、逐对象数据及实际源码。"
        "不要依据组间趋势、预期假说或显著性调整参数；只根据分割和测量误差提出建议。"
        "区分可直接确认的错误、疑似错误与不能判断的区域。"
        "若建议改算法，请给出候选源码、参数、适用条件、回归验证及人工标注方案；不得直接宣称准确性已验证。"
        "如包含manual目录，对比自动与人工修正，不能仅凭数值差异判断优劣。"
        "此包为单视野复核，不是独立生物学重复。原始文件可能含显微镜元数据。"
    )
    proposal_status="未请求提案模板"
    if registry is not None:
        from handoff import compatible_template,parameter_spec
        draft,proposal_status=compatible_template(registry,run,prov)
        if draft is not None:
            add("algorithm-proposal.json",json.dumps(draft,ensure_ascii=False,indent=2).encode("utf-8"))
            add("allowed-parameters.json",json.dumps(parameter_spec(prov["algorithm"]),ensure_ascii=False,indent=2).encode("utf-8"))
            prompt+=" 本ZIP已包含绑定实际基线的algorithm-proposal.json与allowed-parameters.json。若仅需受控参数/策略变更，请返回填写changes及reason的JSON，禁止修改schema、kind和base_package_id。若需要全新算法结构，请另给源码及验证说明，不能直接执行。"
        else:prompt+=" "+proposal_status+"。不要虚构基线ID。"
    add("REVIEW_REQUEST.txt",(prompt+"\n\n用户补充问题：\n"+question.strip()+"\n").encode("utf-8"))
    manifest={"schema":1,"kind":prov["algorithm"],"version":prov["version"],"created":datetime.now(timezone.utc).isoformat(),
              "source_sha256":row["input_sha256"],"includes_manual":bool(revision),"proposal_status":proposal_status,
              "scope":"single-field review; not biological accuracy certification",
              "files_sha256":{k:hashlib.sha256(v).hexdigest() for k,v in files.items()}}
    add("review-manifest.json",json.dumps(manifest,ensure_ascii=False,indent=2).encode())
    if destination.exists():raise FileExistsError("不会覆盖现有复核包")
    destination.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".review-",suffix=".zip",dir=destination.parent);os.close(fd)
    try:
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for name,data in files.items():z.writestr(name,data)
        # Reserve the target without overwriting an existing package.
        with destination.open("xb") as f:
            try:
                with open(tmp,"rb") as src:
                    while chunk:=src.read(1024*1024):f.write(chunk)
            except Exception:
                f.close();destination.unlink(missing_ok=True);raise
    finally:Path(tmp).unlink(missing_ok=True)
    return destination
