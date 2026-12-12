"""Opt-in, small public IHC benchmark. No private images, no model fitting.
LyNSeC 1 (Naji et al., Zenodo 8065174, CC BY 4.0); HF MedOtter PNG re-encoding.
The first three fixed rows are a pilot, not a representative test set.
"""
import argparse,io,json,tempfile
from pathlib import Path
from urllib.parse import urlencode,urlparse
from urllib.request import urlopen,Request
import numpy as np
from PIL import Image
from skimage.measure import regionprops
from specialist_local import run_local
from specialist_validation import verified_run,predictions
from validation import pixel_scores,point_scores,read_points
from registry import canonical
from engine import sha,write_csv

DATASET="MedOtter/LyNSeC"
REVISION="187b2e21db58394e9af6cdc5e8e2699ac31bd715"
PARQUET=f"https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}/data/lynsec1_ihc-00000-of-00001.parquet"
SOURCE="https://zenodo.org/records/8065174"
LICENSE="CC BY 4.0"
PARAMS=dict(dab_threshold=.01,min_area=20,max_area=700,min_distance=4,max_eccentricity=.98)
TOL=5.0

def fetch(url,limit=8*1024*1024):
    host=urlparse(url).hostname or ""
    if not url.startswith("https://") or not (host.endswith(".huggingface.co") or host=="huggingface.co" or host.endswith(".hf.co")):
        raise ValueError("Unrecognized dataset host")
    with urlopen(Request(url,headers={"User-Agent":"BioImage-Adaptive-Lab public benchmark/1.0"}),timeout=35) as r:
        blob=r.read(limit+1)
    if len(blob)>limit:raise ValueError("Public sample exceeds bounded download")
    return blob

def prepare_tile(row,folder):
    folder.mkdir(parents=True,exist_ok=False)
    def decode(key):
        blob=row[key]["bytes"]
        if not isinstance(blob,bytes) or len(blob)>8*1024*1024:raise ValueError("Invalid encoded tile")
        with Image.open(io.BytesIO(blob)) as im:
            if im.format!="PNG" or im.size!=(512,512):raise ValueError("Unexpected PNG encoding")
            print(key,im.mode,im.size)
            return np.asarray(im).copy()
    a,z,c=[decode(k) for k in ("image","instance_mask","class_mask")]
    if a.shape!=(512,512,3) or a.dtype!=np.uint8 or z.shape!=(512,512) or c.shape!=z.shape or not np.issubdtype(z.dtype,np.integer) or not np.isin(c,[0,1,2]).all():
        raise ValueError(f"Unexpected source format: RGB {a.shape}/{a.dtype}; instances {z.shape}/{z.dtype}; classes {c.shape}/{c.dtype} values {np.unique(c)[:20]}")
    if np.any(z<0):raise ValueError("Negative reference ID")
    # Do not reconcile or silently reinterpret inconsistent class annotations.
    # The full nuclear foreground is defined only by the independent instance map.
    all_points=[];ambiguous=0
    for reg in regionprops(z.astype(np.int32)):
        y,x=reg.centroid;all_points.append(dict(x=float(x),y=float(y)))
        labels=np.unique(c[z==reg.label])
        if len(labels)!=1 or labels[0] not in (1,2):ambiguous+=1
    if not all_points:raise ValueError("No annotated nuclei")
    p=folder/"source.png";Image.fromarray(a).save(p)
    Image.fromarray((z>0).astype(np.uint8)*255).save(folder/"all_nuclei.png")
    write_csv(folder/"nuclear_centers.csv",all_points)
    # Retain lossless reference labels and their provenance locally; report mismatches.
    np.save(folder/"reference_instances.npy",z,allow_pickle=False)
    np.save(folder/"reference_classes.npy",c,allow_pickle=False)
    return p,dict(tile_id=row["id"],source_sha256=sha(p),
        instance_sha256=sha(folder/"reference_instances.npy"),class_sha256=sha(folder/"reference_classes.npy"),
        reference_nuclei=len(all_points),reported_num_nuclei=int(row["num_nuclei"]),
        instance_max_id=int(z.max()),ambiguous_class_instances=ambiguous,
        foreground_disagreement_px=int(np.count_nonzero((z>0)!=(c>0))),
        instance_without_class_px=int(np.count_nonzero((z>0)&(c==0))),
        class_without_instance_px=int(np.count_nonzero((z==0)&(c>0))))


