"""Candidate algorithms adapted from historical web analyses; no hidden group-dependent tuning."""
import cv2
import numpy as np
import tifffile
from PIL import Image
from scipy import ndimage as ndi
from skimage import morphology, measure, segmentation, feature
from . import ihc_legacy

TRANSWELL = dict(purple_threshold=20, opening_kernel=15, closing_kernel=9, min_area=350, min_sigma=3.5, max_sigma=10, num_sigma=7, log_threshold=.085, overlap=.45, center_intensity_max=125, local_contrast_min=18, min_distance=10, radius_factor=.65, center_radius=6, ring_inner=12, ring_outer=20)
NC = dict(cytoplasm_strategy=0, dapi_sigma=3, dapi_threshold=25, closing_radius=5, min_nucleus_area=500, peak_distance=23, peak_height=12, green_sigma=7, green_threshold=8, cytoplasm_inner=5, cytoplasm_outer=35, min_cytoplasm_area=200, border=5)
IHC = dict(h_threshold=.017,min_area=12,max_area=500,bbox_padding=3,weak_threshold=.004,moderate_threshold=.010,strong_threshold=.018)

CATALOG = {
    "migration": {"name":"Transwell · 迁移", "version":"1.0.2-candidate", "params":TRANSWELL, "scope":"2048×1536 RGB 8-bit / 结晶紫", "warning":"候选核计数不是人工真值；膜孔干扰需复核。"},
    "invasion": {"name":"Transwell · 侵袭", "version":"1.0.2-candidate", "params":TRANSWELL, "scope":"2048×1536 RGB 8-bit / 结晶紫", "warning":"与迁移共用算法；Matrigel 残留需复核。"},
    "nc": {"name":"免疫荧光 · 核质比", "version":"1.1.0-candidate", "params":NC, "scope":"850×850 RGB(A) 8-bit TIFF / R目的蛋白 G鬼笔环肽 B DAPI", "warning":"默认核周胞质代理；可选绿色信号引导分水岭候选；未扣除背景；勿用于独立原始通道或其他尺度。"},
    "ihc": {"name":"免疫组化 · H-score", "version":"1.0.2-candidate", "params":IHC, "scope":"8-bit RGB H-DAB / 历史40×肺组织参数", "warning":"核周矩形近似，可能混入邻近细胞；跨批次需校准。"}
}

def rgb8(path):
    if path.suffix.lower() in (".tif",".tiff"):
        a=tifffile.imread(path)
    else:
        with Image.open(path) as im:
            a=np.asarray(im)
    if a.dtype != np.uint8 or a.ndim != 3 or a.shape[-1] not in (3,4):
        raise ValueError("仅接受8-bit RGB(A)合并图；不自动降位深、不猜测通道。")
    return np.ascontiguousarray(a[:,:,:3])

def transwell(a, params=None):
    p=TRANSWELL if params is None else params
    if a.shape != (1536,2048,3):
        raise ValueError("历史参数仅适用2048×1536像素。")
    r,g,b=a.astype(float).transpose(2,0,1)
    m=(((r+b)/2-g)>p["purple_threshold"]).astype("uint8")
    for op,k in [(cv2.MORPH_OPEN,p["opening_kernel"]),(cv2.MORPH_CLOSE,p["closing_kernel"])]:
        m=cv2.morphologyEx(m,op,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(k,k)))
    m=ndi.binary_fill_holes(m)
    lab,_=ndi.label(m); sizes=np.bincount(lab.ravel()); m=(sizes[lab]>=p["min_area"])&(lab>0)
    small=cv2.resize(g,(1024,768),interpolation=cv2.INTER_AREA)
    blobs=feature.blob_log((255-small)/255,min_sigma=p["min_sigma"],max_sigma=p["max_sigma"],num_sigma=p["num_sigma"],threshold=p["log_threshold"],overlap=p["overlap"])
    d=ndi.distance_transform_edt(m); points=[]
    overlay=a.copy()
    cv2.drawContours(overlay,cv2.findContours(m.astype("uint8"),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0],-1,(0,220,0),2)
    for y,x,s in blobs:
        Y,X=int(y*2),int(x*2); rad=s*2*1.414
        if d[Y,X]<max(p["min_distance"],rad*p["radius_factor"]): continue
        y0,y1=max(0,Y-30),min(1536,Y+31); x0,x1=max(0,X-30),min(2048,X+31)
        yy,xx=np.ogrid[y0:y1,x0:x1]; rr=(yy-Y)**2+(xx-X)**2; patch=g[y0:y1,x0:x1]
        inner=patch[rr<p["center_radius"]**2]; ring=patch[(rr>p["ring_inner"]**2)&(rr<p["ring_outer"]**2)]
        if inner.mean()>p["center_intensity_max"] or ring.mean()-inner.mean()<p["local_contrast_min"]: continue
        points.append(dict(id=len(points)+1,x=X,y=Y,radius_px=float(rad)))
        cv2.circle(overlay,(X,Y),int(rad),(255,210,0),2)
    return dict(estimated_count=len(points),positive_area_px2=int(m.sum()),positive_area_percent=float(m.mean()*100)), points, m.astype("uint8")*255, overlay

