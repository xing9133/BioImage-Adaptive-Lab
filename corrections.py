"""Manual Transwell corrections. Automatic outputs are immutable; edits create derivatives."""
import csv
import hashlib
import json
import math
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from algorithms.seed import rgb8
from engine import sha, write_csv

SUPPORTED = {"migration", "invasion"}

def read_points(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        return [{"id":int(r["id"]),"x":int(r["x"]),"y":int(r["y"]),
                 "radius_px":float(r["radius_px"])} for r in csv.DictReader(f)]

class Correction:
    def __init__(self, source, run, row):
        self.source=Path(source).resolve()
        self.run=Path(run).resolve()
        self.row=dict(row)
        self.provenance=json.loads((self.run/"provenance.json").read_text(encoding="utf-8"))
        if self.provenance["algorithm"] not in SUPPORTED or row.get("status")!="OK":
            raise ValueError("目前仅支持成功分析的 Transwell 迁移/侵袭结果")
        folder=str(row["folder"])
        if not folder.isdigit(): raise ValueError("无效结果目录")
        self.folder=self.run/folder
        self.parents=[self.run/"provenance.json",self.run/"summary.csv",
                      *[self.folder/x for x in ("mask.png","objects.csv","overlay.png")]]
        self.hashes={p.relative_to(self.run).as_posix():sha(p) for p in self.parents}
        self.input_hash=row["input_sha256"]
        self.check_source()
        # Ensure the supplied row corresponds to the persisted automatic summary.
        with (self.run/"summary.csv").open(encoding="utf-8-sig",newline="") as f:
            matched=[r for r in csv.DictReader(f) if r["folder"]==folder]
        if len(matched)!=1 or matched[0]["input_sha256"]!=self.input_hash or matched[0]["status"]!="OK":
            raise ValueError("自动结果与选中原图不一致")
        self.image=rgb8(self.source)
        with Image.open(self.folder/"mask.png") as im:
            mask=np.asarray(im).copy()
        if mask.ndim!=2 or mask.shape!=self.image.shape[:2] or not np.isin(mask,[0,255]).all():
            raise ValueError("原始Mask不是兼容二值图")
        self.mask=mask
        self.points=read_points(self.folder/"objects.csv")
        h,w=mask.shape
        if len({p["id"] for p in self.points})!=len(self.points) or any(
                not(0<=p["x"]<w and 0<=p["y"]<h and math.isfinite(p["radius_px"]) and p["radius_px"]>0)
                for p in self.points):
            raise ValueError("自动计数点坐标无效")
        if int(matched[0]["estimated_count"])!=len(self.points) or int(matched[0]["positive_area_px2"])!=np.count_nonzero(mask):
            raise ValueError("自动汇总与Mask或计数点不一致")
        self.auto_count=len(self.points)
        self.auto_area=int(np.count_nonzero(mask))
        self.next_id=max((p["id"] for p in self.points),default=0)+1
        self.actions=[]; self.undo_stack=[]

    def remember_undo(self,entry):
        # Only undo storage is evicted. Applied actions remain in the audit.
        self.undo_stack.append(entry)
        while len(self.undo_stack)>50 or (len(self.undo_stack)>1 and
            sum(v.nbytes for e in self.undo_stack for v in e if isinstance(v,np.ndarray))>64*1024*1024):
            self.undo_stack.pop(0)

    def check_source(self):
        if sha(self.source)!=self.input_hash:
            raise ValueError("原始图片已修改，请重新分析")
        for rel,expected in self.hashes.items():
            if sha(self.run/rel)!=expected:
                raise ValueError("自动结果已修改，请重新分析")

    def check_xy(self,x,y):
        h,w=self.mask.shape
        x,y=int(x),int(y)
        if not(0<=x<w and 0<=y<h): raise ValueError("位置超出图片")
        return x,y

    def add_point(self,x,y,radius=15):
        x,y=self.check_xy(x,y)
        radius=int(radius)
        if not 1<=radius<=100:raise ValueError("半径超出范围")
        if any((p["x"]-x)**2+(p["y"]-y)**2<9 for p in self.points):
            return False
        p=dict(id=self.next_id,x=x,y=y,radius_px=float(radius))
        self.next_id+=1; self.points.append(p)
        self.actions.append(dict(action="add_point",point=p.copy()))
        self.remember_undo(("add",p.copy()))
        return True

    def delete_point(self,x,y,tolerance=30):
        x,y=self.check_xy(x,y)
        if not self.points:return False
        i=min(range(len(self.points)),key=lambda j:(self.points[j]["x"]-x)**2+(self.points[j]["y"]-y)**2)
        p=self.points[i]
        if (p["x"]-x)**2+(p["y"]-y)**2>tolerance**2:return False
        self.points.pop(i)
        self.actions.append(dict(action="delete_point",point=p.copy()))
        self.remember_undo(("delete",i,p.copy()))
        return True

    def paint(self,x,y,radius,positive):
        x,y=self.check_xy(x,y); radius=int(radius)
        if not 1<=radius<=100:raise ValueError("画笔半径须为1–100像素")
        h,w=self.mask.shape
        x0,x1=max(0,x-radius),min(w,x+radius+1)
        y0,y1=max(0,y-radius),min(h,y+radius+1)
        patch=self.mask[y0:y1,x0:x1]; old=patch.copy()
        yy,xx=np.ogrid[y0:y1,x0:x1]
        disk=(xx-x)**2+(yy-y)**2<=radius**2
        patch[disk]=255 if positive else 0
        if np.array_equal(patch,old):return False
        self.remember_undo(("paint",x0,x1,y0,y1,old))
        self.actions.append(dict(action="paint_mask",x=x,y=y,radius_px=radius,positive=bool(positive)))
        return True

    def paint_path(self,points,radius,positive,polygon=False):
        """One atomic patch per gesture; original pixel coordinates, no image resampling."""
        if not isinstance(points,(tuple,list)) or not 1<=len(points)<=10000:
            raise ValueError("无效画笔路径")
        radius=int(radius)
        if not 1<=radius<=100:raise ValueError("画笔半径须为1–100像素")
        pts=[self.check_xy(*p) for p in points]
        if polygon and len(set(pts))<3:raise ValueError("多边形至少三个不同顶点")
        if polygon and abs(cv2.contourArea(np.asarray(pts,np.int32)))<.5:
            raise ValueError("多边形面积无效")
        h,w=self.mask.shape;pad=0 if polygon else radius
        x0=max(0,min(p[0] for p in pts)-pad);x1=min(w,max(p[0] for p in pts)+pad+1)
        y0=max(0,min(p[1] for p in pts)-pad);y1=min(h,max(p[1] for p in pts)+pad+1)
        selected=np.zeros((y1-y0,x1-x0),np.uint8)
        coords=np.asarray([(x-x0,y-y0) for x,y in pts],np.int32)
        if polygon:
            cv2.fillPoly(selected,[coords],1,lineType=cv2.LINE_8)
        else:
            # Rasterize contiguous brush with round endpoints; no gap when mouse events are sparse.
            for x,y in coords:cv2.circle(selected,(int(x),int(y)),radius,1,-1,lineType=cv2.LINE_8)
            if len(coords)>1:cv2.polylines(selected,[coords],False,1,2*radius,lineType=cv2.LINE_8)
        patch=self.mask[y0:y1,x0:x1];old=patch.copy()
        patch[selected>0]=255 if positive else 0
        if np.array_equal(old,patch):return False
        self.remember_undo(("paint",x0,x1,y0,y1,old))
        self.actions.append(dict(action="polygon_mask" if polygon else "stroke_mask",points=[list(p) for p in pts],
                                 radius_px=radius,positive=bool(positive),rasterization="opencv_line8_v1"))
        return True

    def undo(self):
        if not self.undo_stack:return False
        op,*data=self.undo_stack.pop()
        if op=="add":
            self.points=[p for p in self.points if p["id"]!=data[0]["id"]]
        elif op=="delete":
            i,p=data;self.points.insert(i,p)
        else:
            x0,x1,y0,y1,old=data;self.mask[y0:y1,x0:x1]=old
        self.actions.pop()
        return True

    def metrics(self):
        area=int(np.count_nonzero(self.mask))
        return dict(estimated_count=len(self.points),positive_area_px2=area,
                    positive_area_percent=area/self.mask.size*100,
                    auto_count=self.auto_count,auto_area_px2=self.auto_area,
                    count_delta=len(self.points)-self.auto_count,area_delta_px2=area-self.auto_area,
                    points_outside_mask=sum(not bool(self.mask[p["y"],p["x"]]) for p in self.points))

    def overlay(self,highlight=None):
        out=self.image.copy()
        contours=cv2.findContours(self.mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
        cv2.drawContours(out,contours,-1,(0,220,0),2)
        # Internal erased regions are also visible.
        cv2.drawContours(out,cv2.findContours(self.mask,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0],-1,(0,220,0),1)
        for p in self.points:
            pos=(p["x"],p["y"]); selected=p["id"]==highlight
            cv2.circle(out,pos,max(3,int(p["radius_px"])),(255,80,80) if selected else (255,210,0),3 if selected else 2)
            if selected:cv2.putText(out,str(p["id"]),pos,cv2.FONT_HERSHEY_SIMPLEX,.65,(255,80,80),2)
        return out

    def save(self,reason):
        if not reason.strip():raise ValueError("请填写人工修正原因")
        if not self.actions:raise ValueError("尚无人工修正")
        self.check_source()
        base=self.run/"manual-corrections";base.mkdir(exist_ok=True)
        target=base/("field-"+self.folder.name+"-"+uuid.uuid4().hex)
        tmp=Path(tempfile.mkdtemp(prefix=".pending-",dir=base))
        try:
            Image.fromarray(self.mask).save(tmp/"mask.png")
            Image.fromarray(self.overlay()).save(tmp/"overlay.png")
            write_csv(tmp/"objects.csv",self.points)
            metrics=self.metrics()
            write_csv(tmp/"summary.csv",[{"image":self.source.name,"status":"MANUAL_CORRECTION",**metrics}])
            record=dict(schema=1,kind=self.provenance["algorithm"],created=datetime.now(timezone.utc).isoformat(),
                        reviewer_reason=reason.strip(),input_sha256=self.input_hash,source_folder=self.folder.name,
                        automatic_files_sha256=self.hashes,actions=self.actions,metrics=metrics,
                        correction_source_sha256=sha(__file__),accuracy_certified=False)
            (tmp/"audit.json").write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8")
            shutil.copyfile(__file__,tmp/"correction_source.py")
            # Link a derivative to the exact automatic run; do not edit its summary.
            self.check_source()
            tmp.rename(target)
        except Exception:
            shutil.rmtree(tmp,ignore_errors=True);raise
        return target
