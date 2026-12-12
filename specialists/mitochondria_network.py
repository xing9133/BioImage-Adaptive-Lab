"""2D mitochondrial foreground and skeleton network candidates."""
import numpy as np
from scipy import ndimage as ndi
from skimage import measure,morphology

def skeleton_stats(skeleton):
    """Undirected 8-neighbor graph; suppress diagonal shortcuts through orthogonal pixels."""
    h,w=skeleton.shape
    degree=np.zeros((h,w),np.uint8)
    length=0.
    # Each forward edge once; diagonal edges only if no orthogonal intermediary.
    for dy,dx in ((0,1),(1,0),(1,1),(1,-1)):
        y0,y1=0,h-dy
        x0,x1=max(0,-dx),min(w,w-dx)
        a=skeleton[y0:y1,x0:x1]
        b=skeleton[y0+dy:y1+dy,x0+dx:x1+dx]
        edges=a&b
        if dy and dx:
            edges=edges&~skeleton[y0:y1,x0+dx:x1+dx]&~skeleton[y0+dy:y1+dy,x0:x1]
        degree[y0:y1,x0:x1]+=edges
        degree[y0+dy:y1+dy,x0+dx:x1+dx]+=edges
        length+=int(edges.sum())*(2**.5 if dy and dx else 1.)
    junctions=measure.label(skeleton&(degree>=3),connectivity=2)
    return dict(skeleton_pixels=int(skeleton.sum()),skeleton_length_px=length,
                endpoints=int((skeleton&(degree==1)).sum()),
                junction_clusters=int(junctions.max()),
                isolated_skeleton_pixels=int((skeleton&(degree==0)).sum()))

def analyze(image,params):
    if set(params)!={"channel","threshold","min_area","smooth_sigma"}:raise ValueError("Require calibrated parameters")
    ch,t,lo,s=params["channel"],params["threshold"],params["min_area"],params["smooth_sigma"]
    if type(ch) is not int or not 0<=ch<=2 or not 0<=t<=254 or type(lo) is not int or not 1<=lo<=100000 or not 0<=s<=5:
        raise ValueError("Invalid parameters")
    raw=image[:,:,ch].astype(float);smooth=ndi.gaussian_filter(raw,s) if s else raw
    mask=morphology.remove_small_objects(smooth>t,min_size=lo,connectivity=2)
    labels=measure.label(mask,connectivity=2)
    rows=[]
    for reg in measure.regionprops(labels,intensity_image=raw):
        y,x=reg.centroid
        sk=morphology.skeletonize(reg.image)
        rows.append(dict(id=reg.label,x=float(x),y=float(y),area_px2=int(reg.area),
                    major_axis_px=float(reg.axis_major_length),minor_axis_px=float(reg.axis_minor_length),
                    aspect_ratio=float(reg.axis_major_length/reg.axis_minor_length) if reg.axis_minor_length else None,
                    mean_intensity=float(reg.mean_intensity),**skeleton_stats(sk)))
    n=len(rows);area=int(mask.sum())
    return dict(summary=dict(network_components=n,positive_area_px2=area,positive_area_percent=100*area/mask.size,
        mean_component_area_px2=area/n if n else None,positive_mfi=float(raw[mask].mean()) if area else None,
        saturation_percent=float((raw==255).mean()*100),**skeleton_stats(morphology.skeletonize(mask))),
        objects=rows,mask=mask.astype(np.uint8)*255)
