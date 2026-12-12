"""Directional pixel association; not cell colocalization or interaction."""
import numpy as np
from skimage import morphology

def analyze(image,params):
    return _analyze(image,params,False)

def analyze_channels(image,params):
    return _analyze(image,params,True)

def _analyze(image,params,channels):
    allowed={"channel_a","channel_b","threshold_a","threshold_b","min_area_a","min_area_b","background_a","background_b"}
    if set(params)!=allowed:raise ValueError("All channel and calibrated threshold parameters required")
    ca,cb=params["channel_a"],params["channel_b"]
    ta,tb=params["threshold_a"],params["threshold_b"]
    ba,bb=params["background_a"],params["background_b"]
    ma,mb=params["min_area_a"],params["min_area_b"]
    if type(ca) is not int or type(cb) is not int or ca==cb or not 0<=ca<=2 or not 0<=cb<=2:
        raise ValueError("Distinct RGB channels required")
    if not (0<=ba<=ta<=254 and 0<=bb<=tb<=254 and type(ma) is int and type(mb) is int and 1<=ma<=100000 and 1<=mb<=100000):
        raise ValueError("Invalid threshold, background or area")
    a=image[:,:,ca].astype(float);b=image[:,:,cb].astype(float)
    am=morphology.remove_small_objects(a>ta,min_size=ma)
    bm=morphology.remove_small_objects(b>tb,min_size=mb)
    both=am&bm
    na,nb,no=int(am.sum()),int(bm.sum()),int(both.sum())
    # B intensity within all A-positive pixels is a regional proxy, not a per-cell result.
    result=dict(summary=dict(a_area_px2=na,b_area_px2=nb,overlap_area_px2=no,
        overlap_percent_a=100*no/na if na else None,overlap_percent_b=100*no/nb if nb else None,
        b_mfi_in_a=float(b[am].mean()) if na else None,b_corrected_mfi_in_a=float((b[am]-bb).mean()) if na else None,
        a_mfi_in_b=float(a[bm].mean()) if nb else None,a_corrected_mfi_in_b=float((a[bm]-ba).mean()) if nb else None,
        a_saturation_percent=float((a==255).mean()*100),b_saturation_percent=float((b==255).mean()*100)),
        objects=[],mask=both.astype(np.uint8)*255)
    if channels:result['channels']=np.stack((am,bm)).astype(np.int32)
    return result
