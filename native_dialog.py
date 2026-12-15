"""Explicit paired native-plane workbench. Separate from RGB8 historical projects."""
from pathlib import Path
from PySide6.QtCore import QThread,Signal,Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QTableWidget,
    QTableWidgetItem,QLineEdit,QCheckBox,QSpinBox,QFileDialog,QMessageBox,QPlainTextEdit,QHeaderView)
from native_fluorescence import CHANNELS,read_plane,display_plane,run_native,verify_native,validate_settings
from viewer import qimage

class NativeWorker(QThread):
    done=Signal(object,object);failed=Signal(str);progress=Signal(int,int)
    def __init__(self,fields,settings,dest,parent=None):super().__init__(parent);self.fields=fields;self.settings=settings;self.dest=dest
    def run(self):
        try:
            root,rows=run_native(self.fields,self.settings,self.dest,lambda i,n,r:self.progress.emit(i,n))
            verify_native(root,self.fields);self.done.emit(root,rows)
        except Exception as e:self.failed.emit(str(e))

class NativeDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent);self.fields=[];self.worker=None;self.result=None
        self.setWindowTitle("原始荧光 · 8/16-bit独立通道");self.resize(1040,760)
        l=QVBoxLayout(self)
        hint=QLabel("原始灰度TIFF或8-bit PNG，最多三个显式配对通道，单图≤4MP。同一视野须已配准，阈值为原始灰度单位；显示转换不参与定量。候选算法，区域关联非细胞共定位。")
        hint.setWordWrap(True);l.addWidget(hint)
        row=QHBoxLayout();l.addLayout(row);row.addWidget(QLabel("通道数"))
        self.count=QComboBox()
        for n in (1,2,3):self.count.addItem(str(n),n)
        row.addWidget(self.count);self.mode=QComboBox();self.mode.addItem("原始MFI / 区域关联",False);self.mode.addItem("BODIPY脂滴候选（单通道）",True);row.addWidget(self.mode)
        self.registered=QCheckBox("已核对同视野、尺寸、像素配准");row.addWidget(self.registered)
        self.params=QTableWidget(3,4);self.params.setHorizontalHeaderLabels(["标记名称","阳性阈值（raw）","背景（raw）","最小面积 px²"]);self.params.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);self.params.setMaximumHeight(145);l.addWidget(self.params)
        for i,k in enumerate(CHANNELS):
            for j,v in enumerate((k,"","0","1")):self.params.setItem(i,j,QTableWidgetItem(v))
        row=QHBoxLayout();l.addLayout(row);row.addWidget(QLabel("脂滴最大面积"));self.max_area=QSpinBox();self.max_area.setRange(1,100000);self.max_area.setValue(5000);row.addWidget(self.max_area)
        self.split=QCheckBox("分水岭拆分");row.addWidget(self.split);row.addWidget(QLabel("最小峰距"));self.distance=QSpinBox();self.distance.setRange(1,50);self.distance.setValue(3);row.addWidget(self.distance);row.addStretch()
        self.table=QTableWidget(0,3);self.table.setHorizontalHeaderLabels(["A 原图","B 原图","C 原图"]);self.table.setEditTriggers(QTableWidget.NoEditTriggers);self.table.setSelectionBehavior(QTableWidget.SelectRows);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);l.addWidget(self.table,1)
        row=QHBoxLayout();l.addLayout(row);self.add=QPushButton("添加视野 / 单通道批量");self.add.clicked.connect(self.add_fields);row.addWidget(self.add);self.remove=QPushButton("移除选中视野");self.remove.clicked.connect(self.remove_field);row.addWidget(self.remove)
        self.channel=QComboBox()
        for k in CHANNELS:self.channel.addItem(k,k)
        row.addWidget(self.channel);self.preview=QPushButton("预览选中原始通道");self.preview.clicked.connect(self.preview_field);row.addWidget(self.preview)
        self.image=QLabel("原始通道预览（显示按数据类型最大值映射）");self.image.setAlignment(Qt.AlignCenter);self.image.setMinimumHeight(110);l.addWidget(self.image,1)
        self.output=QPlainTextEdit();self.output.setReadOnly(True);self.output.setMaximumHeight(115);l.addWidget(self.output)
        row=QHBoxLayout();l.addLayout(row);self.start=QPushButton("批量原始通道定量");self.start.clicked.connect(self.launch);row.addWidget(self.start)
        self.mask=QPushButton("查看已验证Mask");self.mask.clicked.connect(lambda:self.preview_field(True));self.mask.setEnabled(False);row.addWidget(self.mask)
        b=QPushButton("关闭");b.clicked.connect(self.reject);row.addWidget(b)
        self.count.currentIndexChanged.connect(self.sync_count);self.mode.currentIndexChanged.connect(self.invalidate);self.params.itemChanged.connect(self.invalidate);self.registered.toggled.connect(self.invalidate)
        self.max_area.valueChanged.connect(self.invalidate);self.split.toggled.connect(self.invalidate);self.distance.valueChanged.connect(self.invalidate)
        self.sync_count()
    def import_bioslide(self,data):
        from bioslide_receive import select_planes
        from PySide6.QtWidgets import QInputDialog
        options=[f"{c}: {name} ({dtype})" for c,name,dtype in data["channels"]]
        n,ok=QInputDialog.getInt(self,"原始荧光配对","选择1–3个通道",1,1,min(3,len(options)))
        if not ok:return False
        indices=[]
        for k in CHANNELS[:n]:
            label,ok=QInputDialog.getItem(self,"明确通道",k+" 对应原始通道",options,0,False)
            if not ok:return False
            indices.append(data["channels"][options.index(label)][0])
        rows=select_planes(data,indices)
        self.count.setCurrentIndex(n-1)
        self.fields=[dict(zip(CHANNELS[:n],row)) for row in rows]
        for i,c in enumerate(indices):
            name=next(v[1] for v in data["channels"] if v[0]==c)
            self.params.item(i,0).setText(name)
            self.params.item(i,1).setText("")
        self.registered.setChecked(False)
        self.refresh()
        self.output.setPlainText("BioSlide视野已配对。请选择实验、填写原始阈值并确认配准；未分析。组别及ROI身份请核对交接清单。")
        return True

    def invalidate(self,*args):
        self.result=None;self.mask.setEnabled(False)
    def sync_count(self,*args):
        n=self.count.currentData()
        for i in range(3):self.params.setRowHidden(i,i>=n);self.table.setColumnHidden(i,i>=n)
        self.fields=[];self.table.setRowCount(0);self.registered.setChecked(False);self.invalidate();self.output.setPlainText("改变通道数需重新明确配对")
    def refresh(self):
        self.table.setRowCount(len(self.fields))
        for i,f in enumerate(self.fields):
            for j,(k,p) in enumerate(f.items()):
                item=QTableWidgetItem(Path(p).name);item.setToolTip(str(p));self.table.setItem(i,j,item)
        self.invalidate()
    def add_fields(self):
        keys=CHANNELS[:self.count.currentData()]
        filt="原始灰度 (*.tif *.tiff *.png)"
        if len(keys)==1:
            files,_=QFileDialog.getOpenFileNames(self,"选择单通道原始视野","",filt)
            if not files:return
            new=[{"A":str(Path(p).resolve())} for p in files]
        else:
            f={}
            for k in keys:
                path,_=QFileDialog.getOpenFileName(self,"选择同一视野 "+k+"："+self.params.item(CHANNELS.index(k),0).text(),"",filt)
                if not path:return
                f[k]=str(Path(path).resolve())
            new=[f]
        allp=[p for f in self.fields+new for p in f.values()]
        if len(allp)!=len(set(allp)):QMessageBox.warning(self,"配对","文件重复，未添加");return
        self.fields.extend(new);self.refresh();self.table.selectRow(len(self.fields)-1)
    def remove_field(self):
        i=self.table.currentRow()
        if i>=0:self.fields.pop(i);self.refresh()
    def settings(self):
        c={}
        for i,k in enumerate(CHANNELS[:self.count.currentData()]):
            name,th,bg,ma=[self.params.item(i,j).text().strip() for j in range(4)]
            c[k]=dict(name=name,threshold=float(th),background=float(bg),min_area=int(ma))
        d=dict(max_area=self.max_area.value(),split=self.split.isChecked(),peak_distance=self.distance.value()) if self.mode.currentData() else None
        return validate_settings(dict(channels=c,droplets=d,registered=self.registered.isChecked()))
    def preview_field(self,mask=False):
        try:
            i=self.table.currentRow();k=self.channel.currentData()
            if i<0 or k not in self.fields[i]:raise ValueError("请选择有效视野/通道")
            if mask:
                if not self.result:raise ValueError("请先分析")
                m,rows=verify_native(self.result,self.fields)
                if rows[i]["status"]!="OK":raise ValueError("该视野失败")
                pix=QPixmap(str(self.result/f"{i+1:03d}"/(k+"-mask.png")))
            else:
                a,_=read_plane(self.fields[i][k]);g=display_plane(a)
                import numpy as np
                pix=QPixmap.fromImage(qimage(np.repeat(g[...,None],3,axis=2)))
                self.output.setPlainText(f"{k}: {a.shape[1]}×{a.shape[0]} {a.dtype}; 原始最小/最大 {a.min()}/{a.max()}")
            self.image.setPixmap(pix.scaled(max(100,self.image.width()),max(100,self.image.height()),Qt.KeepAspectRatio,Qt.SmoothTransformation))
        except Exception as e:QMessageBox.warning(self,"预览",str(e))
    def launch(self):
        if self.worker and self.worker.isRunning():return
        try:
            settings=self.settings()
            if not self.fields:raise ValueError("请添加原始视野")
            dest=QFileDialog.getExistingDirectory(self,"选择独立输出父目录")
            if not dest:return
            self.invalidate();self.set_busy(True);self.worker=NativeWorker([dict(f) for f in self.fields],settings,dest,self)
            self.worker.progress.connect(lambda i,n:self.output.setPlainText(f"分析 {i}/{n}"))
            self.worker.done.connect(self.complete);self.worker.failed.connect(lambda msg:self.output.setPlainText("失败："+msg))
            self.worker.finished.connect(self.worker_finished);self.worker.start()
        except Exception as e:QMessageBox.warning(self,"定量",str(e))
    def set_busy(self,busy):
        for w in (self.count,self.mode,self.params,self.registered,self.max_area,self.split,self.distance,self.add,self.remove,self.start,self.preview,self.table,self.channel):w.setEnabled(not busy)
    def complete(self,root,rows):
        self.result=root;self.output.setPlainText(f"{sum(r['status']=='OK' for r in rows)}/{len(rows)} 成功\n{root}\nsummary.csv 为视野级结果；失败不记0。")
    def worker_finished(self):
        w=self.worker;self.worker=None;self.set_busy(False);self.mask.setEnabled(self.result is not None)
        if w:w.deleteLater()
    def reject(self):
        if self.worker and self.worker.isRunning():return
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():event.ignore()
        else:super().closeEvent(event)
