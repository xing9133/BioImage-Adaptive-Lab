"""Native 2D fluorescence candidate runner, independent from legacy RGB8 identity.
All measurement uses the original uint8/uint16 plane; display LUT is never measured.
"""
import csv,io,itertools,json,math,re,uuid
from pathlib import Path
import numpy as np
import tifffile
from PIL import Image
from scipy import ndimage as ndi
from skimage import measure,feature,segmentation
from registry import canonical,digest,stamp,environment
from workspace_preview import sha
from engine import write_csv

VERSION="native-0.1.0-candidate"
MAX_PIXELS=4194304
MAX_FILE=64*1024*1024
CHANNELS=("A","B","C")

def read_plane(path):
    p=Path(path)
    if p.stat().st_size>MAX_FILE:raise ValueError("原始通道文件超过64MiB")
    raw=p.read_bytes()
    if len(raw)>MAX_FILE:raise ValueError("原始通道文件超过64MiB")
    if p.suffix.lower() in (".tif",".tiff"):
        with tifffile.TiffFile(io.BytesIO(raw)) as f:
            if len(f.series)!=1 or f.series[0].axes!="YX":raise ValueError("需独立二维YX灰度TIFF；不猜测Z/T/C轴")
            s=f.series[0]
            if len(s.shape)!=2 or math.prod(s.shape)>MAX_PIXELS or s.dtype.kind!="u" or s.dtype.itemsize not in (1,2):raise ValueError("需不超过4MP的8/16-bit无符号平面")
            a=s.asarray()
    elif p.suffix.lower()==".png":
        with Image.open(io.BytesIO(raw)) as im:
            if im.mode!="L" or getattr(im,"n_frames",1)!=1 or im.width*im.height>MAX_PIXELS:raise ValueError("PNG只接受单帧8-bit灰度；16-bit请使用TIFF")
            a=np.array(im)
    else:raise ValueError("原始通道仅支持灰度TIFF或8-bit无损PNG")
    if a.ndim!=2 or a.dtype.kind!="u" or a.dtype.itemsize not in (1,2) or a.size>MAX_PIXELS or not a.size:raise ValueError("原始通道格式不支持")
    a=np.ascontiguousarray(a,dtype=np.uint8 if a.dtype.itemsize==1 else np.uint16);a.setflags(write=False)
    return a,digest(raw)

def display_plane(a):
    # Deterministic full dtype range; no per-image contrast stretch.
    return np.rint(a.astype(np.float64)*(255/np.iinfo(a.dtype).max)).astype(np.uint8)

def numeric(v,lo,hi):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError("原始单位参数超出范围")
    return float(v)

def validate_settings(settings):
    if not isinstance(settings,dict) or set(settings)!={"channels","droplets","registered"}:raise ValueError("设置格式错误")
    c=settings["channels"];d=settings["droplets"]
    if not isinstance(c,dict) or tuple(c)!=CHANNELS[:len(c)] or not 1<=len(c)<=3:raise ValueError("需明确A/B/C通道顺序")
    if type(settings["registered"]) is not bool or len(c)>1 and not settings["registered"]:raise ValueError("多通道必须确认同一视野及像素配准")
    names=[]
    for k,v in c.items():
        if not isinstance(v,dict) or set(v)!={"name","threshold","background","min_area"}:raise ValueError("通道设置不完整")
        if not isinstance(v["name"],str) or not v["name"].strip() or len(v["name"])>80:raise ValueError("需填写通道名称")
        names.append(v["name"].strip().casefold())
        numeric(v["threshold"],0,65534);numeric(v["background"],0,v["threshold"])
        if type(v["min_area"]) is not int or not 1<=v["min_area"]<=100000:raise ValueError("最小面积无效")
    if len(set(names))!=len(names):raise ValueError("通道名称重复")
    if d is not None:
        if len(c)!=1 or not isinstance(d,dict) or set(d)!={"max_area","split","peak_distance"}:raise ValueError("脂滴模式只接受单目标通道")
        if type(d["max_area"]) is not int or not c["A"]["min_area"]<=d["max_area"]<=100000 or type(d["split"]) is not bool or type(d["peak_distance"]) is not int or not 1<=d["peak_distance"]<=50:raise ValueError("脂滴参数无效")
    return settings

