"""Nucleus-seeded tissue double-marker candidate, using bounded perinuclear proxy ROIs."""
import numpy as np
from scipy import ndimage as ndi
from skimage import measure,morphology,segmentation,feature

def analyze(image,params):
    return _analyze(image,params,False)

def analyze_instances(image,params):
    return _analyze(image,params,True)

def _analyze(image,params,instances):
    required={"nuclear_channel","channel_a","channel_b","nuclear_threshold","threshold_a","threshold_b",
              "min_nucleus_area","max_nucleus_area","peak_distance","roi_radius","marker_fraction","target_region"}
    if set(params)!=required:raise ValueError("Require all calibrated parameters")
    nc,ac,bc=[params[k] for k in ("nuclear_channel","channel_a","channel_b")]
    if any(type(ch) is not int or not 0<=ch<=2 for ch in (nc,ac,bc)) or len({nc,ac,bc})!=3:
        raise ValueError("Three distinct RGB channels required")
    nt,at,bt=[params[k] for k in ("nuclear_threshold","threshold_a","threshold_b")]
    lo,hi,d,r=[params[k] for k in ("min_nucleus_area","max_nucleus_area","peak_distance","roi_radius")]
    frac=params["marker_fraction"];region=params["target_region"]
    if not(all(0<=t<=254 for t in (nt,at,bt)) and all(type(v) is int for v in (lo,hi,d,r,region))
           and 1<=lo<=hi<=100000 and 1<=d<=100 and 1<=r<=100 and 0<frac<=1 and region in (0,1)):
        raise ValueError("Invalid parameters")
    n=image[:,:,nc]>nt
    n=morphology.remove_small_objects(n,min_size=lo)
    dist=ndi.distance_transform_edt(n)
    components=measure.label(n,connectivity=1)
    seeds=np.zeros(n.shape,np.int32)
    pts=feature.peak_local_max(dist,labels=components,min_distance=d,exclude_border=False)
    for i,(y,x) in enumerate(pts,1):seeds[y,x]=i
    next_id=len(pts)+1
    for reg in measure.regionprops(components):
        yy,xx=reg.coords.T
        if not np.any(seeds[yy,xx]):
            j=np.argmax(dist[yy,xx]);seeds[yy[j],xx[j]]=next_id;next_id+=1
    labels=segmentation.watershed(-dist,seeds,mask=n)
    a=image[:,:,ac];b=image[:,:,bc]
    # Nearest nucleus includes excluded nuclei to prevent borrowing their pixels.
    distance,idx=ndi.distance_transform_edt(labels==0,return_indices=True)
    owner=labels[idx[0],idx[1]]
    # Limit compute to the bounding box of each accepted nucleus plus radius.
    h,w=n.shape;rows=[];positive_mask=np.zeros_like(n);excluded=0;valid=0
    for reg in measure.regionprops(labels):
        y0,x0,y1,x1=reg.bbox
        if not lo<=reg.area<=hi or y0<r or x0<r or y1+r>h or x1+r>w:
            excluded+=1;continue
        sl=np.s_[y0-r:y1+r,x0-r:x1+r]
        nuclear=labels[sl]==reg.label
        proxy=(owner[sl]==reg.label)&(distance[sl]<=r)&(labels[sl]==0)
        area=int(proxy.sum())
        if not area:excluded+=1;continue
        valid+=1
        a_coverage=float((a[sl][proxy]>at).mean())
        if a_coverage<frac:continue
        # B classification is fixed mean intensity in the declared region.
        target=nuclear if region==0 else proxy
        vals=b[sl][target];mfi=float(vals.mean())
        positive=int(mfi>bt)
        if positive:positive_mask[sl]|=nuclear
        y,x=reg.centroid
        rows.append(dict(id=reg.label,x=float(x),y=float(y),nuclear_area_px2=int(reg.area),
                         proxy_area_px2=area,a_positive_fraction=a_coverage,b_mfi=mfi,b_positive=positive))
    count=len(rows);pos=sum(x["b_positive"] for x in rows)
    result=dict(summary=dict(valid_nuclei=valid,excluded_nuclei=excluded,a_positive_cells=count,
        a_b_positive_cells=pos,b_positive_percent_in_a=100*pos/count if count else None,
        mean_b_mfi_in_a=float(np.mean([x["b_mfi"] for x in rows])) if count else None,
        a_saturation_percent=float((a==255).mean()*100),b_saturation_percent=float((b==255).mean()*100)),
        objects=rows,mask=positive_mask.astype(np.uint8)*255)
    if instances:result["instances"]=labels.astype(np.int32)
    return result
