"""Source-only review dialog; deliberately no run or approve button."""
import json
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QPlainTextEdit,
                               QFileDialog,QInputDialog,QMessageBox,QSplitter,QWidget)
from PySide6.QtCore import Qt
from extension_review import import_external,list_external,get_external,export_audit

class ExtensionDialog(QDialog):
    def __init__(self,registry,parent=None):
        super().__init__(parent);self.registry=registry
        self.setWindowTitle("外部算法 · 源码隔离审核");self.resize(1000,700)
        layout=QVBoxLayout(self);layout.setContentsMargins(18,18,18,18)
        title=QLabel("外部专项算法包");title.setObjectName("heading");layout.addWidget(title)
        hint=QLabel("可接收全新实验类型的Python源码。仅检查、隔离和导出审核意见，不执行。静态检查无警告不等于安全。")
        hint.setWordWrap(True);layout.addWidget(hint)
        line=QHBoxLayout();layout.addLayout(line)
        self.combo=QComboBox();line.addWidget(self.combo,1);self.combo.currentIndexChanged.connect(self.show_source)
        b=QPushButton("导入专项源码ZIP");b.clicked.connect(self.load);line.addWidget(b)
        b=QPushButton("导出审核报告");b.clicked.connect(self.audit);line.addWidget(b)
        split=QSplitter(Qt.Horizontal);layout.addWidget(split,1)
        for caption,key in (("源码（只读）","source"),("清单及静态审核提示","report")):
            w=QWidget();l=QVBoxLayout(w);l.addWidget(QLabel(caption));edit=QPlainTextEdit();edit.setReadOnly(True);l.addWidget(edit,1);split.addWidget(w);setattr(self,key,edit)
        b=QPushButton("关闭");b.clicked.connect(self.accept);layout.addWidget(b)
        self.refresh()
    def refresh(self):
        self.combo.blockSignals(True);self.combo.clear()
        for r in list_external(self.registry):
            m=r["manifest"];self.combo.addItem(m["name"]+" · "+m["version"]+" · "+r["id"][:10],r["id"])
        self.combo.blockSignals(False);self.show_source()
    def show_source(self,*args):
        pid=self.combo.currentData()
        if not pid:self.source.clear();self.report.setPlainText("暂无隔离包");return
        try:
            report,source=get_external(self.registry,pid)
            self.source.setPlainText(source);self.report.setPlainText(json.dumps(report,ensure_ascii=False,indent=2))
        except Exception as e:self.report.setPlainText(str(e))
    def load(self):
        p,_=QFileDialog.getOpenFileName(self,"导入外部专项算法包","","ZIP (*.zip)")
        if p:
            try:
                report=import_external(self.registry,p);self.refresh();self.combo.setCurrentIndex(self.combo.findData(report["id"]))
            except Exception as e:QMessageBox.warning(self,"导入失败",str(e))
    def audit(self):
        pid=self.combo.currentData()
        if not pid:return
        note,ok=QInputDialog.getMultiLineText(self,"源码审核意见","记录风险、算法局限和待验证事项。审核不授予执行权限。")
        if not ok:return
        path,_=QFileDialog.getSaveFileName(self,"保存审核报告","external-audit.json","JSON (*.json)")
        if path:
            try:export_audit(self.registry,pid,path,note)
            except Exception as e:QMessageBox.warning(self,"审核报告",str(e))
