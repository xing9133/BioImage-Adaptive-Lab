"""Capture actual Qt desktop rendering for review on an isolated CI runner."""
import os,sys,json,tempfile
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from app import Window,STYLE
from registry import Registry

def main():
    root=Path(sys.argv[1]);root.mkdir(parents=True,exist_ok=True)
    app=QApplication([]);app.setStyleSheet(STYLE)
    results=[]
    with tempfile.TemporaryDirectory() as t:
        with patch("app.Registry",return_value=Registry(Path(t)/"db")):w=Window()
        for width,height in ((850,620),(1280,800)):
            for advanced in (False,True):
                w.advanced_toggle.setChecked(advanced);w.resize(width,height);w.show();app.processEvents()
                p=w.grab();name=f"{width}x{height}-{'advanced' if advanced else 'normal'}.png"
                if not p.save(str(root/name)):raise RuntimeError("capture failed")
                results.append(dict(file=name,requested=[width,height],actual=[w.width(),w.height()],pixels=[p.width(),p.height()],device_pixel_ratio=p.devicePixelRatio()))
        w.close()
    (root/"geometry.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print(json.dumps(results))
if __name__=="__main__":main()
