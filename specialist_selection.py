"""Specialist review/export with explicit per-field revision selection."""
import json,tempfile,zipfile,hashlib
from pathlib import Path
from engine import sha
from registry import canonical
from review_bundle import csv_bytes,clean_rows
from specialist_local import verify_local,export_local_review
from specialist_corrections import checked_revision,OUTPUTS

def export_selected(run,sources,selection,destination):
    run=Path(run);m,rows=verify_local(run)
    folders={r["folder"] for r in rows}
    if set(sources)!=folders or set(selection)!=folders:raise ValueError("须明确选择全部视野版本")
    for row in rows:
        folder=row["folder"];rev=selection[folder]
        row.update(algorithm=m["algorithm"],algorithm_version=m["version"],freeze_id=m.get("freeze_id"),
            um_per_px=(m.get("physical_scale") or {}).get("um_per_px"),source_sha256=m["source_sha256"],
            parameter_sha256=hashlib.sha256(canonical(m["parameters"])).hexdigest(),
            result_source="ERROR" if row["status"]!="OK" else ("LOCAL_FROZEN" if m.get("freeze_id") else "LOCAL_CANDIDATE"),
            manual_revision="",manual_audit_sha256="")
        if row["status"]!="OK":
            if rev:raise ValueError("失败视野不能选择修正版")
            continue
        if sha(sources[folder])!=row["input_sha256"]:raise ValueError("原图已变更")
        if rev:
            path,a,r=checked_revision(run,folder,rev,row,m)
            for k in a["metrics"]:
                row["automatic_"+k]=row.get(k);row[k]=r[k]
            # Explicitly label selected derivative; retain parent's hashes separately.
            for f,k in (("mask.png","mask_sha256"),("overlay.png","overlay_sha256"),("objects.csv","objects_sha256")):
                row["automatic_"+k]=row[k];row[k]=a["output_sha256"][f]
            if "instances.npy" in a["output_sha256"]:
                row["automatic_instances_sha256"]=row["instances_sha256"];row["instances_sha256"]=a["output_sha256"]["instances.npy"]
            if "channels.npy" in a["output_sha256"]:
                row["automatic_channels_sha256"]=row["channels_sha256"];row["channels_sha256"]=a["output_sha256"]["channels.npy"]
            row.update(result_source="MANUAL_CORRECTION",manual_revision=rev,manual_audit_sha256=sha(path/"audit.json"))
    with Path(destination).open("xb") as f:f.write(csv_bytes(rows))
    return Path(destination)

def export_review_selected(source,run,folder,destination,question="",revision=None):
    if not revision:return export_local_review(source,run,folder,destination,question)
    run=Path(run);m,rows=verify_local(run)
    matching=[r for r in rows if r["folder"]==folder and r["status"]=="OK"]
    if len(matching)!=1 or sha(source)!=matching[0]["input_sha256"]:raise ValueError("原图不匹配")
    path,a,_=checked_revision(run,folder,revision,matching[0],m)
    with tempfile.TemporaryDirectory() as t:
        auto=export_local_review(source,run,folder,Path(t)/"base.zip",question)
        with zipfile.ZipFile(auto) as z:files={k:z.read(k) for k in z.namelist() if k!="review-manifest.json"}
        for f in (*a["output_sha256"],"audit.json"):files["manual/"+f]=(path/f).read_bytes()
        files["REVIEW_REQUEST.txt"]+="\n包含人工修正：请独立复核，不按组间趋势评判。".encode()
        files["review-manifest.json"]=canonical(dict(schema=1,kind=m["algorithm"],includes_manual=True,
            source_sha256=matching[0]["input_sha256"],files_sha256={k:hashlib.sha256(v).hexdigest() for k,v in files.items()}))
        with Path(destination).open("xb") as f:
            with zipfile.ZipFile(f,"w",compression=zipfile.ZIP_DEFLATED) as z:
                for k,v in files.items():z.writestr(k,v)
    return Path(destination)