def main():
    p=argparse.ArgumentParser();p.add_argument("output",type=Path);args=p.parse_args()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    # Read original lossless encoded bytes, not dataset viewer thumbnails.
    # Bounded streaming to disk, no dataset package or remote code execution.
    import pyarrow.parquet as pq
    parquet=out/"source.parquet"
    total=0
    with urlopen(Request(PARQUET,headers={"User-Agent":"BioImage-Adaptive-Lab public benchmark/1.1"}),timeout=60) as response,parquet.open("xb") as f:
        while True:
            chunk=response.read(1024*1024)
            if not chunk:break
            total+=len(chunk)
            if total>220*1024*1024:raise ValueError("Parquet exceeds bounded download")
            f.write(chunk)
    parquet_hash=sha(parquet)
    reader=pq.ParquetFile(parquet)
    if reader.metadata.num_rows!=379:raise ValueError("Unexpected dataset row count")
    items=next(reader.iter_batches(batch_size=3,columns=["id","image","instance_mask","class_mask","num_nuclei"])).to_pylist()
    if [r["id"] for r in items]!=["0_l1","100_l1","101_l1"]:raise ValueError("Unexpected fixed sample identity")
    del reader
    parquet.unlink()
    ref=out/"reference";ref.mkdir();sources={};tiles=[]
    for i,item in enumerate(items,1):
        folder=f"{i:03d}"
        source,info=prepare_tile(item,ref/folder);sources[folder]=source;tiles.append(info)
    run,rows=run_local("ihc_nuclear",list(sources.values()),out/"runs",PARAMS)
    meta,rows=verified_run(run)
    fields=[]
    for row,tile in zip(rows,tiles):
        folder=row["folder"];source=sources[folder]
        if sha(source)!=row["input_sha256"]:raise ValueError("Source changed")
        shape=(512,512);ref_folder=ref/folder
        truth=np.load(ref_folder/"reference_instances.npy",allow_pickle=False)>0
        pred=predictions("ihc_nuclear",run/folder,shape)
        pts=read_points(ref_folder/"nuclear_centers.csv",shape)
        result=dict(tile_id=tile["tile_id"],reference_nuclei=len(pts),predicted_nuclei=len(pred["nuclear_centers"]))
        result.update({"mask_"+k:v for k,v in pixel_scores(pred["all_nuclei"],truth).items()})
        result.update({"points_"+k:v for k,v in point_scores(pred["nuclear_centers"],pts,TOL).items()})
        fields.append(result)
    write_csv(out/"field-scores.csv",fields)
    means={}
    for k in fields[0]:
        if k=="tile_id":continue
        vals=[r[k] for r in fields if r[k] is not None]
        means[k]=dict(mean=float(np.mean(vals)) if vals else None,n_defined=len(vals))
    result=dict(dataset=DATASET,source=SOURCE,license=LICENSE,
        citation="Naji et al. HoLy-Net. Comput Biol Med 2024;170:107978. doi:10.1016/j.compbiomed.2024.107978",
        selection="lynsec1_ihc rows 0..2, fixed exploratory pilot",dataset_revision=REVISION,parquet_sha256=parquet_hash,params=PARAMS,tolerance_px=TOL,
        tiles=tiles,fields=fields,means=means,field_scores_sha256=sha(out/"field-scores.csv"),
        run_provenance_sha256=sha(run/"provenance.json"),run_summary_sha256=meta["summary_sha256"],
        evaluated_endpoint="all-nuclei foreground and center detection only",positivity_evaluated=False,accuracy_certified=False,
        limitations="Fixed small exploratory pilot. Original instance and class foreground disagree; no positivity scoring or label reconciliation. No parameter tuning or generalization claim.")
    (out/"public-pilot.json").write_bytes(canonical(result))
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
