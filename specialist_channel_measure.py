"""Independent channel masks or punctum instances. Original intensity values are never edited."""
import numpy as np
from skimage import measure
from physical_scale import validate_scale,scaled_fields

KINDS={"tandem_lc3","tissue_dual"}
def measure_channels(kind,image,z,params,overrides=None,scale=None):
    if kind not in KINDS or image.dtype!=np.uint8 or z.dtype!=np.int32 or z.shape!=(2,*image.shape[:2]) or np.any(z<0):
        raise ValueError("双通道标签格式无效")
    overrides=overrides or {}
    am,bm=z[0]>0,z[1]>0;rows=[]
    if kind=="tissue_dual":
        if np.any(z>1) or overrides:raise ValueError("双标区域须为二值且无对象分类")
        a=image[:,:,params["channel_a"]].astype(float);b=image[:,:,params["channel_b"]].astype(float)
        ba,bb=params["background_a"],params["background_b"]
        both=am&bm;na,nb,no=int(am.sum()),int(bm.sum()),int(both.sum())
        s=dict(a_area_px2=na,b_area_px2=nb,overlap_area_px2=no,overlap_percent_a=100*no/na if na else None,
            overlap_percent_b=100*no/nb if nb else None,b_mfi_in_a=float(b[am].mean()) if na else None,
            b_corrected_mfi_in_a=float((b[am]-bb).mean()) if na else None,
            a_mfi_in_b=float(a[bm].mean()) if nb else None,a_corrected_mfi_in_b=float((a[bm]-ba).mean()) if nb else None,
            a_saturation_percent=float((a==255).mean()*100),b_saturation_percent=float((b==255).mean()*100))
        mask=both
    else:
        ids=[set(map(int,np.unique(v)))-{0} for v in z]
        if any(len(i)>10000 or (i and max(i)>100000) for i in ids) or not set(overrides)<=ids[0] or any(type(v) is not int or v not in (0,1) for v in overrides.values()):
            raise ValueError("斑点ID或分类无效")
        red=image[:,:,params["red_channel"]];green=image[:,:,params["green_channel"]]
        for channel in z:
            for reg in measure.regionprops(channel):
                if measure.label(reg.image,connectivity=1).max()!=1:raise ValueError("斑点实例不连通")
        for reg in measure.regionprops(z[0]):
            ident=int(reg.label);y,x=reg.centroid;yy,xx=reg.coords.T
            frac=float(bm[yy,xx].mean());auto=int(frac>=params["overlap_fraction"])
            rows.append(dict(id=ident,x=float(x),y=float(y),area_px2=int(reg.area),green_overlap_fraction=frac,
                dual_positive=overrides.get(ident,auto),threshold_dual_positive=auto,manual_classification=int(ident in overrides),
                red_mfi=float(red[yy,xx].mean()),green_mfi=float(green[yy,xx].mean())))
        n=len(rows);yellow=sum(r["dual_positive"] for r in rows)
        # Green objects unmatched by any red label, independent of manual class.
        matched=set(map(int,np.unique(z[1][am])))-{0}
        s=dict(red_puncta=n,dual_positive_puncta=yellow,red_only_classified=n-yellow,
            dual_positive_percent=100*yellow/n if n else None,red_only_percent=100*(n-yellow)/n if n else None,
            green_unmatched_puncta=len(ids[1]-matched),red_puncta_area_px2=int(am.sum()),
            red_saturation_percent=float((red==255).mean()*100),green_saturation_percent=float((green==255).mean()*100))
        mask=am
    scale=validate_scale(scale)
    return dict(s,**scaled_fields(s,scale)),[dict(r,**scaled_fields(r,scale)) for r in rows],mask.astype(np.uint8)*255
