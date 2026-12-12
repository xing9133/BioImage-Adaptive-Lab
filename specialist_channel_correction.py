"""Audited two-channel correction, with independent punctum identity and class overrides."""
import shutil,tempfile,uuid
from pathlib import Path
import numpy as np
import cv2
from PIL import Image
from skimage import measure,segmentation
from scipy import ndimage as ndi
from algorithms.seed import rgb8
from engine import sha,write_csv
from registry import canonical,stamp,environment
from specialist_local import verify_local,execution_identity
from specialist_channel_measure import KINDS,measure_channels
from specialist_corrections import OUTPUTS
from result_selection import comparable
from review_bundle import read_rows

CHANNEL_OUTPUTS=(*OUTPUTS,"channels.npy")

class ChannelCorrection:
    def __init__(self,source,run,row):
        self.source=Path(source).resolve();self.run=Path(run).resolve()
        self.provenance,rows=verify_local(run);self.kind=self.provenance["algorithm"]
        if self.kind not in KINDS or self.provenance.get("execution_identity")!=execution_identity(self.kind):
            raise ValueError("原运行版本不兼容，请重跑")
        matched=[r for r in rows if r["folder"]==row["folder"] and r["status"]=="OK"]
        if len(matched)!=1 or not matched[0].get("channels_sha256"):raise ValueError("须使用保存独立通道的新版结果")
        self.row=matched[0];self.folder=self.run/self.row["folder"];self.input_hash=self.row["input_sha256"]
        self.hashes={p.relative_to(self.run).as_posix():sha(p) for p in (self.run/"provenance.json",self.run/"summary.csv",
            *[self.folder/f for f in ("mask.png","overlay.png","objects.csv","channels.npy")])}
        self.check_source();self.image=rgb8(self.source);self.channels=np.load(self.folder/"channels.npy",allow_pickle=False)
        self.original=self.channels.copy();self.params=self.provenance["parameters"];self.scale=self.provenance.get("physical_scale")
        self.overrides={};self.actions=[];self.undo_stack=[]
        self.auto_metrics,objects,mask=self.remeasure()
        with Image.open(self.folder/"mask.png") as im:stored=np.asarray(im).copy()
        if not np.array_equal(mask,stored) or any(not comparable(self.row.get(k),v) for k,v in self.auto_metrics.items()):
            raise ValueError("自动指标与通道标签不一致")
        old=read_rows(self.folder/"objects.csv")
        if len(old)!=len(objects) or any(any(not comparable(a.get(k),v) for k,v in b.items() if k not in ("threshold_dual_positive","manual_classification")) for a,b in zip(old,objects)):
            raise ValueError("原对象记录不一致")
    def check_source(self):
        if sha(self.source)!=self.input_hash or any(sha(self.run/k)!=v for k,v in self.hashes.items()):raise ValueError("原图或自动结果已改变")
    def remeasure(self):
        return measure_channels(self.kind,self.image,self.channels,self.params,self.overrides,self.scale)
    def ids(self,c):
        return set(map(int,np.unique(self.channels[c])))-{0}
    def pixel(self,c,x,y):
        if c not in (0,1) or not(0<=x<self.channels.shape[2] and 0<=y<self.channels.shape[1]):raise ValueError("坐标或通道无效")
        return int(self.channels[c,y,x])
    def commit(self,z,ov,action):
        if np.array_equal(z,self.channels) and ov==self.overrides:return False
        measure_channels(self.kind,self.image,z,self.params,ov,self.scale)
        if len(self.undo_stack)>=max(1,min(20,128*1024*1024//self.channels.nbytes)):self.undo_stack.pop(0)
        self.undo_stack.append((self.channels,self.overrides.copy()))
        self.channels=z;self.overrides=ov;self.actions.append(action);return True
    def undo(self):
        if not self.undo_stack:return False
        self.channels,self.overrides=self.undo_stack.pop();self.actions.pop();return True
    def brush(self,c,ident,x,y,radius,positive,new=False):
        old=self.pixel(c,x,y)
        if not 1<=radius<=100:raise ValueError("画笔半径无效")
        if self.kind=="tissue_dual":
            ident=1
        elif new:
            if old or not positive:raise ValueError("新斑点中心须为背景")
            ident=int(self.channels[c].max())+1
        elif ident not in self.ids(c):raise ValueError("请选择当前通道的斑点")
        z=self.channels.copy();h,w=z.shape[1:]
        y0,y1=max(0,y-radius),min(h,y+radius+1);x0,x1=max(0,x-radius),min(w,x+radius+1)
        yy,xx=np.ogrid[y0:y1,x0:x1];p=z[c,y0:y1,x0:x1];disk=(xx-x)**2+(yy-y)**2<=radius**2
        p[disk&(p==0 if positive else p==ident)]=ident if positive else 0
        if np.array_equal(z,self.channels):return False
        ov=self.overrides.copy()
        if self.kind=="tandem_lc3":
            if c==0:ov.pop(ident,None)
            else:ov.clear() # green geometry changes class evidence; review all red objects again
        return self.commit(z,ov,dict(action="brush",channel=c,id=ident,x=x,y=y,radius=radius,positive=bool(positive),new=bool(new)))
    def remove(self,c,ident):
        if self.kind!="tandem_lc3" or ident not in self.ids(c):raise ValueError("请选择斑点")
        z=self.channels.copy();z[c][z[c]==ident]=0;ov=self.overrides.copy()
        if c==0:ov.pop(ident,None)
        else:ov.clear()
        return self.commit(z,ov,dict(action="remove",channel=c,id=ident))
    def merge(self,c,keep,other):
        if self.kind!="tandem_lc3" or c not in (0,1) or keep==other or not {keep,other}<=self.ids(c):
            raise ValueError("请选择同通道两个不同斑点")
        z=self.channels.copy();z[c][z[c]==other]=keep;ov=self.overrides.copy()
        if c==0:ov.pop(keep,None);ov.pop(other,None)
        else:ov.clear()
        return self.commit(z,ov,dict(action="merge",channel=c,keep=keep,removed=other))
    def split(self,c,ident,first,second):
        if self.kind!="tandem_lc3" or not ident or first==second or any(self.pixel(c,*p)!=ident for p in (first,second)):
            raise ValueError("两点须在同一选定斑点内")
        mask=self.channels[c]==ident;markers=np.zeros(mask.shape,np.int32)
        markers[first[1],first[0]]=1;markers[second[1],second[0]]=2
        parts=segmentation.watershed(-ndi.distance_transform_edt(mask),markers,mask=mask)
        if not np.any(parts==1) or not np.any(parts==2):raise ValueError("拆分失败")
        new=int(self.channels[c].max())+1;z=self.channels.copy();z[c][parts==2]=new
        ov=self.overrides.copy()
        if c==0:ov.pop(ident,None)
        else:ov.clear()
        return self.commit(z,ov,dict(action="split",channel=c,id=ident,new_id=new,first=list(first),second=list(second)))
    def classify(self,ident,value):
        if self.kind!="tandem_lc3" or ident not in self.ids(0) or value not in (0,1,None):raise ValueError("请选择红斑")
        ov=self.overrides.copy()
        if value is None:ov.pop(ident,None)
        else:ov[ident]=int(value)
        return self.commit(self.channels.copy(),ov,dict(action="classify",id=ident,value=value))
    def overlay(self,active=None,selected=None):
        out=self.image.copy();_,rows,_=self.remeasure()
        if self.kind=="tissue_dual":
            for c,col in ((0,(70,220,140)),(1,(255,100,110))):
                if active is not None and c!=active:continue
                cv2.drawContours(out,cv2.findContours((self.channels[c]>0).astype(np.uint8),cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0],-1,col,1)
        else:
            classes={r["id"]:r["dual_positive"] for r in rows}
            for c in (1,0):
                if active is not None and c!=active:continue
                for reg in measure.regionprops(self.channels[c]):
                    ident=int(reg.label);y0,x0,y1,x1=reg.bbox
                    col=(70,220,130) if c==1 else (255,210,0) if classes[ident] else (255,80,90)
                    if c==active and ident==selected:col=(80,220,255)
                    cv2.drawContours(out[y0:y1,x0:x1],cv2.findContours(reg.image.astype(np.uint8),cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0],-1,col,1)
        return out
    def save(self,reason):
        if not isinstance(reason,str) or not reason.strip() or not self.actions or (np.array_equal(self.channels,self.original) and not self.overrides):raise ValueError("须有实际修正及理由")
        self.check_source();metrics,objects,mask=self.remeasure()
        base=self.run/"manual-corrections";base.mkdir(exist_ok=True);target=base/("field-"+self.folder.name+"-"+uuid.uuid4().hex)
        tmp=Path(tempfile.mkdtemp(prefix=".pending-",dir=base))
        try:
            np.save(tmp/"channels.npy",self.channels,allow_pickle=False)
            Image.fromarray(mask).save(tmp/"mask.png");Image.fromarray(self.overlay()).save(tmp/"overlay.png")
            write_csv(tmp/"objects.csv",objects);write_csv(tmp/"summary.csv",[dict(status="MANUAL_CORRECTION",**metrics)])
            shutil.copyfile(__file__,tmp/"correction_source.py");shutil.copyfile(Path(__file__).with_name("specialist_channel_measure.py"),tmp/"measurement_source.py")
            audit=dict(schema=1,kind=self.kind,created=stamp(),reviewer_reason=reason.strip(),input_sha256=self.input_hash,
                source_folder=self.folder.name,automatic_files_sha256=self.hashes,actions=self.actions,metrics=metrics,
                automatic_metrics=self.auto_metrics,physical_scale=self.scale,parameters=self.params,environment=environment(),
                classification_overrides={str(k):v for k,v in self.overrides.items()},accuracy_certified=False,
                output_sha256={f:sha(tmp/f) for f in CHANNEL_OUTPUTS})
            (tmp/"audit.json").write_bytes(canonical(audit));self.check_source();tmp.rename(target)
        except Exception:
            shutil.rmtree(tmp,ignore_errors=True);raise
        return target
