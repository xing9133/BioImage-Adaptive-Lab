"""Read-only view of external trial outputs; verify source and output hashes."""
from pathlib import Path
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QSplitter,QPlainTextEdit)
from PySide6.QtCore import Qt
from algorithms.seed import rgb8
from engine import sha
from viewer import ImagePane
import json
import numpy as np
from external_layer_view import load_layer,render_layer

class SpecialistPreview(QDialog):
    def __init__(self,root,rows,paths,parent=None,layers=None):
        super().__init__(parent);self.root=Path(root);self.rows=rows;self.paths=[Path(p) for p in paths];self.layers=layers or {}
        self.setWindowTitle("专项分析 · 原图与识别结果");self.resize(1000,680)
        layout=QVBoxLayout(self)
        line=QHBoxLayout();layout.addLayout(line);self.combo=QComboBox();line.addWidget(self.combo,1)
        for i,r in enumerate(rows):
            self.combo.addItem(f"{i+1:03d} · {r['image']} · {r['status']}",i)
        self.layer_combo=QComboBox();self.layer_combo.addItem("主识别轮廓",None)
        for name,spec in self.layers.items():self.layer_combo.addItem(name+" · "+spec["type"],name)
        line.addWidget(self.layer_combo);self.layer_combo.setVisible(bool(self.layers))
        self.layer_mode=QComboBox()
        for label,key in (("原图边界","outline"),("独立标签","labels"),("纯前景","foreground")):self.layer_mode.addItem(label,key)
        line.addWidget(self.layer_mode);self.layer_mode.setVisible(bool(self.layers))
        b=QPushButton("适应窗口");b.clicked.connect(lambda:self.sync(1,.5,.5));line.addWidget(b)
        split=QSplitter(Qt.Horizontal);layout.addWidget(split,3)
        self.views=[ImagePane(),ImagePane()]
        for p in self.views:split.addWidget(p);p.cameraChanged.connect(self.sync)
        self.info=QPlainTextEdit();self.info.setReadOnly(True);layout.addWidget(self.info,1)
        self.combo.currentIndexChanged.connect(self.show_field);self.layer_combo.currentIndexChanged.connect(self.show_field);self.layer_mode.currentIndexChanged.connect(self.show_field)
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
            image=rgb8(source);self.views[0].set_image(image)
            name=self.layer_combo.currentData()
            self.layer_mode.setEnabled(name is not None)
            if name is None:out=rgb8(overlay)
            else:
                spec=self.layers[name];labels=load_layer(overlay.parent,name,spec,r,image.shape[:2])
                out=render_layer(image,labels,spec['type'],self.layer_mode.currentData())
                self.info.appendPlainText('\n标签层：'+name+' · '+spec['description']+'\n前景像素：'+str(int((labels>0).sum())))
                if spec['type']=='instances':self.info.appendPlainText('独立ID数：'+str(len(np.unique(labels[labels>0]))))
            self.views[1].set_image(out)
        except Exception as e:self.info.appendPlainText(str(e))
