"""Single isolated IBA1-positive cell crop morphology; reject ambiguous fields."""
import numpy as np
from skimage import morphology,measure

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
    if set(params)!={"channel","threshold","min_area"}:raise ValueError("Require calibrated parameters")
    ch,t,lo=params["channel"],params["threshold"],params["min_area"]
    if type(ch) is not int or not 0<=ch<=2 or not 0<=t<=254 or type(lo) is not int or not 1<=lo<=100000:
        raise ValueError("Invalid parameters")
    raw=image[:,:,ch]
    mask=morphology.remove_small_objects(raw>t,min_size=lo,connectivity=2)
    labels=measure.label(mask,connectivity=2)
    regs=measure.regionprops(labels)
    if len(regs)!=1:raise ValueError("Require exactly one connected isolated IBA1 cell; crop individually")
    if mask[0,:].any() or mask[-1,:].any() or mask[:,0].any() or mask[:,-1].any():
        raise ValueError("Cell touches crop boundary; incomplete morphology")
    reg=regs[0]
    area=int(reg.area);per=float(reg.perimeter_crofton)
    y,x=reg.centroid
    summary=dict(cell_area_px2=area,perimeter_px=per,convex_area_px2=int(reg.area_convex),
        solidity=float(reg.solidity),circularity=float(4*np.pi*area/per**2) if per else None,
        major_axis_px=float(reg.axis_major_length),minor_axis_px=float(reg.axis_minor_length),
        positive_mfi=float(raw[mask].mean()),**skeleton_stats(morphology.skeletonize(mask)))
    return dict(summary=summary,objects=[dict(id=1,x=float(x),y=float(y),**summary)],mask=mask.astype(np.uint8)*255)
