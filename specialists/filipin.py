"""Whole-field and threshold-positive fluorescence measurements from RGB8 composites."""
import numpy as np

def analyze(image,params):
    allowed={"channel","threshold","background"}
    if set(params)!=allowed:
        raise ValueError("Require channel, fixed threshold and fixed background")
    ch=params["channel"];th=params["threshold"];bg=params["background"]
    if type(ch) is not int or not 0<=ch<=2 or not 0<=bg<=th<=254:
        raise ValueError("Invalid channel or thresholds")
    raw=image[:,:,ch].astype(float)
    m=raw>th
    n=int(m.sum());total=raw.size
    # Signed correction avoids bias introduced by clipping negative values.
    corrected=raw-bg
    return dict(summary=dict(field_mfi=float(raw.mean()),field_corrected_mfi=float(corrected.mean()),
        field_corrected_integrated=float(corrected.sum()),positive_area_px2=n,
        positive_area_percent=100*n/total,positive_mfi=float(raw[m].mean()) if n else None,
        positive_corrected_mfi=float(corrected[m].mean()) if n else None,
        positive_corrected_integrated=float(corrected[m].sum()),
        saturation_percent=float((raw==255).mean()*100)),
        objects=[],mask=m.astype(np.uint8)*255)
