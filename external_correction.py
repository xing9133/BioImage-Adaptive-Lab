"""Trusted declarative remeasurement of external V2 results.
Only explicit, bounded built-in operations; no evaluation of expressions or external Python.
Rules schema 2 supports a single instance layer object table with explicit columns.
"""
import json,math,uuid,shutil,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from registry import canonical,stamp,digest
from workspace_preview import rgb8,sha
from external_workspace import checked_run
from external_layer_view import load_layer
from external_protocol import parse_json
from engine import write_csv
from review_bundle import read_rows
from result_selection import comparable

OPS={"area_px2":("layer",),"instance_count":("layer",),"area_percent":("layer",),
     "overlap_px2":("layer","other"),"overlap_percent":("layer","other"),
     "mean_intensity":("layer","channel"),"integrated_intensity":("layer","channel")}
UNITS={"area_px2":"px2","instance_count":"count","area_percent":"%","overlap_px2":"px2",
       "overlap_percent":"%","mean_intensity":"gray","integrated_intensity":"gray*px2"}

def validate_rules(rules,record):
    m=record["manifest"];layers=m.get("layers",{})
    if m.get("schema")!=2 or not isinstance(rules,dict) or type(rules.get("schema")) is not int or rules["schema"] not in (1,2):
        raise ValueError("仅支持V2冻结算法及重算规则1")
    expected={"schema","freeze_id","source_sha256","primary_layer","metrics"}
    if rules["schema"]==2:expected.add("objects")
    if set(rules)!=expected:raise ValueError("重算规则字段不符")
    if rules["freeze_id"]!=record["freeze_id"] or rules["source_sha256"]!=m["source_sha256"]:raise ValueError("规则与冻结身份不一致")
    if rules["primary_layer"] not in layers or not isinstance(rules["metrics"],dict) or set(rules["metrics"])!=set(m["metrics"]):
        raise ValueError("主层或指标清单不匹配")
    for key,rule in rules["metrics"].items():
        if not isinstance(rule,dict) or rule.get("op") not in OPS:raise ValueError("不支持的重算操作")
        op=rule["op"]
        if set(rule)!={"op",*OPS[op]} or m["metrics"][key]!=UNITS[op]:raise ValueError("重算字段或单位不符："+key)
        if rule["layer"] not in layers or ("other" in rule and rule["other"] not in layers):raise ValueError("未知标签层")
        if op=="instance_count" and layers[rule["layer"]]["type"]!="instances":raise ValueError("计数必须使用实例标签")
        if "channel" in rule and (type(rule["channel"]) is not int or rule["channel"] not in (0,1,2)):raise ValueError("RGB通道无效")
    if rules["schema"]==2:
        obj=rules["objects"]
        if not isinstance(obj,dict) or set(obj)!={"layer","columns"} or obj["layer"] not in layers or layers[obj["layer"]]["type"]!="instances":raise ValueError("对象表须指定实例层")
        columns=obj["columns"]
        if not isinstance(columns,dict) or not 1<=len(columns)<=31 or "id" in columns:raise ValueError("对象列无效")
        import re
        for k,r in columns.items():
            if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,63}",k) or not isinstance(r,dict):raise ValueError("对象列名称无效")
            op=r.get("op")
            required={"op"} if op in ("area_px2","centroid_x","centroid_y") else {"op","channel"} if op in ("mean_intensity","integrated_intensity") else {"op","other"} if op in ("overlap_px2","overlap_percent") else None
            if required is None or set(r)!=required:raise ValueError("对象测量操作无效")
            if "channel" in r and (type(r["channel"]) is not int or r["channel"] not in (0,1,2)):raise ValueError("对象强度通道无效")
            if "other" in r and r["other"] not in layers:raise ValueError("对象重叠层无效")
    return rules

