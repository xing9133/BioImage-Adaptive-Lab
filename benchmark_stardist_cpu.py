"""Compare official H&E StarDist on the exact previously examined IHC development split."""
import argparse,json,resource,time,platform
from pathlib import Path
from importlib.metadata import version
import numpy as np
from PIL import Image
from skimage.measure import regionprops
from validation import pixel_scores,point_scores,read_points
from registry import canonical,environment
from engine import sha,write_csv
from research_stardist_cpu import NAME,URL,PARAMETERS,load_model,predict
from public_ihc_pilot import TOL,REVISION

def main():
    p=argparse.ArgumentParser();p.add_argument("development",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    root=a.development.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    report=json.loads((root/"development.json").read_bytes());split=json.loads((root/"split.json").read_bytes())
    if report["role"]!="development_only" or report["dataset_revision"]!=REVISION or report["n_development"]!=12 or report["n_reserved_unscored"]!=12 or sha(root/"split.json")!=report["split_sha256"]:raise ValueError("Unexpected development split")
    if split["development"]!=[r["tile_id"] for r in report["tiles"]] or set(split["development"])&set(split["reserved_unscored"]):raise ValueError("Split identity mismatch")
    start=time.perf_counter();model,identity=load_model(out/"models");setup_seconds=time.perf_counter()-start
    rows=[]
    for i,tile in enumerate(report["tiles"],1):
        folder=root/f"{i:03d}";p=folder/"source.png";ref=folder/"reference_instances.npy"
        if sha(p)!=tile["source_sha256"] or sha(ref)!=tile["instance_sha256"]:raise ValueError("Source/ref changed")
        with Image.open(p) as im:image=np.asarray(im).copy()
        truth=np.load(ref,allow_pickle=False).astype(np.int32)
        # Compute independent reference centers directly from the verified instance map.
        pts=np.asarray([(r.centroid[1],r.centroid[0]) for r in regionprops(truth)],float).reshape(-1,2)
        start=time.perf_counter();z=predict(model,image,identity["thresholds"]);elapsed=time.perf_counter()-start
        centers=np.asarray([(r.centroid[1],r.centroid[0]) for r in regionprops(z)],float).reshape(-1,2)
        rows.append(dict(tile_id=tile["tile_id"],method="stardist_he_cpu",reference_nuclei=len(pts),predicted_nuclei=len(centers),absolute_count_error=abs(len(centers)-len(pts)),seconds=elapsed,
            **{"mask_"+k:v for k,v in pixel_scores(z>0,truth>0).items()},
            **{"points_"+k:v for k,v in point_scores(centers,pts,TOL).items()}))
    means={}
    for k in rows[0]:
        if k in ("tile_id","method"):continue
        v=[r[k] for r in rows if r[k] is not None];means[k]=float(np.mean(v)) if v else None
    means["net_count_error_percent"]=100*sum(r["points_count_error"] for r in rows)/sum(r["reference_nuclei"] for r in rows)
    write_csv(out/"field-scores.csv",rows)
    r=dict(schema=1,role="development_only",model=NAME,model_source=URL,model_identity=identity,params=PARAMETERS,
        dataset_revision=REVISION,split_sha256=report["split_sha256"],development_report_sha256=sha(root/"development.json"),
        source_sha256={p:sha(Path(__file__).parent/p) for p in ("research_stardist_cpu.py","benchmark_stardist_cpu.py","validation.py")},
        n_development=12,n_reserved_unscored=12,setup_seconds=setup_seconds,process_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        environment=environment(),optional_versions={k:version(k) for k in ("tensorflow-cpu","keras","stardist","csbdeep","h5py")},means=means,fields=rows,
        baseline_means=report["means"],field_scores_sha256=sha(out/"field-scores.csv"),
        accuracy_certified=False,automatic_promotion=False,patient_independence_established=False,
        limitations="Official H&E pretrained model applied to H-DAB IHC without adaptation. Same 12 development tiles, not independent holdout; no positivity scoring or automatic promotion. CPU Linux runner, first inference includes warmup. No redistribution or inclusion in default package.")
    (out/"stardist-development.json").write_bytes(canonical(r))
    print(json.dumps({k:v for k,v in r.items() if k!="fields"},indent=2))
if __name__=="__main__":main()
