"""Experimental IHC nuclear segmentation, isolated from production dispatch.
No fitting against reference labels, no group labels or image-specific parameter search.
DAB class cutoff unchanged; this module has not established positivity accuracy.
"""
import numpy as np
from scipy import ndimage as ndi
from skimage import color,filters,morphology,measure,segmentation

STRATEGIES=("hed_peak","hed_prominence")
PARAMS=dict(dab_threshold=.01,min_area=20,max_area=700,min_distance=4,max_eccentricity=.98,
            sigma=1.,threshold_factor=.8,min_od=.012,peak_prominence=1.5)

def segment(image,params,strategy):
    if image.dtype!=np.uint8 or image.ndim!=3 or image.shape[-1]!=3:
        raise ValueError("Require RGB8")
    if strategy not in STRATEGIES:raise ValueError("Unknown strategy")
    if set(params)!=set(PARAMS):raise ValueError("Require explicit complete parameters")
    p=params
    if not all(type(v) in (int,float) and np.isfinite(v) for v in p.values()):
        raise ValueError("Nonfinite parameters")
    if not (type(p["min_area"]) is int and type(p["max_area"]) is int and
            type(p["min_distance"]) is int and 1<=p["min_area"]<=p["max_area"]<=50000 and
            1<=p["min_distance"]<=100 and 0<=p["max_eccentricity"]<=1 and
            0<=p["dab_threshold"]<=2 and 0<=p["sigma"]<=5 and
            .1<=p["threshold_factor"]<=2 and 0<p["min_od"]<=1 and
            .1<=p["peak_prominence"]<=20):raise ValueError("Parameter bounds")
    hed=color.rgb2hed(image)
    # Both H-rich and DAB-rich nuclei can contribute. Neither is a unique nuclear marker.
    signal=np.maximum(hed[:,:,0],hed[:,:,2])
    smooth=filters.gaussian(signal,sigma=p["sigma"],preserve_range=True)
    if np.ptp(smooth)==0:return np.zeros(image.shape[:2],np.int32)
    th=max(p["min_od"],p["threshold_factor"]*float(filters.threshold_otsu(smooth)))
    mask=smooth>th
    mask=morphology.remove_small_objects(mask,min_size=p["min_area"])
    mask=morphology.remove_small_holes(mask,area_threshold=p["min_area"])
    if not mask.any():return np.zeros(mask.shape,np.int32)
    distance=ndi.distance_transform_edt(mask)
    if strategy=="hed_peak":
        from skimage.feature import peak_local_max
        coords=peak_local_max(distance,min_distance=p["min_distance"],labels=mask,exclude_border=False)
        markers=np.zeros(mask.shape,np.int32)
        if len(coords):markers[tuple(coords.T)]=np.arange(1,len(coords)+1,dtype=np.int32)
    else:
        # h-maxima rejects peaks with low topographic prominence rather than every local peak.
        peaks=morphology.h_maxima(distance,p["peak_prominence"]) & mask
        markers=measure.label(peaks,connectivity=1).astype(np.int32)
    # Guarantee at least one seed for each surviving connected foreground component.
    components=measure.label(mask,connectivity=1)
    next_id=int(markers.max())
    for reg in measure.regionprops(components):
        y0,x0,y1,x1=reg.bbox
        sl=np.s_[y0:y1,x0:x1]
        if np.any(markers[sl][reg.image]):continue
        d=np.where(reg.image,distance[sl],-1)
        y,x=np.unravel_index(int(d.argmax()),d.shape)
        next_id+=1;markers[y+y0,x+x0]=next_id
    raw=segmentation.watershed(-distance,markers,mask=mask)
    labels=np.zeros(raw.shape,np.int32)
    new_id=0
    for reg in measure.regionprops(raw):
        if not p["min_area"]<=reg.area<=p["max_area"]:continue
        if reg.eccentricity>p["max_eccentricity"] and reg.area>80:continue
        new_id+=1
        y0,x0,y1,x1=reg.bbox
        labels[y0:y1,x0:x1][reg.image]=new_id
    return labels

def analyze_candidate(image,params,strategy):
    z=segment(image,params,strategy)
    dab=color.rgb2hed(image)[:,:,2]
    rows=[]
    for r in measure.regionprops(z,intensity_image=dab):
        y,x=r.centroid;v=float(r.mean_intensity)
        rows.append(dict(id=int(r.label),x=float(x),y=float(y),area_px2=int(r.area),mean_dab=v,
                         positive=int(v>params["dab_threshold"])))
    n=len(rows);pos=sum(r["positive"] for r in rows)
    return dict(instances=z,objects=rows,mask=np.isin(z,[r["id"] for r in rows if r["positive"]]).astype(np.uint8)*255,
                summary=dict(total_nuclei=n,positive_nuclei=pos,positive_percent=100*pos/n if n else None,
                    mean_nuclear_dab=float(np.mean([r["mean_dab"] for r in rows])) if n else None,dab_threshold=params["dab_threshold"]))
