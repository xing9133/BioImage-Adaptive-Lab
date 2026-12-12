"""BODIPY green-channel droplet candidate; fixed calibrated thresholds."""
import numpy as np
from scipy import ndimage as ndi
from skimage import measure,segmentation,feature,morphology

def analyze(image,params):
    return _analyze(image,params,False)

def analyze_instances(image,params):
    return _analyze(image,params,True)

def _analyze(image,params,instances):
    allowed={"threshold","channel","min_area","max_area","smooth_sigma","split","peak_distance"}
    if set(params)-allowed or "threshold" not in params:raise ValueError("Require a fixed calibrated intensity threshold")
    threshold=params["threshold"];channel=params.get("channel",1)
    lo=params.get("min_area",5);hi=params.get("max_area",5000)
    sigma=params.get("smooth_sigma",0);split=params.get("split",0);distance=params.get("peak_distance",3)
    if not(0<=threshold<=254 and type(channel) is int and 0<=channel<=2 and type(lo) is int and type(hi) is int and 1<=lo<=hi<=100000 and 0<=sigma<=5 and type(split) is int and split in (0,1) and type(distance) is int and 1<=distance<=50):
        raise ValueError("Invalid parameters")
    raw=image[:,:,channel].astype(float)
    smooth=ndi.gaussian_filter(raw,sigma) if sigma else raw
    m=smooth>threshold
    if split:
        d=ndi.distance_transform_edt(m)
        # Ensure each foreground component gets at least one seed.
        seeds=np.zeros(m.shape,np.int32)
        components=measure.label(m,connectivity=1)
        points=feature.peak_local_max(d,labels=components,min_distance=distance,exclude_border=False)
        for i,(y,x) in enumerate(points,1):seeds[y,x]=i
        next_id=len(points)+1
        for reg in measure.regionprops(components):
            coords=reg.coords
            if not np.any(seeds[coords[:,0],coords[:,1]]):
                y,x=coords[np.argmax(d[coords[:,0],coords[:,1]])]
                seeds[y,x]=next_id;next_id+=1
        labels=segmentation.watershed(-d,seeds,mask=m)
    else:
        labels=measure.label(m,connectivity=1)
    rows=[];accepted=[]
    for reg in measure.regionprops(labels,intensity_image=raw):
        if not lo<=reg.area<=hi:continue
        y,x=reg.centroid
        rows.append(dict(id=reg.label,x=float(x),y=float(y),area_px2=int(reg.area),
                         equivalent_diameter_px=float(reg.equivalent_diameter_area),mean_intensity=float(reg.mean_intensity)))
        accepted.append(reg.label)
    mask=np.isin(labels,accepted)
    n=len(rows);area=int(mask.sum())
    result=dict(summary=dict(droplet_count=n,positive_area_px2=area,positive_area_percent=100*area/mask.size,
                             mean_droplet_area_px2=area/n if n else None,mean_positive_intensity=float(raw[mask].mean()) if area else None,
                             integrated_intensity=float(raw[mask].sum()),saturated_pixel_percent=float((raw==255).mean()*100)),
                objects=rows,mask=mask.astype(np.uint8)*255)
    if instances:result['instances']=np.where(mask,labels,0).astype(np.int32)
    return result
