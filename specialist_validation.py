"""Independent reference scoring for installed specialist automatic results.
No manual result masquerades as truth; no automatic acceptance/freeze.
"""
import argparse,json,math,uuid
from pathlib import Path
import numpy as np
from PIL import Image
from skimage.measure import regionprops
from engine import sha,write_csv
from registry import canonical,stamp
from specialist_local import verify_local
from algorithms.seed import rgb8
from review_bundle import read_rows
from validation import binary_mask,point_scores,pixel_scores,read_points,ref_path

# Match the actual candidate output definitions, not a different biological endpoint.
DEFINITIONS={
 "fluorescence_mfi": {"positive":"mask"},
 "filipin":{"positive":"mask"},
 "ihc_dab_area":{"dab_positive":"mask"},
 "mitochondria_network":{"foreground":"mask"},
 "microglia_morphology":{"isolated_cell":"mask"},
 "bodipy_droplets":{"droplet_foreground":"mask","droplet_centers":"points"},
 "ihc_nuclear":{"positive_nuclei":"mask","all_nuclei":"mask","nuclear_centers":"points","positive_centers":"points"},
 "tissue_dual":{"marker_a":"mask","marker_b":"mask","overlap":"mask"},
 "tandem_lc3":{"red_foreground":"mask","green_foreground":"mask","red_centers":"points","green_centers":"points","dual_class_centers":"points"},
 "tissue_cell_dual":{"double_positive_nuclei":"mask","a_positive_centers":"points","double_positive_centers":"points"},
}

def verified_run(run):
    run=Path(run).resolve();m,rows=verify_local(run)
    if m.get("status")!="COMPLETE" or not rows or any(r["status"]!="OK" for r in rows):
        raise ValueError("验证需要完整成功的自动运行")
    hashes=[r["input_sha256"] for r in rows]
    if len(set(hashes))!=len(hashes):raise ValueError("重复原图不能作为独立参考视野")
    return m,rows

def make_template(run,destination,role="holdout"):
    if role not in ("calibration","holdout"):raise ValueError("未知参考集类型")
    m,rows=verified_run(run);defs=DEFINITIONS[m["algorithm"]]
    fields=[]
    for row in rows:
        folder=row["folder"]
        files={k:folder+"/"+k+(".png" if v=="mask" else ".csv") for k,v in defs.items()}
        fields.append(dict(folder=folder,input_sha256=row["input_sha256"],files=files,sha256={k:"" for k in defs}))
    template=dict(schema=1,kind=m["algorithm"],run_provenance_sha256=sha(Path(run)/"provenance.json"),
        run_summary_sha256=m["summary_sha256"],role=role,reviewer="",protocol="",independent_of_predictions=False,
        held_out_from_tuning=False,point_tolerance_px=None,fields=fields)
    with Path(destination).open("xb") as f:f.write(canonical(template))
    return Path(destination)

def seal(path,destination):
    path=Path(path).resolve();m=json.loads(path.read_text(encoding="utf-8-sig"))
    for field in m["fields"]:
        field["sha256"]={k:sha(ref_path(path.parent,v)) for k,v in field["files"].items()}
    with Path(destination).open("xb") as f:f.write(canonical(m))
    return Path(destination)

def centers(rows,filter_key=None):
    if filter_key:rows=[r for r in rows if int(r[filter_key])==1]
    arr=np.asarray([(float(r["x"]),float(r["y"])) for r in rows],float).reshape(-1,2)
    if len(arr)>3000 or not np.isfinite(arr).all():raise ValueError("对象点超出验证范围")
    return arr

def label_centers(z):
    return np.asarray([(r.centroid[1],r.centroid[0]) for r in regionprops(z)],float).reshape(-1,2)

def predictions(kind,folder,shape):
    with Image.open(folder/"mask.png") as im:raw=np.asarray(im).copy()
    if raw.shape!=shape or raw.dtype!=np.uint8 or not np.isin(raw,[0,255]).all():raise ValueError("预测Mask格式无效")
    mask=raw>0;objects=read_rows(folder/"objects.csv")
    if kind in ("fluorescence_mfi","filipin","ihc_dab_area","mitochondria_network","microglia_morphology"):
        return {next(iter(DEFINITIONS[kind])):mask}
    if kind=="bodipy_droplets":return dict(droplet_foreground=mask,droplet_centers=centers(objects))
    if kind=="ihc_nuclear":
        z=np.load(folder/"instances.npy",allow_pickle=False)
        if z.shape!=shape or z.dtype!=np.int32 or np.any(z<0):raise ValueError("核标签无效")
        return dict(positive_nuclei=mask,all_nuclei=z>0,nuclear_centers=centers(objects),positive_centers=centers(objects,"positive"))
    if kind=="tissue_cell_dual":
        return dict(double_positive_nuclei=mask,a_positive_centers=centers(objects),double_positive_centers=centers(objects,"b_positive"))
    z=np.load(folder/"channels.npy",allow_pickle=False)
    if z.shape!=(2,*shape) or z.dtype!=np.int32 or np.any(z<0):raise ValueError("双通道标签无效")
    if kind=="tissue_dual":
        if np.any(z>1):raise ValueError("双标标签非二值")
        return dict(marker_a=z[0]>0,marker_b=z[1]>0,overlap=mask)
    if kind=="tandem_lc3":
        return dict(red_foreground=z[0]>0,green_foreground=z[1]>0,red_centers=centers(objects),
                    green_centers=label_centers(z[1]),dual_class_centers=centers(objects,"dual_positive"))
    raise ValueError("未知专项")

