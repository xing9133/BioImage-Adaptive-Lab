"""Manual edits using only the trusted declarative measurement core."""
import json
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QSpinBox,QSplitter,
    QPlainTextEdit,QInputDialog,QMessageBox)
from viewer import ImagePane
from external_layer_view import render_layer
from external_correction import ExternalCorrection,measure_objects

class ExternalCorrectionDialog(QDialog):
    def __init__(self,registry,project,run,sources,folder,rules,parent=None):
        super().__init__(parent);self.session=ExternalCorrection(registry,project,run,sources,folder,rules)
        self.saved_path=None;self.ident=None;self.resize(1050,700);self.setWindowTitle("自定义算法 · 安全重算")
        l=QVBoxLayout(self);hint=QLabel("只修改选定标签层；修正前已复现全部自动汇总。仅支持声明式面积、计数、重叠与强度规则；保存独立汇总，不覆盖自动结果。")
        hint.setWordWrap(True);l.addWidget(hint)
        top=QHBoxLayout();l.addLayout(top)
        self.layer=QComboBox()
        for name,spec in self.session.specs.items():self.layer.addItem(name+" · "+spec["type"],name)
        top.addWidget(self.layer)
        self.mode=QComboBox()
        for text,key in (("浏览","pan"),("选择实例","select"),("补画","paint"),("擦除","erase"),("新增实例","new")):self.mode.addItem(text,key)
        top.addWidget(self.mode);top.addWidget(QLabel("半径(px)"));self.radius=QSpinBox();self.radius.setRange(1,100);self.radius.setValue(3);top.addWidget(self.radius)
        self.undo_button=QPushButton("撤销");self.undo_button.clicked.connect(self.undo);top.addWidget(self.undo_button)
        split=QSplitter(Qt.Horizontal);l.addWidget(split,3)
        self.original=ImagePane();self.edited=ImagePane();self.original.set_image(self.session.image)
        for p in (self.original,self.edited):split.addWidget(p);p.cameraChanged.connect(self.sync)
        self.edited.pixelClicked.connect(self.edit)
        self.info=QPlainTextEdit();self.info.setReadOnly(True);l.addWidget(self.info,1)
        bottom=QHBoxLayout();l.addLayout(bottom);bottom.addStretch()
        self.save_button=QPushButton("保存独立修正版");self.save_button.clicked.connect(self.save);bottom.addWidget(self.save_button)
        b=QPushButton("关闭");b.clicked.connect(self.reject);bottom.addWidget(b)
        self.layer.currentIndexChanged.connect(self.layer_changed)
        self.mode.currentIndexChanged.connect(lambda:self.edited.set_edit_mode(self.mode.currentData()!="pan"))
        self.refresh()
    def sync(self,z,x,y):
        for p in (self.original,self.edited):p.set_camera(z,x,y)
    def layer_changed(self,*args):
        self.ident=None;self.refresh()
    def refresh(self):
        name=self.layer.currentData();z=self.session.layers[name];kind=self.session.specs[name]["type"]
        self.edited.set_image(render_layer(self.session.image,z,kind,"outline"))
        values,_=self.session.remeasure()
        objects=measure_objects(self.session.image,self.session.layers,self.session.rules)
        self.info.setPlainText("选中实例："+str(self.ident)+"\n"+json.dumps({"automatic":self.session.auto,"corrected":values,"object_count":len(objects),"selected_object":next((r for r in objects if r["id"]==self.ident),None) if self.session.rules["schema"]==2 and name==self.session.rules["objects"]["layer"] else None},ensure_ascii=False,indent=2))
        self.undo_button.setEnabled(bool(self.session.undo_stack));self.save_button.setEnabled(bool(self.session.actions))
    def edit(self,x,y):
        name=self.layer.currentData();mode=self.mode.currentData();z=self.session.layers[name]
        try:
            if mode=="select":self.ident=int(z[y,x]) or None
            elif mode in ("paint","erase","new"):
                if mode=="new" and self.session.specs[name]["type"]!="instances":raise ValueError("二值层请使用补画")
                self.session.brush(name,x,y,self.radius.value(),mode!="erase",self.ident,mode=="new")
                if mode=="new":self.ident=int(z[y,x]) or None
            self.refresh()
        except Exception as e:QMessageBox.warning(self,"精修",str(e))
    def undo(self):
        if self.session.undo():self.ident=None;self.refresh()
    def save(self):
        reason,ok=QInputDialog.getMultiLineText(self,"审核理由","记录实际识别错误，不按组间预期趋势修正。")
        if not ok:return
        try:self.saved_path=self.session.save(reason);self.accept()
        except Exception as e:QMessageBox.warning(self,"保存失败",str(e))
    def reject(self):
        if self.session.actions and not self.saved_path and QMessageBox.question(self,"放弃修改","放弃未保存的修正？")!=QMessageBox.Yes:return
        super().reject()
