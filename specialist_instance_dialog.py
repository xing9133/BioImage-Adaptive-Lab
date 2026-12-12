"""Instance-aware desktop editor; no edits to original image or automatic results."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QPushButton,QSpinBox,
    QSplitter,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QInputDialog)
from viewer import ImagePane
from specialist_instance_correction import InstanceCorrection

class InstanceCorrectionDialog(QDialog):
    def __init__(self,source,run,row,parent=None):
        super().__init__(parent);self.session=InstanceCorrection(source,run,row);self.saved_path=None
        self.selected=None;self.first=None;self.rows=[]
        self.setWindowTitle("脂滴实例精修" if self.session.kind=="bodipy_droplets" else "IHC细胞核及阳性分类精修")
        self.resize(1120,760)
        layout=QVBoxLayout(self);layout.setContentsMargins(16,16,16,16)
        hint=QLabel("先选择对象，再修改轮廓或分类。合并需相邻对象；两点拆分须在同一对象内。新增对象在背景单击。几何变化后重新测量原图强度。")
        hint.setWordWrap(True);layout.addWidget(hint)
        tools=QHBoxLayout();layout.addLayout(tools)
        self.mode=QComboBox()
        for title,key in (("浏览/平移","pan"),("点击选择","select"),("新增对象","new"),("补画选中对象","paint"),("擦除选中对象","erase"),("合并到选中对象","merge"),("两点拆分","split")):self.mode.addItem(title,key)
        tools.addWidget(self.mode);self.mode.currentIndexChanged.connect(self.mode_changed)
        tools.addWidget(QLabel("画笔半径(px)"));self.radius=QSpinBox();self.radius.setRange(1,100);self.radius.setValue(5);tools.addWidget(self.radius)
        self.remove_button=QPushButton("删除选中");self.remove_button.clicked.connect(self.remove);tools.addWidget(self.remove_button)
        self.undo_button=QPushButton("撤销");self.undo_button.clicked.connect(self.undo);tools.addWidget(self.undo_button)
        fit=QPushButton("适应窗口");fit.clicked.connect(lambda:self.sync(1,.5,.5));tools.addWidget(fit)
        if self.session.kind=="ihc_nuclear":
            line=QHBoxLayout();layout.addLayout(line)
            for title,value in (("设为阳性",1),("设为阴性",0),("恢复阈值分类",None)):
                b=QPushButton(title);b.clicked.connect(lambda checked=False,v=value:self.classify(v));line.addWidget(b)
            line.addWidget(QLabel("橙红：阳性；浅蓝：阴性；黄色：选中"));line.addStretch()
        split=QSplitter(Qt.Horizontal);layout.addWidget(split,3)
        self.original=ImagePane();self.edited=ImagePane();self.original.set_image(self.session.image)
        for p in (self.original,self.edited):split.addWidget(p);p.cameraChanged.connect(self.sync)
        self.edited.pixelClicked.connect(self.edit)
        self.table=QTableWidget();self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.cellClicked.connect(self.select_row);layout.addWidget(self.table,2)
        self.status=QLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
        buttons=QHBoxLayout();layout.addLayout(buttons);buttons.addStretch()
        self.save_button=QPushButton("保存独立修正版");self.save_button.clicked.connect(self.save);buttons.addWidget(self.save_button)
        b=QPushButton("关闭");b.clicked.connect(self.reject);buttons.addWidget(b);self.refresh()
    def sync(self,z,x,y):
        for p in (self.original,self.edited):p.set_camera(z,x,y)
    def mode_changed(self,*args):
        self.first=None;self.edited.set_edit_mode(self.mode.currentData()!="pan")
    def refresh(self):
        import numpy as np
        if self.selected not in self.session.ids():self.selected=None
        s,self.rows,_=self.session.remeasure()
        self.edited.set_image(self.session.overlay(self.selected))
        keys=("id","area_px2","mean_intensity","equivalent_diameter_px") if self.session.kind=="bodipy_droplets" else ("id","area_px2","mean_dab","threshold_positive","positive","manual_classification")
        labels={"id":"ID","area_px2":"面积(px²)","mean_intensity":"MFI","equivalent_diameter_px":"等效直径(px)","mean_dab":"DAB强度","threshold_positive":"阈值分类","positive":"最终阳性","manual_classification":"人工分类"}
        self.table.setColumnCount(len(keys));self.table.setHorizontalHeaderLabels([labels[k] for k in keys]);self.table.setRowCount(len(self.rows))
        for i,r in enumerate(self.rows):
            for j,k in enumerate(keys):
                v=r[k];self.table.setItem(i,j,QTableWidgetItem(f"{v:.5g}" if isinstance(v,float) else str(v)))
            if r["id"]==self.selected:self.table.selectRow(i)
        old=self.session.auto_metrics
        metrics=("droplet_count","positive_area_px2") if self.session.kind=="bodipy_droplets" else ("total_nuclei","positive_nuclei","positive_percent")
        self.status.setText("选中ID："+str(self.selected or "无")+"；"+"；".join(k+": "+str(old[k])+" → "+str(s[k]) for k in metrics))
        self.remove_button.setEnabled(self.selected is not None);self.undo_button.setEnabled(bool(self.session.undo_stack))
        self.save_button.setEnabled(bool(self.session.actions) and (not np.array_equal(self.session.original,self.session.labels) or bool(self.session.overrides)))
    def select_row(self,i,j):
        self.selected=self.rows[i]["id"];self.first=None;self.refresh()
    def edit(self,x,y):
        try:
            mode=self.mode.currentData();ident=self.session.pixel(x,y)
            if mode=="select":self.selected=ident or None
            elif mode=="new":
                self.session.brush(None,x,y,self.radius.value(),True,True);self.selected=self.session.pixel(x,y)
            elif mode in ("paint","erase"):self.session.brush(self.selected,x,y,self.radius.value(),mode=="paint")
            elif mode=="merge":self.session.merge(self.selected,ident)
            elif mode=="split":
                if not ident or ident!=self.selected:raise ValueError("两点必须位于已选对象内")
                if self.first is None:self.first=(x,y);self.status.setText("已记录第一个种子，请点击第二个种子");return
                first=self.first;self.first=None;self.session.split(ident,first,(x,y))
            else:return
            self.refresh()
        except Exception as e:self.first=None;QMessageBox.warning(self,"实例编辑",str(e))
    def remove(self):
        try:self.session.remove(self.selected);self.first=None;self.refresh()
        except Exception as e:QMessageBox.warning(self,"删除对象",str(e))
    def classify(self,value):
        try:self.session.classify(self.selected,value);self.refresh()
        except Exception as e:QMessageBox.warning(self,"核分类",str(e))
    def undo(self):
        if self.session.undo():self.first=None;self.refresh()
    def save(self):
        note,ok=QInputDialog.getMultiLineText(self,"审核依据","记录对象增删、拆分合并或阳性分类理由。不得按预期组间差异修正。")
        if not ok:return
        try:self.saved_path=self.session.save(note);self.accept()
        except Exception as e:QMessageBox.warning(self,"保存失败",str(e))
    def reject(self):
        if self.session.actions and not self.saved_path:
            if QMessageBox.question(self,"放弃修改","关闭将丢弃未保存的精修，是否继续？")!=QMessageBox.Yes:return
        super().reject()
