"""External candidate comparison on identical development fields, with explicit review."""
import json
from pathlib import Path
from PySide6.QtCore import QThread,Signal
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QPushButton,QPlainTextEdit,
    QMessageBox,QFileDialog,QInputDialog)
from external_comparison import candidates,compare_external
from external_protocol import parse_json
from external_freeze import get_frozen
from extension_review import get_external

class ComparisonWorker(QThread):
    done=Signal(object);failed=Signal(str);progress=Signal(int,int)
    def __init__(self,args,parent=None):super().__init__(parent);self.args=args
    def run(self):
        try:self.done.emit(compare_external(*self.args,progress=lambda i,n,r:self.progress.emit(i,n)))
        except Exception as e:self.failed.emit(str(e))

class ExternalComparisonDialog(QDialog):
    def __init__(self,registry,freeze_id,paths,parent=None):
        super().__init__(parent);self.registry=registry;self.fid=freeze_id;self.paths=list(paths);self.worker=None;self.result=None
        self.parent_record=get_frozen(registry,freeze_id)
        self.setWindowTitle("冻结算法 · 新旧候选对照");self.resize(880,700)
        layout=QVBoxLayout(self)
        hint=QLabel("同一批开发图分别运行旧冻结版和新候选，使用各自明确参数。只比较结果差异，不是独立准确性评分。审核源码、指标定义及主Mask语义后再开始；不自动晋升或改变原项目。")
        hint.setWordWrap(True);layout.addWidget(hint)
        layout.addWidget(QLabel(f"原冻结版：{self.parent_record['manifest']['name']} · {self.parent_record['manifest']['version']}；当前导入 {len(paths)} 张图"))
        self.combo=QComboBox();layout.addWidget(self.combo)
        for r in candidates(registry,freeze_id):self.combo.addItem(r["manifest"]["version"]+" · "+r["id"][:12],r["id"])
        self.source=QPlainTextEdit();self.source.setReadOnly(True);layout.addWidget(self.source,2)
        self.combo.currentIndexChanged.connect(self.show_source)
        self.params=QPlainTextEdit("{}");self.params.setMaximumHeight(90);layout.addWidget(QLabel("新候选参数JSON（按候选说明校准，不默认复制旧参数）"));layout.addWidget(self.params)
        self.note=QPlainTextEdit();self.note.setPlaceholderText("审核意见：已检查源码、参数、单位、分母及主Mask语义；记录实际识别问题");self.note.setMaximumHeight(90);layout.addWidget(self.note)
        self.output=QPlainTextEdit();self.output.setReadOnly(True);layout.addWidget(self.output,1)
        row=QHBoxLayout();layout.addLayout(row)
        self.start=QPushButton("运行同图新旧对照");self.start.clicked.connect(self.launch);row.addWidget(self.start)
        self.preview_old=QPushButton("查看旧版识别");self.preview_old.clicked.connect(lambda:self.preview(False));row.addWidget(self.preview_old)
        self.preview_new=QPushButton("查看候选识别");self.preview_new.clicked.connect(lambda:self.preview(True));row.addWidget(self.preview_new)
        for b in (self.preview_old,self.preview_new):b.setEnabled(False)
        b=QPushButton("关闭");b.clicked.connect(self.reject);row.addWidget(b)
        self.start.setEnabled(bool(self.combo.count() and paths));self.show_source()
    def show_source(self,*args):
        pid=self.combo.currentData()
        if not pid:self.source.setPlainText("暂无同算法ID、不同版本和相同指标单位的已导入无静态警告候选。");return
        try:
            report,src=get_external(self.registry,pid)
            import zipfile
            with zipfile.ZipFile(self.registry.root/"external-quarantine"/(pid+".zip")) as z:readme=z.read("README.md").decode("utf-8-sig")
            self.source.setPlainText(json.dumps(report["manifest"],ensure_ascii=False,indent=2)+"\n"+readme+"\n"+src)
        except Exception as e:self.source.setPlainText(str(e))
    def launch(self):
        try:
            params=parse_json(self.params.toPlainText());note=self.note.toPlainText().strip()
            if not note:raise ValueError("需填写人工审核意见")
            if QMessageBox.question(self,"确认隔离运行","将在本地Docker运行两次整批图像；不联网、不覆盖原项目。已知开发图不可再作为独立留出集。继续？")!=QMessageBox.Yes:return
            dest=QFileDialog.getExistingDirectory(self,"选择对照报告父目录")
            if not dest:return
            self.result=None
            for b in (self.start,self.preview_old,self.preview_new,self.combo,self.params,self.note):b.setEnabled(False)
            self.worker=ComparisonWorker((self.registry,self.fid,self.combo.currentData(),self.paths,dest,params,note),self)
            self.worker.done.connect(self.complete);self.worker.failed.connect(lambda msg:self.output.setPlainText("对照失败："+msg))
            self.worker.progress.connect(lambda i,n:self.output.setPlainText(f"处理 {i}/{n}"))
            self.worker.finished.connect(self.finished);self.worker.start()
        except Exception as e:QMessageBox.warning(self,"对照",str(e))
    def complete(self,result):
        self.result=result;root,rows,old,new=result
        self.output.setPlainText(str(root)+"\n"+json.dumps(rows,ensure_ascii=False,indent=2))
    def finished(self):
        for b in (self.start,self.combo,self.params,self.note):b.setEnabled(True)
        for b in (self.preview_old,self.preview_new):b.setEnabled(bool(self.result))
    def preview(self,new):
        if not self.result:return
        from specialist_preview import SpecialistPreview
        from review_bundle import read_rows
        run=self.result[3 if new else 2];m=json.loads((run/"trial.json").read_bytes())
        SpecialistPreview(run,read_rows(run/"summary.csv"),self.paths,self,layers=m["manifest"].get("layers",{})).exec()
    def reject(self):
        if self.worker and self.worker.isRunning():return
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():event.ignore()
        else:super().closeEvent(event)
