"""Compare predeclared candidate methods on the previously inspected three development tiles.
This is explicitly not independent validation or parameter optimization.
"""
import argparse,json,time
from pathlib import Path
import numpy as np
from urllib.request import urlopen,Request
from PIL import Image
from public_ihc_pilot import PARQUET,REVISION,PARAMS as BASE_PARAMS,TOL,prepare_tile,SOURCE
from specialists.ihc_nuclear import analyze_instances
from research_ihc_candidate import analyze_candidate,PARAMS,STRATEGIES
from validation import pixel_scores,point_scores,read_points
from registry import canonical,environment
from engine import sha,write_csv

def main():
    p=argparse.ArgumentParser();p.add_argument("output",type=Path);a=p.parse_args()
    root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
    import pyarrow.parquet as pq
    parquet=root/"source.parquet";total=0
    with urlopen(Request(PARQUET,headers={"User-Agent":"BioImage-Adaptive-Lab IHC development comparison"}),timeout=60) as response,parquet.open("xb") as f:
        while True:
            chunk=response.read(1024*1024)
            if not chunk:break
            total+=len(chunk)
            if total>220*1024*1024:raise ValueError("Download limit")
            f.write(chunk)
    parquet_hash=sha(parquet);reader=pq.ParquetFile(parquet)
    if reader.metadata.num_rows!=379:raise ValueError("Unexpected dataset count")
    items=next(reader.iter_batches(batch_size=3,columns=["id","image","instance_mask","class_mask","num_nuclei"])).to_pylist()
    if [r["id"] for r in items]!=["0_l1","100_l1","101_l1"]:raise ValueError("Unexpected development sample IDs")
    del reader;parquet.unlink()
    fields=[];tiles=[]
    for i,row in enumerate(items,1):
        folder=root/f"{i:03d}";source,info=prepare_tile(row,folder);tiles.append(info)
        with Image.open(source) as im:image=np.asarray(im).copy()
        truth=np.load(folder/"reference_instances.npy",allow_pickle=False)>0
        pts=read_points(folder/"nuclear_centers.csv",truth.shape)
        for method in ("historical",*STRATEGIES):
            start=time.perf_counter()
            pred=analyze_instances(image,BASE_PARAMS) if method=="historical" else analyze_candidate(image,PARAMS,method)
            duration=time.perf_counter()-start
            z=pred["instances"];centers=np.asarray([(r["x"],r["y"]) for r in pred["objects"]],float).reshape(-1,2)
            result=dict(tile_id=info["tile_id"],method=method,reference_nuclei=len(pts),predicted_nuclei=len(centers),seconds=duration)
            result.update({"mask_"+k:v for k,v in pixel_scores(z>0,truth).items()})
            result.update({"points_"+k:v for k,v in point_scores(centers,pts,TOL).items()})
            fields.append(result)
    write_csv(root/"comparison.csv",fields)
    means={}
    for method in ("historical",*STRATEGIES):
        rows=[r for r in fields if r["method"]==method];means[method]={}
        for key in rows[0]:
            if key in ("tile_id","method"):continue
            vals=[r[key] for r in rows if r[key] is not None]
            means[method][key]=float(np.mean(vals)) if vals else None
    report=dict(schema=1,source=SOURCE,dataset_revision=REVISION,parquet_sha256=parquet_hash,
        role="development_only_previously_inspected_tiles",reference="original instance foreground and centers",
        baseline_parameters=BASE_PARAMS,candidate_parameters=PARAMS,point_tolerance_px=TOL,
        candidate_source_sha256=sha(Path(__file__).with_name("research_ihc_candidate.py")),
        historical_source_sha256=sha(Path(__file__).parent/"specialists/ihc_nuclear.py"),environment=environment(),
        fields=fields,means=means,tiles=tiles,comparison_sha256=sha(root/"comparison.csv"),
        positivity_evaluated=False,accuracy_certified=False,automatic_promotion=False,
        limitations="Three previously inspected development tiles, no new independent validation, no tuning sweep, no patient independence established. No class foreground scoring.")
    (root/"comparison.json").write_bytes(canonical(report));print(json.dumps(report,indent=2))
if __name__=="__main__":main()
