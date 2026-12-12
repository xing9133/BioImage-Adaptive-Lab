"""CPU-only experimental nuclear segmentation. No production dispatch or positivity inference."""
import numpy as np
from scipy import ndimage as ndi
from skimage import color,filters,feature,morphology,measure,segmentation

METHODS=("local_distance","local_log","local_conservative","local_saddle_merge")
PARAMETERS=dict(background_sigma=13.,smoothing_sigma=.8,threshold_factor=.75,
                contrast_floor=.018,min_area=20,max_area=700,min_distance=5,
                peak_prominence=1.2,log_sigmas=(2.,3.,4.,5.),log_relative_floor=.10)

REFINEMENT=dict(conservative_prominence=2.4,saddle_ratio=.72,merge_max_area=700)

def merge_weak_boundaries(labels,distance,ratio=.72,max_area=700):
    """Merge only four-neighbor touching basins with a high relative distance saddle.
    Fixed edge order, area bound; does not create or discard foreground pixels.
    This is a geometric heuristic, not a biological object identity guarantee.
    """
    if labels.shape!=distance.shape or labels.ndim!=2 or labels.dtype!=np.int32 or np.any(labels<0):
        raise ValueError("invalid watershed labels")
    n=int(labels.max())
    if not n:return labels.copy()
    if n>labels.size or not 0<ratio<=1 or max_area<1:raise ValueError("invalid merge bounds")
    area=np.bincount(labels.ravel(),minlength=n+1)
    peaks=np.zeros(n+1,float);np.maximum.at(peaks,labels.ravel(),distance.ravel())
    edges={}
    for a,b,da,db in ((labels[:,:-1],labels[:,1:],distance[:,:-1],distance[:,1:]),
                       (labels[:-1,:],labels[1:,:],distance[:-1,:],distance[1:,:])):
        valid=(a!=b)&(a>0)&(b>0)
        for x,y,v in zip(a[valid],b[valid],np.minimum(da[valid],db[valid])):
            k=(min(int(x),int(y)),max(int(x),int(y)))
            edges[k]=max(edges.get(k,0.),float(v))
    parent=np.arange(n+1,dtype=np.int32)
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=int(parent[i])
        return i
    ordered=sorted(((v/max(min(peaks[a],peaks[b]),1e-12),a,b) for (a,b),v in edges.items()),
                   key=lambda x:(-x[0],x[1],x[2]))
    for score,edge_a,edge_b in ordered:
        if score<ratio:break
        a,b=find(edge_a),find(edge_b)
        if a==b or area[a]+area[b]>max_area:continue
        if edges[(edge_a,edge_b)]<ratio*min(peaks[a],peaks[b]):continue
        if a>b:a,b=b,a
        parent[b]=a;area[a]+=area[b];peaks[a]=max(peaks[a],peaks[b])
    lut=np.array([find(i) for i in range(n+1)],np.int32)
    return lut[labels]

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
    if method!="local_log":
        prominence=REFINEMENT["conservative_prominence"] if method in ("local_conservative","local_saddle_merge") else p["peak_prominence"]
        peaks=morphology.h_maxima(distance,prominence)&mask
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
    labels=segmentation.watershed(-distance,markers,mask=mask).astype(np.int32)
    if method=="local_saddle_merge":labels=merge_weak_boundaries(labels,distance,REFINEMENT["saddle_ratio"],REFINEMENT["merge_max_area"])
    out=np.zeros(mask.shape,np.int32);n=0
    for r in measure.regionprops(labels):
        if not p["min_area"]<=r.area<=p["max_area"] or (r.eccentricity>.98 and r.area>80):continue
        n+=1;y0,x0,y1,x1=r.bbox;out[y0:y1,x0:x1][r.image]=n
    return out
