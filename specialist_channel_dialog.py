"""Independent channel correction workspace."""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QPushButton,QSpinBox,
    QSplitter,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QInputDialog)
from viewer import ImagePane,channel_view
from specialist_channel_correction import ChannelCorrection

class ChannelCorrectionDialog(QDialog):
    def __init__(self,source,run,row,parent=None):
        super().__init__(parent);self.session=ChannelCorrection(source,run,row);self.saved_path=None;self.selected=None;self.first=None
        self.lc3=self.session.kind=="tandem_lc3"
        self.setWindowTitle("LC3双通道斑点及分类精修" if self.lc3 else "组织双标独立通道精修");self.resize(1100,740)
        layout=QVBoxLayout(self);layout.setContentsMargins(16,16,16,16)
        hint=QLabel("选择当前编辑通道，再修正对应区域。两个通道允许真实空间重叠，原始荧光强度不修改。"+("修改绿色斑点将清除已有人工红斑分类，需重新审核。" if self.lc3 else "修改A、B区域后重算重叠比例及区域MFI。"))
        hint.setWordWrap(True);layout.addWidget(hint)
        tools=QHBoxLayout();layout.addLayout(tools)
        self.channel=QComboBox()
        for i,k in enumerate(("mCherry红斑","GFP绿斑") if self.lc3 else ("标记A","标记B")):self.channel.addItem(k,i)
        tools.addWidget(QLabel("编辑通道"));tools.addWidget(self.channel)
        self.mode=QComboBox()
        modes=[("浏览/平移","pan"),("点击选择","select"),("新增斑点","new"),("补画选中","paint"),("擦除选中","erase"),("合并到选中","merge"),("两点拆分","split")] if self.lc3 else [("浏览/平移","pan"),("补充区域","paint"),("擦除区域","erase")]
        for title,key in modes:self.mode.addItem(title,key)
        tools.addWidget(self.mode);tools.addWidget(QLabel("半径(px)"));self.radius=QSpinBox();self.radius.setRange(1,100);self.radius.setValue(3);tools.addWidget(self.radius)
        self.display=QComboBox();self.display.addItem("双通道轮廓",False);self.display.addItem("仅当前通道",True);tools.addWidget(self.display)
        self.undo_button=QPushButton("撤销");self.undo_button.clicked.connect(self.undo);tools.addWidget(self.undo_button)
        fit=QPushButton("适应窗口");fit.clicked.connect(lambda:self.sync(1,.5,.5));tools.addWidget(fit)
        self.class_buttons=[]
        if self.lc3:
            line=QHBoxLayout();layout.addLayout(line)
            self.remove_button=QPushButton("删除选中斑点");self.remove_button.clicked.connect(self.remove);line.addWidget(self.remove_button)
            for title,value in (("设为双阳性",1),("设为红色分类",0),("恢复自动分类",None)):
                b=QPushButton(title);b.clicked.connect(lambda checked=False,v=value:self.classify(v));line.addWidget(b);self.class_buttons.append(b)
            line.addWidget(QLabel("黄色：双阳性；红色：低重叠；绿色：GFP；青色：选中"));line.addStretch()
        split=QSplitter(Qt.Horizontal);layout.addWidget(split,3)
        self.original=ImagePane();self.edited=ImagePane()
        for p in (self.original,self.edited):split.addWidget(p);p.cameraChanged.connect(self.sync)
        self.edited.pixelClicked.connect(self.edit)
        self.table=QTableWidget();self.table.setEditTriggers(QTableWidget.NoEditTriggers);self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents);self.table.cellClicked.connect(self.select_row)
        layout.addWidget(self.table,2)
        self.status=QLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
        buttons=QHBoxLayout();layout.addLayout(buttons);buttons.addStretch()
        self.save_button=QPushButton("保存独立修正版");self.save_button.clicked.connect(self.save);buttons.addWidget(self.save_button)
        b=QPushButton("关闭");b.clicked.connect(self.reject);buttons.addWidget(b)
        self.channel.currentIndexChanged.connect(self.channel_changed);self.display.currentIndexChanged.connect(self.refresh)
        self.mode.currentIndexChanged.connect(self.mode_changed)
        self.refresh()
    def sync(self,z,x,y):
        for p in (self.original,self.edited):p.set_camera(z,x,y)
    def mode_changed(self,*args):
        self.first=None;self.edited.set_edit_mode(self.mode.currentData()!='pan')
    def channel_changed(self,*args):
        self.first=None;self.selected=None;self.refresh()
    def refresh(self,*args):
        c=self.channel.currentData();s,rows,_=self.session.remeasure();old=self.session.auto_metrics
        if self.selected not in self.session.ids(c):self.selected=None
        p=self.session.params;raw_index=p[("red_channel","green_channel")[c] if self.lc3 else ("channel_a","channel_b")[c]]
        self.original.set_image(channel_view(self.session.image,("R","G","B")[raw_index]) if self.display.currentData() else self.session.image)
        # Show selected object even in combined view, while preserving both channels.
        self.edited.set_image(self.session.overlay(c if self.display.currentData() else None,self.selected if self.display.currentData() else None))
        self.table.clearSelection()
        if self.lc3:
            self.table.setColumnCount(6);self.table.setHorizontalHeaderLabels(["红斑ID","面积(px²)","绿色重叠比例","自动双阳性","最终双阳性","人工分类"])
            self.table.setRowCount(len(rows));self.rows=rows
            for i,r in enumerate(rows):
                for j,k in enumerate(("id","area_px2","green_overlap_fraction","threshold_dual_positive","dual_positive","manual_classification")):
                    v=r[k];self.table.setItem(i,j,QTableWidgetItem(f"{v:.5g}" if isinstance(v,float) else str(v)))
                if c==0 and r["id"]==self.selected:self.table.selectRow(i)
            for b in self.class_buttons:b.setEnabled(c==0 and self.selected is not None)
            self.remove_button.setEnabled(self.selected is not None)
            keys=("red_puncta","dual_positive_puncta","red_only_classified","green_unmatched_puncta")
        else:
            self.table.setColumnCount(3);self.table.setHorizontalHeaderLabels(["指标","自动","修正"])
            self.table.setRowCount(len(s))
            for i,(k,v) in enumerate(s.items()):
                for j,x in enumerate((k,old[k],v)):self.table.setItem(i,j,QTableWidgetItem(f"{x:.5g}" if isinstance(x,float) else "—" if x is None else str(x)))
            keys=("a_area_px2","b_area_px2","overlap_area_px2")
        self.status.setText("选中ID："+str(self.selected or "无")+"；"+"；".join(k+": "+str(old[k])+" → "+str(s[k]) for k in keys))
        self.undo_button.setEnabled(bool(self.session.undo_stack))
        self.save_button.setEnabled(bool(self.session.actions) and (not np.array_equal(self.session.channels,self.session.original) or bool(self.session.overrides)))
    def select_row(self,i,j):
        if self.lc3:
            self.channel.setCurrentIndex(0);self.selected=self.rows[i]["id"];self.display.setCurrentIndex(1);self.refresh()
    def edit(self,x,y):
        c=self.channel.currentData();mode=self.mode.currentData()
        try:
            if mode=="select":self.first=None;self.selected=self.session.pixel(c,x,y) or None;self.display.setCurrentIndex(1)
            elif mode=="new":
                self.session.brush(c,None,x,y,self.radius.value(),True,True);self.selected=self.session.pixel(c,x,y)
            elif mode in ("paint","erase"):self.session.brush(c,self.selected,x,y,self.radius.value(),mode=="paint")
            elif mode=="merge":self.session.merge(c,self.selected,self.session.pixel(c,x,y))
            elif mode=="split":
                if not self.selected or self.session.pixel(c,x,y)!=self.selected:raise ValueError("请在选定斑点内点击")
                if self.first is None:self.first=(x,y);self.status.setText("已记录第一种子，请点击第二点");return
                first=self.first;self.first=None;self.session.split(c,self.selected,first,(x,y))
            else:return
            self.refresh()
        except Exception as e:self.first=None;QMessageBox.warning(self,"通道编辑",str(e))
    def remove(self):
        try:self.session.remove(self.channel.currentData(),self.selected);self.refresh()
        except Exception as e:QMessageBox.warning(self,"删除斑点",str(e))
    def classify(self,value):
        try:
            if self.channel.currentData()!=0:raise ValueError("请先选择红斑")
            self.session.classify(self.selected,value);self.refresh()
        except Exception as e:QMessageBox.warning(self,"斑点分类",str(e))
    def undo(self):
        if self.session.undo():self.first=None;self.refresh()
    def save(self):
        note,ok=QInputDialog.getMultiLineText(self,"修正依据","记录独立通道识别错误或分类依据，不按预期组间结果调整。")
        if not ok:return
        try:self.saved_path=self.session.save(note);self.accept()
        except Exception as e:QMessageBox.warning(self,"保存失败",str(e))
    def reject(self):
        if self.session.actions and not self.saved_path and QMessageBox.question(self,"放弃修改","关闭将丢弃未保存的编辑，是否继续？")!=QMessageBox.Yes:return
        super().reject()
