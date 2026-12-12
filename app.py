"""Native desktop development preview. Run locally with Python/PySide6."""
import sys
from pathlib import Path
from PySide6.QtCore import Qt,QThread,Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QListWidget,QFileDialog,QSplitter,QTableWidget,QTableWidgetItem,QProgressBar,QMessageBox,QFrame,QHeaderView)
from engine import run_batch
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
    def __init__(self,kind,files,dest):
        super().__init__(); self.kind=kind; self.files=files; self.dest=dest
    def run(self):
        try:
            root,rows=run_batch(self.kind,self.files,self.dest,lambda i,n,r:self.progress.emit(i,n,r))
            self.done.emit(root,rows)
        except Exception as e: self.failed.emit(str(e))

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("BioImage Adaptive Lab | 科研图像定量")
        self.resize(1280,800); self.setMinimumSize(850,620)
        self.paths=[]; self.rows=[]; self.root=None; self.worker=None
        central=QWidget(); self.setCentralWidget(central); main=QVBoxLayout(central); main.setContentsMargins(24,18,24,18); main.setSpacing(12)
        title=QLabel("BioImage Adaptive Lab"); title.setObjectName("heading"); main.addWidget(title)
        sub=QLabel("科研图像自适应定量工作站   /   本地离线 · CPU · 候选算法"); sub.setObjectName("hint"); main.addWidget(sub)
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
    def info(self):
        x=CATALOG[self.combo.currentData()]; self.scope.setText(x["scope"]+"\n"+x["warning"])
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
        for x in (self.add,self.clear,self.combo,self.start):x.setEnabled(not yes)
    def launch(self):
        if not self.paths: QMessageBox.information(self,"提示","请先导入图片。");return
        dest=QFileDialog.getExistingDirectory(self,"选择结果保存目录")
        if not dest:return
        self.root=None; self.rows=[]; self.table.setRowCount(0); self.preview(self.list.currentRow())
        self.busy(True); self.bar.setValue(0); self.status.setText("正在执行统一算法…")
        self.worker=Worker(self.combo.currentData(),self.paths.copy(),dest)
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
