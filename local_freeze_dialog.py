"""Read-only inspector of installed specialist freeze records.
Does not import, delete, promote or execute stored source; project locking remains explicit.
"""
import json
from pathlib import Path
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,
    QTableWidget,QTableWidgetItem,QHeaderView,QPlainTextEdit)
from specialist_freeze import get_local
from specialist_local import execution_identity
from specialist_packages import SPECS

def inspect_records(registry):
    result=[]
    identities={}
    for path in sorted((registry.root/"local-specialist-frozen").glob("*.json")):
        try:
            record=get_local(registry,path.stem,False)
            kind=record["identity"]["algorithm"]
            if kind not in identities:
                try:identities[kind]=execution_identity(kind)
                except Exception:identities[kind]=None
            compatible=identities[kind]==record["identity"]
            result.append(dict(id=path.stem,kind=kind,version=record["identity"]["version"],
                compatible=compatible,record=record,error=None))
        except Exception as e:
            result.append(dict(id=path.stem,kind=None,version="—",compatible=False,record=None,error=str(e)))
    return result

class LocalFreezeDialog(QDialog):
    def __init__(self,registry,parent=None):
        super().__init__(parent);self.registry=registry;self.rows=[]
        self.setWindowTitle("本地专项冻结库");self.resize(950,680)
        layout=QVBoxLayout(self);layout.setContentsMargins(16,16,16,16)
        hint=QLabel("仅查看本机保存的专项冻结记录。兼容表示当前安装源码和计算环境一致，不代表准确性合格。历史不兼容记录不能直接运行；项目锁定仍在主工作台完成。")
        hint.setWordWrap(True);layout.addWidget(hint)
        top=QHBoxLayout();layout.addLayout(top)
        self.kind=QComboBox();self.kind.addItem("全部专项",None)
        for k,v in SPECS.items():self.kind.addItem(v["name"],k)
        top.addWidget(self.kind,1)
        self.status_filter=QComboBox()
        for label,val in (("全部状态","all"),("兼容","compatible"),("不兼容或异常","other")):self.status_filter.addItem(label,val)
        top.addWidget(self.status_filter)
        refresh=QPushButton("刷新");refresh.clicked.connect(self.reload);top.addWidget(refresh)
        self.table=QTableWidget();self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["专项","版本","兼容性","尺度","冻结ID"])
        self.table.setSelectionBehavior(QTableWidget.SelectRows);self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table,2)
        self.detail=QPlainTextEdit();self.detail.setReadOnly(True);layout.addWidget(self.detail,2)
        self.summary=QLabel();layout.addWidget(self.summary)
        close=QPushButton("关闭");close.clicked.connect(self.accept);layout.addWidget(close)
        self.table.itemSelectionChanged.connect(self.show_detail)
        self.kind.currentIndexChanged.connect(self.filter_rows);self.status_filter.currentIndexChanged.connect(self.filter_rows)
        self.reload()
    def reload(self):
        self.all_rows=inspect_records(self.registry);self.filter_rows()
    def filter_rows(self,*args):
        kind=self.kind.currentData();status=self.status_filter.currentData()
        self.rows=[r for r in self.all_rows if (kind is None or r["kind"]==kind) and
                   (status=="all" or (status=="compatible" and r["compatible"]) or (status=="other" and not r["compatible"]))]
        self.table.blockSignals(True);self.table.clearContents();self.table.setRowCount(len(self.rows))
        for i,r in enumerate(self.rows):
            record=r["record"] or {};scale=record.get("physical_scale")
            vals=(SPECS.get(r["kind"],{}).get("name",r["kind"] or "异常记录"),r["version"],
                  "兼容" if r["compatible"] else "异常" if r["error"] else "不兼容",
                  str(scale["um_per_px"])+" µm/px" if scale else "像素",r["id"][:12])
            for j,val in enumerate(vals):self.table.setItem(i,j,QTableWidgetItem(str(val)))
        self.table.blockSignals(False)
        self.summary.setText(f"显示 {len(self.rows)} / {len(self.all_rows)} 条记录；兼容 {sum(r['compatible'] for r in self.rows)} 条")
        if self.rows:self.table.selectRow(0);self.show_detail()
        else:self.detail.setPlainText("没有符合条件的冻结记录。")
    def show_detail(self):
        i=self.table.currentRow()
        if not 0<=i<len(self.rows):return
        r=self.rows[i]
        if r["error"]:self.detail.setPlainText("记录异常，禁止使用：\n"+r["id"]+"\n"+r["error"]);return
        record=r["record"]
        # No upload or execution; keep all information available for local inspection.
        self.detail.setPlainText(json.dumps(record,ensure_ascii=False,indent=2))
