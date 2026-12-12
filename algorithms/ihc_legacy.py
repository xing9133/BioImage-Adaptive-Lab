#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
IHC cell-based H-score quantification for hematoxylin-DAB images.

H-score = 1 × weak_positive(%) + 2 × moderate_positive(%) + 3 × strong_positive(%)
Range: 0–300.

This version was calibrated for the two provided 40× lung IHC images:
- Hematoxylin threshold: 0.017
- Nuclear object area: 12–500 pixels
- Perinuclear bounding-box padding: 3 pixels
- DAB OD thresholds: 0.004 / 0.010 / 0.018

Important:
1. Use identical acquisition settings, magnification and thresholds for all groups.
2. For collagen/ECM staining, area-based quantification is often also advisable.
3. Thresholds should be revalidated if the scanner, staining batch, magnification,
   resolution or color balance changes.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
from skimage.color import rgb2hed
from skimage.measure import label, regionprops


SUPPORTED_EXTENSIONS = {".tif", ".tiff", ".png", ".jpg", ".jpeg", ".bmp"}


def load_rgb(path: Path) -> np.ndarray:
    """Load image as RGB float array in [0, 1]."""
    with Image.open(path) as im:
        rgb = np.asarray(im.convert("RGB"), dtype=np.float64) / 255.0
    return rgb


def filter_nuclear_components(
    h_channel: np.ndarray,
    h_threshold: float,
    min_area: int,
    max_area: int,
) -> Tuple[np.ndarray, List]:
    """
    Segment hematoxylin-positive nuclear objects and filter by area.

    The two-stage connectivity reproduces the calibration used for the
    supplied images:
    1. Remove tiny 4-connected components with area <= min_area.
    2. Relabel the remaining mask using 8-connectivity.
    3. Retain measured objects with area <= max_area.

    Returns:
        filtered_labels: relabeled image containing the cleaned nuclear mask
        retained_regions: regionprops list for measured objects
    """
    raw_labels = label(h_channel > h_threshold, connectivity=1)
    component_sizes = np.bincount(raw_labels.ravel())

    keep_lookup = np.zeros(component_sizes.shape[0], dtype=bool)
    if component_sizes.shape[0] > 1:
        keep_lookup[1:] = component_sizes[1:] > min_area

    cleaned_mask = keep_lookup[raw_labels]
    filtered_labels = label(cleaned_mask, connectivity=2)
    retained_regions = [
        region for region in regionprops(filtered_labels)
        if region.area <= max_area
    ]
    return filtered_labels, retained_regions


def quantify_image(
    path: Path,
    h_threshold: float = 0.017,
    min_area: int = 12,
    max_area: int = 500,
    bbox_padding: int = 3,
    weak_threshold: float = 0.004,
    moderate_threshold: float = 0.010,
    strong_threshold: float = 0.018,
) -> Tuple[Dict, pd.DataFrame, np.ndarray]:
    """
    Quantify one IHC image using cell-associated perinuclear DAB optical density.

    For each segmented nucleus, a padded bounding box is created. DAB OD is measured
    in the box excluding the nucleus itself. Each cell is categorized as:
        0 = negative
        1 = weak positive
        2 = moderate positive
        3 = strong positive
    """
    rgb = load_rgb(path)
    hed = rgb2hed(rgb)
    h_channel = hed[:, :, 0]
    dab_channel = hed[:, :, 2]

    labels, regions = filter_nuclear_components(
        h_channel=h_channel,
        h_threshold=h_threshold,
        min_area=min_area,
        max_area=max_area,
    )

    cell_records: List[Dict] = []
    height, width = dab_channel.shape

    for cell_id, region in enumerate(regions, start=1):
        min_row, min_col, max_row, max_col = region.bbox

        row0 = max(0, min_row - bbox_padding)
        col0 = max(0, min_col - bbox_padding)
        row1 = min(height, max_row + bbox_padding)
        col1 = min(width, max_col + bbox_padding)

        local_labels = labels[row0:row1, col0:col1]
        local_dab = dab_channel[row0:row1, col0:col1]

        # Perinuclear region: padded bounding box excluding the indexed nucleus.
        measurement_mask = local_labels != region.label

        if np.any(measurement_mask):
            mean_dab_od = float(np.mean(local_dab[measurement_mask]))
        else:
            mean_dab_od = float(np.mean(local_dab))

        if mean_dab_od < weak_threshold:
            category = 0
            category_name = "negative"
        elif mean_dab_od < moderate_threshold:
            category = 1
            category_name = "weak"
        elif mean_dab_od < strong_threshold:
            category = 2
            category_name = "moderate"
        else:
            category = 3
            category_name = "strong"

        centroid_row, centroid_col = region.centroid
        cell_records.append(
            {
                "image": path.name,
                "cell_id": cell_id,
                "centroid_x": float(centroid_col),
                "centroid_y": float(centroid_row),
                "nuclear_area_px": int(region.area),
                "mean_DAB_OD": mean_dab_od,
                "category": category,
                "category_name": category_name,
            }
        )

    cells = pd.DataFrame(cell_records)

    total = len(cells)
    counts = (
        cells["category"]
        .value_counts()
        .reindex([0, 1, 2, 3], fill_value=0)
        .astype(int)
        if total > 0
        else pd.Series([0, 0, 0, 0], index=[0, 1, 2, 3])
    )
    percentages = counts / total * 100.0 if total > 0 else counts.astype(float)

    h_score = (
        1.0 * percentages.loc[1]
        + 2.0 * percentages.loc[2]
        + 3.0 * percentages.loc[3]
    )

    summary = {
        "image": path.name,
        "total_cells": total,
        "negative_n": int(counts.loc[0]),
        "weak_n": int(counts.loc[1]),
        "moderate_n": int(counts.loc[2]),
        "strong_n": int(counts.loc[3]),
        "negative_pct": float(percentages.loc[0]),
        "weak_pct": float(percentages.loc[1]),
        "moderate_pct": float(percentages.loc[2]),
        "strong_pct": float(percentages.loc[3]),
        "H_score": float(h_score),
        "h_threshold": h_threshold,
        "min_nuclear_area_px": min_area,
        "max_nuclear_area_px": max_area,
        "bbox_padding_px": bbox_padding,
        "weak_DAB_threshold": weak_threshold,
        "moderate_DAB_threshold": moderate_threshold,
        "strong_DAB_threshold": strong_threshold,
    }

    return summary, cells, labels