def measure_native(planes,settings):
    validate_settings(settings);c=settings["channels"]
    if tuple(planes)!=tuple(c):raise ValueError("通道配对不完整")
    shape=planes["A"].shape
    if any(a.shape!=shape or a.dtype!=planes["A"].dtype or a.ndim!=2 or a.dtype not in (np.uint8,np.uint16) for a in planes.values()):raise ValueError("通道尺寸与位深必须一致")
    summary={};masks={};objects=[];instances=None
    for k,a in planes.items():
        v=c[k];mx=int(np.iinfo(a.dtype).max);th=numeric(v["threshold"],0,mx-1);bg=numeric(v["background"],0,th)
        fg=a>th;lab=measure.label(fg,connectivity=1)
        if settings["droplets"] is not None:
            d=settings["droplets"]
            if d["split"] and fg.any():
                dist=ndi.distance_transform_edt(fg);seeds=np.zeros(shape,np.int32)
                pts=feature.peak_local_max(dist,labels=lab,min_distance=d["peak_distance"],exclude_border=False)
                for i,(y,x) in enumerate(pts,1):seeds[y,x]=i
                nxt=len(pts)
                for r in measure.regionprops(lab):
                    yy,xx=r.coords.T
                    if not np.any(seeds[yy,xx]):
                        j=np.argmax(dist[yy,xx]);nxt+=1;seeds[yy[j],xx[j]]=nxt
                lab=segmentation.watershed(-dist,seeds,mask=fg)
            keep=[r.label for r in measure.regionprops(lab) if v["min_area"]<=r.area<=d["max_area"]]
            m=np.isin(lab,keep);instances=np.where(m,lab,0).astype(np.int32)
            for r in measure.regionprops(instances,intensity_image=a):
                y,x=r.centroid;objects.append(dict(id=int(r.label),x=float(x),y=float(y),area_px2=int(r.area),mfi_raw=float(r.mean_intensity)))
            summary["droplet_count"]=len(objects);summary["mean_droplet_area_px2"]=int(m.sum())/len(objects) if objects else None
        else:
            counts=np.bincount(lab.ravel());valid=counts>=v["min_area"];valid[0]=False;m=valid[lab]
        masks[k]=m;n=int(m.sum());total=float(a.sum(dtype=np.float64));pos=float(a[m].sum(dtype=np.float64))
        summary.update({k+"_field_mfi_raw":total/a.size,k+"_field_mfi_corrected":total/a.size-bg,
            k+"_field_integrated_corrected":total-a.size*bg,k+"_positive_area_px2":n,k+"_positive_area_percent":100*n/a.size,
            k+"_positive_mfi_raw":pos/n if n else None,k+"_positive_mfi_corrected":pos/n-bg if n else None,
            k+"_positive_integrated_corrected":pos-n*bg,k+"_saturation_percent":100*int((a==mx).sum())/a.size})
    for x,y in itertools.combinations(c,2):
        a,b=masks[x],masks[y];n=int((a&b).sum());na=int(a.sum());nb=int(b.sum());p=x+y+"_"
        summary.update({p+"overlap_px2":n,p+"overlap_percent_of_"+x:100*n/na if na else None,
                        p+"overlap_percent_of_"+y:100*n/nb if nb else None,
                        p+y+"_mfi_in_"+x:float(planes[y][a].mean()) if na else None,
                        p+x+"_mfi_in_"+y:float(planes[x][b].mean()) if nb else None})
    if len(c)==3:summary["ABC_overlap_px2"]=int((masks["A"]&masks["B"]&masks["C"]).sum())
    return summary,masks,objects,instances

