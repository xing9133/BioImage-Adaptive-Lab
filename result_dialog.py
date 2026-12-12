from pathlib import Path
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QTableWidget,QTableWidgetItem,QComboBox,
                               QHeaderView,QPushButton,QFileDialog,QMessageBox)
from review_bundle import list_revisions,read_rows
from result_selection import export_summary
from specialist_selection import export_selected

class ResultSelectionDialog(QDialog):
    def __init__(self,run,source_by_folder,parent=None,specialist=False):
        super().__init__(parent)
        self.specialist=specialist;self.run=Path(run);self.sources=source_by_folder;self.rows=read_rows(self.run/"summary.csv");self.saved_path=None
        self.setWindowTitle("批量结果版本管理");self.resize(900,550)
        layout=QVBoxLayout(self);layout.setContentsMargins(18,18,18,18)
        heading=QLabel("选择最终导出的视野版本");heading.setObjectName("heading");layout.addWidget(heading)
        hint=QLabel("默认保留自动结果；有人工修正时请逐视野明确选择。此操作不覆盖任何原始数据。导出的是视野数据，不是生物学重复；同一实验应采用一致的审核规则。")
        hint.setWordWrap(True);layout.addWidget(hint)
        self.table=QTableWidget(len(self.rows),3);self.table.setHorizontalHeaderLabels(["图像","状态","选择结果版本"])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table,1);self.combos=[]
        for i,row in enumerate(self.rows):
            self.table.setItem(i,0,QTableWidgetItem(row["image"]))
            self.table.setItem(i,1,QTableWidgetItem(row["status"]))
            c=QComboBox();c.addItem("自动结果" if row["status"]=="OK" else "保留失败记录",None)
            if row["status"]=="OK":
                for v in list_revisions(self.run,row["folder"]):
                    c.addItem(v["created"]+" · "+v["id"][-8:],v["id"])
                    c.setItemData(c.count()-1,v["reason"],3)
            self.table.setCellWidget(i,2,c);self.combos.append(c)
        line=QHBoxLayout();layout.addLayout(line);line.addStretch()
        b=QPushButton("关闭");b.clicked.connect(self.reject);line.addWidget(b)
        b=QPushButton("导出独立汇总 CSV");b.setObjectName("primary");b.clicked.connect(self.save);line.addWidget(b)
    def save(self):
        path,_=QFileDialog.getSaveFileName(self,"保存视野版本汇总","field-results-selected.csv","CSV (*.csv)")
        if not path:return
        try:
            selection={r["folder"]:c.currentData() for r,c in zip(self.rows,self.combos)}
            self.saved_path=(export_selected if self.specialist else export_summary)(self.run,self.sources,selection,path);self.accept()
        except Exception as e:QMessageBox.warning(self,"无法导出",str(e))
