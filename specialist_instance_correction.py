"""Immutable instance derivative; labels never overlap, class override is explicit."""
import shutil,tempfile,uuid
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from skimage import measure,segmentation
from algorithms.seed import rgb8
from engine import sha,write_csv
from registry import canonical,stamp,environment
from specialist_local import verify_local,execution_identity
from specialist_instance_measure import measure_instances,KINDS
from specialist_corrections import OUTPUTS
from result_selection import comparable
from review_bundle import read_rows

INSTANCE_OUTPUTS=(*OUTPUTS,"instances.npy")

class InstanceCorrection:
    def __init__(self,source,run,row):
        self.source=Path(source).resolve();self.run=Path(run).resolve()
        self.provenance,rows=verify_local(run);self.kind=self.provenance["algorithm"]
        if self.kind not in KINDS or self.provenance.get("execution_identity")!=execution_identity(self.kind):
            raise ValueError("原运行版本不兼容，请重跑")
        matched=[r for r in rows if r["folder"]==row["folder"] and r["status"]=="OK"]
        if len(matched)!=1 or not matched[0].get("instances_sha256"):raise ValueError("请用新版重新分析并保存实例标签")
        self.row=matched[0];self.folder=self.run/self.row["folder"]
        self.input_hash=self.row["input_sha256"]
        self.hashes={p.relative_to(self.run).as_posix():sha(p) for p in (self.run/"provenance.json",self.run/"summary.csv",
            *[self.folder/f for f in ("mask.png","overlay.png","objects.csv","instances.npy")])}
        self.check_source()
        self.image=rgb8(self.source);self.labels=np.load(self.folder/"instances.npy",allow_pickle=False)
        self.params=self.provenance["parameters"];self.scale=self.provenance.get("physical_scale")
        self.overrides={};self.actions=[];self.undo_stack=[]
        self.original=self.labels.copy()
        self.auto_metrics,objects,mask=self.remeasure()
        with Image.open(self.folder/"mask.png") as im:stored=np.asarray(im).copy()
        original_rows=read_rows(self.folder/"objects.csv")
        if not np.array_equal(mask,stored) or any(not comparable(self.row.get(k),v) for k,v in self.auto_metrics.items()):
            raise ValueError("自动结果与标签重算不一致")
        if len(objects)!=len(original_rows) or any(any(not comparable(old.get(k),v) for k,v in r.items() if k not in ("threshold_positive","manual_classification")) for old,r in zip(original_rows,objects)):
            raise ValueError("原始对象记录与标签不一致")
    def check_source(self):
        if sha(self.source)!=self.input_hash or any(sha(self.run/k)!=v for k,v in self.hashes.items()):raise ValueError("原图或自动结果已变更")
    def remeasure(self):
        return measure_instances(self.kind,self.image,self.labels,self.params,self.overrides,self.scale)
    def ids(self):return set(map(int,np.unique(self.labels)))-{0}
    def pixel(self,x,y):
        if not(0<=x<self.labels.shape[1] and 0<=y<self.labels.shape[0]):raise ValueError("坐标越界")
        return int(self.labels[y,x])
    def next_id(self):
        n=int(self.labels.max())+1
        if n>100000:raise ValueError("实例ID上限")
        return n
    def commit(self,new,overrides,action):
        # Validate candidate before committing; reject disconnected instances and malformed IDs.
        measure_instances(self.kind,self.image,new,self.params,overrides,self.scale)
        if np.array_equal(new,self.labels) and overrides==self.overrides:return False
        # Bound undo memory; oldest checkpoints may be dropped but complete audit remains.
        if len(self.undo_stack)>=max(1,min(20,(128*1024*1024)//self.labels.nbytes)):
            self.undo_stack.pop(0)
        self.undo_stack.append((self.labels,self.overrides.copy()))
        self.labels=new;self.overrides=overrides;self.actions.append(action);return True
    def undo(self):
        if not self.undo_stack:return False
        self.labels,self.overrides=self.undo_stack.pop();self.actions.pop();return True
    def brush(self,ident,x,y,radius,positive,new_object=False):
        self.pixel(x,y)
        if not 1<=radius<=100:raise ValueError("画笔半径无效")
        if new_object:
            if self.pixel(x,y):raise ValueError("新对象中心必须在背景")
            ident=self.next_id()
        elif ident not in self.ids():raise ValueError("请选择已有对象")
        if not positive and new_object:raise ValueError("无效操作")
        z=self.labels.copy()
        h,w=z.shape;y0,y1=max(0,y-radius),min(h,y+radius+1);x0,x1=max(0,x-radius),min(w,x+radius+1)
        yy,xx=np.ogrid[y0:y1,x0:x1];p=z[y0:y1,x0:x1];disk=(xx-x)**2+(yy-y)**2<=radius**2
        p[disk&(p==0 if positive else p==ident)]=ident if positive else 0
        ov=self.overrides.copy()
        # Geometry changes invalidate any prior manual classification for that object.
        if not np.array_equal(z,self.labels):ov.pop(ident,None)
        return self.commit(z,ov,dict(action="brush",id=ident,x=x,y=y,radius=radius,positive=bool(positive),new_object=bool(new_object)))
    def remove(self,ident):
        if ident not in self.ids():raise ValueError("请选择对象")
        z=self.labels.copy();z[z==ident]=0;ov=self.overrides.copy();ov.pop(ident,None)
        return self.commit(z,ov,dict(action="remove",id=ident))
    def merge(self,keep,other):
        if keep==other or not {keep,other}<=self.ids():raise ValueError("请选择两个不同对象")
        z=self.labels.copy();z[z==other]=keep;ov=self.overrides.copy();ov.pop(keep,None);ov.pop(other,None)
        return self.commit(z,ov,dict(action="merge",keep=keep,removed=other))
    def split(self,ident,first,second):
        if first==second or any(self.pixel(*p)!=ident for p in (first,second)) or ident==0:raise ValueError("两点须位于同一选定对象内")
        mask=self.labels==ident;markers=np.zeros(mask.shape,np.int32)
        markers[first[1],first[0]]=1;markers[second[1],second[0]]=2
        parts=segmentation.watershed(-ndi.distance_transform_edt(mask),markers,mask=mask)
        new=self.next_id();z=self.labels.copy();z[parts==2]=new
        if not np.any(parts==1) or not np.any(parts==2):raise ValueError("拆分失败")
        ov=self.overrides.copy();ov.pop(ident,None)
        return self.commit(z,ov,dict(action="split",id=ident,new_id=new,first=list(first),second=list(second)))
    def classify(self,ident,value):
        if self.kind!="ihc_nuclear" or ident not in self.ids() or value not in (0,1,None):raise ValueError("分类无效")
        ov=self.overrides.copy()
        if value is None:ov.pop(ident,None)
        else:ov[ident]=int(value)
        return self.commit(self.labels.copy(),ov,dict(action="classify",id=ident,value=value))
    def overlay(self,selected=None):
        out=self.image.copy()
        _,rows,_=self.remeasure()
        classes={r["id"]:r.get("positive",0) for r in rows}
        for reg in measure.regionprops(self.labels):
            ident=int(reg.label);y0,x0,y1,x1=reg.bbox
            color=(255,210,0) if ident==selected else (0,220,130)
            if self.kind=="ihc_nuclear" and ident!=selected:
                color=(255,100,70) if classes[ident] else (80,190,255)
            cv2.drawContours(out[y0:y1,x0:x1],cv2.findContours(reg.image.astype(np.uint8),cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0],-1,color,1)
        return out
    def save(self,reason):
        if not isinstance(reason,str) or not reason.strip() or not self.actions or (np.array_equal(self.labels,self.original) and not self.overrides):
            raise ValueError("须有真实修正及审核理由")
        self.check_source();metrics,objects,mask=self.remeasure()
        base=self.run/"manual-corrections";base.mkdir(exist_ok=True)
        target=base/("field-"+self.folder.name+"-"+uuid.uuid4().hex)
        tmp=Path(tempfile.mkdtemp(prefix=".pending-",dir=base))
        try:
            np.save(tmp/"instances.npy",self.labels,allow_pickle=False)
            Image.fromarray(mask).save(tmp/"mask.png");Image.fromarray(self.overlay()).save(tmp/"overlay.png")
            write_csv(tmp/"objects.csv",objects);write_csv(tmp/"summary.csv",[dict(status="MANUAL_CORRECTION",**metrics)])
            shutil.copyfile(__file__,tmp/"correction_source.py")
            shutil.copyfile(Path(__file__).with_name("specialist_instance_measure.py"),tmp/"measurement_source.py")
            audit=dict(schema=1,kind=self.kind,created=stamp(),reviewer_reason=reason.strip(),input_sha256=self.input_hash,
                source_folder=self.folder.name,automatic_files_sha256=self.hashes,actions=self.actions,
                metrics=metrics,automatic_metrics=self.auto_metrics,physical_scale=self.scale,parameters=self.params,
                classification_overrides={str(k):v for k,v in self.overrides.items()},environment=environment(),accuracy_certified=False,
                output_sha256={f:sha(tmp/f) for f in INSTANCE_OUTPUTS})
            (tmp/"audit.json").write_bytes(canonical(audit))
            self.check_source();tmp.rename(target)
        except Exception:
            shutil.rmtree(tmp,ignore_errors=True);raise
        return target
