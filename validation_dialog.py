"""Manual reference scoring from a local annotated dataset."""
import json,uuid
from pathlib import Path
from PySide6.QtCore import QThread,Signal
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QFileDialog,
                               QComboBox,QLineEdit,QPlainTextEdit,QCheckBox,QSpinBox,QMessageBox,
                               QTableWidget,QTableWidgetItem,QHeaderView)
from validation import reference_template,seal_reference,validate_reference

class ValidationWorker(QThread):
    done=Signal(object);failed=Signal(str)
    def __init__(self,registry,pid,report,draft,out,parent=None):
        super().__init__(parent);self.registry=registry;self.pid=pid;self.report=report;self.draft=draft;self.out=out
    def run(self):
        try:
            sealed=self.draft.with_name("sealed-"+uuid.uuid4().hex+".json")
            seal_reference(self.draft,sealed)
            self.done.emit(validate_reference(self.registry,self.pid,self.report,sealed,self.out))
        except Exception as e:self.failed.emit(str(e))

class ValidationDialog(QDialog):
    def __init__(self,registry,pid,report,parent=None):
        super().__init__(parent)
        self.registry=registry;self.pid=pid;self.report=Path(report);self.worker=None
        self.setWindowTitle("独立人工标注验证");self.resize(820,660)
        layout=QVBoxLayout(self);layout.setContentsMargins(18,18,18,18);layout.setSpacing(9)
        title=QLabel("人工参考集 · 新旧算法准确性评分");title.setObjectName("heading");layout.addWidget(title)
        m=json.loads(self.report.read_text(encoding="utf-8"))
        self.kind=m["kind"]
        hint=QLabel(f"共 {m['n_fields']} 个对照视野。按对照表中的 field 编号建立 001、002 等标注子目录。"+
                    ("每个目录放 nucleus.png、cytoplasm.png（同尺寸0/255二值图）。" if self.kind=="nc" else "每个目录放 mask.png 与 points.csv（x,y列，原图像素坐标）。")+
                    " 独立标注后再评分；不能用自动分割冒充人工真值。")
        hint.setWordWrap(True);layout.addWidget(hint)
        self.role=QComboBox();self.role.addItem("保留验证集","holdout");self.role.addItem("校准集","calibration");layout.addWidget(self.role)
        self.reviewer=QLineEdit();self.reviewer.setPlaceholderText("标注者（本地记录，可使用代号）");layout.addWidget(self.reviewer)
        self.protocol=QPlainTextEdit();self.protocol.setPlaceholderText("预先制定的标注规则、排除条件与盲法流程");self.protocol.setMaximumHeight(100);layout.addWidget(self.protocol)
        self.independent=QCheckBox("确认标注独立于待比较算法的预测结果；保留验证集未用于调参")
        layout.addWidget(self.independent)
        line=QHBoxLayout();layout.addLayout(line);line.addWidget(QLabel("点匹配容差（原图像素）"))
        self.tol=QSpinBox();self.tol.setRange(1,50);self.tol.setValue(15);self.tol.setEnabled(self.kind!="nc");line.addWidget(self.tol);line.addStretch()
        self.buttons=[]
        for label,fn in (("导出标注清单",self.export_template),("选择标注目录并评分",self.launch)):
            b=QPushButton(label);b.clicked.connect(fn);line.addWidget(b);self.buttons.append(b)
        self.table=QTableWidget();self.table.setColumnCount(3);self.table.setHorizontalHeaderLabels(["指标","视野平均","有效视野数"])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents);layout.addWidget(self.table,1)
        self.status=QLabel("尚未评分。不会自动冻结或推荐版本。");self.status.setWordWrap(True);layout.addWidget(self.status)
        b=QPushButton("关闭");b.clicked.connect(self.reject);layout.addWidget(b)
    def export_template(self):
        path,_=QFileDialog.getSaveFileName(self,"导出参考集标注清单","reference-draft.json","JSON (*.json)")
        if path:
            try:reference_template(self.registry,self.pid,self.report,path,self.role.currentData());self.status.setText("已导出清单："+path)
            except Exception as e:QMessageBox.warning(self,"导出失败",str(e))
    def launch(self):
        if self.worker and self.worker.isRunning():return
        if not self.reviewer.text().strip() or not self.protocol.toPlainText().strip() or not self.independent.isChecked():
            QMessageBox.warning(self,"需要审核信息","请填写标注者、预定规则，并确认标注独立性。");return
        folder=QFileDialog.getExistingDirectory(self,"选择含001、002等标注子目录的根目录")
        if not folder:return
        out=QFileDialog.getExistingDirectory(self,"选择独立验证报告输出目录")
        if not out:return
        try:
            draft=Path(folder)/("draft-"+uuid.uuid4().hex+".json")
            reference_template(self.registry,self.pid,self.report,draft,self.role.currentData())
            m=json.loads(draft.read_text(encoding="utf-8"))
            m.update(reviewer=self.reviewer.text().strip(),protocol=self.protocol.toPlainText().strip(),
                     independent_of_predictions=True,point_tolerance_px=self.tol.value() if self.kind!="nc" else None)
            draft.write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf-8")
            for b in self.buttons:b.setEnabled(False)
            self.status.setText("正在本地评分…")
            self.worker=ValidationWorker(self.registry,self.pid,self.report,draft,out,self)
            self.worker.done.connect(self.complete);self.worker.failed.connect(self.fail);self.worker.finished.connect(self.finished);self.worker.start()
        except Exception as e:QMessageBox.warning(self,"验证失败",str(e))
    def finished(self):
        for b in self.buttons:b.setEnabled(True)
    def fail(self,msg):
        self.status.setText("评分失败："+msg);QMessageBox.warning(self,"评分失败",msg)
    def complete(self,result):
        root,s=result;items=list(s["means"].items());self.table.setRowCount(len(items))
        for i,(k,v) in enumerate(items):
            for j,x in enumerate((k,"—" if v["mean"] is None else f"{v['mean']:.4f}",str(v["n_defined"]))):
                self.table.setItem(i,j,QTableWidgetItem(x))
        self.status.setText("报告已保存："+str(root/"validation.json")+"。此评分不代表自动准确性认证。")
    def reject(self):
        if self.worker and self.worker.isRunning():return
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():event.ignore()
        else:super().closeEvent(event)
