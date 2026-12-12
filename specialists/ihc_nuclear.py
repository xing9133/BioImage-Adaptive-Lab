"""Historical nuclear segmentation with explicitly fixed DAB classification."""
import numpy as np
from scipy import ndimage as ndi
from skimage import color, filters, morphology, measure, segmentation, feature

def segment_nuclei(
    img_rgb: np.ndarray,
    min_area: int = 20,
    max_area: int = 700,
    min_distance: int = 4,
    max_eccentricity: float = 0.98,
) -> np.ndarray:
    """
    Segment nuclei-like objects from DAB/Hematoxylin IHC image.

    Strategy:
    1. Use dark-object enhancement to detect hematoxylin-positive and DAB-positive nuclei.
    2. Apply Otsu threshold plus a percentile guard to suppress pale background.
    3. Split touching nuclei by distance-transform watershed.
    4. Filter by nuclear-like size and shape.

    Returns
    -------
    labels: 2D label image. 0 = background; 1...N = individual nuclei.
    """

    # Dark nuclear objects are emphasized by inverse grayscale.
    gray = color.rgb2gray(img_rgb / 255.0)
    dark = 1.0 - gray
    dark_smooth = filters.gaussian(dark, sigma=1.0)

    # Conservative threshold to avoid counting pale background.
    otsu_th = filters.threshold_otsu(dark_smooth)
    percentile_th = np.percentile(dark_smooth, 75)
    mask = dark_smooth > max(otsu_th, percentile_th)

    # Clean mask.
    mask = morphology.remove_small_objects(mask, min_size=min_area)
    mask = morphology.remove_small_holes(mask, area_threshold=min_area)

    # Watershed splitting.
    distance = ndi.distance_transform_edt(mask)
    coords = feature.peak_local_max(
        distance,
        min_distance=min_distance,
        labels=mask,
        exclude_border=False,
    )

    markers = np.zeros(mask.shape, dtype=np.int32)
    if len(coords) > 0:
        markers[tuple(coords.T)] = np.arange(1, len(coords) + 1)

    labels_raw = segmentation.watershed(-distance, markers, mask=mask)

    # Filter objects by size and eccentricity.
    labels_final = np.zeros_like(labels_raw, dtype=np.int32)
    new_label = 0

    for region in measure.regionprops(labels_raw):
        if region.area < min_area or region.area > max_area:
            continue

        # Exclude very elongated artifacts.
        if region.eccentricity > max_eccentricity and region.area > 80:
            continue

        new_label += 1
        labels_final[labels_raw == region.label] = new_label

    return labels_final


def extract_nuclear_dab_values(img_rgb: np.ndarray, labels: np.ndarray) -> np.ndarray:
    """
    Extract mean DAB optical-density-like value for each segmented nucleus.

    Uses HED color deconvolution:
    - H channel: hematoxylin
    - E channel: eosin-like residual
    - D channel: DAB

    Higher DAB channel value generally indicates stronger brown DAB signal.
    """

    hed = color.rgb2hed(img_rgb)
    dab_channel = hed[:, :, 2]

    dab_means = []
    for region in measure.regionprops(labels):
        mask = labels == region.label
        dab_means.append(float(dab_channel[mask].mean()))

    return np.array(dab_means, dtype=float)



def analyze(image, params):
    return _analyze(image,params,False)

def analyze_instances(image,params):
    return _analyze(image,params,True)

def _analyze(image,params,instances):
    allowed={"dab_threshold","min_area","max_area","min_distance","max_eccentricity"}
    if set(params)-allowed or "dab_threshold" not in params:
        raise ValueError("Require fixed dab_threshold from blinded calibration; unknown parameters rejected")
    threshold=params["dab_threshold"]
    lo=params.get("min_area",20);hi=params.get("max_area",700)
    distance=params.get("min_distance",4);ecc=params.get("max_eccentricity",.98)
    if not (0<=threshold<=2 and type(lo) is int and type(hi) is int and 1<=lo<=hi<=50000 and type(distance) is int and 1<=distance<=100 and 0<=ecc<=1):
        raise ValueError("Invalid parameter ranges")
    labels=segment_nuclei(image,lo,hi,distance,ecc)
    values=extract_nuclear_dab_values(image,labels)
    rows=[]
    for reg,v in zip(measure.regionprops(labels),values):
        y,x=reg.centroid
        rows.append(dict(id=reg.label,x=float(x),y=float(y),area_px2=int(reg.area),mean_dab=float(v),positive=int(v>threshold)))
    n=len(rows);pos=sum(r["positive"] for r in rows)
    mask=np.isin(labels,[r["id"] for r in rows if r["positive"]]).astype(np.uint8)*255
    result=dict(summary=dict(total_nuclei=n,positive_nuclei=pos,positive_percent=100*pos/n if n else None,
                             mean_nuclear_dab=float(values.mean()) if n else None,dab_threshold=threshold),
                objects=rows,mask=mask)
    if instances:result['instances']=labels.astype(np.int32)
    return result
