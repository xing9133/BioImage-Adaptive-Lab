"""Read-only view of external trial outputs; verify source and output hashes."""
from pathlib import Path
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QSplitter,QPlainTextEdit)
from PySide6.QtCore import Qt
from algorithms.seed import rgb8
from engine import sha
from viewer import ImagePane
import json

class SpecialistPreview(QDialog):
    def __init__(self,root,rows,paths,parent=None):
        super().__init__(parent);self.root=Path(root);self.rows=rows;self.paths=[Path(p) for p in paths]
        self.setWindowTitle("专项分析 · 原图与识别结果");self.resize(1000,680)
        layout=QVBoxLayout(self)
        line=QHBoxLayout();layout.addLayout(line);self.combo=QComboBox();line.addWidget(self.combo,1)
        for i,r in enumerate(rows):
            self.combo.addItem(f"{i+1:03d} · {r['image']} · {r['status']}",i)
        b=QPushButton("适应窗口");b.clicked.connect(lambda:self.sync(1,.5,.5));line.addWidget(b)
        split=QSplitter(Qt.Horizontal);layout.addWidget(split,3)
        self.views=[ImagePane(),ImagePane()]
        for p in self.views:split.addWidget(p);p.cameraChanged.connect(self.sync)
        self.info=QPlainTextEdit();self.info.setReadOnly(True);layout.addWidget(self.info,1)
        self.combo.currentIndexChanged.connect(self.show_field)
        close=QPushButton("关闭");close.clicked.connect(self.accept);layout.addWidget(close)
        self.show_field()
    def sync(self,z,x,y):
        for p in self.views:p.set_camera(z,x,y)
    def show_field(self,*args):
        i=self.combo.currentData()
        for p in self.views:p.set_image(None,"尚无可用结果")
        if i is None:return
        r=self.rows[i]
        self.info.setPlainText(json.dumps({k:v for k,v in r.items() if k.startswith("metric_") or k in ("status","error")},ensure_ascii=False,indent=2))
        try:
            if r["status"]!="OK":return
            source=self.paths[i];overlay=self.root/f"{int(r['field']):03d}"/"overlay.png"
            if sha(source)!=r["input_sha256"] or sha(overlay)!=r["overlay_sha256"]:raise ValueError("原图或结果已变更")
            self.views[0].set_image(rgb8(source));self.views[1].set_image(rgb8(overlay));self.sync(1,.5,.5)
        except Exception as e:self.info.appendPlainText(str(e))
