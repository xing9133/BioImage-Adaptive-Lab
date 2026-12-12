#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
IHC nuclear-positive quantification script
=========================================

Purpose
-------
Automatically quantify DAB-positive nuclei (%) from DAB/Hematoxylin IHC images,
such as Ki-67, 8-OHdG, PCNA, p65 nuclear staining, Nrf2 nuclear staining, etc.

Main output
-----------
1. positive_nuclei_quantification.csv
2. overlay images:
   - red contour: DAB-positive nuclei
   - cyan contour: DAB-negative nuclei
3. overlay_montage.png

Recommended reporting metric
----------------------------
Positive nuclei (%) = DAB-positive nuclei / total nuclei × 100%

Suggested usage
---------------
python ihc_positive_nuclei_quantification.py \
  --input_dir ./images \
  --output_dir ./ihc_results

Optional parameters
-------------------
python ihc_positive_nuclei_quantification.py \
  --input_dir ./images \
  --output_dir ./ihc_results \
  --min_area 20 \
  --max_area 700 \
  --min_distance 4 \
  --threshold_method pooled_otsu

Dependencies
------------
pip install numpy pandas scipy scikit-image matplotlib tifffile
"""

import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import ndimage as ndi
from skimage import io, color, filters, morphology, measure, segmentation, feature
import matplotlib.pyplot as plt


SUPPORTED_EXTENSIONS = (".tif", ".tiff", ".jpg", ".jpeg", ".png", ".bmp")


def read_rgb_image(path: Path) -> np.ndarray:
    """Read an image and return RGB uint8 array."""
    img = io.imread(str(path))

    # Handle grayscale images
    if img.ndim == 2:
        img = np.stack([img, img, img], axis=-1)

    # Handle RGBA
    if img.shape[-1] > 3:
        img = img[..., :3]

    # Convert to uint8 if necessary
    if img.dtype != np.uint8:
        img = img.astype(np.float32)
        if img.max() <= 1:
            img = img * 255
        img = np.clip(img, 0, 255).astype(np.uint8)

    return img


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


def determine_dab_threshold(all_dab_values: np.ndarray, method: str, manual_threshold: float = None) -> float:
    """
    Determine DAB-positive threshold.
    """

    if method == "manual":
        if manual_threshold is None:
            raise ValueError("manual threshold method requires --manual_threshold")
        return float(manual_threshold)

    if len(all_dab_values) == 0:
        raise ValueError("No nuclei detected. Cannot determine DAB threshold.")

    if method == "pooled_otsu":
        return float(filters.threshold_otsu(all_dab_values))

    if method == "pooled_percentile":
        return float(np.percentile(all_dab_values, 75))

    raise ValueError(f"Unsupported threshold method: {method}")


def make_overlay(img_rgb: np.ndarray, labels: np.ndarray, dab_values: np.ndarray, dab_threshold: float) -> np.ndarray:
    """
    Create overlay image.
    - Red contour: DAB-positive nuclei
    - Cyan contour: DAB-negative nuclei
    """

    overlay = img_rgb.copy()

    regions = list(measure.regionprops(labels))
    for region, dab in zip(regions, dab_values):
        mask = labels == region.label
        contour = segmentation.find_boundaries(mask, mode="outer")

        if dab > dab_threshold:
            overlay[contour] = [255, 0, 0]       # positive nuclei: red
        else:
            overlay[contour] = [0, 180, 255]     # negative nuclei: cyan

    return overlay


def quantify_images(args):
    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    overlay_dir = output_dir / "overlays"
    overlay_dir.mkdir(parents=True, exist_ok=True)

    image_paths = []
    for ext in SUPPORTED_EXTENSIONS:
        image_paths.extend(sorted(input_dir.glob(f"*{ext}")))
        image_paths.extend(sorted(input_dir.glob(f"*{ext.upper()}")))

    # Deduplicate paths
    image_paths = sorted(set(image_paths))

    if len(image_paths) == 0:
        raise FileNotFoundError(f"No supported image files found in: {input_dir}")

    # First pass: segmentation and per-nucleus DAB values.
    image_data = []
    pooled_dab_values = []

    for path in image_paths:
        img = read_rgb_image(path)
        labels = segment_nuclei(
            img,
            min_area=args.min_area,
            max_area=args.max_area,
            min_distance=args.min_distance,
            max_eccentricity=args.max_eccentricity,
        )
        dab_values = extract_nuclear_dab_values(img, labels)

        image_data.append({
            "path": path,
            "image": img,
            "labels": labels,
            "dab_values": dab_values,
        })
        pooled_dab_values.extend(dab_values.tolist())

    pooled_dab_values = np.array(pooled_dab_values, dtype=float)
    dab_threshold = determine_dab_threshold(
        pooled_dab_values,
        method=args.threshold_method,
        manual_threshold=args.manual_threshold,
    )

    # Second pass: quantification and overlay.
    rows = []
    montage_items = []

    for item in image_data:
        path = item["path"]
        img = item["image"]
        labels = item["labels"]
        dab_values = item["dab_values"]

        total_nuclei = int(len(dab_values))
        positive_nuclei = int(np.sum(dab_values > dab_threshold))
        positive_percent = positive_nuclei / total_nuclei * 100 if total_nuclei > 0 else np.nan
        mean_nuclear_dab = float(np.mean(dab_values)) if total_nuclei > 0 else np.nan

        rows.append({
            "Image": path.name,
            "Total nuclei": total_nuclei,
            "DAB-positive nuclei": positive_nuclei,
            "Positive nuclei (%)": round(positive_percent, 2),
            "Mean nuclear DAB OD": round(mean_nuclear_dab, 6),
            "DAB positivity threshold": round(float(dab_threshold), 6),
            "Threshold method": args.threshold_method,
        })

        overlay = make_overlay(img, labels, dab_values, dab_threshold)
        overlay_path = overlay_dir / f"{path.stem}_overlay.png"
        io.imsave(str(overlay_path), overlay)

        montage_items.append((path.stem, overlay, positive_nuclei, total_nuclei, positive_percent))

    results = pd.DataFrame(rows)
    csv_path = output_dir / "positive_nuclei_quantification.csv"
    results.to_csv(csv_path, index=False, encoding="utf-8-sig")

    # Montage
    n = len(montage_items)
    ncols = min(4, n)
    nrows = int(np.ceil(n / ncols))

    fig, axes = plt.subplots(nrows, ncols, figsize=(4.2 * ncols, 4.2 * nrows))
    if n == 1:
        axes = np.array([axes])
    axes = np.ravel(axes)

    for ax in axes:
        ax.axis("off")

    for ax, (name, overlay, pos, total, pct) in zip(axes, montage_items):
        ax.imshow(overlay)
        ax.set_title(f"{name}\n{pos}/{total} = {pct:.1f}%", fontsize=9)
        ax.axis("off")

    plt.tight_layout()
    montage_path = output_dir / "overlay_montage.png"
    fig.savefig(str(montage_path), dpi=300, bbox_inches="tight")
    plt.close(fig)

    print("\nQuantification completed.")
    print(f"Input directory: {input_dir}")
    print(f"Output directory: {output_dir}")
    print(f"DAB positivity threshold: {dab_threshold:.6f}")
    print(f"Saved CSV: {csv_path}")
    print(f"Saved overlays: {overlay_dir}")
    print(f"Saved montage: {montage_path}")
    print("\nResults:")
    print(results.to_string(index=False))


def build_parser():
    parser = argparse.ArgumentParser(
        description="Quantify DAB-positive nuclei (%) from IHC images."
    )

    parser.add_argument(
        "--input_dir",
        required=True,
        help="Folder containing IHC images. Supported: tif, tiff, jpg, jpeg, png, bmp.",
    )

    parser.add_argument(
        "--output_dir",
        required=True,
        help="Folder to save CSV and overlay images.",
    )

    parser.add_argument(
        "--threshold_method",
        default="pooled_otsu",
        choices=["pooled_otsu", "pooled_percentile", "manual"],
        help=(
            "Method to classify DAB-positive nuclei. "
            "pooled_otsu is recommended for group comparison."
        ),
    )

    parser.add_argument(
        "--manual_threshold",
        type=float,
        default=None,
        help="Manual DAB threshold. Required only when --threshold_method manual.",
    )

    parser.add_argument(
        "--min_area",
        type=int,
        default=20,
        help="Minimum nucleus area in pixels. Increase this to remove tiny noise.",
    )

    parser.add_argument(
        "--max_area",
        type=int,
        default=700,
        help="Maximum nucleus area in pixels. Decrease this to remove merged objects.",
    )

    parser.add_argument(
        "--min_distance",
        type=int,
        default=4,
        help="Minimum distance between local maxima for watershed splitting.",
    )

    parser.add_argument(
        "--max_eccentricity",
        type=float,
        default=0.98,
        help="Exclude objects more elongated than this value.",
    )

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    quantify_images(args)


if __name__ == "__main__":
    main()