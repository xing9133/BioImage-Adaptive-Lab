"""Desktop workflow for independently drawn or imported specialist reference annotations."""
import json,uuid
from pathlib import Path
from PySide6.QtCore import QThread,Signal
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QFileDialog,QComboBox,
    QLineEdit,QPlainTextEdit,QCheckBox,QDoubleSpinBox,QMessageBox,QTableWidget,QTableWidgetItem,QHeaderView)
from specialist_validation import make_template,seal,score,verified_run,DEFINITIONS
from registry import canonical
from engine import sha

class ReferenceWorker(QThread):
    done=Signal(object);failed=Signal(str)
    def __init__(self,run,sources,reference,out,parent=None):
        super().__init__(parent);self.run_path=run;self.sources=sources;self.reference=reference;self.out=out
    def run(self):
        try:self.done.emit(score(self.run_path,self.sources,self.reference,self.out))
        except Exception as e:self.failed.emit(str(e))

class SpecialistValidationDialog(QDialog):
    def __init__(self,run,sources,parent=None):
        super().__init__(parent);self.run_path=Path(run);self.sources={k:Path(v) for k,v in sources.items()}
        self.meta,self.rows=verified_run(run);self.kind=self.meta["algorithm"];self.worker=None;self.report_path=None
        if set(self.sources)!={r["folder"] for r in self.rows}:raise ValueError("原图列表不完整")
        for r in self.rows:
            if sha(self.sources[r["folder"]])!=r["input_sha256"]:raise ValueError("原图已经变化")
        self.setWindowTitle("独立参考验证");self.resize(880,720)
        layout=QVBoxLayout(self);layout.setContentsMargins(18,18,18,18);layout.setSpacing(8)
        hint=QLabel(f"{self.kind} · {len(self.rows)} 个视野。独立标注者仅查看原图；不要使用自动或人工修正预测作为参考。先准备同尺寸二值PNG（0/255）和原图坐标CSV（x,y）。")
        hint.setWordWrap(True);layout.addWidget(hint)
        self.role=QComboBox();self.role.addItem("保留验证集","holdout");self.role.addItem("校准集","calibration");layout.addWidget(self.role)
        self.reviewer=QLineEdit();self.reviewer.setPlaceholderText("标注者 / 公开参考数据来源");layout.addWidget(self.reviewer)
        self.protocol=QPlainTextEdit();self.protocol.setPlaceholderText("预先制定的标注协议、对象定义、排除条件、来源及许可证");self.protocol.setMaximumHeight(100);layout.addWidget(self.protocol)
        self.independent=QCheckBox("确认标注独立于待测算法及其人工修正版");layout.addWidget(self.independent)
        self.holdout=QCheckBox("确认保留验证集未参与调参");layout.addWidget(self.holdout)
        self.role.currentIndexChanged.connect(self.role_changed)
        line=QHBoxLayout();layout.addLayout(line);line.addWidget(QLabel("预设点匹配容差(px)"))
        self.tol=QDoubleSpinBox();self.tol.setRange(0,100);self.tol.setDecimals(2);self.tol.setValue(0);self.tol.setSpecialValueText("未设置")
        self.tol.setEnabled("points" in DEFINITIONS[self.kind].values());line.addWidget(self.tol);line.addStretch()
        self.buttons=[]
        for title,fn in (("准备标注目录",self.prepare),("封存标注并评分",self.launch),("读取已封存参考",self.open_sealed)):
            b=QPushButton(title);b.clicked.connect(fn);line.addWidget(b);self.buttons.append(b)
        self.table=QTableWidget();self.table.setColumnCount(3);self.table.setHorizontalHeaderLabels(["指标","视野平均","有效视野数"])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents);layout.addWidget(self.table,1)
        self.status=QLabel("尚未评分。参考标注及报告保留本地，不会自动冻结算法。");self.status.setWordWrap(True);layout.addWidget(self.status)
        b=QPushButton("关闭");b.clicked.connect(self.reject);layout.addWidget(b)
    def role_changed(self,*args):
        self.holdout.setChecked(False);self.holdout.setEnabled(self.role.currentData()=="holdout")
    def metadata(self):
        role=self.role.currentData()
        if not self.reviewer.text().strip() or not self.protocol.toPlainText().strip() or not self.independent.isChecked() or (role=="holdout" and not self.holdout.isChecked()):
            raise ValueError("请填写标注者及协议，确认独立性与留出条件")
        if self.tol.isEnabled() and self.tol.value()<=0:raise ValueError("请预先设定点匹配容差")
        return dict(reviewer=self.reviewer.text().strip(),protocol=self.protocol.toPlainText().strip(),
            independent_of_predictions=True,held_out_from_tuning=role=="holdout",
            point_tolerance_px=self.tol.value() if self.tol.isEnabled() else None)
    def prepare_at(self,folder):
        root=Path(folder)/("reference-"+uuid.uuid4().hex);root.mkdir(parents=True,exist_ok=False)
        draft=make_template(self.run_path,root/"draft.json",self.role.currentData())
        data=json.loads(draft.read_text(encoding="utf-8"))
        for field in data["fields"]:(root/field["folder"]).mkdir()
        # Export mapping separately; no predictions or overlay files. Do not copy unpublished image bytes.
        mapping={r["folder"]:str(self.sources[r["folder"]].resolve()) for r in self.rows}
        (root/"sources-local.json").write_bytes(canonical(mapping))
        (root/"annotation-instructions.txt").write_text("独立标注：仅打开sources-local.json对应原图，不查看算法预测。\n按draft.json的fields.files保存标注；二值PNG 0/255；点CSV为x,y列。无对象保留CSV表头。不要将自动预测复制为真值。\n本目录包含本地路径，不宜公开分享。",encoding="utf-8")
        return root
    def prepare(self):
        dest=QFileDialog.getExistingDirectory(self,"选择新参考集的父目录")
        if not dest:return
        try:self.status.setText("已建立参考标注目录："+str(self.prepare_at(dest)))
        except Exception as e:QMessageBox.warning(self,"准备失败",str(e))
    def seal_at(self,folder):
        folder=Path(folder);metadata=self.metadata()
        # Rebuild manifest against the current verified run; leave user annotations untouched.
        draft=make_template(self.run_path,folder/("draft-"+uuid.uuid4().hex+".json"),self.role.currentData())
        m=json.loads(draft.read_text(encoding="utf-8"));m.update(metadata);draft.write_bytes(canonical(m))
        return seal(draft,folder/("sealed-"+uuid.uuid4().hex+".json"))
    def launch(self):
        try:self.metadata()
        except ValueError as e:QMessageBox.warning(self,"需要审核信息",str(e));return
        folder=QFileDialog.getExistingDirectory(self,"选择独立标注根目录（含001等子目录）")
        if not folder:return
        out=QFileDialog.getExistingDirectory(self,"选择报告输出目录")
        if not out:return
        try:self.start_score(self.seal_at(folder),out)
        except Exception as e:QMessageBox.warning(self,"封存失败",str(e))
    def open_sealed(self):
        path,_=QFileDialog.getOpenFileName(self,"选择已封存参考清单","","JSON (*.json)")
        if not path:return
        out=QFileDialog.getExistingDirectory(self,"选择报告输出目录")
        if out:self.start_score(Path(path),out)
    def start_score(self,ref,out):
        if self.worker and self.worker.isRunning():return
        self.report_path=None;self.table.setRowCount(0)
        for b in self.buttons:b.setEnabled(False)
        self.status.setText("正在本地评分…")
        self.worker=ReferenceWorker(self.run_path,self.sources,ref,out,self)
        self.worker.done.connect(self.complete);self.worker.failed.connect(self.fail);self.worker.finished.connect(self.finished);self.worker.start()
    def complete(self,result):
        root,report=result;self.report_path=root/"validation.json"
        items=list(report["means"].items());self.table.setRowCount(len(items))
        for i,(key,v) in enumerate(items):
            for j,x in enumerate((key,"—" if v["mean"] is None else f"{v['mean']:.5g}",str(v["n_defined"]))):
                self.table.setItem(i,j,QTableWidgetItem(x))
        self.status.setText("评分报告："+str(self.report_path)+"；不代表生物学准确性认证。")
    def fail(self,msg):
        self.status.setText("评分失败："+msg);QMessageBox.warning(self,"评分失败",msg)
    def finished(self):
        for b in self.buttons:b.setEnabled(True)
    def reject(self):
        if self.worker and self.worker.isRunning():return
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():event.ignore()
        else:super().closeEvent(event)
