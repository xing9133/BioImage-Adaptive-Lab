"""Build starter source packages, not pre-approved executable packages."""
import argparse,json,zipfile
from pathlib import Path
from registry import digest
from extension_review import inspect_external

ROOT=Path(__file__).resolve().parent/"specialists"
SPECS={
 "ihc_nuclear":dict(name="IHC 核阳性率",version="0.2.0-candidate",
    metrics={"total_nuclei":"count","positive_nuclei":"count","positive_percent":"%","mean_nuclear_dab":"HED proxy","dab_threshold":"HED proxy"},
    scope="H-DAB RGB8 nuclear stain; requires fixed DAB cutoff from blinded calibration; historical pixel-scale segmentation; mask positive nuclei only; no real-image accuracy validation.",
    params={"dab_threshold":None,"min_area":20,"max_area":700,"min_distance":4,"max_eccentricity":.98},deps=["numpy","scipy","scikit-image"]),
 "bodipy_droplets":dict(name="BODIPY 脂滴",version="0.2.0-candidate",
    metrics={"droplet_count":"count","positive_area_px2":"px2","positive_area_percent":"% field","mean_droplet_area_px2":"px2","mean_positive_intensity":"8-bit intensity","integrated_intensity":"intensity*px2","saturated_pixel_percent":"% field"},
    scope="RGB8 fluorescence, specified target channel (default green); fixed calibrated threshold; whole field, not per-cell; no background correction or physical scale; watershed optional; real-image accuracy unverified.",
    params={"threshold":None,"channel":1,"min_area":5,"max_area":5000,"smooth_sigma":0,"split":0,"peak_distance":3},deps=["numpy","scipy","scikit-image"]),
 "ihc_dab_area":dict(name="IHC DAB面积及光密度代理",version="0.1.0-candidate",
    metrics={"tissue_area_px2":"px2","positive_area_px2":"px2","positive_percent_tissue":"% tissue proxy","positive_percent_field":"% field","dab_iod_proxy":"HED proxy*px2","dab_aod_proxy":"HED proxy"},
    scope="H-DAB RGB8, fixed calibrated tissue and DAB thresholds; intensity proxy tissue mask; HED-derived OD proxy not instrument-calibrated IOD; no real-image validation.",
    params={"dab_threshold":None,"tissue_threshold":None},deps=["numpy","scikit-image"]),

 "fluorescence_mfi":dict(name="通用免疫荧光 MFI",version="0.1.0-candidate",
    metrics={"field_mfi":"8-bit intensity","field_corrected_mfi":"8-bit intensity","field_corrected_integrated":"intensity*px2","positive_area_px2":"px2","positive_area_percent":"% field","positive_mfi":"8-bit intensity","positive_corrected_mfi":"8-bit intensity","positive_corrected_integrated":"intensity*px2","saturation_percent":"% field"},
    scope="RGB8 fluorescence; explicit target channel; fixed background and positivity threshold; whole-field and positive-region MFI are different denominators; signed correction; no real-image validation.",
    params={"channel":1,"threshold":None,"background":None},deps=["numpy"]),
 "filipin":dict(name="Filipin 游离胆固醇相关荧光",version="0.1.0-candidate",
    metrics={"field_mfi":"8-bit intensity","field_corrected_mfi":"8-bit intensity","field_corrected_integrated":"intensity*px2","positive_area_px2":"px2","positive_area_percent":"% field","positive_mfi":"8-bit intensity","positive_corrected_mfi":"8-bit intensity","positive_corrected_integrated":"intensity*px2","saturation_percent":"% field"},
    scope="RGB8 Filipin fluorescence; confirm target channel (often blue); fixed background and positivity threshold; no DAPI separation in same channel; signal proxy, not cholesterol concentration; field-level only; no real-image validation.",
    params={"channel":2,"threshold":None,"background":None},deps=["numpy"]),
 "tissue_dual":dict(name="组织双标荧光 · 区域关联",version="0.1.0-candidate",
    metrics={"a_area_px2":"px2","b_area_px2":"px2","overlap_area_px2":"px2","overlap_percent_a":"% A area","overlap_percent_b":"% B area","b_mfi_in_a":"8-bit intensity","b_corrected_mfi_in_a":"8-bit intensity","a_mfi_in_b":"8-bit intensity","a_corrected_mfi_in_b":"8-bit intensity","a_saturation_percent":"% field","b_saturation_percent":"% field"},
    scope="RGB8 tissue dual labeling, distinct channels A/B; fixed thresholds and backgrounds; region association only, not cell double positivity, molecular interaction or intracellular localization; mask intersection; no real-image validation.",
    params={"channel_a":1,"channel_b":0,"threshold_a":None,"threshold_b":None,"min_area_a":5,"min_area_b":5,"background_a":None,"background_b":None},deps=["numpy","scikit-image"]),

 "tandem_lc3":dict(name="mCherry-GFP-LC3 自噬斑点",version="0.1.0-candidate",
    metrics={"red_puncta":"count","dual_positive_puncta":"count","red_only_classified":"count","dual_positive_percent":"% red puncta","red_only_percent":"% red puncta","green_unmatched_puncta":"count","red_puncta_area_px2":"px2","red_saturation_percent":"% field","green_saturation_percent":"% field"},
    scope="RGB8 tandem LC3; red-anchored puncta, fixed thresholds and overlap fraction. Red-only class includes low-overlap puncta; green-only QC. Not proof of flux, per-cell count or autolysosome identity. Real-image accuracy unverified.",
    params={"red_channel":0,"green_channel":1,"red_threshold":None,"green_threshold":None,"min_area":3,"max_area":500,"overlap_fraction":0.5},deps=["numpy","scikit-image"]),
 "mitochondria_network":dict(name="MitoTracker 线粒体网络",version="0.1.0-candidate",
    metrics={"network_components":"count","positive_area_px2":"px2","positive_area_percent":"% field","mean_component_area_px2":"px2","positive_mfi":"8-bit intensity","saturation_percent":"% field","skeleton_pixels":"px count","skeleton_length_px":"px","endpoints":"count","junction_clusters":"count","isolated_skeleton_pixels":"count"},
    scope="RGB8 single target channel, 2D threshold foreground and skeleton graph; connected components not individual mitochondria; length in pixels; no membrane potential inference; no real-image validation.",
    params={"channel":0,"threshold":None,"min_area":5,"smooth_sigma":0.0},deps=["numpy","scipy","scikit-image"]),
 "microglia_morphology":dict(name="IBA1 小胶质细胞形态 · 单细胞ROI",version="0.1.0-candidate",
    metrics={"cell_area_px2":"px2","perimeter_px":"px","convex_area_px2":"px2","solidity":"ratio","circularity":"ratio estimate","major_axis_px":"px","minor_axis_px":"px","positive_mfi":"8-bit intensity","skeleton_pixels":"px count","skeleton_length_px":"px","endpoints":"count","junction_clusters":"count","isolated_skeleton_pixels":"count"},
    scope="RGB8 individually cropped isolated IBA1 cell, 2D only; rejects multiple connected components or edge contact. Connected overlap not automatically detectable; verify one cell manually. Skeleton includes soma; no Sholl or activation inference; real-image accuracy unverified.",
    params={"channel":1,"threshold":None,"min_area":20},deps=["numpy","scikit-image"]),
 "tissue_cell_dual":dict(name="组织双标 · 核种子逐细胞候选",version="0.1.0-candidate",
    metrics={"valid_nuclei":"count","excluded_nuclei":"count","a_positive_cells":"count","a_b_positive_cells":"count","b_positive_percent_in_a":"% A-positive candidates","mean_b_mfi_in_a":"8-bit intensity","a_saturation_percent":"% field","b_saturation_percent":"% field"},
    scope="Three distinct RGB8 channels: DAPI, cell marker A, target B. Nucleus-seeded bounded perinuclear proxy, not true whole-cell segmentation. A classified by positive area fraction; B by mean nuclear or proxy intensity. Excludes border nuclei. Mask shows double-positive nuclei only. Independent cell annotations required.",
    params={"nuclear_channel":2,"channel_a":1,"channel_b":0,"nuclear_threshold":None,"threshold_a":None,"threshold_b":None,"min_nucleus_area":20,"max_nucleus_area":2000,"peak_distance":5,"roi_radius":12,"marker_fraction":0.25,"target_region":0},deps=["numpy","scipy","scikit-image"])
}

def build(kind,destination):
    spec=SPECS[kind];source=(ROOT/(kind+".py")).read_bytes()
    manifest=dict(schema=1,algorithm_id=kind,name=spec["name"],version=spec["version"],input="rgb8_array_v1",
                  metrics=spec["metrics"],dependencies=spec["deps"],scope=spec["scope"],source_sha256=digest(source))
    readme=spec["scope"]+"\nParameter template (replace null with calibrated numeric values):\n"+json.dumps(spec["params"],indent=2)+"\nFreeze parameters across the same study. No biological accuracy certification.\n"
    destination=Path(destination)
    # Validate before reserving destination.
    import io
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json",json.dumps(manifest,ensure_ascii=False));z.writestr("algorithm.py",source);z.writestr("README.md",readme)
    blob=buf.getvalue();report,_=inspect_external(blob)
    if report["flags"]:raise ValueError("Starter source contains review flags")
    with destination.open("xb") as f:f.write(blob)
    return report

def main():
    p=argparse.ArgumentParser();p.add_argument("kind",choices=sorted(SPECS));p.add_argument("output",type=Path)
    a=p.parse_args();print(build(a.kind,a.output)["id"])
if __name__=="__main__":main()
