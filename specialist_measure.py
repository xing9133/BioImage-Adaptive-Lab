"""Recompute measurement from edited foreground, without silently changing object identity."""
import numpy as np
from skimage import color,measure,morphology
from specialists.mitochondria_network import skeleton_stats
from specialist_packages import SPECS
from physical_scale import scaled_fields,validate_scale

SUPPORTED={"fluorescence_mfi","filipin","ihc_dab_area","mitochondria_network","microglia_morphology"}

def measure_mask(kind,image,mask,params,scale=None):
    if kind not in SUPPORTED:raise ValueError("此算法需要专用实例或通道编辑器")
    if image.dtype!=np.uint8 or mask.dtype!=np.uint8 or mask.shape!=image.shape[:2] or not np.isin(mask,[0,255]).all():
        raise ValueError("Mask格式不兼容")
    m=mask>0;n=int(m.sum());rows=[]
    if kind in ("fluorescence_mfi","filipin"):
        raw=image[:,:,params["channel"]].astype(float);corrected=raw-params["background"]
        s=dict(field_mfi=float(raw.mean()),field_corrected_mfi=float(corrected.mean()),
            field_corrected_integrated=float(corrected.sum()),positive_area_px2=n,
            positive_area_percent=100*n/m.size,positive_mfi=float(raw[m].mean()) if n else None,
            positive_corrected_mfi=float(corrected[m].mean()) if n else None,
            positive_corrected_integrated=float(corrected[m].sum()),saturation_percent=float((raw==255).mean()*100))
    elif kind=="ihc_dab_area":
        tissue=(1-color.rgb2gray(image))>params["tissue_threshold"]
        if np.any(m&~tissue):raise ValueError("阳性区域超出固定组织Mask；不可改变组织分母")
        total=int(tissue.sum());dab=color.rgb2hed(image)[:,:,2];iod=float(dab[m].sum())
        s=dict(tissue_area_px2=total,positive_area_px2=n,positive_percent_tissue=100*n/total if total else None,
               positive_percent_field=100*n/m.size,dab_iod_proxy=iod,dab_aod_proxy=iod/n if n else None)
    elif kind=="mitochondria_network":
        raw=image[:,:,params["channel"]].astype(float)
        labels=measure.label(m,connectivity=2)
        for reg in measure.regionprops(labels,intensity_image=raw):
            y,x=reg.centroid
            rows.append(dict(id=reg.label,x=float(x),y=float(y),area_px2=int(reg.area),
                major_axis_px=float(reg.axis_major_length),minor_axis_px=float(reg.axis_minor_length),
                aspect_ratio=float(reg.axis_major_length/reg.axis_minor_length) if reg.axis_minor_length else None,
                mean_intensity=float(reg.mean_intensity),**skeleton_stats(morphology.skeletonize(reg.image))))
        count=len(rows)
        s=dict(network_components=count,positive_area_px2=n,positive_area_percent=100*n/m.size,
               mean_component_area_px2=n/count if count else None,positive_mfi=float(raw[m].mean()) if n else None,
               saturation_percent=float((raw==255).mean()*100),**skeleton_stats(morphology.skeletonize(m)))
    else:
        regs=measure.regionprops(measure.label(m,connectivity=2))
        if len(regs)!=1:raise ValueError("须保留一个完整连通细胞")
        if m[0,:].any() or m[-1,:].any() or m[:,0].any() or m[:,-1].any():raise ValueError("细胞接触边界")
        reg=regs[0];per=float(reg.perimeter_crofton);y,x=reg.centroid
        s=dict(cell_area_px2=n,perimeter_px=per,convex_area_px2=int(reg.area_convex),
            solidity=float(reg.solidity),circularity=float(4*np.pi*n/per**2) if per else None,
            major_axis_px=float(reg.axis_major_length),minor_axis_px=float(reg.axis_minor_length),
            positive_mfi=float(image[:,:,params["channel"]][m].mean()),**skeleton_stats(morphology.skeletonize(m)))
        rows=[dict(id=1,x=float(x),y=float(y),**s)]
    if set(s)!=set(SPECS[kind]["metrics"]):raise ValueError("重算指标与专项规范不符")
    scale=validate_scale(scale)
    return dict(s,**scaled_fields(s,scale)),[dict(x,**scaled_fields(x,scale)) for x in rows]
