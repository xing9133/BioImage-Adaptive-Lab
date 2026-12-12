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
from specialist_validation import make_template,seal,score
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
    if np.any(z<0) or not np.array_equal(z>0,c>0):raise ValueError("Instance and class foreground disagree")
    all_points=[];pos_points=[]
    for reg in regionprops(z.astype(np.int32)):
        labels=np.unique(c[z==reg.label])
        if len(labels)!=1 or labels[0] not in (1,2):raise ValueError("Ambiguous reference instance class")
        y,x=reg.centroid;point=dict(x=float(x),y=float(y))
        all_points.append(point)
        if labels[0]==2:pos_points.append(point)
    if len(all_points)!=row["num_nuclei"]:raise ValueError("Source count mismatch")
    p=folder/"source.png";Image.fromarray(a).save(p)
    for name,mask in (("all_nuclei",z>0),("positive_nuclei",c==2)):
        Image.fromarray(mask.astype(np.uint8)*255).save(folder/(name+".png"))
    for name,points in (("nuclear_centers",all_points),("positive_centers",pos_points)):
        dest=folder/(name+".csv")
        if points:write_csv(dest,points)
        else:dest.write_text("x,y\n",encoding="utf-8")
    return p,dict(tile_id=row["id"],source_sha256=sha(p),reference_nuclei=len(all_points),reference_positive=len(pos_points))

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
    draft=make_template(run,ref/"draft.json",role="holdout")
    meta=json.loads(draft.read_text(encoding="utf-8"))
    meta.update(reviewer="LyNSeC 1 authors / MedOtter re-encoding",protocol="Fixed first 3 rows; original authors' masks; class 2 positive per Zenodo description; 5 px matching; no tuning. Mixed IHC marker subset, marker identity per tile not established.",
        independent_of_predictions=True,held_out_from_tuning=True,point_tolerance_px=TOL)
    draft.write_bytes(canonical(meta));sealed=seal(draft,ref/"sealed.json")
    root,report=score(run,sources,sealed,out)
    # Store actual metrics, hashes, source and fixed parameters, not a claim of accuracy certification.
    result=dict(dataset=DATASET,source=SOURCE,license=LICENSE,
        citation="Naji et al. HoLy-Net. Comput Biol Med 2024;170:107978. doi:10.1016/j.compbiomed.2024.107978",
        selection="lynsec1_ihc rows 0..2, fixed exploratory pilot",dataset_revision=REVISION,parquet_sha256=parquet_hash,params=PARAMS,tolerance_px=TOL,
        tiles=tiles,means=report["means"],field_scores_sha256=report["field_scores_sha256"],accuracy_certified=False,
        limitations="Small mixed-marker pilot, not a representative Ki-67 cohort. Threshold not optimized; no generalization claim.")
    (out/"public-pilot.json").write_bytes(canonical(result))
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
