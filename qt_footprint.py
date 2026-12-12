"""Observe installed file size for pinned Qt distributions; no production changes."""
import argparse,json,platform,sys
from pathlib import Path
from importlib.metadata import distribution,PackageNotFoundError

NAMES=("PySide6","PySide6-Essentials","PySide6-Addons","shiboken6")
def report():
    packages={};all_files={}
    for name in NAMES:
        try:d=distribution(name)
        except PackageNotFoundError:continue
        files={}
        for item in d.files or []:
            p=Path(d.locate_file(item)).resolve()
            if p.is_file():files[str(p)]=p.stat().st_size
        packages[name]=dict(version=d.version,bytes=sum(files.values()),file_count=len(files))
        all_files.update(files)
    if not {"PySide6-Essentials","shiboken6"}<=set(packages):raise RuntimeError("Qt dependencies incomplete")
    return dict(platform=platform.platform(),python=sys.version,packages=packages,unique_recorded_file_bytes=sum(all_files.values()),
                limitations="Installed RECORD-listed file sizes, not installer or EXE size; excludes unrecorded caches.")
def main():
    p=argparse.ArgumentParser();p.add_argument("output",type=Path);a=p.parse_args()
    result=report();a.output.write_text(json.dumps(result,indent=2),encoding="utf-8");print(json.dumps(result,indent=2))
if __name__=="__main__":main()