def measure_objects(image,layers,rules):
    if rules["schema"]==1:return []
    from skimage.measure import regionprops,label
    obj=rules["objects"];z=layers[obj["layer"]];rows=[]
    for reg in regionprops(z):
        if label(reg.image,connectivity=1).max()!=1:raise ValueError("实例对象须四连通")
        yy,xx=reg.coords.T;n=int(reg.area);y,x=reg.centroid
        row={"id":int(reg.label)}
        for k,r in obj["columns"].items():
            op=r["op"]
            if op=="area_px2":v=n
            elif op=="centroid_x":v=float(x)
            elif op=="centroid_y":v=float(y)
            elif op in ("mean_intensity","integrated_intensity"):
                p=image[yy,xx,r["channel"]];v=float(p.mean() if op=="mean_intensity" else p.sum())
            else:
                count=int(np.count_nonzero(layers[r["other"]][yy,xx]));v=count if op=="overlap_px2" else 100*count/n
            row[k]=v
        rows.append(row)
    return rows

def same_objects(actual,expected):
    if len(actual)!=len(expected):return False
    # Require exact IDs and columns, independent of CSV row order.
    try:
        actual=sorted(actual,key=lambda r:int(r["id"]));expected=sorted(expected,key=lambda r:r["id"])
    except (ValueError,KeyError,TypeError):return False
    return all(set(a)==set(b) and str(a["id"])==str(b["id"]) and all(comparable(a[k],v) for k,v in b.items()) for a,b in zip(actual,expected))

def measure(image,layers,rules):
    result={}
    for key,r in rules["metrics"].items():
        op=r["op"];z=layers[r["layer"]];mask=z>0;n=int(mask.sum())
        if op=="area_px2":v=n
        elif op=="instance_count":v=int(len(np.unique(z[mask])))
        elif op=="area_percent":v=100*n/mask.size
        elif op in ("overlap_px2","overlap_percent"):
            overlap=int((mask&(layers[r["other"]]>0)).sum())
            v=overlap if op=="overlap_px2" else 100*overlap/n if n else None
        else:
            values=image[:,:,r["channel"]][mask]
            v=float(values.sum()) if op=="integrated_intensity" else float(values.mean()) if n else None
        result[key]=v
    primary=(layers[rules["primary_layer"]]>0).astype(np.uint8)*255
    return result,primary

