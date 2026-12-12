"""Tandem LC3 red-anchored puncta classification, not a flux measurement."""
import numpy as np
from skimage import measure

def analyze(image,params):
    return _analyze(image,params,False)

def analyze_channels(image,params):
    return _analyze(image,params,True)

def _analyze(image,params,channels):
    allowed={"red_channel","green_channel","red_threshold","green_threshold","min_area","max_area","overlap_fraction"}
    if set(params)!=allowed:raise ValueError("Require all calibrated parameters")
    r,g=params["red_channel"],params["green_channel"]
    rt,gt=params["red_threshold"],params["green_threshold"]
    lo,hi=params["min_area"],params["max_area"]
    f=params["overlap_fraction"]
    if type(r) is not int or type(g) is not int or r==g or not 0<=r<=2 or not 0<=g<=2:
        raise ValueError("Distinct reporter channels required")
    if not(0<=rt<=254 and 0<=gt<=254 and type(lo) is int and type(hi) is int and 1<=lo<=hi<=100000 and 0<f<=1):
        raise ValueError("Invalid thresholds or area")
    red=image[:,:,r];green=image[:,:,g]
    rl=measure.label(red>rt,connectivity=1);gl=measure.label(green>gt,connectivity=1)
    good_green=[reg.label for reg in measure.regionprops(gl) if lo<=reg.area<=hi]
    gm=np.isin(gl,good_green)
    rows=[];accepted=[];yellow=0
    for reg in measure.regionprops(rl):
        if not lo<=reg.area<=hi:continue
        y,x=reg.centroid;coords=reg.coords
        yy,xx=coords[:,0],coords[:,1]
        fraction=float(gm[yy,xx].mean())
        dual=int(fraction>=f);yellow+=dual;accepted.append(reg.label)
        rows.append(dict(id=reg.label,x=float(x),y=float(y),area_px2=int(reg.area),
                         green_overlap_fraction=fraction,dual_positive=dual,
                         red_mfi=float(red[yy,xx].mean()),green_mfi=float(green[yy,xx].mean())))
    mask=np.isin(rl,accepted);n=len(rows)
    # Green-only candidates are QC, not counted as red-only or dual puncta.
    unmatched=sum(not np.any(mask[gl==label]) for label in good_green)
    result=dict(summary=dict(red_puncta=n,dual_positive_puncta=yellow,red_only_classified=n-yellow,
        dual_positive_percent=100*yellow/n if n else None,red_only_percent=100*(n-yellow)/n if n else None,
        green_unmatched_puncta=unmatched,red_puncta_area_px2=int(mask.sum()),
        red_saturation_percent=float((red==255).mean()*100),green_saturation_percent=float((green==255).mean()*100)),
        objects=rows,mask=mask.astype(np.uint8)*255)
    if channels:result['channels']=np.stack((np.where(mask,rl,0),np.where(gm,gl,0))).astype(np.int32)
    return result
