"""Audited N/C instance editing. All measurements use unmodified source pixels."""
import csv
import json
import shutil
import tempfile
import uuid
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
from PIL import Image
from algorithms.seed import rgb8
from engine import sha,write_csv
from nc_instances import validate_labels,measure_instances,instance_overlay

class NCCorrection:
    def __init__(self,source,run,row):
        self.source=Path(source).resolve();self.run=Path(run).resolve()
        self.input_hash=row["input_sha256"];self.folder_name=str(row["folder"])
        if not self.folder_name.isdigit() or row.get("status")!="OK":
            raise ValueError("无效的自动结果")
        self.folder=self.run/self.folder_name
        self.provenance=json.loads((self.run/"provenance.json").read_text(encoding="utf-8"))
        if self.provenance["algorithm"]!="nc":raise ValueError("仅接受核质比结果")
        if not (self.folder/"instances.npz").is_file():
            raise ValueError("旧版本不含逐细胞标签，请使用兼容的新候选版本整批重分析")
        parents=[self.run/"provenance.json",self.run/"summary.csv",*[self.folder/x for x in ("instances.npz","mask.png","overlay.png","objects.csv")]]
        self.hashes={p.relative_to(self.run).as_posix():sha(p) for p in parents}
        self.check_source()
        with (self.run/"summary.csv").open(encoding="utf-8-sig",newline="") as f:
            rows=[r for r in csv.DictReader(f) if r["folder"]==self.folder_name]
        if len(rows)!=1 or rows[0]["input_sha256"]!=self.input_hash or rows[0]["status"]!="OK":raise ValueError("原图与自动记录不一致")
        self.image=rgb8(self.source)
        with np.load(self.folder/"instances.npz",allow_pickle=False) as z:
            self.n=z["nuclear_labels"].copy();self.c=z["cytoplasmic_labels"].copy()
        ids=validate_labels(self.image,self.n,self.c)
        with Image.open(self.folder/"mask.png") as im:
            m=np.asarray(im)
            if m.shape!=self.image.shape or not np.array_equal(m[:,:,0]>0,self.n>0) or not np.array_equal(m[:,:,1]>0,self.c>0):
                raise ValueError("标签与自动Mask不一致")
        self.auto,self.auto_cells=measure_instances(self.image,self.n,self.c)
        with (self.folder/"objects.csv").open(encoding="utf-8-sig",newline="") as f:
            objects=list(csv.DictReader(f))
        if len(objects)!=len(ids) or int(rows[0]["n_nuclei"])!=len(ids):
            raise ValueError("实例数量与自动结果不一致")
        by_id={int(x["label"]):x for x in objects}
        if set(by_id)!=set(ids):raise ValueError("实例ID与自动结果不一致")
        for obj in self.auto_cells:
            original=by_id[obj["label"]]
            for k in ("nuclear_pixels","cytoplasmic_pixels","nuclear_mean","cytoplasmic_mean","NC"):
                if obj[k] is None or not np.isclose(float(original[k]),obj[k],rtol=1e-10,atol=1e-10):
                    raise ValueError("实例重新测量与自动结果不一致")
        self.actions=[];self.undo_stack=[]
        self.next_id=max(ids,default=0)+1

    def check_source(self):
        if sha(self.source)!=self.input_hash:raise ValueError("原图已变更")
        for name,h in self.hashes.items():
            if sha(self.run/name)!=h:raise ValueError("自动结果已变更")

    def ids(self):
        return sorted(int(i) for i in (set(np.unique(self.n))|set(np.unique(self.c)))-{0})

    def pending(self):
        return sorted(int(i) for i in (set(np.unique(self.n))^set(np.unique(self.c)))-{0})

    def new_id(self):
        i=self.next_id;self.next_id+=1;return i

    def paint(self,label,region,x,y,radius,positive):
        label=int(label);x=int(x);y=int(y);radius=int(radius)
        h,w=self.n.shape
        if label<=0 or label>=self.next_id or region not in ("nucleus","cytoplasm") or not(0<=x<w and 0<=y<h and 1<=radius<=100):
            raise ValueError("编辑参数无效")
        target,other=(self.n,self.c) if region=="nucleus" else (self.c,self.n)
        x0,x1=max(0,x-radius),min(w,x+radius+1);y0,y1=max(0,y-radius),min(h,y+radius+1)
        p=target[y0:y1,x0:x1];q=other[y0:y1,x0:x1];old=p.copy()
        yy,xx=np.ogrid[y0:y1,x0:x1];disk=(xx-x)**2+(yy-y)**2<=radius**2
        # Only vacant pixels can be added. Never overwrite another cell or opposite compartment.
        if positive:p[disk&(p==0)&(q==0)]=label
        else:p[disk&(p==label)]=0
        if np.array_equal(p,old):return False
        self.remember_undo(("paint",region,x0,x1,y0,y1,old))
        self.actions.append(dict(action="paint",label=label,region=region,x=x,y=y,radius_px=radius,positive=bool(positive)))
        return True

    def remove(self,label):
        label=int(label)
        nidx=np.flatnonzero(self.n==label);cidx=np.flatnonzero(self.c==label)
        if not label or not(nidx.size or cidx.size):return False
        self.n.flat[nidx]=0;self.c.flat[cidx]=0
        self.remember_undo(("remove",label,nidx,cidx))
        self.actions.append(dict(action="exclude_cell",label=label))
        return True

    def remember_undo(self,entry):
        self.undo_stack.append(entry)
        while len(self.undo_stack)>50 or (len(self.undo_stack)>1 and
            sum(v.nbytes for e in self.undo_stack for v in e if isinstance(v,np.ndarray))>64*1024*1024):
            self.undo_stack.pop(0)

    def undo(self):
        if not self.undo_stack:return False
        op,*data=self.undo_stack.pop()
        if op=="paint":
            region,x0,x1,y0,y1,old=data
            target=self.n if region=="nucleus" else self.c
            target[y0:y1,x0:x1]=old
        else:
            label,nidx,cidx=data;self.n.flat[nidx]=label;self.c.flat[cidx]=label
        self.actions.pop();return True

    def measure(self):
        return measure_instances(self.image,self.n,self.c)

    def overlay(self,label=None):
        return instance_overlay(self.image,self.n,self.c,label)

    def save(self,reason):
        if not reason.strip() or not self.actions:raise ValueError("需要人工修正及理由")
        self.check_source()
        summary,cells=self.measure() # rejects unpaired instances
        base=self.run/"manual-corrections";base.mkdir(exist_ok=True)
        target=base/("field-"+self.folder_name+"-"+uuid.uuid4().hex)
        tmp=Path(tempfile.mkdtemp(prefix=".pending-",dir=base))
        try:
            np.savez_compressed(tmp/"instances.npz",nuclear_labels=self.n,cytoplasmic_labels=self.c)
            mask=np.stack([(self.n>0)*255,(self.c>0)*255,np.zeros_like(self.n)],axis=-1).astype(np.uint8)
            Image.fromarray(mask).save(tmp/"mask.png");Image.fromarray(self.overlay()).save(tmp/"overlay.png")
            write_csv(tmp/"objects.csv",cells)
            write_csv(tmp/"summary.csv",[{"image":self.source.name,"status":"MANUAL_CORRECTION",**summary}])
            record=dict(schema=1,kind="nc",created=datetime.now(timezone.utc).isoformat(),reviewer_reason=reason.strip(),
                        source_folder=self.folder_name,input_sha256=self.input_hash,automatic_files_sha256=self.hashes,
                        actions=self.actions,metrics=summary,automatic_metrics=self.auto,accuracy_certified=False,
                        measurement_definition="manual paired ROI, RGB8 red MFI, no background subtraction",
                        correction_source_sha256=sha(__file__),measurement_source_sha256=sha(Path(__file__).with_name("nc_instances.py")))
            (tmp/"audit.json").write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8")
            shutil.copyfile(__file__,tmp/"correction_source.py")
            shutil.copyfile(Path(__file__).with_name("nc_instances.py"),tmp/"nc_instances.py")
            self.check_source();tmp.rename(target)
        except Exception:
            shutil.rmtree(tmp,ignore_errors=True);raise
        return target
