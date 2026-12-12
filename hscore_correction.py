"""H-score category-only review of original measured cells.
No geometry inference, no change to DAB intensity or historical measurement definition.
"""
import shutil,tempfile,uuid
from pathlib import Path
import numpy as np
import cv2
from PIL import Image
from algorithms.seed import rgb8
from engine import sha,write_csv
from registry import canonical,stamp,environment
from review_bundle import load_field,read_rows
from result_selection import comparable

NAMES=("negative","weak","moderate","strong")
METRICS=("total_cells",*(x+"_n" for x in NAMES),*(x+"_pct" for x in NAMES),"H_score")
FILES=("mask.png","overlay.png","objects.csv","summary.csv","correction_source.py")

def summarize(rows):
    counts=[sum(r["category"]==i for r in rows) for i in range(4)];n=len(rows)
    pct=[100*c/n if n else 0. for c in counts]
    return dict(total_cells=n,**{x+"_n":c for x,c in zip(NAMES,counts)},
                **{x+"_pct":v for x,v in zip(NAMES,pct)},H_score=sum(i*v for i,v in enumerate(pct)) if n else None)

class HScoreCorrection:
    kind="ihc"
    def __init__(self,source,run,row):
        self.source=Path(source).resolve();self.run=Path(run).resolve();self.row,self.provenance=load_field(source,run,row["folder"])
        if self.provenance["algorithm"]!="ihc":raise ValueError("仅支持H-score")
        self.folder=self.run/self.row["folder"];self.input_hash=self.row["input_sha256"]
        self.hashes={p.relative_to(self.run).as_posix():sha(p) for p in (self.run/"provenance.json",self.run/"summary.csv",
            *[self.folder/f for f in ("mask.png","overlay.png","objects.csv")])}
        self.check_source();self.image=rgb8(self.source);h,w=self.image.shape[:2]
        with Image.open(self.folder/"mask.png") as im:self.mask=np.asarray(im).copy()
        if self.mask.shape!=(h,w) or not np.isin(self.mask,[0,255]).all():raise ValueError("自动核Mask无效")
        self.original=[];p=self.provenance["parameters"]
        for raw in read_rows(self.folder/"objects.csv"):
            r={k:(int(raw[k]) if k in ("cell_id","nuclear_area_px","category") else float(raw[k])) for k in
               ("cell_id","centroid_x","centroid_y","nuclear_area_px","mean_DAB_OD","category")}
            cat=r["category"];od=r["mean_DAB_OD"];x,y=r["centroid_x"],r["centroid_y"]
            if not np.isfinite([od,x,y]).all() or not (0<=x<w and 0<=y<h and r["nuclear_area_px"]>0 and cat in range(4)):
                raise ValueError("无效细胞记录")
            expected=sum(od>=p[k] for k in ("weak_threshold","moderate_threshold","strong_threshold"))
            if cat!=expected or raw["category_name"]!=NAMES[cat]:raise ValueError("自动分类与原阈值不符")
            self.original.append(dict(r,category_name=NAMES[cat]))
        self.auto_metrics=summarize(self.original)
        if len({r["cell_id"] for r in self.original})!=len(self.original) or any(not comparable(self.row.get(k),v) for k,v in self.auto_metrics.items()):
            raise ValueError("自动汇总与对象不一致")
        self.overrides={};self.actions=[];self.undo_stack=[]
    def check_source(self):
        if sha(self.source)!=self.input_hash or any(sha(self.run/k)!=v for k,v in self.hashes.items()):raise ValueError("原图或父结果已变更")
    def remeasure(self):
        rows=[]
        for r in self.original:
            ident=r["cell_id"];cat=self.overrides.get(ident,r["category"])
            rows.append(dict(r,category=cat,category_name=NAMES[cat],threshold_category=r["category"],manual_classification=int(ident in self.overrides)))
        return summarize(rows),rows
    def change(self,ident,value):
        if ident not in {r["cell_id"] for r in self.original} or (value is not None and (type(value) is not int or value not in range(4))):raise ValueError("无效分类")
        ov=self.overrides.copy()
        if value is None:ov.pop(ident,None)
        else:ov[ident]=value
        if ov==self.overrides:return False
        self.undo_stack.append(self.overrides);self.overrides=ov;self.actions.append(dict(id=ident,category=value));return True
    def undo(self):
        if not self.undo_stack:return False
        self.overrides=self.undo_stack.pop();self.actions.pop();return True
    def overlay(self,selected=None):
        out=self.image.copy()
        for r in self.remeasure()[1]:
            x,y=round(r["centroid_x"]),round(r["centroid_y"])
            # Centroid markers, not reconstructed nuclear outlines.
            radius=max(3,round((r["nuclear_area_px"]/np.pi)**.5))
            col=((80,160,255),(255,220,80),(255,145,50),(230,55,55))[r["category"]]
            cv2.circle(out,(x,y),radius,(0,230,170) if selected==r["cell_id"] else col,1)
        return out
    def save(self,reason):
        if not isinstance(reason,str) or not reason.strip() or not self.overrides:raise ValueError("须有分类修正及理由")
        self.check_source();metrics,objects=self.remeasure()
        base=self.run/"manual-corrections";base.mkdir(exist_ok=True);target=base/("field-"+self.folder.name+"-"+uuid.uuid4().hex)
        tmp=Path(tempfile.mkdtemp(prefix=".pending-",dir=base))
        try:
            shutil.copyfile(self.folder/"mask.png",tmp/"mask.png")
            Image.fromarray(self.overlay()).save(tmp/"overlay.png");write_csv(tmp/"objects.csv",objects)
            write_csv(tmp/"summary.csv",[dict(status="MANUAL_CORRECTION",**metrics)])
            shutil.copyfile(__file__,tmp/"correction_source.py")
            audit=dict(schema=1,kind=self.kind,created=stamp(),reviewer_reason=reason.strip(),input_sha256=self.input_hash,
                source_folder=self.folder.name,automatic_files_sha256=self.hashes,actions=self.actions,metrics=metrics,automatic_metrics=self.auto_metrics,
                parameters=self.provenance["parameters"],environment=environment(),classification_overrides={str(k):v for k,v in self.overrides.items()},
                measurement_definition="Historical perinuclear DAB; category-only review; centroid markers; unchanged geometry",accuracy_certified=False,
                output_sha256={f:sha(tmp/f) for f in FILES})
            (tmp/"audit.json").write_bytes(canonical(audit));self.check_source();tmp.rename(target)
        except Exception:
            shutil.rmtree(tmp,ignore_errors=True);raise
        return target
