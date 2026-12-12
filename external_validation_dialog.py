"""V2 independent reference workflow. Annotation remains in independent tools."""
import json,uuid
from pathlib import Path
from PySide6.QtCore import QThread,Signal
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QLabel,QPushButton,QFileDialog,QComboBox,QPlainTextEdit,QMessageBox)
from registry import canonical
from external_validation import template,score
from validation import seal_reference

class ExternalValidationWorker(QThread):
    done=Signal(object);failed=Signal(str)
    def __init__(self,args,parent=None):super().__init__(parent);self.args=args
    def run(self):
        try:self.done.emit(score(*self.args))
        except Exception as e:self.failed.emit(str(e))

class ExternalValidationDialog(QDialog):
    def __init__(self,registry,project,run,sources,parent=None):
        super().__init__(parent);self.args=(registry,project,run,sources);self.worker=None
        self.setWindowTitle("自定义算法 · 独立标签验证");self.resize(800,580)
        layout=QVBoxLayout(self)
        hint=QLabel("准备独立标注目录；只查看原图，不查看预测。每层提供0/255 PNG，实例层另提供x,y坐标CSV。编辑draft.json填写reviewer、protocol、独立性声明及预设点容差。留出集不得包含冻结校准图。")
        hint.setWordWrap(True);layout.addWidget(hint)
        self.role=QComboBox();self.role.addItem("留出验证","holdout");self.role.addItem("校准评估","calibration");layout.addWidget(self.role)
        self.buttons=[]
        for text,fn in (("准备标注目录",self.prepare),("封存独立参考JSON",self.seal),("选择封存参考并评分",self.launch)):
            b=QPushButton(text);b.clicked.connect(fn);layout.addWidget(b);self.buttons.append(b)
        self.info=QPlainTextEdit();self.info.setReadOnly(True);layout.addWidget(self.info,1)
        close=QPushButton("关闭");close.clicked.connect(self.reject);layout.addWidget(close)
    def prepare(self):
        p=QFileDialog.getExistingDirectory(self,"选择标注父目录")
        if not p:return
        try:
            root=Path(p)/("external-reference-"+uuid.uuid4().hex);root.mkdir()
            data=template(*self.args,root/"draft.json",self.role.currentData())
            for f in data["fields"]:(root/f["folder"]).mkdir()
            (root/"sources-local.json").write_bytes(canonical({k:str(Path(v).resolve()) for k,v in self.args[3].items()}))
            self.info.setPlainText(str(root)+"\n请使用独立工具标注原图，完成清单及声明后封存。原图路径仅保留本地。")
        except Exception as e:QMessageBox.warning(self,"准备失败",str(e))
    def seal(self):
        p,_=QFileDialog.getOpenFileName(self,"选择填写后的draft.json","","JSON (*.json)")
        if not p:return
        try:
            dest=Path(p).parent/("sealed-"+uuid.uuid4().hex+".json")
            seal_reference(p,dest);self.info.setPlainText("参考已封存："+str(dest))
        except Exception as e:QMessageBox.warning(self,"封存失败",str(e))
    def launch(self):
        p,_=QFileDialog.getOpenFileName(self,"选择已封存参考JSON","","JSON (*.json)")
        if not p:return
        dest=QFileDialog.getExistingDirectory(self,"选择报告输出目录")
        if not dest:return
        for b in self.buttons:b.setEnabled(False)
        self.worker=ExternalValidationWorker((*self.args,p,dest),self)
        self.worker.done.connect(lambda r:self.info.setPlainText(str(r[0])+"\n"+json.dumps(r[1],ensure_ascii=False,indent=2)))
        self.worker.failed.connect(lambda s:self.info.setPlainText("验证失败："+s))
        self.worker.finished.connect(self.finished);self.worker.start()
    def finished(self):
        for b in self.buttons:b.setEnabled(True)
    def reject(self):
        if self.worker and self.worker.isRunning():return
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():event.ignore()
        else:super().closeEvent(event)
