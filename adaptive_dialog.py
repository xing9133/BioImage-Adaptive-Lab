"""Simple parameter proposal and paired review workspace."""
import json
from pathlib import Path
from PySide6.QtCore import QThread,Signal,Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QFileDialog,
                               QMessageBox,QTableWidget,QTableWidgetItem,QHeaderView,QSplitter,QProgressBar)
from algorithms.seed import rgb8
from proposals import template,read_proposal,register_proposal,proposal_record,SCHEMAS
from comparison import compare
from viewer import ImagePane
from validation_dialog import ValidationDialog

class TrialWorker(QThread):
    progress=Signal(int,int);done=Signal(object);failed=Signal(str)
    def __init__(self,registry,pid,paths,dest,parent=None):
        super().__init__(parent);self.registry=registry;self.pid=pid;self.paths=paths;self.dest=dest
    def run(self):
        try:self.done.emit(compare(self.registry,self.pid,self.paths,self.dest,lambda i,n,r:self.progress.emit(i,n)))
        except Exception as e:self.failed.emit(str(e))

class AdaptiveDialog(QDialog):
    def __init__(self,registry,parent=None):
        super().__init__(parent);self.registry=registry;self.pid=None;self.worker=None;self.result=None;self.paths=[]
        self.setWindowTitle("AI算法改进 · 本地对照试验");self.resize(1120,750)
        layout=QVBoxLayout(self);layout.setContentsMargins(18,18,18,18);layout.setSpacing(10)
        title=QLabel("AI算法改进");title.setObjectName("heading");layout.addWidget(title)
        hint=QLabel("导出提案模板 → 让ChatGPT返回JSON → 导入并比较。仅执行受控数值参数，不运行外部Python。分割一致性不是准确率。")
        hint.setWordWrap(True);layout.addWidget(hint)
        tools=QHBoxLayout();layout.addLayout(tools)
        self.kind=QComboBox()
        for name,k in (("核质比","nc"),("Transwell迁移","migration"),("Transwell侵袭","invasion")):self.kind.addItem(name,k)
        tools.addWidget(self.kind)
        self.buttons=[]
        for name,fn in (("导出JSON模板",self.export_template),("导入改进JSON",self.import_proposal),("选择校准图片",self.choose),("新旧算法对比",self.launch)):
            b=QPushButton(name);b.clicked.connect(fn);tools.addWidget(b);self.buttons.append(b)
        self.buttons[-1].setObjectName("primary");self.buttons[-1].setEnabled(False);tools.addStretch()
        self.status=QLabel("尚未导入参数提案");self.status.setWordWrap(True);layout.addWidget(self.status)
        split=QSplitter(Qt.Horizontal);layout.addWidget(split,3);self.views=[]
        for name in ("原算法识别图","候选算法识别图"):
            from PySide6.QtWidgets import QWidget
            w=QWidget();l=QVBoxLayout(w);l.addWidget(QLabel(name))
            p=ImagePane();p.cameraChanged.connect(self.sync);l.addWidget(p,1);split.addWidget(w);self.views.append(p)
        self.table=QTableWidget();self.table.setEditTriggers(QTableWidget.NoEditTriggers);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.cellClicked.connect(self.select);layout.addWidget(self.table,2)
        self.bar=QProgressBar();layout.addWidget(self.bar)
        self.report=QLabel("对比报告将在本地保存；候选版本不会自动启用。");self.report.setWordWrap(True);layout.addWidget(self.report)
        bottom=QHBoxLayout();layout.addLayout(bottom)
        self.validation=QPushButton("人工标注验证");self.validation.setEnabled(False);self.validation.clicked.connect(self.open_validation);bottom.addWidget(self.validation)
        bottom.addStretch()
        close=QPushButton("关闭");close.clicked.connect(self.reject);bottom.addWidget(close)
    def open_validation(self):
        if not self.result or (self.worker and self.worker.isRunning()):return
        try:ValidationDialog(self.registry,self.pid,self.result[0]/"comparison.json",self).exec()
        except Exception as e:QMessageBox.warning(self,"验证",str(e))
    def sync(self,z,x,y):
        for p in self.views:p.set_camera(z,x,y)
    def clear_comparison(self):
        self.result=None;self.validation.setEnabled(False);self.table.setRowCount(0);self.table.setColumnCount(0)
        for p in self.views:p.set_image(None,"尚未比较")
        self.report.setText("对比报告将在本地保存；候选版本不会自动启用。")
    def export_template(self):
        p,_=QFileDialog.getSaveFileName(self,"保存JSON模板","algorithm-proposal.json","JSON (*.json)")
        if not p:return
        try:
            d=template(self.registry,self.kind.currentData())
            with Path(p).open("x",encoding="utf-8") as f:json.dump(d,f,ensure_ascii=False,indent=2)
            self.status.setText("模板已保存，请让ChatGPT填写changes和reason；基线ID不可修改。")
        except Exception as e:QMessageBox.warning(self,"提案模板",str(e))
    def import_proposal(self):
        p,_=QFileDialog.getOpenFileName(self,"导入AI参数提案","","JSON (*.json)")
        if not p:return
        try:
            d=read_proposal(p)
            pid=register_proposal(self.registry,d)
            self.pid=pid;self.clear_comparison()
            self.kind.setCurrentIndex(self.kind.findData(d["kind"]))
            self.status.setText("候选 "+pid[:12]+" · "+json.dumps(d["changes"],ensure_ascii=False)+" · "+d["reason"])
            self.buttons[-1].setEnabled(bool(self.paths))
        except Exception as e:QMessageBox.warning(self,"提案导入失败",str(e))
    def choose(self):
        paths,_=QFileDialog.getOpenFileNames(self,"选择代表性盲法校准视野","","Images (*.png *.jpg *.jpeg *.tif *.tiff *.webp *.bmp)")
        if paths:self.paths=[Path(p) for p in paths];self.clear_comparison();self.buttons[-1].setEnabled(bool(self.pid));self.report.setText(f"已选择 {len(paths)} 张校准图片")
    def launch(self):
        if not self.pid or not self.paths or (self.worker and self.worker.isRunning()):return
        dest=QFileDialog.getExistingDirectory(self,"选择独立对比报告目录")
        if not dest:return
        self.clear_comparison()
        for b in self.buttons:b.setEnabled(False)
        self.kind.setEnabled(False);self.bar.setValue(0)
        self.worker=TrialWorker(self.registry,self.pid,self.paths,dest,self)
        self.worker.progress.connect(lambda i,n:self.bar.setValue(int(i/n*100)))
        self.worker.done.connect(self.complete);self.worker.failed.connect(lambda s:QMessageBox.warning(self,"比较失败",s))
        self.worker.finished.connect(self.finished);self.worker.start()
    def finished(self):
        for b in self.buttons:b.setEnabled(True)
        self.kind.setEnabled(True);self.buttons[-1].setEnabled(bool(self.pid and self.paths))
        self.validation.setEnabled(bool(self.result and all(r["baseline_status"]==r["candidate_status"]=="OK" for r in self.result[1])))
    def complete(self,result):
        self.result=result;root,rows,_,_=result
        keys=list(dict.fromkeys(k for row in rows for k in row if k not in ("input_sha256","baseline_folder","candidate_folder")))
        self.table.setColumnCount(len(keys));self.table.setHorizontalHeaderLabels(keys);self.table.setRowCount(len(rows))
        for i,row in enumerate(rows):
            for j,k in enumerate(keys):
                v=row.get(k);self.table.setItem(i,j,QTableWidgetItem(f"{v:.4f}" if isinstance(v,float) else str(v) if v is not None else "—"))
        self.report.setText("对比报告："+str(root/"comparison.json")+"；请依据盲法人工标注判断，不按组间趋势选择。")
        if rows:self.select(0,0)
    def select(self,i,j):
        if not self.result:return
        _,rows,a,b=self.result
        if not 0<=i<len(rows):return
        row=rows[i]
        for p,root,key in zip(self.views,(a,b),("baseline","candidate")):
            try:
                if row[key+"_status"]!="OK":raise ValueError("试运行失败")
                p.set_image(rgb8(root/row[key+"_folder"]/"overlay.png"))
            except Exception as e:p.set_image(None,str(e))
        self.sync(1,.5,.5)
    def reject(self):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self,"试运行中","本地试运行结束后方可关闭窗口。");return
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():event.ignore()
        else:super().closeEvent(event)
