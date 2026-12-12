"""Maintenance stress on synthetic large RGB8 fields. No experimental accuracy claim."""
import argparse,json,time,gc,tempfile,threading
from pathlib import Path
import numpy as np
from PIL import Image
import psutil
from registry import canonical,environment
from specialist_local import run_local,verify_local
from specialist_corrections import SpecialistCorrection
from specialist_selection import export_selected
from engine import sha
from review_bundle import read_rows

def main():
    p=argparse.ArgumentParser();p.add_argument("report",type=Path);a=p.parse_args()
    proc=psutil.Process();samples=[];stop=threading.Event()
    def monitor():
        while not stop.is_set():
            samples.append(proc.memory_info().rss)
            stop.wait(.05)
    worker=threading.Thread(target=monitor,daemon=True);worker.start()
    try:
        with tempfile.TemporaryDirectory(prefix="bioimage-stress-") as t:
            root=Path(t)/"科研 大图";root.mkdir()
            paths=[];expected=[]
            h,w=1536,2048
            for i in range(24):
                im=np.zeros((h,w,3),np.uint8);im[:,:,1]=10
                width=128+i
                im[100:228,200:200+width,1]=100
                im[800:864,1000:1064,1]=130
                f=root/f"图像_{i:02d}.png";Image.fromarray(im).save(f)
                expected.append(128*width+64*64);paths.append(f)
            del im
            original_hashes=[sha(p) for p in paths];assert len(set(original_hashes))==24
            runs=[];baseline=None;params=dict(channel=1,threshold=50,background=10)
            for i in range(4):
                gc.collect();start_rss=proc.memory_info().rss;offset=len(samples);start=time.perf_counter()
                run,_=run_local("fluorescence_mfi",paths,root/"results",params)
                m,rows=verify_local(run)
                assert m["status"]=="COMPLETE" and len(rows)==24
                assert [int(r["positive_area_px2"]) for r in rows]==expected
                assert [r["input_sha256"] for r in rows]==original_hashes
                if baseline is None:baseline=rows
                else:assert baseline==rows,"Deterministic result mismatch"
                end=time.perf_counter();gc.collect()
                rss_end=proc.memory_info().rss;peak=max([start_rss,rss_end,*samples[offset:]])
                runs.append(dict(round=i+1,fields=24,seconds=end-start,rss_start_bytes=start_rss,rss_end_bytes=rss_end,peak_sampled_rss_bytes=peak,
                    output_bytes=sum(p.stat().st_size for p in run.rglob("*") if p.is_file()),summary_sha256=m["summary_sha256"]))
            # Large whole-field gestures exceed the undo byte limit; retain only newest
            # patches while preserving the complete applied action log.
            c=SpecialistCorrection(paths[0],run,rows[0]);old=c.mask.copy()
            full=[(0,0),(w-1,0),(w-1,h-1),(0,h-1)]
            for i in range(24):assert c.paint_path(full,1,i%2==0,polygon=True)
            assert len(c.actions)==24
            n=len(c.undo_stack);cache=sum(x[-1].nbytes for x in c.undo_stack)
            assert n<24 and n<=50 and cache<=64*1024*1024
            for _ in range(n):assert c.undo()
            assert not c.undo();assert len(c.actions)==24-n
            retained=24-n
            assert bool(c.mask.any())==(retained%2==1)
            assert not np.array_equal(c.mask,old)
            rev=c.save("Synthetic whole-field stress")
            assert len(json.loads((rev/"audit.json").read_bytes())["actions"])==retained
            sources={r["folder"]:p for r,p in zip(rows,paths)}
            sel={r["folder"]:None for r in rows};sel["001"]=rev.name
            out=export_selected(run,sources,sel,root/"selected.csv")
            first=read_rows(out)[0]
            assert first["result_source"]=="MANUAL_CORRECTION"
            assert int(first["automatic_positive_area_px2"])==expected[0]
            assert int(first["positive_area_px2"])==int(np.count_nonzero(c.mask))
            assert verify_local(run)[1]==baseline
            assert [sha(p) for p in paths]==original_hashes
            report=dict(schema=1,role="synthetic_maintenance_stress",size_px=[w,h],distinct_fields=24,field_executions=96,
                        all_rows_and_output_hashes_identical=True,environment=environment(),runs=runs,
                        correction=dict(actions=24,undo_retained=n,undo_cache_bytes=cache,older_applied_actions_preserved=retained,
                                        original_outputs_unchanged=True,selected_export_verified=True),
                        limitations="Synthetic sparse RGB8 images; one production fluorescence MFI runner only, same process. RSS sampled 50ms, not a leak proof, not accuracy validation, not whole desktop GUI/EXE benchmark.")
            a.report.write_bytes(canonical(report));print(json.dumps(report,indent=2))
    finally:stop.set();worker.join()
if __name__=="__main__":main()