def run_native(fields,settings,dest,progress=lambda *args:None):
    settings=validate_settings(json.loads(canonical(settings)))
    if not isinstance(fields,list) or not 1<=len(fields)<=1000:raise ValueError("需1–1000个明确配对视野")
    fields=[{k:Path(f[k]).resolve(strict=True) for k in settings["channels"]} if set(f)==set(settings["channels"]) else None for f in fields]
    if any(f is None for f in fields):raise ValueError("存在不完整视野")
    paths=[p for f in fields for p in f.values()]
    if len(set(paths))!=len(paths):raise ValueError("同一文件不得重复用作独立通道或视野")
    root=Path(dest)/("native-"+uuid.uuid4().hex);root.mkdir(parents=True,exist_ok=False)
    src=Path(__file__).read_bytes();(root/"algorithm.py").write_bytes(src)
    meta=dict(schema=1,version=VERSION,status="INCOMPLETE",settings=settings,environment=environment(),source_sha256=digest(src),created=stamp(),accuracy_certified=False,
        input_contract="independent aligned YX uint8/uint16; native intensity; display only LUT",expected_fields=len(fields))
    (root/"provenance.json").write_bytes(canonical(meta))
    rows=[];seen=set();batch_dtype=None
    for i,f in enumerate(fields,1):
        folder=root/f"{i:03d}";folder.mkdir();row=dict(field=folder.name,status="ERROR")
        try:
            planes={};hashes={}
            for k,p in f.items():planes[k],hashes[k]=read_plane(p)
            if len(set(hashes.values()))!=len(hashes) or seen.intersection(hashes.values()):raise ValueError("检测到重复像素文件哈希；核对原图配对")
            dtype=str(planes["A"].dtype)
            if batch_dtype is not None and dtype!=batch_dtype:raise ValueError("同批次不能混合8/16-bit")
            summary,masks,objects,instances=measure_native(planes,settings)
            files={}
            for k,m in masks.items():
                for name,arr in ((k+"-mask.png",m.astype(np.uint8)*255),(k+"-display.png",display_plane(planes[k]))):
                    Image.fromarray(arr).save(folder/name);files[name]=sha(folder/name)
            if instances is not None:
                np.save(folder/"instances.npy",instances,allow_pickle=False);files["instances.npy"]=sha(folder/"instances.npy")
            write_csv(folder/"objects.csv",objects);files["objects.csv"]=sha(folder/"objects.csv")
            if any(sha(p)!=hashes[k] for k,p in f.items()):raise ValueError("计算期间原图发生变化")
            record=dict(source_sha256=hashes,source_names={k:p.name for k,p in f.items()},dtype=dtype,shape=list(planes["A"].shape),output_sha256=files)
            (folder/"field.json").write_bytes(canonical(record))
            row.update(status="OK",dtype=dtype,field_record_sha256=sha(folder/"field.json"),**{k+"_input_sha256":h for k,h in hashes.items()},**summary)
            batch_dtype=dtype;seen.update(hashes.values())
        except Exception as e:row.update(error=str(e)[:1000])
        rows.append(row);write_csv(root/"summary.csv",rows);progress(i,len(fields),row)
    meta.update(status="COMPLETE" if all(r["status"]=="OK" for r in rows) else "PARTIAL",summary_sha256=sha(root/"summary.csv"))
    (root/"provenance.json").write_bytes(canonical(meta))
    return root,rows

def verify_native(root,fields):
    root=Path(root);m=json.loads((root/"provenance.json").read_bytes())
    if m["version"]!=VERSION or sha(root/"algorithm.py")!=m["source_sha256"] or sha(root/"summary.csv")!=m["summary_sha256"]:raise ValueError("运行身份或汇总变更")
    with (root/"summary.csv").open(encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f))
    if len(rows)!=len(fields) or len(rows)!=m["expected_fields"]:raise ValueError("视野数不一致")
    for i,(r,f) in enumerate(zip(rows,fields),1):
        if r["field"]!=f"{i:03d}":raise ValueError("视野错配")
        if r["status"]!="OK":continue
        p=root/r["field"]
        if sha(p/"field.json")!=r["field_record_sha256"]:raise ValueError("视野记录被修改")
        info=json.loads((p/"field.json").read_bytes())
        if set(f)!=set(info["source_sha256"]) or any(sha(f[k])!=h or r[k+"_input_sha256"]!=h for k,h in info["source_sha256"].items()):raise ValueError("原图不匹配")
        for n,h in info["output_sha256"].items():
            if Path(n).name!=n or sha(p/n)!=h:raise ValueError("输出文件被修改")
    return m,rows
