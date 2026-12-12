"""Specialist foreground editor, preserving automatic results."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QPushButton,
    QSpinBox,QSplitter,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QInputDialog)
from viewer import ImagePane,channel_view,compose_mask
from specialist_corrections import SpecialistCorrection
from mask_gestures import install_mask_tools

class SpecialistCorrectionDialog(QDialog):
    def __init__(self,source,run,row,parent=None):
        super().__init__(parent);self.session=SpecialistCorrection(source,run,row);self.saved_path=None
        self.setWindowTitle("专项Mask人工精修");self.resize(1080,740)
        layout=QVBoxLayout(self);layout.setContentsMargins(16,16,16,16)
        hint=QLabel("拖动画笔补充或擦除；多边形逐点选取后点击完成（Ctrl+Enter）；Ctrl+Z撤销（最近最多50步，受缓存大小限制）。原始图及自动结果不修改。修正后点击重新定量，保存时再次重算。")
        hint.setWordWrap(True);layout.addWidget(hint)
        tools=QHBoxLayout();layout.addLayout(tools)
        self.mode=QComboBox()
        for label,key in (("浏览/平移","pan"),("补充阳性区域","paint"),("擦除误检区域","erase"),("多边形补充","poly_add"),("多边形擦除","poly_erase")):self.mode.addItem(label,key)
        tools.addWidget(self.mode)
        self.radius=QSpinBox();self.radius.setRange(1,100);self.radius.setValue(5);tools.addWidget(QLabel("半径(px)"));tools.addWidget(self.radius)
        self.channel=QComboBox()
        for label,key in (("合并RGB","RGB"),("红","R"),("绿","G"),("蓝","B")):self.channel.addItem(label,key)
        tools.addWidget(self.channel)
        self.display=QComboBox();self.display.addItem("识别轮廓","outline");self.display.addItem("Mask叠加","mask");tools.addWidget(self.display)
        self.undo=QPushButton("撤销");self.undo.clicked.connect(self.undo_action);tools.addWidget(self.undo)
        fit=QPushButton("适应窗口");fit.clicked.connect(lambda:self.sync(1,.5,.5));tools.addWidget(fit)
        split=QSplitter(Qt.Horizontal);layout.addWidget(split,3)
        self.original=ImagePane();self.corrected=ImagePane()
        for p in (self.original,self.corrected):split.addWidget(p);p.cameraChanged.connect(self.sync)
        self.corrected.pixelClicked.connect(self.edit)
        install_mask_tools(self,tools,self.dirty)
        self.channel.currentIndexChanged.connect(self.render);self.display.currentIndexChanged.connect(self.render)
        self.table=QTableWidget();self.table.setColumnCount(3);self.table.setHorizontalHeaderLabels(["指标","自动结果","修正结果"])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table,2)
        self.status=QLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
        line=QHBoxLayout();layout.addLayout(line);line.addStretch()
        recalc=QPushButton("重新定量");recalc.clicked.connect(self.recalculate);line.addWidget(recalc)
        self.save_button=QPushButton("保存独立修正版");self.save_button.clicked.connect(self.save);line.addWidget(self.save_button)
        b=QPushButton("关闭");b.clicked.connect(self.reject);line.addWidget(b)
        self.render();self.recalculate()
    def sync(self,z,x,y):
        for p in (self.original,self.corrected):p.set_camera(z,x,y)
    def render(self,*args):
        a=channel_view(self.session.image,self.channel.currentData())
        self.original.set_image(a)
        if self.display.currentData()=="outline":
            import cv2
            cv2.drawContours(a,cv2.findContours(self.session.mask,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0],-1,(0,230,130),1)
        else:a=compose_mask(a,self.session.mask,self.session.kind,.4)
        self.corrected.set_image(a)
    def dirty(self):
        self.render();self.undo.setEnabled(bool(self.session.undo_stack));self.save_button.setEnabled(False)
        for i in range(self.table.rowCount()):self.table.setItem(i,2,QTableWidgetItem("待重算"))
        self.status.setText("Mask已修改，请重新定量；指标不沿用旧数值。")
    def edit(self,x,y):
        mode=self.mode.currentData()
        if mode in ("paint","erase") and self.session.paint(x,y,self.radius.value(),mode=="paint"):self.dirty()
    def undo_action(self):
        if self.session.undo():self.dirty()
    def recalculate(self):
        self.undo.setEnabled(bool(self.session.undo_stack))
        try:
            values,_=self.session.remeasure()
            self.table.setRowCount(len(values))
            for i,(k,v) in enumerate(values.items()):
                old=self.session.auto_metrics[k]
                for j,x in enumerate((k,old,v)):
                    self.table.setItem(i,j,QTableWidgetItem(f"{x:.5g}" if isinstance(x,float) else "—" if x is None else str(x)))
            import numpy as np
            self.save_button.setEnabled(bool(self.session.actions) and not np.array_equal(self.session.mask,self.session.original_mask))
            self.status.setText("重算完成；人工确认后保存独立结果。")
        except Exception as e:
            self.save_button.setEnabled(False);self.status.setText("不能重算："+str(e))
            for i in range(self.table.rowCount()):self.table.setItem(i,2,QTableWidgetItem("无效"))
    def save(self):
        if self.corrected.gesture:QMessageBox.warning(self,"未完成选区","请先完成或取消选区");return
        note,ok=QInputDialog.getMultiLineText(self,"修正理由","记录误检、漏检及修正依据，不按预期组间趋势调整。")
        if not ok:return
        try:self.saved_path=self.session.save(note);self.accept()
        except Exception as e:QMessageBox.warning(self,"保存失败",str(e))
    def reject(self):
        if self.corrected.gesture:self.corrected.cancel_gesture();return
        if self.session.actions and not self.saved_path:
            if QMessageBox.question(self,"放弃修改","本次未保存的编辑将丢弃，是否关闭？")!=QMessageBox.Yes:return
        super().reject()
