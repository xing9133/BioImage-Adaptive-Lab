"""Explicit field-level external result version selection."""
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QTableWidget,QTableWidgetItem,QComboBox,QHeaderView,QPushButton,QFileDialog,QMessageBox)
from external_workspace import checked_run
from external_selection import revisions,export_selected

class ExternalSelectionDialog(QDialog):
    def __init__(self,registry,project,run,sources,parent=None):
        super().__init__(parent);self.args=(registry,project,run,sources);self.saved_path=None
        record,_,self.rows=checked_run(*self.args)
        self.setWindowTitle("自定义算法 · 视野版本选择");self.resize(900,550)
        layout=QVBoxLayout(self)
        hint=QLabel("默认自动结果。逐视野明确选择已核验人工修正版；不同重算规则不得混用。导出保留自动指标与修正审计，不改变原始结果。")
        hint.setWordWrap(True);layout.addWidget(hint)
        self.table=QTableWidget(len(self.rows),3);self.table.setHorizontalHeaderLabels(["视野","图像","最终版本"])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);layout.addWidget(self.table,1)
        self.combos=[]
        for i,row in enumerate(self.rows):
            f=row["folder"];self.table.setItem(i,0,QTableWidgetItem(f));self.table.setItem(i,1,QTableWidgetItem(row["image"]))
            c=QComboBox();c.addItem("自动结果",None)
            for v in revisions(run,record,row,sources[f]):
                c.addItem(v["created"]+" · "+v["id"][-8:],v["id"]);c.setItemData(c.count()-1,v["reason"],3)
            self.table.setCellWidget(i,2,c);self.combos.append(c)
        bottom=QHBoxLayout();layout.addLayout(bottom);bottom.addStretch()
        b=QPushButton("导出所选版本 CSV");b.clicked.connect(self.save);bottom.addWidget(b)
        b=QPushButton("关闭");b.clicked.connect(self.reject);bottom.addWidget(b)
    def save(self):
        path,_=QFileDialog.getSaveFileName(self,"导出最终视野汇总","external-selected.csv","CSV (*.csv)")
        if not path:return
        try:
            self.saved_path=export_selected(*self.args,{r["folder"]:c.currentData() for r,c in zip(self.rows,self.combos)},path);self.accept()
        except Exception as e:QMessageBox.warning(self,"导出失败",str(e))
