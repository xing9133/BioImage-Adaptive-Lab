"""Calculate N/C measurements directly from paired instance masks and original RGB8."""
import numpy as np
from skimage import segmentation

def validate_labels(a,n,c):
    if a.ndim!=3 or a.shape[2]!=3 or a.dtype!=np.uint8:
        raise ValueError("需要原始RGB8图像")
    if n.shape!=a.shape[:2] or c.shape!=n.shape:
        raise ValueError("实例标签尺寸不匹配")
    if n.dtype.kind not in "iu" or c.dtype.kind not in "iu" or (n<0).any() or (c<0).any():
        raise ValueError("标签必须为非负整数")
    if ((n>0)&(c>0)).any():raise ValueError("核/胞质区域重叠")
    ni=set(np.unique(n))-{0};ci=set(np.unique(c))-{0}
    if ni!=ci:raise ValueError("核与胞质实例ID不对应")
    return sorted(ni)

def measure_instances(a,n,c):
    ids=validate_labels(a,n,c)
    red=a[:,:,0].astype(float);cells=[];invalid=[]
    for i in ids:
        nm=n==i;cm=c==i
        v,w=float(red[nm].mean()),float(red[cm].mean())
        # Explicitly report zero denominator rather than inventing a ratio.
        ratio=v/w if w>0 else None
        cells.append(dict(label=int(i),nuclear_pixels=int(nm.sum()),cytoplasmic_pixels=int(cm.sum()),
                          nuclear_mean=v,cytoplasmic_mean=w,NC=ratio))
        if ratio is None:invalid.append(int(i))
    rs=[x["NC"] for x in cells if x["NC"] is not None]
    nm=float(red[n>0].mean()) if ids else None
    cm=float(red[c>0].mean()) if ids else None
    # Pooled ratio includes all paired regions; missing per-cell ratios remain visible.
    summary=dict(n_nuclei=len(cells),n_valid_ratios=len(rs),invalid_ratio_ids=invalid,
                 nuclear_mean=nm,cytoplasmic_mean=cm,pooled_NC=nm/cm if cm else None,
                 mean_cell_NC=float(np.mean(rs)) if rs else None,
                 SD_cell_NC=float(np.std(rs,ddof=1)) if len(rs)>1 else None,
                 median_cell_NC=float(np.median(rs)) if rs else None,
                 red_saturation_percent=float((red==255).mean()*100))
    return summary,cells

def instance_overlay(a,n,c,highlight=None):
    out=a.copy()
    out[segmentation.find_boundaries(n,mode="inner")]=[0,255,255]
    out[segmentation.find_boundaries(c,mode="inner")]=[255,255,0]
    if highlight is not None:
        out[segmentation.find_boundaries(n==highlight,mode="inner")]=[255,80,80]
        out[segmentation.find_boundaries(c==highlight,mode="inner")]=[255,140,80]
    return out
