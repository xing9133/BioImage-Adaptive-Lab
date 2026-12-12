"""Audited classification of fixed nucleus-seeded candidate cells."""
import shutil,tempfile,uuid
from pathlib import Path
import numpy as np
import cv2
from PIL import Image
from skimage import measure
from algorithms.seed import rgb8
from engine import sha,write_csv
from registry import canonical,stamp,environment
from specialist_local import verify_local,execution_identity
from specialist_cell_measure import measure_cells
from specialist_corrections import OUTPUTS
from review_bundle import read_rows
from result_selection import comparable

CELL_OUTPUTS=(*OUTPUTS,"instances.npy","all_candidates.csv")

class CellCorrection:
    def __init__(self,source,run,row):
        self.source=Path(source).resolve();self.run=Path(run).resolve()
        self.provenance,rows=verify_local(run);self.kind=self.provenance["algorithm"]
        if self.kind!="tissue_cell_dual" or self.provenance.get("execution_identity")!=execution_identity(self.kind):raise ValueError("原运行不兼容")
        matched=[r for r in rows if r["folder"]==row["folder"] and r["status"]=="OK"]
        if len(matched)!=1 or not matched[0].get("instances_sha256"):raise ValueError("请用新版保存全部核标签")
        self.row=matched[0];self.folder=self.run/self.row["folder"];self.input_hash=self.row["input_sha256"]
        self.hashes={p.relative_to(self.run).as_posix():sha(p) for p in (self.run/"provenance.json",self.run/"summary.csv",
            *[self.folder/f for f in ("mask.png","overlay.png","objects.csv","instances.npy")])}
        self.check_source();self.image=rgb8(self.source);self.labels=np.load(self.folder/"instances.npy",allow_pickle=False)
        self.params=self.provenance["parameters"];self.scale=self.provenance.get("physical_scale")
        self.overrides={};self.excluded=set();self.actions=[];self.undo_stack=[]
        self.auto_metrics,objects,mask,_=self.remeasure()
        with Image.open(self.folder/"mask.png") as im:stored=np.asarray(im).copy()
        old=read_rows(self.folder/"objects.csv")
        if not np.array_equal(mask,stored) or any(not comparable(self.row.get(k),v) for k,v in self.auto_metrics.items()) or len(old)!=len(objects) or any(any(not comparable(a.get(k),v) for k,v in b.items()) for a,b in zip(old,objects)):
            raise ValueError("原始测量与核标签重算不一致")
    def check_source(self):
        if sha(self.source)!=self.input_hash or any(sha(self.run/k)!=v for k,v in self.hashes.items()):raise ValueError("原图或父结果已改变")
    def remeasure(self):return measure_cells(self.image,self.labels,self.params,self.overrides,self.excluded,self.scale)
    def pixel(self,x,y):
        if not(0<=x<self.labels.shape[1] and 0<=y<self.labels.shape[0]):raise ValueError("坐标越界")
        return int(self.labels[y,x])
    def change(self,ident,marker=None,value=None,exclude=None):
        if ident not in {r["id"] for r in self.remeasure()[3]}:raise ValueError("请选择合格候选核")
        ov={k:v.copy() for k,v in self.overrides.items()};ex=self.excluded.copy()
        if exclude is not None:
            if exclude:ex.add(ident)
            else:ex.discard(ident)
        else:
            if marker not in ("a","b") or value not in (None,0,1):raise ValueError("无效分类")
            item=ov.setdefault(ident,{})
            if value is None:item.pop(marker,None)
            else:item[marker]=int(value)
            if not item:ov.pop(ident,None)
        if ov==self.overrides and ex==self.excluded:return False
        self.undo_stack.append((self.overrides,self.excluded));self.overrides=ov;self.excluded=ex
        self.actions.append(dict(id=ident,marker=marker,value=value,exclude=exclude));return True
    def undo(self):
        if not self.undo_stack:return False
        self.overrides,self.excluded=self.undo_stack.pop();self.actions.pop();return True
    def overlay(self,selected=None):
        out=self.image.copy();rows={r["id"]:r for r in self.remeasure()[3]}
        for reg in measure.regionprops(self.labels):
            ident=int(reg.label);r=rows.get(ident);y0,x0,y1,x1=reg.bbox
            col=(140,140,140) if not r or r["excluded"] else (255,210,0) if r["a_positive"] and r["b_positive"] else (70,220,130) if r["a_positive"] else (90,170,255)
            if ident==selected:col=(255,255,255)
            cv2.drawContours(out[y0:y1,x0:x1],cv2.findContours(reg.image.astype(np.uint8),cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0],-1,col,1)
        return out
    def save(self,reason):
        if not isinstance(reason,str) or not reason.strip() or not(self.overrides or self.excluded):raise ValueError("须有实际修正及理由")
        self.check_source();metrics,objects,mask,all_rows=self.remeasure()
        base=self.run/"manual-corrections";base.mkdir(exist_ok=True);target=base/("field-"+self.folder.name+"-"+uuid.uuid4().hex)
        tmp=Path(tempfile.mkdtemp(prefix=".pending-",dir=base))
        try:
            np.save(tmp/"instances.npy",self.labels,allow_pickle=False)
            Image.fromarray(mask).save(tmp/"mask.png");Image.fromarray(self.overlay()).save(tmp/"overlay.png")
            write_csv(tmp/"objects.csv",objects);write_csv(tmp/"all_candidates.csv",all_rows);write_csv(tmp/"summary.csv",[dict(status="MANUAL_CORRECTION",**metrics)])
            shutil.copyfile(__file__,tmp/"correction_source.py");shutil.copyfile(Path(__file__).with_name("specialist_cell_measure.py"),tmp/"measurement_source.py")
            audit=dict(schema=1,kind=self.kind,created=stamp(),reviewer_reason=reason.strip(),input_sha256=self.input_hash,
                source_folder=self.folder.name,automatic_files_sha256=self.hashes,actions=self.actions,metrics=metrics,automatic_metrics=self.auto_metrics,
                physical_scale=self.scale,parameters=self.params,environment=environment(),classification_overrides={str(k):v for k,v in self.overrides.items()},
                excluded_ids=sorted(self.excluded),accuracy_certified=False,output_sha256={f:sha(tmp/f) for f in CELL_OUTPUTS})
            (tmp/"audit.json").write_bytes(canonical(audit));self.check_source();tmp.rename(target)
        except Exception:
            shutil.rmtree(tmp,ignore_errors=True);raise
        return target
