"""Recompute BODIPY and IHC nuclear metrics from nonoverlapping integer instances."""
import numpy as np
from skimage import color,measure
from physical_scale import validate_scale,scaled_fields

KINDS={"bodipy_droplets","ihc_nuclear"}

def measure_instances(kind,image,labels,params,overrides=None,scale=None):
    if kind not in KINDS or image.dtype!=np.uint8 or labels.dtype!=np.int32 or labels.shape!=image.shape[:2] or np.any(labels<0):
        raise ValueError("无效实例标签")
    overrides=overrides or {}
    ids=set(map(int,np.unique(labels)))-{0}
    if len(ids)>10000 or (ids and max(ids)>100000) or not set(overrides)<=ids or any(type(v) is not int or v not in (0,1) for v in overrides.values()):
        raise ValueError("实例ID或分类无效")
    if kind=="bodipy_droplets" and overrides:raise ValueError("脂滴无核阳性分类")
    raw=image[:,:,params["channel"]].astype(float) if kind=="bodipy_droplets" else color.rgb2hed(image)[:,:,2]
    rows=[]
    for reg in measure.regionprops(labels,intensity_image=raw):
        if measure.label(reg.image,connectivity=1).max()!=1:raise ValueError("实例 "+str(reg.label)+" 不连通，请拆分或修正")
        ident=int(reg.label);y,x=reg.centroid
        row=dict(id=ident,x=float(x),y=float(y),area_px2=int(reg.area))
        if kind=="bodipy_droplets":
            row.update(equivalent_diameter_px=float(reg.equivalent_diameter_area),mean_intensity=float(reg.mean_intensity))
        else:
            v=float(reg.mean_intensity);auto=int(v>params["dab_threshold"])
            row.update(mean_dab=v,positive=overrides.get(ident,auto),threshold_positive=auto,manual_classification=int(ident in overrides))
        rows.append(row)
    n=len(rows)
    if kind=="bodipy_droplets":
        mask=labels>0;area=int(mask.sum())
        summary=dict(droplet_count=n,positive_area_px2=area,positive_area_percent=100*area/mask.size,
            mean_droplet_area_px2=area/n if n else None,mean_positive_intensity=float(raw[mask].mean()) if area else None,
            integrated_intensity=float(raw[mask].sum()),saturated_pixel_percent=float((raw==255).mean()*100))
    else:
        positives=[r["id"] for r in rows if r["positive"]];pos=len(positives);mask=np.isin(labels,positives)
        summary=dict(total_nuclei=n,positive_nuclei=pos,positive_percent=100*pos/n if n else None,
            mean_nuclear_dab=float(np.mean([r["mean_dab"] for r in rows])) if n else None,dab_threshold=params["dab_threshold"])
    scale=validate_scale(scale)
    return dict(summary,**scaled_fields(summary,scale)),[dict(r,**scaled_fields(r,scale)) for r in rows],mask.astype(np.uint8)*255