class ExternalCorrection:
    def __init__(self,registry,project,run,sources,folder,rules):
        self.registry=registry;self.project=Path(project);self.run=Path(run);self.sources=sources;self.folder=folder
        self.record,self.meta,rows=checked_run(registry,project,run,sources)
        self.rules=validate_rules(parse_json(canonical(rules)),self.record);self.specs=self.record["manifest"]["layers"]
        self.row=next((r for r in rows if r["folder"]==folder),None)
        if self.row is None:raise ValueError("视野不存在")
        self.source=Path(sources[folder]);self.image=rgb8(self.source)
        if sha(self.source)!=self.row["input_sha256"]:raise ValueError("原图变化")
        root=self.run/folder
        old_objects=read_rows(root/"objects.csv")
        self.original={k:load_layer(root,k,v,self.row,self.image.shape[:2]) for k,v in self.specs.items()}
        self.layers={k:v.copy() for k,v in self.original.items()}
        self.auto,mask=measure(self.image,self.layers,self.rules)
        if not same_objects(old_objects,measure_objects(self.image,self.layers,self.rules)):raise ValueError("无法复现自动逐对象表，禁止精修")
        with Image.open(root/"mask.png") as im:stored=np.asarray(im).copy()
        if not np.array_equal(mask,stored) or any(not comparable(self.row.get("metric_"+k),v) for k,v in self.auto.items()):
            raise ValueError("规则无法复现自动结果，禁止精修")
        self.actions=[];self.undo_stack=[]
    def brush(self,name,x,y,radius,positive,ident=None,new=False):
        if name not in self.layers or any(type(v) is not int for v in (x,y,radius)) or not 1<=radius<=100:raise ValueError("画笔参数无效")
        z=self.layers[name];h,w=z.shape
        if not(0<=x<w and 0<=y<h):raise ValueError("坐标越界")
        if self.specs[name]["type"]=="binary":ident=255
        elif new:
            if not positive or z[y,x]:raise ValueError("新对象必须位于背景")
            ident=int(z.max())+1
        elif type(ident) is not int or not 1<=ident<=100000 or not np.any(z==ident):raise ValueError("请选择有效实例")
        if ident>100000:raise ValueError("实例ID超限")
        y0,y1=max(0,y-radius),min(h,y+radius+1);x0,x1=max(0,x-radius),min(w,x+radius+1)
        yy,xx=np.ogrid[y0:y1,x0:x1];patch=z[y0:y1,x0:x1];old=patch.copy()
        disk=(yy-y)**2+(xx-x)**2<=radius**2
        patch[disk&(patch==0 if positive else patch==ident)]=ident if positive else 0
        if np.array_equal(old,patch):return False
        try:
            if self.specs[name]["type"]=="instances":
                from skimage.measure import label
                if np.any(z==ident) and label(z==ident,connectivity=1).max()!=1:raise ValueError("实例必须保持连通")
                if len(np.unique(z[z>0]))>10000:raise ValueError("实例数量超限")
        except Exception:
            patch[:]=old;raise
        self.undo_stack.append((name,y0,y1,x0,x1,old))
        while len(self.undo_stack)>1 and (len(self.undo_stack)>50 or sum(v[-1].nbytes for v in self.undo_stack)>64*1024*1024):self.undo_stack.pop(0)
        self.actions.append(dict(layer=name,x=x,y=y,radius=radius,positive=bool(positive),id=ident,new=bool(new)))
        return True
    def undo(self):
        if not self.undo_stack:return False
        name,y0,y1,x0,x1,old=self.undo_stack.pop()
        self.layers[name][y0:y1,x0:x1]=old;self.actions.pop();return True
    def remeasure(self):return measure(self.image,self.layers,self.rules)
    def save(self,reason):
        if not isinstance(reason,str) or not reason.strip() or not any(not np.array_equal(self.layers[k],v) for k,v in self.original.items()):
            raise ValueError("需实际修正及理由")
        record,meta,rows=checked_run(self.registry,self.project,self.run,self.sources)
        row=next(r for r in rows if r["folder"]==self.folder)
        if record!=self.record or meta!=self.meta or row!=self.row:raise ValueError("父运行已变化")
        values,mask=self.remeasure();base=self.run/"external-corrections";base.mkdir(exist_ok=True)
        target=base/("field-"+self.folder+"-"+uuid.uuid4().hex)
        tmp=Path(tempfile.mkdtemp(prefix=".pending-",dir=base))
        try:
            Image.fromarray(mask).save(tmp/"mask.png")
            from external_layer_view import render_layer
            Image.fromarray(render_layer(self.image,self.layers[self.rules["primary_layer"]],self.specs[self.rules["primary_layer"]]["type"],"outline")).save(tmp/"overlay.png")
            for name,z in self.layers.items():np.save(tmp/("layer-"+name+".npy"),z,allow_pickle=False)
            write_csv(tmp/"summary.csv",[dict(status="MANUAL_CORRECTION",**{"metric_"+k:v for k,v in values.items()})])
            if self.rules["schema"]==2:write_csv(tmp/"objects.csv",measure_objects(self.image,self.layers,self.rules))
            (tmp/"rules.json").write_bytes(canonical(self.rules));shutil.copyfile(__file__,tmp/"measurement_source.py")
            audit=dict(schema=1,freeze_id=record["freeze_id"],folder=self.folder,input_sha256=row["input_sha256"],
                automatic_row_sha256=digest(canonical(row)),trial_sha256=sha(self.run/"trial.json"),rule_sha256=sha(tmp/"rules.json"),
                created=stamp(),reason=reason.strip(),actions=self.actions,automatic_metrics=self.auto,metrics=values,
                accuracy_certified=False,output_sha256={p.name:sha(p) for p in tmp.iterdir()})
            (tmp/"audit.json").write_bytes(canonical(audit))
            checked_run(self.registry,self.project,self.run,self.sources);tmp.rename(target)
        except Exception:
            shutil.rmtree(tmp,ignore_errors=True);raise
        return target
