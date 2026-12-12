"""Explicit isotropic pixel calibration; never infer scale from displayed magnification."""
import math

def validate_scale(scale):
    if scale is None:return None
    if not isinstance(scale,dict) or set(scale)!={"um_per_px","evidence"}:raise ValueError("尺度记录不完整")
    v=scale["um_per_px"]
    if type(v) not in (int,float) or not math.isfinite(v) or not 0<v<=1000:
        raise ValueError("µm/px须为有限正数")
    if not isinstance(scale["evidence"],str) or not scale["evidence"].strip() or len(scale["evidence"])>2000:
        raise ValueError("请记录显微镜标定或原始图像像素尺度来源")
    return {"um_per_px":float(v),"evidence":scale["evidence"].strip()}

# Explicit allowlist: no conversion of percentages, ratios, pixel counts, intensity integrals.
AREAS={"area_px2","positive_area_px2","tissue_area_px2","mean_droplet_area_px2","a_area_px2","b_area_px2",
       "overlap_area_px2","red_puncta_area_px2","mean_component_area_px2","cell_area_px2","convex_area_px2",
       "nuclear_area_px2","proxy_area_px2"}
LENGTHS={"equivalent_diameter_px","major_axis_px","minor_axis_px","skeleton_length_px","perimeter_px"}

def scaled_fields(row,scale):
    if scale is None:return {}
    s=scale["um_per_px"];out={}
    for k,v in row.items():
        if k in AREAS:out[k[:-4]+"_um2"]=None if v is None else v*s*s
        elif k in LENGTHS:out[k[:-3]+"_um"]=None if v is None else v*s
    return out
