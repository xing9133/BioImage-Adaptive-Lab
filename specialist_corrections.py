"""Auditable derivative mask correction for installed specialist runs."""
import json,shutil,tempfile,uuid
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from corrections import Correction
from specialist_local import verify_local,execution_identity
from specialist_measure import measure_mask,SUPPORTED
from algorithms.seed import rgb8
from engine import sha,write_csv
from registry import canonical,stamp,environment
from review_bundle import read_rows,verify_revision
from result_selection import comparable

OUTPUTS=("mask.png","overlay.png","objects.csv","summary.csv","correction_source.py","measurement_source.py")

class SpecialistCorrection(Correction):
    def __init__(self,source,run,row):
        self.source=Path(source).resolve();self.run=Path(run).resolve()
        self.provenance,rows=verify_local(self.run)
        self.kind=self.provenance["algorithm"]
        if self.kind not in SUPPORTED:raise ValueError("此算法暂不支持通用Mask精修")
        if self.provenance.get("execution_identity")!=execution_identity(self.kind):
            raise ValueError("当前环境与原始计算版本不同；不能重算历史Mask")
        folder=row["folder"]
        matches=[r for r in rows if r["folder"]==folder and r["status"]=="OK"]
        if len(matches)!=1:raise ValueError("自动结果不匹配")
        self.row=matches[0];self.folder=self.run/folder
        self.input_hash=self.row["input_sha256"]
        self.parents=[self.run/"provenance.json",self.run/"summary.csv",*[self.folder/f for f in ("mask.png","overlay.png","objects.csv")]]
        self.hashes={p.relative_to(self.run).as_posix():sha(p) for p in self.parents}
        self.check_source()
        self.image=rgb8(self.source)
        with Image.open(self.folder/"mask.png") as im:self.mask=np.asarray(im).copy()
        self.original_mask=self.mask.copy();self.actions=[];self.undo_stack=[]
        self.params=self.provenance["parameters"];self.scale=self.provenance.get("physical_scale")
        self.auto_metrics,_=self.remeasure()
        if any(not comparable(self.row.get(k),v) for k,v in self.auto_metrics.items()):
            raise ValueError("原Mask重算与原自动结果不一致，拒绝精修")
    def remeasure(self):
        return measure_mask(self.kind,self.image,self.mask,self.params,self.scale)
    def overlay(self):
        out=self.image.copy()
        cv2.drawContours(out,cv2.findContours(self.mask,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0],-1,(0,230,130),1)
        return out
    def save(self,reason):
        if not isinstance(reason,str) or not reason.strip() or not self.actions or np.array_equal(self.mask,self.original_mask):
            raise ValueError("须存在实际Mask修改并填写理由")
        self.check_source();metrics,objects=self.remeasure()
        base=self.run/"manual-corrections";base.mkdir(exist_ok=True)
        target=base/("field-"+self.folder.name+"-"+uuid.uuid4().hex)
        tmp=Path(tempfile.mkdtemp(prefix=".pending-",dir=base))
        try:
            Image.fromarray(self.mask).save(tmp/"mask.png")
            Image.fromarray(self.overlay()).save(tmp/"overlay.png")
            write_csv(tmp/"objects.csv",objects)
            write_csv(tmp/"summary.csv",[dict(status="MANUAL_CORRECTION",**metrics)])
            shutil.copyfile(__file__,tmp/"correction_source.py")
            shutil.copyfile(Path(__file__).with_name("corrections.py"),tmp/"mask_edit_source.py")
            shutil.copyfile(Path(__file__).with_name("specialist_measure.py"),tmp/"measurement_source.py")
            audit=dict(schema=1,kind=self.kind,created=stamp(),reviewer_reason=reason.strip(),
                input_sha256=self.input_hash,source_folder=self.folder.name,automatic_files_sha256=self.hashes,
                actions=self.actions,metrics=metrics,automatic_metrics=self.auto_metrics,physical_scale=self.scale,
                parameters=self.params,environment=environment(),accuracy_certified=False,
                output_sha256={f:sha(tmp/f) for f in (*OUTPUTS,"mask_edit_source.py")})
            (tmp/"audit.json").write_bytes(canonical(audit))
            self.check_source();tmp.rename(target)
        except Exception:
            shutil.rmtree(tmp,ignore_errors=True);raise
        return target

def checked_revision(run,folder,revision,row,prov):
    path,a=verify_revision(run,folder,revision,row,prov)
    expected=set(OUTPUTS)
    if prov["algorithm"] in ("bodipy_droplets","ihc_nuclear"):expected.add("instances.npy")
    if prov["algorithm"] in ("tandem_lc3","tissue_dual"):expected.add("channels.npy")
    if prov["algorithm"]=="tissue_cell_dual":expected.update(("instances.npy","all_candidates.csv"))
    if "mask_edit_source.py" in a["output_sha256"] and prov["algorithm"] in SUPPORTED:expected.add("mask_edit_source.py")
    if set(a["output_sha256"])!=expected:raise ValueError("人工修正文件清单不完整")
    for f,h in a["output_sha256"].items():
        if sha(path/f)!=h:raise ValueError("人工修正文件已变更")
    records=read_rows(path/"summary.csv")
    if len(records)!=1 or records[0]["status"]!="MANUAL_CORRECTION":raise ValueError("修正汇总无效")
    if set(a["metrics"])!=set(records[0])-{"status"} or any(not comparable(records[0][k],v) for k,v in a["metrics"].items()):
        raise ValueError("修正指标不一致")
    return path,a,records[0]