def save_nuclei_qc_overlay(
    image_path: Path,
    labels: np.ndarray,
    output_path: Path,
) -> None:
    """Save a simple QC image showing retained nuclear boundaries."""
    with Image.open(image_path) as im:
        base = im.convert("RGB")

    boundary = np.zeros_like(labels, dtype=bool)
    boundary[:-1, :] |= labels[:-1, :] != labels[1:, :]
    boundary[:, :-1] |= labels[:, :-1] != labels[:, 1:]
    boundary &= labels > 0

    overlay = np.asarray(base).copy()
    # White boundary improves visibility without encoding intensity class.
    overlay[boundary] = [255, 255, 255]
    Image.fromarray(overlay).save(output_path)


def iter_images(input_path: Path) -> Iterable[Path]:
    """Yield one image or all supported images in a folder."""
    if input_path.is_file():
        if input_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported image format: {input_path.suffix}")
        yield input_path
        return

    if input_path.is_dir():
        for path in sorted(input_path.iterdir()):
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
                yield path
        return

    raise FileNotFoundError(f"Input does not exist: {input_path}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Calculate cell-based IHC H-score from hematoxylin-DAB images."
    )
    parser.add_argument("--input", required=True, help="Input image or folder")
    parser.add_argument(
        "--output",
        default="ihc_hscore_output",
        help="Output folder (default: ihc_hscore_output)",
    )
    parser.add_argument("--h-threshold", type=float, default=0.017)
    parser.add_argument("--min-area", type=int, default=12)
    parser.add_argument("--max-area", type=int, default=500)
    parser.add_argument("--bbox-padding", type=int, default=3)
    parser.add_argument("--weak-threshold", type=float, default=0.004)
    parser.add_argument("--moderate-threshold", type=float, default=0.010)
    parser.add_argument("--strong-threshold", type=float, default=0.018)
    args = parser.parse_args()

    input_path = Path(args.input)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    summaries: List[Dict] = []
    found_any = False

    for image_path in iter_images(input_path):
        found_any = True
        summary, cells, labels = quantify_image(
            path=image_path,
            h_threshold=args.h_threshold,
            min_area=args.min_area,
            max_area=args.max_area,
            bbox_padding=args.bbox_padding,
            weak_threshold=args.weak_threshold,
            moderate_threshold=args.moderate_threshold,
            strong_threshold=args.strong_threshold,
        )
        summaries.append(summary)

        stem = image_path.stem
        cells.to_csv(
            output_dir / f"{stem}_cell_details.csv",
            index=False,
            encoding="utf-8-sig",
        )
        save_nuclei_qc_overlay(
            image_path=image_path,
            labels=labels,
            output_path=output_dir / f"{stem}_nuclei_QC.png",
        )

        print(
            f"{image_path.name}: "
            f"n={summary['total_cells']}, "
            f"H-score={summary['H_score']:.2f}"
        )

    if not found_any:
        raise RuntimeError("No supported image files were found.")

    summary_df = pd.DataFrame(summaries)
    summary_df.to_csv(
        output_dir / "H_score_summary.csv",
        index=False,
        encoding="utf-8-sig",
    )
    print(f"Results saved to: {output_dir.resolve()}")


if __name__ == "__main__":
    main()