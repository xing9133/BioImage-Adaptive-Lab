"""N/C manual correction dialog with paired ROI review."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QSpinBox,
                               QSplitter,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QInputDialog)
import numpy as np
from viewer import ImagePane,channel_view
from nc_corrections import NCCorrection

class NCCorrectionDialog(QDialog):
    def __init__(self,source,run,row,parent=None):
        super().__init__(parent)
        self.session=NCCorrection(source,run,row);self.saved_path=None;self.selected=None
        self.setWindowTitle("核质比 · 逐细胞精修");self.resize(1120,760)
        layout=QVBoxLayout(self);layout.setContentsMargins(18,18,18,18);layout.setSpacing(10)
        title=QLabel("核质比 · 逐细胞精修");title.setObjectName("heading");layout.addWidget(title)
        hint=QLabel("青色为核、黄色为胞质。选中一个细胞再修改；添加仅占用空白像素，禁止覆盖其他标签。未配对的细胞不能保存。")
        hint.setWordWrap(True);layout.addWidget(hint)
        tools=QHBoxLayout();layout.addLayout(tools)
        self.mode=QComboBox()
        for label,key in (("浏览 / 平移","pan"),("补充细胞核","n_add"),("擦除细胞核","n_del"),("补充胞质","c_add"),("擦除胞质","c_del")):
            self.mode.addItem(label,key)
        tools.addWidget(self.mode);self.mode.currentIndexChanged.connect(self.mode_changed)
        self.radius=QSpinBox();self.radius.setRange(1,100);self.radius.setValue(8);self.radius.setSuffix(" px");tools.addWidget(self.radius)
        self.channel=QComboBox();self.channel.addItems(["RGB","R","G","B"]);tools.addWidget(self.channel);self.channel.currentTextChanged.connect(self.display_original)
        for text,fn in (("新增细胞",self.new_cell),("排除选中",self.remove_cell),("撤销",self.undo_action),("适应",lambda:self.sync(1,.5,.5))):
            b=QPushButton(text);b.clicked.connect(fn);tools.addWidget(b)
        split=QSplitter(Qt.Horizontal);layout.addWidget(split,3)
        self.original=ImagePane();self.corrected=ImagePane()
        for pane in (self.original,self.corrected):
            split.addWidget(pane);pane.cameraChanged.connect(self.sync)
        self.corrected.pixelClicked.connect(self.edit)
        bottom=QHBoxLayout();layout.addLayout(bottom,1)
        self.metrics=QLabel();self.metrics.setWordWrap(True);bottom.addWidget(self.metrics,1)
        self.table=QTableWidget();self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["ID","核内 MFI","胞质 MFI","N/C"])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers);self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);self.table.cellClicked.connect(self.select_cell)
        bottom.addWidget(self.table,2)
        buttons=QHBoxLayout();layout.addLayout(buttons);buttons.addStretch()
        b=QPushButton("关闭");b.clicked.connect(self.reject);buttons.addWidget(b)
        b=QPushButton("保存修正版");b.setObjectName("primary");b.clicked.connect(self.save);buttons.addWidget(b)
        self.save_button=b
        ids=self.session.ids();self.selected=ids[0] if ids else None
        self.display_original();self.refresh()

    def sync(self,z,x,y):
        for pane in (self.original,self.corrected):pane.set_camera(z,x,y)
    def mode_changed(self,*args):self.corrected.set_edit_mode(self.mode.currentData()!="pan")
    def display_original(self,*args):self.original.set_image(channel_view(self.session.image,self.channel.currentText()))
    def new_cell(self):
        self.selected=self.session.new_id()
        self.mode.setCurrentIndex(self.mode.findData("n_add"));self.refresh()
    def remove_cell(self):
        if self.selected is not None and self.session.remove(self.selected):
            ids=self.session.ids();self.selected=ids[0] if ids else None;self.refresh()
    def undo_action(self):
        if self.session.undo():self.refresh()
    def edit(self,x,y):
        m=self.mode.currentData()
        if m=="pan":return
        if self.selected is None:
            QMessageBox.information(self,"请选择","请选择已有细胞或新增细胞。");return
        if self.session.paint(self.selected,"nucleus" if m.startswith("n") else "cytoplasm",x,y,self.radius.value(),m.endswith("add")):self.refresh()
    def refresh(self):
        self.corrected.set_image(self.session.overlay(self.selected))
        pending=self.session.pending()
        ids=self.session.ids()
        if self.selected is not None and self.selected not in ids:ids.append(self.selected)
        rows={}
        if not pending:
            summary,objects=self.session.measure();rows={x["label"]:x for x in objects}
            value=summary["mean_cell_NC"]
            text=f"修正后细胞数：{summary['n_nuclei']}\n有效核质比：{summary['n_valid_ratios']}\n平均 N/C："+(f"{value:.4f}" if value is not None else "缺失")
            if summary["invalid_ratio_ids"]:text+="\n胞质零强度 ID："+str(summary["invalid_ratio_ids"])
        else:text="存在未配对区域："+str(pending)+"\n请补齐核/胞质，或排除该细胞。"
        auto=self.session.auto["mean_cell_NC"]
        self.metrics.setText("自动平均 N/C："+(f"{auto:.4f}" if auto is not None else "缺失")+"\n当前细胞 ID："+str(self.selected)+"\n"+text+"\n修正不覆盖自动结果。")
        self.table.setRowCount(len(ids));self.ids=ids
        for i,label in enumerate(ids):
            obj=rows.get(label,{})
            for j,v in enumerate([label,obj.get("nuclear_mean"),obj.get("cytoplasmic_mean"),obj.get("NC")]):
                self.table.setItem(i,j,QTableWidgetItem(f"{v:.4f}" if isinstance(v,float) else str(v) if v is not None else "—"))
            if label==self.selected:self.table.selectRow(i)
        self.save_button.setEnabled(bool(self.session.actions) and not pending)
    def select_cell(self,row,column):
        if not 0<=row<len(self.ids):return
        self.selected=self.ids[row]
        n=self.session.n==self.selected;c=self.session.c==self.selected
        y,x=np.nonzero(n|c)
        if len(x):
            h,w=n.shape;self.sync(max(3,self.corrected.zoom),float(x.mean()/w),float(y.mean()/h))
        self.refresh()
    def save(self):
        reason,ok=QInputDialog.getMultiLineText(self,"人工审核记录","填写修改理由和所用审核规则")
        if ok:
            try:self.saved_path=self.session.save(reason);self.accept()
            except Exception as e:QMessageBox.warning(self,"无法保存",str(e))
    def reject(self):
        if self.session.actions and not self.saved_path:
            if QMessageBox.question(self,"放弃修改？","未保存的精修将丢失。")!=QMessageBox.Yes:return
        super().reject()
