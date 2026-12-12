"""Linux real-image production batch repeatability and resource observation.
Run after the development benchmark; 3 runs of the same 12 distinct public RGB8 tiles.
No claim of independent samples, GUI speed, large image stress or accuracy.
"""
import argparse,json,resource,time
from pathlib import Path
from specialist_local import run_local,verify_local
from registry import canonical,environment
from engine import sha
from public_ihc_pilot import PARAMS

def current_rss():
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):return int(line.split()[1])
    return None

def main():
    p=argparse.ArgumentParser();p.add_argument("development",type=Path);a=p.parse_args()
    root=a.development.resolve()
    report=json.loads((root/"development.json").read_bytes())
    if report["role"]!="development_only" or report["n_development"]!=12:raise ValueError("Need fixed development run")
    paths=[root/f"{i:03d}"/"source.png" for i in range(1,13)]
    hashes=[sha(p) for p in paths]
    if hashes!=[t["source_sha256"] for t in report["tiles"]] or len(set(hashes))!=12:raise ValueError("Input identity mismatch")
    runs=[];baseline=None
    for i in range(3):
        samples=[]
        def progress(j,n,row):
            samples.append(dict(field=j,rss_kib=current_rss(),peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
        start=time.perf_counter()
        run,_=run_local("ihc_nuclear",paths,root/"batch-runs",PARAMS,progress)
        seconds=time.perf_counter()-start
        start=time.perf_counter();meta,rows=verify_local(run);verified_seconds=time.perf_counter()-start
        if meta["status"]!="COMPLETE" or len(rows)!=12 or any(r["status"]!="OK" for r in rows):raise ValueError("Incomplete batch")
        if [r["input_sha256"] for r in rows]!=hashes or [sha(p) for p in paths]!=hashes:raise ValueError("Input changed")
        # Compare all per-field result columns including actual output file hashes.
        if baseline is None:baseline=rows
        elif rows!=baseline:raise ValueError("Repeated field outputs differ")
        runs.append(dict(round=i+1,fields=len(rows),seconds=seconds,verification_seconds=verified_seconds,
                         fields_per_second=len(rows)/seconds,per_field_memory=samples,
                         output_bytes=sum(p.stat().st_size for p in run.rglob("*") if p.is_file()),
                         process_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                         execution_identity=meta["execution_identity"],summary_sha256=meta["summary_sha256"]))
    result=dict(schema=1,role="repeatability_and_resource_observation",dataset_revision=report["dataset_revision"],
                n_distinct_fields=12,total_field_executions=36,all_field_rows_identical=True,
                input_sha256=hashes,environment=environment(),runs=runs,
                limitations="Linux same process, 3 sequential batches of same 512x512 public tiles. Peak RSS cumulative and includes imports, not a leak proof or Windows benchmark. No accuracy certification.")
    (root/"batch-performance.json").write_bytes(canonical(result));print(json.dumps(result,indent=2))
if __name__=="__main__":main()