def nc(a, instance_output=None, params=None):
    p=NC if params is None else params
    if a.shape != (850,850,3):
        raise ValueError("历史参数仅适用850×850 RGB图。")
    r,g,b=a.astype(float).transpose(2,0,1)
    n=ndi.gaussian_filter(b,p["dapi_sigma"])>p["dapi_threshold"]
    n=morphology.binary_closing(n,morphology.disk(p["closing_radius"])); n=ndi.binary_fill_holes(n)
    n=morphology.remove_small_objects(n,min_size=p["min_nucleus_area"])
    d=ndi.distance_transform_edt(n); pk=feature.peak_local_max(d,min_distance=p["peak_distance"],threshold_abs=p["peak_height"],labels=n)
    seed=np.zeros(n.shape,int); seed[tuple(pk.T)]=np.arange(1,len(pk)+1)
    lab=segmentation.watershed(-d,seed,mask=n)
    support=ndi.gaussian_filter(g,p["green_sigma"])>p["green_threshold"]
    dist,idx=ndi.distance_transform_edt(~n,return_indices=True); nearest=lab[tuple(idx)]
    strategy=p.get("cytoplasm_strategy",0)
    if strategy==0:
        cm=(dist>=p["cytoplasm_inner"])&(dist<=p["cytoplasm_outer"])&support
    elif strategy==1:
        # Green-supported, nucleus-seeded watershed; not a certified whole-cell boundary.
        # The radial cap still prevents unbounded spill into adjacent tissue.
        gs=ndi.gaussian_filter(g,p["green_sigma"])
        domain=n|(support&(dist<=p["cytoplasm_outer"]))
        nearest=segmentation.watershed(-gs,lab,mask=domain)
        cm=(~n)&support&(dist>=p["cytoplasm_inner"])&(dist<=p["cytoplasm_outer"])&(nearest>0)
    else:
        raise ValueError("未知胞质分割策略")
    valid=np.zeros_like(n); cy=np.zeros_like(n); cells=[]
    if instance_output is not None:
        nuclear_labels=np.zeros(n.shape,np.int32); cytoplasmic_labels=np.zeros(n.shape,np.int32)
    for reg in measure.regionprops(lab):
        y0,x0,y1,x1=reg.bbox
        if min(y0,x0,850-y1,850-x1)<p["border"] or reg.area<p["min_nucleus_area"]: continue
        nm=lab==reg.label; c=cm&(nearest==reg.label)
        if c.sum()<p["min_cytoplasm_area"]: continue
        v,w=float(r[nm].mean()),float(r[c].mean())
        if w<=0: continue
        valid|=nm; cy|=c
        if instance_output is not None:
            nuclear_labels[nm]=reg.label; cytoplasmic_labels[c]=reg.label
        cells.append(dict(label=reg.label,nuclear_pixels=int(nm.sum()),cytoplasmic_pixels=int(c.sum()),nuclear_mean=v,cytoplasmic_mean=w,NC=v/w))
    overlay=a.copy()
    overlay[segmentation.find_boundaries(valid,mode="inner")]=[0,255,255]
    overlay[segmentation.find_boundaries(cy,mode="inner")]=[255,255,0]
    mask=np.stack([valid*255,cy*255,np.zeros_like(n)],axis=-1).astype("uint8")
    if instance_output is not None:
        instance_output.update(nuclear_labels=nuclear_labels,cytoplasmic_labels=cytoplasmic_labels)
    rs=[x["NC"] for x in cells]
    nm=float(r[valid].mean()) if rs else None
    cm=float(r[cy].mean()) if rs else None
    return dict(n_nuclei=len(cells),nuclear_mean=nm,cytoplasmic_mean=cm,pooled_NC=nm/cm if cm else None,mean_cell_NC=float(np.mean(rs)) if rs else None,SD_cell_NC=float(np.std(rs,ddof=1)) if len(rs)>1 else None,median_cell_NC=float(np.median(rs)) if rs else None,red_saturation_percent=float((r==255).mean()*100)),cells,mask,overlay

def analyze(kind,path,instance_output=None):
    a=rgb8(path)
    if kind in ("migration","invasion"): return transwell(a,CATALOG[kind]["params"])
    if kind=="nc": return nc(a,instance_output,CATALOG[kind]["params"])
    if kind=="ihc":
        summary,cells,labels=ihc_legacy.quantify_image(path,**CATALOG[kind]["params"])
        summary.pop("image",None)
        # Preserve original measurement algorithm; overlay only retained nuclei.
        regions=measure.regionprops(labels)
        keep=[reg.label for reg in regions if reg.area<=CATALOG[kind]["params"]["max_area"]]
        mask=np.isin(labels,keep)
        overlay=a.copy(); overlay[segmentation.find_boundaries(mask,mode="inner")]=[255,255,255]
        rows=cells.drop(columns=["image"],errors="ignore").to_dict("records")
        if not rows: summary["H_score"]=None
        return summary,rows,mask.astype("uint8")*255,overlay
    raise ValueError("Unknown algorithm")
