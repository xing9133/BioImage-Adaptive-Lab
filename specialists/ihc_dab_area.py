"""H-DAB positive area and stain optical-density proxy. Explicit tissue/positive thresholds."""
import numpy as np
from skimage import color

def analyze(image,params):
    if set(params)!={"dab_threshold","tissue_threshold"}:raise ValueError("Require both calibrated thresholds")
    dt=params["dab_threshold"];tt=params["tissue_threshold"]
    if not (0<=dt<=2 and 0<=tt<=1):raise ValueError("Invalid thresholds")
    hed=color.rgb2hed(image)
    dab=hed[:,:,2]
    # Tissue is an intensity-based proxy, not pathology or ROI segmentation.
    tissue=(1-color.rgb2gray(image))>tt
    mask=tissue&(dab>dt)
    n=int(tissue.sum());p=int(mask.sum())
    iod=float(dab[mask].sum())
    return dict(summary=dict(tissue_area_px2=n,positive_area_px2=p,positive_percent_tissue=100*p/n if n else None,
                             positive_percent_field=100*p/mask.size,dab_iod_proxy=iod,dab_aod_proxy=iod/p if p else None),
                objects=[],mask=mask.astype(np.uint8)*255)
