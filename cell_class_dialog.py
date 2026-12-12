"""Classification-only review dialogs for fixed tissue nuclei and historical H-score."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QSplitter,
    QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QInputDialog)
from viewer import ImagePane
from specialist_cell_correction import CellCorrection
from hscore_correction import HScoreCorrection

class CellClassDialog(QDialog):
    def __init__(self,source,run,row,parent=None,hscore=False):
        super().__init__(parent);self.hs=hscore;self.session=(HScoreCorrection if hscore else CellCorrection)(source,run,row)
        self.saved_path=None;self.selected=None
        self.setWindowTitle("H-score 四级分类审核" if hscore else "组织双标逐细胞分类审核");self.resize(1100,740)
        layout=QVBoxLayout(self)
        hint=QLabel("固定原始测量区域，只修改分类。H-score彩圈表示细胞中心及类别，并非核轮廓。" if hscore else "固定核及核周候选ROI；支持A/B分类与排除。所有原核仍参与区域归属，避免邻居借用被排除核的区域。")
        hint.setWordWrap(True);layout.addWidget(hint)
        self.buttons=[]
        def line(specs):
            l=QHBoxLayout();layout.addLayout(l)
            for text,fn in specs:
                b=QPushButton(text);b.clicked.connect(fn);l.addWidget(b);self.buttons.append(b)
            l.addStretch()
        if hscore:
            line([(name,lambda checked=False,v=v:self.change(value=v)) for name,v in (("阴性",0),("弱阳性",1),("中阳性",2),("强阳性",3),("恢复自动",None))])
        else:
            for marker in ("a","b"):
                line([(marker.upper()+name,lambda checked=False,m=marker,v=v:self.change(marker=m,value=v)) for name,v in (("阳性",1),("阴性",0),("恢复自动",None))])
            line([("排除选中",lambda checked=False:self.change(exclude=True)),("恢复纳入",lambda checked=False:self.change(exclude=False))])
        top=QHBoxLayout();layout.addLayout(top);self.undo_button=QPushButton("撤销");self.undo_button.clicked.connect(self.undo);top.addWidget(self.undo_button)
        fit=QPushButton("适应窗口");fit.clicked.connect(lambda:self.sync(1,.5,.5));top.addWidget(fit);top.addStretch()
        split=QSplitter(Qt.Horizontal);layout.addWidget(split,3)
        self.original=ImagePane();self.edited=ImagePane();self.original.set_image(self.session.image)
        for p in (self.original,self.edited):split.addWidget(p);p.cameraChanged.connect(self.sync)
        # Selection is explicit in the table; clicking a nucleus is optional for tissue cells.
        if not hscore:self.edited.set_edit_mode(True);self.edited.pixelClicked.connect(self.select_pixel)
        self.table=QTableWidget();self.table.setEditTriggers(QTableWidget.NoEditTriggers);self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents);self.table.cellClicked.connect(self.select_row);layout.addWidget(self.table,2)
        self.status=QLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
        bottom=QHBoxLayout();layout.addLayout(bottom);bottom.addStretch()
        self.save_button=QPushButton("保存独立修正版");self.save_button.clicked.connect(self.save);bottom.addWidget(self.save_button)
        close=QPushButton("关闭");close.clicked.connect(self.reject);bottom.addWidget(close);self.refresh()
    def sync(self,z,x,y):
        for p in (self.original,self.edited):p.set_camera(z,x,y)
    def refresh(self):
        result=self.session.remeasure();s=result[0];self.rows=result[1] if self.hs else result[3]
        idkey="cell_id" if self.hs else "id"
        if self.selected not in {r[idkey] for r in self.rows}:self.selected=None
        self.edited.set_image(self.session.overlay(self.selected))
        keys=("cell_id","mean_DAB_OD","threshold_category","category","manual_classification") if self.hs else ("id","a_positive_fraction","b_mfi","threshold_a_positive","a_positive","threshold_b_positive","b_positive","excluded")
        self.table.setColumnCount(len(keys));self.table.setHorizontalHeaderLabels(list(keys));self.table.setRowCount(len(self.rows));self.table.clearSelection()
        for i,r in enumerate(self.rows):
            for j,k in enumerate(keys):
                v=r[k];self.table.setItem(i,j,QTableWidgetItem(f"{v:.5g}" if isinstance(v,float) else str(v)))
            if r[idkey]==self.selected:self.table.selectRow(i)
        for b in self.buttons:b.setEnabled(self.selected is not None)
        self.undo_button.setEnabled(bool(self.session.undo_stack))
        self.save_button.setEnabled(bool(self.session.overrides or (not self.hs and self.session.excluded)))
        keys=("total_cells","negative_n","weak_n","moderate_n","strong_n","H_score") if self.hs else ("valid_nuclei","a_positive_cells","a_b_positive_cells","b_positive_percent_in_a")
        self.status.setText("选中ID："+str(self.selected or "无")+"；"+"；".join(k+": "+str(self.session.auto_metrics[k])+" → "+str(s[k]) for k in keys))
    def select_row(self,i,j):
        self.selected=self.rows[i]["cell_id" if self.hs else "id"];self.refresh()
    def select_pixel(self,x,y):
        self.selected=self.session.pixel(x,y) or None;self.refresh()
    def change(self,**kw):
        try:self.session.change(self.selected,**kw);self.refresh()
        except Exception as e:QMessageBox.warning(self,"分类审核",str(e))
    def undo(self):
        if self.session.undo():self.refresh()
    def save(self):
        note,ok=QInputDialog.getMultiLineText(self,"审核依据","记录分类或排除原因，不按预期组间趋势调整。")
        if not ok:return
        try:self.saved_path=self.session.save(note);self.accept()
        except Exception as e:QMessageBox.warning(self,"保存失败",str(e))
    def reject(self):
        if self.session.actions and not self.saved_path and QMessageBox.question(self,"放弃修改","关闭将丢弃未保存的审核，是否继续？")!=QMessageBox.Yes:return
        super().reject()

class HScoreDialog(CellClassDialog):
    def __init__(self,source,run,row,parent=None):super().__init__(source,run,row,parent,hscore=True)
