"""Separate correction workspace so the primary window remains uncluttered."""
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QPushButton,
                               QSpinBox,QSplitter,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QInputDialog)
from PySide6.QtCore import Qt
from viewer import ImagePane
from corrections import Correction
from mask_gestures import install_mask_tools

class CorrectionDialog(QDialog):
    def __init__(self,source,run,row,parent=None):
        super().__init__(parent)
        self.session=Correction(source,run,row);self.saved_path=None
        self.setWindowTitle("Transwell · 人工精修");self.resize(1120,760)
        layout=QVBoxLayout(self);layout.setContentsMargins(18,18,18,18);layout.setSpacing(10)
        title=QLabel("人工精修 · 自动结果保留");title.setObjectName("heading");layout.addWidget(title)
        hint=QLabel("计数点和染色面积分别修正；添加细胞不自动填充面积。滚轮缩放，浏览模式可拖动；细胞计数单击，面积画笔可拖动；多边形逐点选取后完成，Ctrl+Z撤销（最近最多50步，受缓存大小限制）。")
        hint.setWordWrap(True);layout.addWidget(hint)
        tools=QHBoxLayout();layout.addLayout(tools)
        self.mode=QComboBox()
        for label,key in (("浏览 / 平移","pan"),("添加细胞","add"),("删除细胞","delete"),("补充阳性区域","paint"),("擦除阳性区域","erase"),("多边形补充","poly_add"),("多边形擦除","poly_erase")):
            self.mode.addItem(label,key)
        tools.addWidget(self.mode)
        tools.addWidget(QLabel("半径 (px)"));self.radius=QSpinBox();self.radius.setRange(1,100);self.radius.setValue(15);tools.addWidget(self.radius)
        self.undo=QPushButton("撤销");self.undo.clicked.connect(self.undo_action);tools.addWidget(self.undo)
        fit=QPushButton("适应窗口");fit.clicked.connect(lambda:self.sync(1,.5,.5));tools.addWidget(fit);tools.addStretch()
        split=QSplitter(Qt.Horizontal);layout.addWidget(split,3)
        self.original=ImagePane();self.corrected=ImagePane()
        self.original.set_image(self.session.image)
        for p in (self.original,self.corrected):
            split.addWidget(p);p.cameraChanged.connect(self.sync)
        self.corrected.pixelClicked.connect(self.edit)
        install_mask_tools(self,tools,self.refresh)
        bottom=QHBoxLayout();layout.addLayout(bottom,1)
        self.metrics=QLabel();self.metrics.setWordWrap(True);bottom.addWidget(self.metrics,1)
        self.table=QTableWidget();self.table.setColumnCount(3);self.table.setHorizontalHeaderLabels(["对象 ID","X (px)","Y (px)"])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers);self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);self.table.cellClicked.connect(self.select_point)
        bottom.addWidget(self.table,1)
        buttons=QHBoxLayout();layout.addLayout(buttons);buttons.addStretch()
        cancel=QPushButton("关闭");cancel.clicked.connect(self.reject);buttons.addWidget(cancel)
        save=QPushButton("保存人工修正版");save.setObjectName("primary");save.clicked.connect(self.save);buttons.addWidget(save)
        self.refresh()

    def sync(self,z,x,y):
        for p in (self.original,self.corrected):p.set_camera(z,x,y)

    def mode_changed(self,*args):
        self.corrected.set_edit_mode(self.mode.currentData()!="pan")

    def edit(self,x,y):
        m=self.mode.currentData()
        if m=="add":changed=self.session.add_point(x,y,self.radius.value())
        elif m=="delete":changed=self.session.delete_point(x,y,max(15,self.radius.value()*2))
        elif m in ("paint","erase"):changed=self.session.paint(x,y,self.radius.value(),m=="paint")
        else:return
        if changed:self.refresh()

    def undo_action(self):
        if self.session.undo():self.refresh()

    def refresh(self):
        self.corrected.set_image(self.session.overlay())
        m=self.session.metrics()
        self.metrics.setText(f"自动计数：{m['auto_count']}   →   修正计数：{m['estimated_count']}\n"
                             f"自动面积：{m['auto_area_px2']} px²\n修正面积：{m['positive_area_px2']} px² ({m['positive_area_percent']:.2f}%)\n"
                             f"Mask 外计数点：{m['points_outside_mask']}（需复核）\n"
                             "此处仅显示人工修正候选结果，不覆盖原始分析。")
        self.undo.setEnabled(bool(self.session.undo_stack))
        self.table.setRowCount(len(self.session.points))
        for i,p in enumerate(self.session.points):
            for j,k in enumerate(("id","x","y")):self.table.setItem(i,j,QTableWidgetItem(str(p[k])))

    def select_point(self,row,col):
        if 0<=row<len(self.session.points):
            p=self.session.points[row];h,w=self.session.mask.shape
            self.corrected.set_image(self.session.overlay(p["id"]))
            self.sync(max(3,self.corrected.zoom),p["x"]/w,p["y"]/h)

    def save(self):
        if self.corrected.gesture:QMessageBox.warning(self,"未完成选区","请先完成或取消选区");return
        note,ok=QInputDialog.getMultiLineText(self,"修正记录","请记录修正理由（如膜孔误检、粘连细胞漏检）")
        if not ok:return
        try:
            self.saved_path=self.session.save(note)
            self.accept()
        except Exception as e:QMessageBox.warning(self,"无法保存",str(e))

    def reject(self):
        if self.corrected.gesture:self.corrected.cancel_gesture();return
        if self.session.actions and not self.saved_path:
            if QMessageBox.question(self,"放弃未保存修改？","关闭将丢弃本次未保存的人工修正。")!=QMessageBox.Yes:return
        super().reject()
