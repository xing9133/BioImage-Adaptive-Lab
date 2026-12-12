"""Build starter source packages, not pre-approved executable packages."""
import argparse,json,zipfile
from pathlib import Path
from registry import digest
from extension_review import inspect_external

ROOT=Path(__file__).resolve().parent/"specialists"
SPECS={
 "ihc_nuclear":dict(name="IHC 核阳性率",version="0.1.0-candidate",
    metrics={"total_nuclei":"count","positive_nuclei":"count","positive_percent":"%","mean_nuclear_dab":"HED proxy","dab_threshold":"HED proxy"},
    scope="H-DAB RGB8 nuclear stain; requires fixed DAB cutoff from blinded calibration; historical pixel-scale segmentation; mask positive nuclei only; no real-image accuracy validation.",
    params={"dab_threshold":None,"min_area":20,"max_area":700,"min_distance":4,"max_eccentricity":.98},deps=["numpy","scipy","scikit-image"]),
 "bodipy_droplets":dict(name="BODIPY 脂滴",version="0.1.0-candidate",
    metrics={"droplet_count":"count","positive_area_px2":"px2","positive_area_percent":"% field","mean_droplet_area_px2":"px2","mean_positive_intensity":"8-bit intensity","integrated_intensity":"intensity*px2","saturated_pixel_percent":"% field"},
    scope="RGB8 fluorescence, specified target channel (default green); fixed calibrated threshold; whole field, not per-cell; no background correction or physical scale; watershed optional; real-image accuracy unverified.",
    params={"threshold":None,"channel":1,"min_area":5,"max_area":5000,"smooth_sigma":0,"split":0,"peak_distance":3},deps=["numpy","scipy","scikit-image"]),
 "ihc_dab_area":dict(name="IHC DAB面积及光密度代理",version="0.1.0-candidate",
    metrics={"tissue_area_px2":"px2","positive_area_px2":"px2","positive_percent_tissue":"% tissue proxy","positive_percent_field":"% field","dab_iod_proxy":"HED proxy*px2","dab_aod_proxy":"HED proxy"},
    scope="H-DAB RGB8, fixed calibrated tissue and DAB thresholds; intensity proxy tissue mask; HED-derived OD proxy not instrument-calibrated IOD; no real-image validation.",
    params={"dab_threshold":None,"tissue_threshold":None},deps=["numpy","scikit-image"])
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
