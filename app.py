"""Native desktop development preview. Run locally with Python/PySide6."""
import sys
import json
from pathlib import Path
from PySide6.QtCore import Qt,QThread,Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QListWidget,QFileDialog,QSplitter,QTableWidget,QTableWidgetItem,QProgressBar,QMessageBox,QFrame,QHeaderView,QDialog,QInputDialog)
from engine import run_batch
from registry import Registry
from algorithms.seed import CATALOG

STYLE="""
QWidget { background:#f5f7fb; color:#182a3d; font-family:'Microsoft YaHei UI','Segoe UI'; font-size:13px; }
QFrame#card { background:white; border:1px solid #dce5ed; border-radius:12px; }
QLabel#heading { font-size:24px; font-weight:700; }
QLabel#hint { color:#60758a; }
QPushButton { background:white; border:1px solid #cbd8e3; border-radius:7px; padding:9px 15px; font-weight:600; }
QPushButton:hover { background:#e8f1f5; }
QPushButton#primary { background:#167c83; color:white; border:1px solid #167c83; }
QPushButton:disabled { color:#8999a8; background:#e4e9ee; }
QListWidget,QComboBox,QTableWidget { background:white; border:1px solid #dce5ed; border-radius:7px; padding:5px; }
QLabel#image { background:#152332; color:#c8d5e1; border-radius:8px; }
QProgressBar { border:0; border-radius:5px; background:#e2e9ef; text-align:center; }
QProgressBar::chunk { background:#167c83; border-radius:5px; }
"""
class Worker(QThread):
    progress=Signal(int,int,object); done=Signal(object,object); failed=Signal(str)
    def __init__(self,kind,files,dest,project=None,registry=None):
        super().__init__(); self.kind=kind; self.files=files; self.dest=dest; self.project=project; self.registry=registry
    def run(self):
        try:
            callback=lambda i,n,r:self.progress.emit(i,n,r)
            if self.project:
                root,rows=self.registry.run_project(self.project,self.files,callback)
            else:
                root,rows=run_batch(self.kind,self.files,self.dest,callback)
            self.done.emit(root,rows)
        except Exception as e: self.failed.emit(str(e))

