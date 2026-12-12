"""Predeclared tile-level development/holdback split for the pinned public LyNSeC re-encoding.
Only development images are decoded and scored. No patient-level independence is asserted.
"""
import argparse,hashlib,json,time
from pathlib import Path
from urllib.request import Request,urlopen
import numpy as np
from PIL import Image
from skimage.measure import regionprops,label
from public_ihc_pilot import PARQUET,REVISION,DATASET,SOURCE,LICENSE,PARAMS as BASE_PARAMS,TOL,prepare_tile
from research_ihc_candidate import PARAMS as HED_PARAMS,STRATEGIES,segment as hed_segment
from research_ihc_local import PARAMETERS,REFINEMENT,METHODS,segment
from specialists.ihc_nuclear import segment_nuclei
from validation import pixel_scores,point_scores,read_points
from registry import canonical,environment
from engine import sha,write_csv

PILOT=("0_l1","100_l1","101_l1")
SALT="bioimage-ihc-stage7-development-split-v1"
ALL_METHODS=("historical",*STRATEGIES,*METHODS)

def split_ids(ids):
    if len(ids)!=379 or len(set(ids))!=379 or not set(PILOT)<=set(ids):raise ValueError("Unexpected dataset IDs")
    order=sorted(set(ids)-set(PILOT),key=lambda s:(hashlib.sha256((SALT+":"+s).encode()).hexdigest(),s))
    return list(PILOT)+order[:9],order[9:21]

def evaluate(image,truth,points,method):
    start=time.perf_counter()
    if method=="historical":z=segment_nuclei(image,**{k:v for k,v in BASE_PARAMS.items() if k!="dab_threshold"})
    elif method in STRATEGIES:z=hed_segment(image,HED_PARAMS,method)
    else:z=segment(image,method)
    secs=time.perf_counter()-start
    centers=np.asarray([(r.centroid[1],r.centroid[0]) for r in regionprops(z)],float).reshape(-1,2)
    return dict(reference_nuclei=len(points),predicted_nuclei=len(centers),
        absolute_count_error=abs(len(centers)-len(points)),seconds=secs,
        **{"mask_"+k:v for k,v in pixel_scores(z>0,truth>0).items()},
        **{"points_"+k:v for k,v in point_scores(centers,points,TOL).items()})

def main():
    p=argparse.ArgumentParser();p.add_argument("output",type=Path);a=p.parse_args()
    root=a.output.resolve();root.mkdir(parents=True,exist_ok=False)
    import pyarrow.parquet as pq
    parquet=root/"source.parquet";total=0
    with urlopen(Request(PARQUET,headers={"User-Agent":"BioImage-Adaptive-Lab Stage7 IHC development"}),timeout=60) as response,parquet.open("xb") as f:
        while True:
            chunk=response.read(1024*1024)
            if not chunk:break
            total+=len(chunk)
            if total>220*1024*1024:raise ValueError("Parquet exceeds limit")
            f.write(chunk)
    ph=sha(parquet)
    reader=pq.ParquetFile(parquet)
    ids=reader.read(columns=["id"]).column("id").to_pylist()
    dev,reserved=split_ids(ids)
    split=dict(schema=1,dataset=DATASET,revision=REVISION,parquet_sha256=ph,salt=SALT,development=dev,
               reserved_unscored=reserved,patient_independence_established=False)
    (root/"split.json").write_bytes(canonical(split))
    # Never decode held-back PNGs; only select records by their ID.
    items={}
    for batch in reader.iter_batches(batch_size=12,columns=["id","image","instance_mask","class_mask","num_nuclei"]):
        for row in batch.to_pylist():
            if row["id"] in dev:items[row["id"]]=row
    del reader;parquet.unlink()
    if set(items)!=set(dev):raise ValueError("Missing development rows")
    fields=[];tiles=[];seen=set()
    for i,tile in enumerate(dev,1):
        folder=root/f"{i:03d}";source,info=prepare_tile(items[tile],folder)
        if info["source_sha256"] in seen:raise ValueError("Duplicate development image")
        seen.add(info["source_sha256"])
        with Image.open(source) as im:image=np.asarray(im).copy()
        truth=np.load(folder/"reference_instances.npy",allow_pickle=False).astype(np.int32)
        pts=read_points(folder/"nuclear_centers.csv",truth.shape)
        # Record reference anomalies rather than silently correcting or discarding them.
        info["disconnected_reference_ids_8connected"]=sum(int(label(r.image,connectivity=2).max()!=1) for r in regionprops(truth))
        info["count_agrees_with_source_metadata"]=info["reference_nuclei"]==info["reported_num_nuclei"]
        tiles.append(info)
        for method in ALL_METHODS:
            row=dict(tile_id=tile,method=method,**evaluate(image,truth,pts,method))
            fields.append(row)
    write_csv(root/"field-scores.csv",fields)
    means={}
    for method in ALL_METHODS:
        rows=[r for r in fields if r["method"]==method];means[method]={}
        for k in rows[0]:
            if k in ("tile_id","method"):continue
            v=[r[k] for r in rows if r[k] is not None]
            means[method][k]=float(np.mean(v)) if v else None
        means[method]["net_count_error_percent"]=100*sum(r["points_count_error"] for r in rows)/sum(r["reference_nuclei"] for r in rows)
    report=dict(schema=1,role="development_only",dataset=DATASET,source=SOURCE,license=LICENSE,
        dataset_revision=REVISION,parquet_sha256=ph,split_sha256=sha(root/"split.json"),
        methods=ALL_METHODS,parameters={"historical":BASE_PARAMS,"hed":HED_PARAMS,"local":PARAMETERS,"refinement":REFINEMENT},
        source_sha256={name:sha(Path(__file__).parent/name) for name in ("research_ihc_local.py","research_ihc_candidate.py","specialists/ihc_nuclear.py","validation.py")},
        environment=environment(),point_tolerance_px=TOL,n_development=len(dev),n_reserved_unscored=len(reserved),
        fields=fields,tiles=tiles,means=means,field_scores_sha256=sha(root/"field-scores.csv"),
        evaluated_endpoint="instance foreground and centers; not DAB positivity",accuracy_certified=False,
        automatic_promotion=False,patient_independence_established=False,
        limitations="Tile-level split only, no patient/slide grouping metadata confirmed. Development includes previously inspected pilot tiles. Reserved tiles not decoded or scored; same dataset is not an external cohort. Label QC reported, no reconciliation. No parameter sweep or automatic selection.")
    (root/"development.json").write_bytes(canonical(report))
    print(json.dumps(dict(split=split,means=means,reference_qc=[{k:v for k,v in t.items() if k in ("tile_id","reference_nuclei","reported_num_nuclei","disconnected_reference_ids_8connected","foreground_disagreement_px")} for t in tiles]),indent=2))
if __name__=="__main__":main()
