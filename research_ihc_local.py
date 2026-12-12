"""CPU-only experimental nuclear segmentation. No production dispatch or positivity inference."""
import numpy as np
from scipy import ndimage as ndi
from skimage import color,filters,feature,morphology,measure,segmentation

METHODS=("local_distance","local_log")
PARAMETERS=dict(background_sigma=13.,smoothing_sigma=.8,threshold_factor=.75,
                contrast_floor=.018,min_area=20,max_area=700,min_distance=5,
                peak_prominence=1.2,log_sigmas=(2.,3.,4.,5.),log_relative_floor=.10)

def segment(image,method):
    if method not in METHODS:raise ValueError("unknown experimental method")
    if image.dtype!=np.uint8 or image.ndim!=3 or image.shape[-1]!=3 or image.shape[0]*image.shape[1]>4194304:
        raise ValueError("require bounded RGB8")
    p=PARAMETERS
    # Inverse grayscale is deliberately used to include both brown and blue nuclei.
    # Local contrast removes slowly varying background, not all nonnuclear staining.
    dark=1.-color.rgb2gray(image)
    smooth=filters.gaussian(dark,sigma=p["smoothing_sigma"],preserve_range=True)
    bg=filters.gaussian(smooth,sigma=p["background_sigma"],preserve_range=True)
    contrast=np.maximum(smooth-bg,0.)
    if float(contrast.max())<=p["contrast_floor"]:return np.zeros(image.shape[:2],np.int32)
    t=max(p["contrast_floor"],p["threshold_factor"]*float(filters.threshold_otsu(contrast)))
    mask=morphology.remove_small_objects(contrast>t,min_size=p["min_area"])
    mask=morphology.remove_small_holes(mask,area_threshold=p["min_area"])
    if not mask.any():return np.zeros(mask.shape,np.int32)
    distance=ndi.distance_transform_edt(mask)
    if method=="local_distance":
        peaks=morphology.h_maxima(distance,p["peak_prominence"])&mask
        markers=measure.label(peaks,connectivity=1).astype(np.int32)
    else:
        # Scale-normalized LoG; fixed scales, not fitted against reference counts.
        response=np.maximum.reduce([-s*s*ndi.gaussian_laplace(contrast,s) for s in p["log_sigmas"]])
        coords=feature.peak_local_max(response,labels=mask,min_distance=p["min_distance"],
            threshold_abs=max(0.,float(response[mask].max())*p["log_relative_floor"]),exclude_border=False)
        markers=np.zeros(mask.shape,np.int32)
        if len(coords):markers[tuple(coords.T)]=np.arange(1,len(coords)+1,dtype=np.int32)
    components=measure.label(mask,connectivity=1)
    next_id=int(markers.max())
    for r in measure.regionprops(components):
        y0,x0,y1,x1=r.bbox;sl=np.s_[y0:y1,x0:x1]
        if np.any(markers[sl][r.image]):continue
        y,x=np.unravel_index(np.argmax(np.where(r.image,distance[sl],-1)),r.image.shape)
        next_id+=1;markers[y+y0,x+x0]=next_id
    labels=segmentation.watershed(-distance,markers,mask=mask)
    out=np.zeros(mask.shape,np.int32);n=0
    for r in measure.regionprops(labels):
        if not p["min_area"]<=r.area<=p["max_area"] or (r.eccentricity>.98 and r.area>80):continue
        n+=1;y0,x0,y1,x1=r.bbox;out[y0:y1,x0:x1][r.image]=n
    return out