class LibraryDialog(QDialog):
    def __init__(self,registry,parent=None):
        super().__init__(parent)
        self.registry=registry; self.packages=[]
        self.setWindowTitle("本地算法中心"); self.resize(820,520)
        layout=QVBoxLayout(self); layout.setContentsMargins(20,20,20,20); layout.setSpacing(12)
        heading=QLabel("算法库"); heading.setObjectName("heading"); layout.addWidget(heading)
        hint=QLabel("冻结用于版本追溯，并不代表生物学准确性已通过验证。外部算法默认隔离。")
        hint.setWordWrap(True); hint.setObjectName("hint"); layout.addWidget(hint)
        self.table=QTableWidget(); self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["专项算法","版本","状态","包 ID"])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table,1)
        self.detail=QLabel("请选择算法查看适用条件"); self.detail.setWordWrap(True); layout.addWidget(self.detail)
        self.table.itemSelectionChanged.connect(self.show_detail)
        line=QHBoxLayout(); layout.addLayout(line)
        for label,fn in [("登记内置算法",self.capture),("导入 ZIP",self.import_package),("导出 ZIP",self.export_package),
                         ("人工确认并冻结",self.freeze),("设为新项目默认",self.activate)]:
            button=QPushButton(label); button.clicked.connect(fn); line.addWidget(button)
        close=QPushButton("完成"); close.clicked.connect(self.accept); layout.addWidget(close)
        self.refresh()
    def selected(self):
        i=self.table.currentRow()
        if i<0 or i>=len(self.packages): raise ValueError("请选择一个算法包")
        return self.packages[i]
    def refresh(self):
        self.packages=self.registry.list()
        self.table.setRowCount(len(self.packages))
        for i,p in enumerate(self.packages):
            m=json.loads(p["manifest"])
            status="待审核 · 隔离" if not p["trusted"] else ("已冻结 · 默认" if p["active"] else ("已冻结" if p["frozen"] else "候选"))
            for j,v in enumerate((m["name"],m["version"],status,p["id"][:12])):
                self.table.setItem(i,j,QTableWidgetItem(v))
        if self.packages: self.table.selectRow(0)
        else: self.detail.setText("尚无本地算法包。请先登记内置算法。")
    def show_detail(self):
        try:
            p=self.selected(); m=json.loads(p["manifest"])
            self.detail.setText(m["scope"]+" | "+m["warning"]+"\n完整 ID: "+p["id"])
        except ValueError: pass
    def action(self,fn):
        try: fn(); self.refresh()
        except Exception as e: QMessageBox.warning(self,"算法库",str(e))
    def capture(self):
        names=[x["name"] for x in CATALOG.values()]
        name,ok=QInputDialog.getItem(self,"登记算法","选择内置候选算法",names,0,False)
        if ok: self.action(lambda:self.registry.capture(list(CATALOG)[names.index(name)]))
    def import_package(self):
        path,_=QFileDialog.getOpenFileName(self,"导入待审核算法","","Algorithm bundle (*.zip)")
        if path: self.action(lambda:self.registry.import_bundle(path))
    def export_package(self):
        def do():
            p=self.selected()
            path,_=QFileDialog.getSaveFileName(self,"导出算法包",p["kind"]+"-"+p["id"][:12]+".zip","ZIP (*.zip)")
            if path:self.registry.export(p["id"],path)
        self.action(do)
    def freeze(self):
        def do():
            p=self.selected()
            evidence,_=QFileDialog.getOpenFileName(self,"选择本地人工审核记录")
            if not evidence:return
            note,ok=QInputDialog.getMultiLineText(self,"人工确认","记录审核范围、发现的问题和局限（不是准确性认证）")
            if ok:self.registry.freeze(p["id"],evidence,note)
        self.action(do)
    def activate(self):
        self.action(lambda:self.registry.activate(self.selected()["id"]))

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("BioImage Adaptive Lab | 科研图像定量")
        self.resize(1280,800); self.setMinimumSize(850,620)
        self.paths=[]; self.rows=[]; self.root=None; self.worker=None; self.project=None
        self.registry=Registry()
        central=QWidget(); self.setCentralWidget(central); main=QVBoxLayout(central); main.setContentsMargins(24,18,24,18); main.setSpacing(12)
        title=QLabel("BioImage Adaptive Lab"); title.setObjectName("heading"); main.addWidget(title)
        sub=QLabel("科研图像自适应定量工作站   /   本地离线 · CPU · 候选算法"); sub.setObjectName("hint"); main.addWidget(sub)
        top=QHBoxLayout(); main.addLayout(top)
        self.lib=QPushButton("算法中心"); self.lib.clicked.connect(self.open_library); top.addWidget(self.lib)
        self.project_button=QPushButton("打开 / 锁定实验项目"); self.project_button.clicked.connect(self.choose_project); top.addWidget(self.project_button)
        self.unlock=QPushButton("返回候选预览"); self.unlock.clicked.connect(self.leave_project); top.addWidget(self.unlock)
        self.project_status=QLabel("候选预览 · 未锁定项目"); self.project_status.setObjectName("hint"); top.addWidget(self.project_status,1)
        split=QSplitter(Qt.Horizontal); main.addWidget(split,1)
        left=QFrame(); left.setObjectName("card"); ll=QVBoxLayout(left); ll.setContentsMargins(16,16,16,16)
        ll.addWidget(QLabel("01  导入原始图片"))
        self.add=QPushButton("＋ 添加图片"); self.add.clicked.connect(self.choose); ll.addWidget(self.add)
        self.clear=QPushButton("清空列表"); self.clear.clicked.connect(self.reset); ll.addWidget(self.clear)
        self.list=QListWidget(); self.list.currentRowChanged.connect(self.preview); ll.addWidget(self.list,1)
        ll.addWidget(QLabel("02  选择专项算法"))
        self.combo=QComboBox()
        for k,v in CATALOG.items(): self.combo.addItem(v["name"],k)
        self.combo.currentIndexChanged.connect(self.info); ll.addWidget(self.combo)
        self.scope=QLabel(); self.scope.setWordWrap(True); self.scope.setObjectName("hint"); ll.addWidget(self.scope)
        self.start=QPushButton("运行本地分析"); self.start.setObjectName("primary"); self.start.clicked.connect(self.launch); ll.addWidget(self.start)
        self.bar=QProgressBar(); self.bar.setRange(0,100); ll.addWidget(self.bar)
        split.addWidget(left)
        center=QWidget(); cl=QVBoxLayout(center); cl.setContentsMargins(8,0,0,0)
        cl.addWidget(QLabel("03  原图 / 分割结果"))
        images=QSplitter(Qt.Horizontal); cl.addWidget(images,2)
        self.views=[]
        for label in ("原图","识别预览"):
            w=QWidget(); l=QVBoxLayout(w); l.addWidget(QLabel(label))
            view=QLabel("请选择图片"); view.setAlignment(Qt.AlignCenter); view.setObjectName("image"); view.setMinimumSize(150,180)
            l.addWidget(view,1); images.addWidget(w); self.views.append(view)
        cl.addWidget(QLabel("04  视野级定量结果（候选算法，需人工复核）"))
        self.table=QTableWidget(); self.table.setEditTriggers(QTableWidget.NoEditTriggers); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); cl.addWidget(self.table,1)
        self.status=QLabel("准备就绪"); self.status.setWordWrap(True); self.status.setObjectName("hint"); cl.addWidget(self.status)
        split.addWidget(center); split.setSizes([300,920]); self.info()
    def open_library(self):
        LibraryDialog(self.registry,self).exec()
    def choose_project(self):
        folder=QFileDialog.getExistingDirectory(self,"选择独立实验目录（已有锁定记录将自动读取）")
        if not folder:return
        try:
            folder=Path(folder)
            if (folder/"algorithm-lock.json").exists():
                lock=self.registry.project_lock(folder)
            else:
                kind=self.combo.currentData()
                pid=self.registry.active(kind)
                m=json.loads(self.registry.get(pid)["manifest"])
                if QMessageBox.question(self,"锁定实验项目","将此目录永久锁定为 "+m["name"]+" · "+m["version"]+"？\n换版本请建立新的重分析目录。")!=QMessageBox.Yes:return
                lock=self.registry.lock_project(folder,kind,pid)
            self.reset(); self.project=folder
            self.combo.setCurrentIndex(self.combo.findData(lock["kind"])); self.combo.setEnabled(False); self.info()
            self.project_status.setText("已锁定 · "+folder.name+" · "+lock["package_id"][:12])
            self.start.setText("运行锁定项目")
        except Exception as e: QMessageBox.warning(self,"实验项目",str(e))
    def leave_project(self):
        self.reset(); self.project=None; self.combo.setEnabled(True); self.info()
        self.project_status.setText("候选预览 · 未锁定项目"); self.start.setText("运行本地分析")
    def info(self):
        x=CATALOG[self.combo.currentData()]
        if self.project:
            try: x=json.loads(self.registry.get(self.registry.project_lock(self.project)["package_id"])["manifest"])
            except Exception: pass
        self.scope.setText(x["scope"]+"\n"+x["warning"])
    def reset(self):
        self.paths=[]; self.rows=[]; self.root=None; self.list.clear(); self.table.clear(); self.table.setRowCount(0); self.table.setColumnCount(0)
        for v in self.views: v.clear(); v.setText("请选择图片")
    def choose(self):
        files,_=QFileDialog.getOpenFileNames(self,"导入图像","","Images (*.png *.jpg *.jpeg *.tif *.tiff *.webp *.bmp)")
        if not files:return
        self.reset(); self.paths=[Path(f) for f in files]; self.list.addItems([p.name for p in self.paths]); self.list.setCurrentRow(0)
    def display(self,view,path):
        view.clear()
        if not path: view.setText("尚未分析"); return
        pix=QPixmap(str(path))
        if pix.isNull():
            try:
                from algorithms.seed import rgb8
                from PySide6.QtGui import QImage
                a=rgb8(Path(path)); h,w,_=a.shape
                pix=QPixmap.fromImage(QImage(a.data,w,h,3*w,QImage.Format_RGB888).copy())
            except Exception: view.setText("无法显示该格式");return
        view.setPixmap(pix.scaled(view.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
    def preview(self,i):
        if i<0 or i>=len(self.paths):return
        self.display(self.views[0],self.paths[i])
        out=self.root/f"{i+1:03d}"/"overlay.png" if self.root else None
        self.display(self.views[1],out if out and out.exists() else None)
    def resizeEvent(self,e):
        super().resizeEvent(e)
        if hasattr(self,"list"): self.preview(self.list.currentRow())
    def busy(self,yes):
        for x in (self.add,self.clear,self.combo,self.start,self.lib,self.project_button,self.unlock):x.setEnabled(not yes)
        if self.project:self.combo.setEnabled(False)
    def launch(self):
        if not self.paths: QMessageBox.information(self,"提示","请先导入图片。");return
        dest=self.project or QFileDialog.getExistingDirectory(self,"选择候选预览结果保存目录")
        if not dest:return
        self.root=None; self.rows=[]; self.table.setRowCount(0); self.preview(self.list.currentRow())
        self.busy(True); self.bar.setValue(0); self.status.setText("正在执行统一算法…")
        self.worker=Worker(self.combo.currentData(),self.paths.copy(),dest,self.project,self.registry)
        self.worker.progress.connect(lambda i,n,r:(self.bar.setValue(int(i/n*100)),self.status.setText(f"{i}/{n}  {r['status']}")))
        self.worker.done.connect(self.complete); self.worker.failed.connect(self.fail); self.worker.start()
    def complete(self,root,rows):
        self.root=root; self.rows=rows; keys=list(dict.fromkeys(k for row in rows for k in row if k not in ("input_sha256","folder")))
        self.table.setColumnCount(len(keys)); self.table.setHorizontalHeaderLabels(keys); self.table.setRowCount(len(rows))
        for i,row in enumerate(rows):
            for j,k in enumerate(keys):
                v=row.get(k); self.table.setItem(i,j,QTableWidgetItem(f"{v:.4f}" if isinstance(v,float) else str(v) if v is not None else "—"))
        self.status.setText(f"结果已保存：{root} · {sum(r['status']=='OK' for r in rows)}/{len(rows)} 成功")
        self.busy(False); self.preview(self.list.currentRow())
    def fail(self,msg):
        self.busy(False); self.status.setText(msg); QMessageBox.warning(self,"运行失败",msg)
    def closeEvent(self,e):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self,"正在分析","请等待当前本地任务完成后关闭。");e.ignore()
        else: e.accept()
if __name__=="__main__":
    app=QApplication(sys.argv); app.setStyleSheet(STYLE); w=Window(); w.show(); sys.exit(app.exec())