def score(run,source_by_folder,reference,destination):
    run=Path(run).resolve();reference=Path(reference).resolve();m,rows=verified_run(run);kind=m["algorithm"];defs=DEFINITIONS[kind]
    ref=json.loads(reference.read_text(encoding="utf-8-sig"))
    if ref.get("schema")!=1 or ref.get("kind")!=kind or ref.get("run_provenance_sha256")!=sha(run/"provenance.json") or ref.get("run_summary_sha256")!=m["summary_sha256"]:
        raise ValueError("参考集不属于当前自动结果")
    if ref.get("role") not in ("calibration","holdout") or ref.get("independent_of_predictions") is not True:
        raise ValueError("必须确认标注独立于自动预测")
    if ref["role"]=="holdout" and ref.get("held_out_from_tuning") is not True:raise ValueError("留出集不得参与调参")
    if any(not isinstance(ref.get(k),str) or not ref[k].strip() for k in ("reviewer","protocol")):
        raise ValueError("需标注者和预先确定的规则")
    if set(source_by_folder)!={r["folder"] for r in rows} or [(f["folder"],f["input_sha256"]) for f in ref["fields"]]!=[(r["folder"],r["input_sha256"]) for r in rows]:
        raise ValueError("视野顺序或原图映射不匹配")
    tol=ref.get("point_tolerance_px")
    if "points" in defs.values() and (type(tol) not in (int,float) or not math.isfinite(tol) or not 0<tol<=100):
        raise ValueError("需预设点匹配容差（px）")
    results=[]
    for row,field in zip(rows,ref["fields"]):
        folder=row["folder"];source=Path(source_by_folder[folder])
        if sha(source)!=row["input_sha256"]:raise ValueError("原图已变化")
        shape=rgb8(source).shape[:2]
        if set(field["files"])!=set(defs) or set(field["sha256"])!=set(defs):raise ValueError("参考文件清单不符")
        files={k:ref_path(reference.parent,v) for k,v in field["files"].items()}
        if any(sha(p)!=field["sha256"][k] for k,p in files.items()):raise ValueError("参考文件未封存或已修改")
        pred=predictions(kind,run/folder,shape);r=dict(folder=folder,input_sha256=row["input_sha256"])
        for key,typ in defs.items():
            if typ=="mask":metrics=pixel_scores(pred[key],binary_mask(files[key],shape))
            else:
                pts=pred[key]
                if len(pts)>3000 or not np.isfinite(pts).all() or np.any(pts<0) or np.any(pts[:,0]>=shape[1]) or np.any(pts[:,1]>=shape[0]):
                    raise ValueError("预测对象点超出范围")
                metrics=point_scores(pts,read_points(files[key],shape),tol)
            r.update({key+"_"+k:v for k,v in metrics.items()})
        results.append(r)
    root=Path(destination)/("specialist-validation-"+uuid.uuid4().hex);root.mkdir(parents=True,exist_ok=False)
    write_csv(root/"field-scores.csv",results)
    means={}
    for k in results[0]:
        if k in ("folder","input_sha256"):continue
        values=[r[k] for r in results if r[k] is not None]
        means[k]=dict(mean=float(np.mean(values)) if values else None,n_defined=len(values))
    report=dict(schema=1,kind=kind,role=ref["role"],reviewer=ref["reviewer"],protocol=ref["protocol"],
        n_fields=len(results),reference_sha256=sha(reference),run_summary_sha256=m["summary_sha256"],
        run_provenance_sha256=sha(run/"provenance.json"),field_scores_sha256=sha(root/"field-scores.csv"),
        created=stamp(),means=means,accuracy_certified=False,
        limitations="User-attested independent annotations. Foreground and point detection only; no full cell pairing, quantitative intensity, skeleton, flux or biological endpoint accuracy. Field means not independent biological replicates.")
    (root/"validation.json").write_bytes(canonical(report));(root/"reference-manifest.json").write_bytes(canonical(ref))
    return root,report

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="cmd",required=True)
    s=sub.add_parser("template");s.add_argument("run");s.add_argument("output");s.add_argument("--role",choices=["holdout","calibration"],default="holdout")
    s=sub.add_parser("seal");s.add_argument("reference");s.add_argument("output")
    s=sub.add_parser("score");s.add_argument("run");s.add_argument("sources_json");s.add_argument("reference");s.add_argument("output")
    a=p.parse_args()
    if a.cmd=="template":print(make_template(a.run,a.output,a.role))
    elif a.cmd=="seal":print(seal(a.reference,a.output))
    else:print(score(a.run,json.loads(Path(a.sources_json).read_text(encoding="utf-8-sig")),a.reference,a.output)[0])
if __name__=="__main__":main()
