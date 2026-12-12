"""Recompute fixed nucleus-seeded proxy regions from all retained nucleus labels.
Only manual classification and exclusion are supported here; geometry remains fixed.
"""
import numpy as np
from scipy import ndimage as ndi
from skimage import measure
from physical_scale import validate_scale,scaled_fields

def measure_cells(image,labels,p,overrides=None,excluded=None,scale=None):
    overrides=overrides or {};excluded=excluded or set()
    if labels.dtype!=np.int32 or labels.shape!=image.shape[:2] or np.any(labels<0):raise ValueError("核标签无效")
    ids=set(map(int,np.unique(labels)))-{0}
    if len(ids)>10000 or (ids and max(ids)>100000):raise ValueError("核标签超限")
    if not excluded<=ids or not set(overrides)<=ids:raise ValueError("核ID无效")
    for value in overrides.values():
        if not isinstance(value,dict) or not set(value)<={"a","b"} or any(type(v) is not int or v not in (0,1) for v in value.values()):raise ValueError("分类无效")
    # All original labels, including excluded cells, still block borrowing of territory.
    d,idx=ndi.distance_transform_edt(labels==0,return_indices=True);owner=labels[idx[0],idx[1]]
    r=p["roi_radius"];h,w=labels.shape;a=image[:,:,p["channel_a"]];b=image[:,:,p["channel_b"]]
    rows=[];all_rows=[];mask=np.zeros(labels.shape,np.uint8);valid=0;bad=0
    for reg in measure.regionprops(labels):
        ident=int(reg.label);y0,x0,y1,x1=reg.bbox
        if not p["min_nucleus_area"]<=reg.area<=p["max_nucleus_area"] or y0<r or x0<r or y1+r>h or x1+r>w:
            bad+=1;continue
        sl=np.s_[y0-r:y1+r,x0-r:x1+r];nuclear=labels[sl]==ident
        proxy=(owner[sl]==ident)&(d[sl]<=r)&(labels[sl]==0)
        area=int(proxy.sum())
        if not area:bad+=1;continue
        y,x=reg.centroid;fraction=float((a[sl][proxy]>p["threshold_a"]).mean())
        mfi=float(b[sl][nuclear if p["target_region"]==0 else proxy].mean())
        aa=int(fraction>=p["marker_fraction"]);bb=int(mfi>p["threshold_b"])
        override=overrides.get(ident,{})
        afinal=override.get("a",aa);bfinal=override.get("b",bb)
        row=dict(id=ident,x=float(x),y=float(y),nuclear_area_px2=int(reg.area),proxy_area_px2=area,
            a_positive_fraction=fraction,b_mfi=mfi,b_positive=bfinal)
        all_rows.append(dict(row,threshold_a_positive=aa,threshold_b_positive=bb,a_positive=afinal,
                             manual_a=int("a" in override),manual_b=int("b" in override),excluded=int(ident in excluded)))
        if ident in excluded:bad+=1;continue
        valid+=1
        if afinal:
            rows.append(row)
            if bfinal:mask[sl][nuclear]=255
    valid_ids={r["id"] for r in all_rows}
    if not excluded<=valid_ids or not set(overrides)<=valid_ids:raise ValueError("仅允许编辑合格候选核")
    count=len(rows);pos=sum(x["b_positive"] for x in rows)
    s=dict(valid_nuclei=valid,excluded_nuclei=bad,a_positive_cells=count,a_b_positive_cells=pos,
        b_positive_percent_in_a=100*pos/count if count else None,mean_b_mfi_in_a=float(np.mean([x["b_mfi"] for x in rows])) if count else None,
        a_saturation_percent=float((a==255).mean()*100),b_saturation_percent=float((b==255).mean()*100))
    scale=validate_scale(scale)
    return dict(s,**scaled_fields(s,scale)),[dict(x,**scaled_fields(x,scale)) for x in rows],mask,[dict(x,**scaled_fields(x,scale)) for x in all_rows]
