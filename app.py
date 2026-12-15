"""Native desktop development preview. Run locally with Python/PySide6."""
import sys
import json
import numpy as np
from pathlib import Path
from PySide6.QtCore import Qt,QThread,Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QListWidget,QFileDialog,QSplitter,QTableWidget,QTableWidgetItem,QProgressBar,QMessageBox,QFrame,QHeaderView,QDialog,QInputDialog,QSlider,QCheckBox,QScrollArea,QSizePolicy,QToolButton,QGridLayout)
from registry import Registry
from viewer import ImagePane,channel_view,compose_mask,read_mask,qimage
from specialist_packages import SPECS
from physical_scale import validate_scale
from workspace_metadata import CATALOG
from workspace_preview import rgb8,sha,file_signature

SPECIALIST_CORRECTIONS={'fluorescence_mfi','filipin','ihc_dab_area','mitochondria_network','microglia_morphology'}
CHANNEL_CORRECTIONS={'tandem_lc3','tissue_dual'}
INSTANCE_CORRECTIONS={'bodipy_droplets','ihc_nuclear'}
EXTERNAL_KIND='__external_frozen__'

ALGORITHM_GROUPS={
    "细胞功能":("migration","invasion"),
    "免疫荧光与定位":("fluorescence_mfi","nc","tissue_dual","tissue_cell_dual"),
    "免疫组化":("ihc","ihc_nuclear","ihc_dab_area"),
    "脂质代谢":("bodipy_droplets","filipin"),
    "自噬及细胞形态":("tandem_lc3","mitochondria_network","microglia_morphology"),
}
ALGORITHM_LABELS={"migration":"Transwell 迁移","invasion":"Transwell 侵袭","nc":"蛋白核质比","ihc":"IHC H-score",
    "fluorescence_mfi":"通用荧光 MFI","tissue_dual":"组织双标 · 区域关联","tissue_cell_dual":"组织双标 · 逐细胞候选",
    "ihc_nuclear":"IHC 核阳性率","ihc_dab_area":"IHC 阳性面积 / IOD / AOD","bodipy_droplets":"BODIPY 脂滴",
    "filipin":"Filipin 胆固醇","tandem_lc3":"mCherry-GFP-LC3","mitochondria_network":"MitoTracker 网络",
    "microglia_morphology":"IBA1 单细胞形态"}
STYLE="""
QWidget { background:#f5f7fb; color:#182a3d; font-family:'Microsoft YaHei UI','Segoe UI'; font-size:13px; }
QFrame#card { background:white; border:1px solid #dce5ed; border-radius:12px; }
QLabel#heading { font-size:24px; font-weight:700; }
QLabel#hint { color:#60758a; }
QPushButton,QToolButton { background:white; border:1px solid #cbd8e3; border-radius:7px; padding:6px 10px; font-weight:600; }
QToolButton:checked { background:#e8f1f5; color:#167c83; }
QScrollArea { border:0; background:transparent; }
QLabel#section { color:#36536a; font-weight:700; font-size:13px; }
QFrame#toolPanel { background:#eaf0f5; border:1px solid #dce5ed; border-radius:9px; }
QFrame#toolPanel QLabel { background:transparent; }
QFrame#toolPanel QPushButton { padding:5px 8px; }
QTableWidget { alternate-background-color:#f2f6f9; gridline-color:#e4ebf0; }
QSplitter::handle { background:#dce5ed; }
QSplitter::handle:hover { background:#a6cdd0; }
QPushButton#secondary { background:#e8f3f2; color:#17616a; border:1px solid #b8d8d7; }
QPushButton#secondary:disabled { color:#8999a8; background:#e4e9ee; border-color:#cbd8e3; }
QPushButton#primary:disabled { color:#8999a8; background:#e4e9ee; border-color:#cbd8e3; }
QHeaderView::section { background:#edf3f7; color:#36536a; padding:6px; border:0; border-right:1px solid #dce5ed; }
QTableWidget::item:selected,QListWidget::item:selected { background:#d4eae9; color:#16363d; }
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
    def __init__(self,kind,files,dest,project=None,registry=None,params=None,scale=None):
        super().__init__(); self.kind=kind; self.files=files; self.dest=dest; self.project=project; self.registry=registry; self.params=params; self.scale=scale
    def run(self):
        try:
            callback=lambda i,n,r:self.progress.emit(i,n,r)
            if self.kind==EXTERNAL_KIND:
                from external_freeze import run_frozen_external
                from external_workspace import workspace_rows
                if not self.project:raise ValueError('自定义冻结算法需要锁定项目')
                root,rows=run_frozen_external(self.registry,self.project,self.files,callback)
                rows=workspace_rows(rows)
            elif self.project and self.kind in SPECS:
                from specialist_freeze import run_locked_local
                root,rows=run_locked_local(self.registry,self.project,self.files,callback)
            elif self.project:
                root,rows=self.registry.run_project(self.project,self.files,callback)
            elif self.kind in SPECS:
                from specialist_local import run_local
                root,rows=run_local(self.kind,self.files,self.dest,self.params,callback,scale=self.scale)
            else:
                from engine import run_batch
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
        history=QPushButton("登记历史实测候选");history.clicked.connect(self.capture_history);layout.addWidget(history)
        external=QPushButton("外部专项源码审核");external.clicked.connect(self.open_external);layout.addWidget(external)
        local=QPushButton("本地专项冻结记录");local.clicked.connect(self.open_local_freezes);layout.addWidget(local)
        close=QPushButton("完成"); close.clicked.connect(self.accept); layout.addWidget(close)
        self.refresh()
    def capture_history(self):
        try:
            from historical_candidates import register_history
            records,path=register_history(self.registry);self.refresh()
            QMessageBox.information(self,"历史实测候选",f"已登记 {len(records)} 种历史实测复现候选，未自动冻结或激活。独立人工标注尚缺。\n{path}")
        except Exception as e:QMessageBox.warning(self,"历史登记",str(e))
    def open_local_freezes(self):
        from local_freeze_dialog import LocalFreezeDialog
        LocalFreezeDialog(self.registry,self).exec()
    def open_external(self):
        from extension_dialog import ExtensionDialog
        ExtensionDialog(self.registry,self).exec()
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
            adaptive=json.loads(p["manifest"])["version"].startswith("adaptive-")
            evidence,_=QFileDialog.getOpenFileName(self,"选择完整对照报告 comparison.json" if adaptive else "选择本地人工审核记录", "", "JSON (*.json)" if adaptive else "All files (*)")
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
        action=self.menuBar().addAction("导入BioSlide");action.triggered.connect(lambda checked=False:self.import_bioslide())
        self.registry=Registry();self.seed_lock=None
        self.specialist_params={}; self.specialist_scales={}; self.local_frozen=None;self.external_frozen=None
        self.result_indices=[]; self.job_indices=[]; self.job_kind=None; self.result_kind=None; self.single_preview=False; self.cached_index=-1; self.cached_original=None; self.cached_result=None
        self.cached_signature=None;self.display_key=None;self.display_base=None;self.display_qimage=None
        central=QWidget(); self.setCentralWidget(central); main=QVBoxLayout(central); main.setContentsMargins(16,12,16,12); main.setSpacing(8)
        title=QLabel("BioImage Adaptive Lab"); title.setObjectName("heading"); main.addWidget(title)
        sub=QLabel("科研图像自适应定量工作站   /   本地离线 · CPU · 候选算法"); sub.setObjectName("hint"); main.addWidget(sub)
        top=QHBoxLayout(); main.addLayout(top)
        self.project_button=QPushButton("打开 / 锁定项目"); self.project_button.clicked.connect(self.choose_project); top.addWidget(self.project_button)
        self.unlock=QPushButton("退出项目"); self.unlock.clicked.connect(self.leave_project); top.addWidget(self.unlock)
        self.project_status=QLabel("候选预览 · 未锁定项目"); self.project_status.setObjectName("hint"); self.project_status.setWordWrap(True); self.project_status.setMinimumWidth(0); top.addWidget(self.project_status,1)
        self.advanced_toggle=QToolButton();self.advanced_toggle.setText("高级工具");self.advanced_toggle.setCheckable(True);top.addWidget(self.advanced_toggle)
        self.advanced_panel=QFrame();self.advanced_panel.setObjectName('toolPanel');advanced=QGridLayout(self.advanced_panel);advanced.setContentsMargins(8,6,8,6);advanced.setSpacing(5);main.addWidget(self.advanced_panel)
        for row,label in enumerate(('算法与版本','AI与环境')):
            heading=QLabel(label);heading.setObjectName('section');advanced.addWidget(heading,row,0)
        for column in range(1,5):advanced.setColumnStretch(column,1)
        self.lib=QPushButton("算法中心"); self.lib.clicked.connect(self.open_library); advanced.addWidget(self.lib,0,1)
        self.adaptive=QPushButton("AI算法改进");self.adaptive.clicked.connect(self.open_adaptive);advanced.addWidget(self.adaptive,0,2)
        self.match_button=QPushButton("匹配冻结算法");self.match_button.clicked.connect(self.match_project);advanced.addWidget(self.match_button,0,3)
        self.ai_service_button=QPushButton("AI服务配置");self.ai_service_button.clicked.connect(self.open_ai_service);advanced.addWidget(self.ai_service_button,1,1)
        self.ai_vision_button=QPushButton("当前图像AI复核");self.ai_vision_button.clicked.connect(self.open_ai_vision);advanced.addWidget(self.ai_vision_button,1,2)
        self.codex_button=QPushButton("Codex协作");self.codex_button.clicked.connect(self.open_codex);advanced.addWidget(self.codex_button,1,3)
        self.external_compare_button=QPushButton("新旧候选对照");self.external_compare_button.clicked.connect(self.open_external_comparison);advanced.addWidget(self.external_compare_button,0,4)
        self.runtime_button=QPushButton("运行环境");self.runtime_button.clicked.connect(self.open_runtime);advanced.addWidget(self.runtime_button,1,4)
        self.advanced_panel.hide();self.advanced_toggle.toggled.connect(self.advanced_panel.setVisible)
        split=QSplitter(Qt.Horizontal);split.setChildrenCollapsible(False);split.setHandleWidth(5);self.workspace_split=split; main.addWidget(split,1)
        left=QFrame(); left.setObjectName("card"); ll=QVBoxLayout(left); ll.setContentsMargins(16,16,16,16)
        label=QLabel("01  导入原始图片");label.setObjectName("section");ll.addWidget(label)
        file_actions=QHBoxLayout();ll.addLayout(file_actions)
        self.add=QPushButton("＋ 添加图片"); self.add.clicked.connect(self.choose); file_actions.addWidget(self.add,1)
        self.clear=QPushButton("清空"); self.clear.clicked.connect(self.reset); file_actions.addWidget(self.clear)
        self.list=QListWidget();self.list.setMinimumHeight(110);self.list.currentRowChanged.connect(self.preview); ll.addWidget(self.list,1)
        self.native_button=QPushButton("原始8/16-bit荧光 · 通道配对");self.native_button.clicked.connect(self.open_native);ll.addWidget(self.native_button)
        self.file_count=QLabel("尚未导入图片");self.file_count.setObjectName("hint");ll.addWidget(self.file_count)
        label=QLabel("02  选择专项算法");label.setObjectName("section");ll.addWidget(label)
        self.category=QComboBox();self.category.addItem("全部实验类别","all")
        for name in ALGORITHM_GROUPS:self.category.addItem(name,name)
        ll.addWidget(self.category)
        self.combo=QComboBox()
        for k in (*CATALOG,*SPECS):self.combo.addItem(ALGORITHM_LABELS[k],k)
        self.combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon);self.combo.setMinimumContentsLength(12)
        self.combo.currentIndexChanged.connect(self.info); ll.addWidget(self.combo)
        self.category.currentIndexChanged.connect(self.filter_algorithms)
        self.custom_request_button=QPushButton("＋ 自定义分析需求");self.custom_request_button.setToolTip("没有对应算法？填写中文需求，创建AI开发协作包");self.custom_request_button.clicked.connect(self.open_custom_request);ll.addWidget(self.custom_request_button)
        self.external_button=QPushButton("使用已冻结自定义算法");self.external_button.clicked.connect(self.choose_external);ll.addWidget(self.external_button)
        self.scope=QLabel(); self.scope.setWordWrap(True); self.scope.setObjectName("hint"); ll.addWidget(self.scope)
        calibration=QHBoxLayout();ll.addLayout(calibration)
        self.param_button=QPushButton("校准参数");self.param_button.clicked.connect(self.calibrate_specialist);calibration.addWidget(self.param_button)
        self.scale_button=QPushButton("物理尺度");self.scale_button.clicked.connect(self.calibrate_scale);calibration.addWidget(self.scale_button)
        self.one=QPushButton("单图预分析");self.one.setObjectName("secondary"); self.one.clicked.connect(self.launch_one); ll.addWidget(self.one)
        self.start=QPushButton("批量分析"); self.start.setObjectName("primary"); self.start.clicked.connect(self.launch); ll.addWidget(self.start)
        self.bar=QProgressBar(); self.bar.setRange(0,100); ll.addWidget(self.bar)
        self.left_scroll=QScrollArea();self.left_scroll.setWidgetResizable(True);self.left_scroll.setWidget(left);self.left_scroll.setMinimumWidth(250);self.left_scroll.setMaximumWidth(450);split.addWidget(self.left_scroll)
        center=QWidget(); cl=QVBoxLayout(center); cl.setContentsMargins(8,0,0,0)
        label=QLabel("03  原图 / 分割结果");label.setObjectName("section");cl.addWidget(label)
        tools=QHBoxLayout(); cl.addLayout(tools);tools.setSpacing(5)
        zoom_tools=QHBoxLayout();cl.addLayout(zoom_tools);zoom_tools.setSpacing(5)
        self.channel=QComboBox()
        for label,key in (("合并 RGB","RGB"),("红 R","R"),("绿 G","G"),("蓝 B","B"),("红+绿","RG"),("红+蓝","RB"),("绿+蓝","GB")):self.channel.addItem(label,key)
        self.channel.setToolTip("仅改变显示，不改变定量像素"); tools.addWidget(self.channel)
        self.mode=QComboBox()
        for label,key in (("识别轮廓","outline"),("Mask 叠加","mask"),("纯 Mask","binary"),("原图对照","original")):self.mode.addItem(label,key)
        tools.addWidget(self.mode)
        self.opacity=QSlider(Qt.Horizontal); self.opacity.setRange(0,100); self.opacity.setValue(35); self.opacity.setMinimumWidth(48);self.opacity.setMaximumWidth(140); self.opacity.setToolTip("Mask叠加透明度"); tools.addWidget(self.opacity)
        self.zoom_label=QLabel("适应窗口"); zoom_tools.addWidget(self.zoom_label)
        for label,fn in (("−",lambda:self.zoom_by(1/1.25)),("+",lambda:self.zoom_by(1.25)),("适应",self.fit_views)):
            b=QPushButton(label);b.setMinimumWidth(34); b.clicked.connect(fn); zoom_tools.addWidget(b)
        zoom_tools.addStretch(1)
        self.channel.currentIndexChanged.connect(self.render_views)
        self.mode.currentIndexChanged.connect(self.render_views)
        self.opacity.valueChanged.connect(self.render_views)
        result_split=QSplitter(Qt.Vertical);result_split.setChildrenCollapsible(False);result_split.setHandleWidth(5);cl.addWidget(result_split,1);self.result_split=result_split
        images=QSplitter(Qt.Horizontal);images.setChildrenCollapsible(False);images.setHandleWidth(5);result_split.addWidget(images);self.image_split=images
        self.views=[]
        for label in ("原图","识别预览"):
            w=QWidget(); l=QVBoxLayout(w);l.setContentsMargins(0,0,0,0);l.setSpacing(4);l.addWidget(QLabel(label))
            view=ImagePane(); view.cameraChanged.connect(self.sync_camera)
            l.addWidget(view,1); images.addWidget(w); self.views.append(view)
        result_panel=QWidget();rl=QVBoxLayout(result_panel);rl.setContentsMargins(0,2,0,0);rl.setSpacing(5);result_split.addWidget(result_panel)
        result_header=QHBoxLayout();rl.addLayout(result_header)
        label=QLabel("04  视野定量结果");label.setObjectName("section");result_header.addWidget(label,1)
        result_actions=QGridLayout();result_actions.setSpacing(5);rl.addLayout(result_actions)
        for c in range(2):result_actions.setColumnStretch(c,1)
        self.correct=QPushButton("人工精修");self.correct.setEnabled(False)
        self.correct.clicked.connect(self.open_correction);result_actions.addWidget(self.correct,0,0)
        self.layers_button=QPushButton("分层预览");self.layers_button.setEnabled(False);self.layers_button.setVisible(False);self.layers_button.clicked.connect(self.open_layers);result_actions.addWidget(self.layers_button,1,0)
        self.review=QPushButton("导出AI复核包");self.review.setEnabled(False)
        self.review.clicked.connect(self.open_review);result_actions.addWidget(self.review,1,1)
        self.export_results=QPushButton("结果导出");self.export_results.setObjectName("primary");self.export_results.setEnabled(False)
        self.export_results.clicked.connect(self.open_results);result_actions.addWidget(self.export_results,0,1)
        self.validation_button=QPushButton("独立验证");self.validation_button.setEnabled(False);self.validation_button.clicked.connect(self.open_validation);result_header.addWidget(self.validation_button)
        self.freeze_button=QPushButton("审核冻结");self.freeze_button.setEnabled(False);self.freeze_button.clicked.connect(self.freeze_specialist);result_header.addWidget(self.freeze_button)
        self.table=QTableWidget();self.table.setMinimumHeight(65);self.table.setAlternatingRowColors(True);self.table.verticalHeader().setVisible(False);self.table.setSelectionBehavior(QTableWidget.SelectRows);self.table.setEditTriggers(QTableWidget.NoEditTriggers); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents);rl.addWidget(self.table,1);self.table.cellClicked.connect(self.select_result)
        result_split.setStretchFactor(0,2);result_split.setStretchFactor(1,1);result_split.setSizes([360,200])
        self.status=QLabel("准备就绪"); self.status.setWordWrap(True); self.status.setObjectName("hint"); cl.addWidget(self.status)
        split.addWidget(center);split.setStretchFactor(0,0);split.setStretchFactor(1,1);split.setSizes([300,920]); self.info()
    def open_external_comparison(self):
        if not self.external_frozen or not self.paths:
            QMessageBox.information(self,"新旧候选对照","请先打开已锁定的自定义算法项目并导入开发图像，再导入改进候选包。");return
        try:
            from external_comparison_dialog import ExternalComparisonDialog
            ExternalComparisonDialog(self.registry,self.external_frozen["freeze_id"],self.paths,self).exec()
        except Exception as e:QMessageBox.warning(self,"新旧候选对照",str(e))
    def open_runtime(self):
        from runtime_dialog import RuntimeDialog
        RuntimeDialog(self.registry,self).exec()
    def open_codex(self):
        from codex_handoff_dialog import CodexHandoffDialog
        CodexHandoffDialog(self).exec()
    def open_ai_vision(self):
        i=self.list.currentRow()
        if i<0 or i>=len(self.paths):return
        try:
            from ai_vision import prepare
            from ai_service import SessionBudget
            from ai_service_dialog import AIServiceDialog
            if self.result_kind==EXTERNAL_KIND and self.external_frozen and self.root and i in self.result_indices and self.cached_result is not None:
                choice,ok=QInputDialog.getItem(self,"AI协作方式","选择复核或新候选改进",["定性图像复核","改进冻结算法（文本）","改进冻结算法（原图＋轮廓）"],0,False)
                if not ok:return
                if choice!="定性图像复核":
                    from ai_improvement import improvement_request
                    question,ok=QInputDialog.getMultiLineText(self,"实际识别问题","说明误检、漏检、通道及采集条件；不填写分组及预期趋势。")
                    if not ok:return
                    sources={r["folder"]:self.paths[j] for r,j in zip(self.rows,self.result_indices)}
                    prompt,images,parent=improvement_request(self.registry,self.project,self.root,sources,self.rows[self.result_indices.index(i)]["folder"],question,choice.endswith("原图＋轮廓）"))
                    if not hasattr(self,"ai_budget"):self.ai_budget=SessionBudget()
                    AIServiceDialog(self.registry,self.ai_budget,self,prompt=prompt,images=images,expected_metrics=parent["metrics"],parent_manifest=parent).exec();return
            paths=[self.paths[i]];labels=["Original RGB"]
            hashes=[sha(paths[0])]
            if self.root and i in self.result_indices and self.cached_result is not None:
                row=self.rows[self.result_indices.index(i)]
                if row.get("input_sha256")!=hashes[0]:raise ValueError("原图已改变")
                # Only attach the automatic overlay when a recorded hash exists and matches.
                if row.get("overlay_sha256"):
                    paths.append(self.root/row["folder"]/"overlay.png");labels.append("Automatic overlay")
                    hashes.append(row["overlay_sha256"])
            images=prepare(paths,labels,hashes)
            if not hasattr(self,"ai_budget"):self.ai_budget=SessionBudget()
            prompt="请仅对所附RGB图像进行定性识别复核。指出可能的漏检、误检、通道或染色限制、需人工核查的区域及可验证的改进策略。先由用户填写通道含义及实验条件。不得用视觉估计代替实际定量，不声称独立验证，不直接修改数据或执行代码。\n实验条件："
            AIServiceDialog(self.registry,self.ai_budget,self,prompt=prompt,images=images).exec()
        except Exception as e:QMessageBox.warning(self,"图像AI复核",str(e))
    def open_ai_service(self):
        from ai_service import SessionBudget
        from ai_service_dialog import AIServiceDialog
        if not hasattr(self,"ai_budget"):self.ai_budget=SessionBudget()
        AIServiceDialog(self.registry,self.ai_budget,self).exec()
    def open_custom_request(self):
        from custom_request_dialog import CustomRequestDialog
        CustomRequestDialog(self.registry,self.paths,self).exec()
    def open_validation(self):
        if not self.root or (self.result_kind not in SPECS and self.result_kind!=EXTERNAL_KIND) or self.single_preview:return
        try:
            sources={r["folder"]:self.paths[i] for r,i in zip(self.rows,self.result_indices)}
            if self.result_kind==EXTERNAL_KIND:
                from external_validation_dialog import ExternalValidationDialog
                ExternalValidationDialog(self.registry,self.project,self.root,sources,self).exec();return
            from specialist_validation_dialog import SpecialistValidationDialog
            SpecialistValidationDialog(self.root,sources,self).exec()
        except Exception as e:QMessageBox.warning(self,"独立验证",str(e))
    def open_adaptive(self):
        from adaptive_dialog import AdaptiveDialog
        AdaptiveDialog(self.registry,self).exec()
    def open_library(self):
        LibraryDialog(self.registry,self).exec()
    def calibrate_specialist(self):
        kind=self.combo.currentData()
        if kind not in SPECS or self.project:return False
        from specialist_parameters import StarterParameters
        d=StarterParameters(kind,self)
        if kind in self.specialist_params:
            for key,value in self.specialist_params[kind].items():
                w=d.fields[key]
                if isinstance(w,QComboBox):w.setCurrentIndex(w.findData(value))
                else:w.setText(str(value))
        if not d.exec():return False
        if self.specialist_params.get(kind)!=d.result_params:self.clear_results()
        self.specialist_params[kind]=dict(d.result_params);self.info();return True

    def calibrate_scale(self):
        kind=self.combo.currentData()
        if kind not in SPECS or self.project:return
        current=self.specialist_scales.get(kind)
        options=["使用显微镜标定的等方像素尺度","仅保留像素单位"]
        option,ok=QInputDialog.getItem(self,"物理尺度校准","同批图像必须具有一致的原始像素尺寸。",options,0,False)
        if not ok:return
        if option==options[1]:scale=None
        else:
            value,ok=QInputDialog.getDouble(self,"像素尺度","µm / px（不可仅根据放大倍数推算）",current["um_per_px"] if current else .1,.000001,1000,6)
            if not ok:return
            evidence,ok=QInputDialog.getMultiLineText(self,"标定来源","记录显微镜像素尺寸、标尺标定或原始元数据依据",current["evidence"] if current else "")
            if not ok:return
            try:scale=validate_scale(dict(um_per_px=value,evidence=evidence))
            except ValueError as e:QMessageBox.warning(self,"尺度校准",str(e));return
        if scale!=current:self.clear_results()
        self.specialist_scales[kind]=scale;self.info()

    def freeze_specialist(self):
        if not self.root or self.result_kind not in SPECS or self.project or self.single_preview:return
        if not self.rows or any(r["status"]!="OK" for r in self.rows):return
        try:
            note,ok=QInputDialog.getMultiLineText(self,"审核后冻结","请记录盲法校准、人工参考标注、适用条件和局限。冻结仅锁定技术版本，不证明生物学准确性。")
            if not ok:return
            from specialist_freeze import freeze_local
            fid=freeze_local(self.registry,self.root,note)
            self.status.setText("已冻结专项版本："+fid[:12]+"；可通过匹配冻结算法选择并锁定实验项目。")
        except Exception as e:QMessageBox.warning(self,"冻结专项",str(e))

    def select_local_frozen(self,kind):
        from specialist_freeze import list_local
        records=list_local(self.registry,kind)
        items=[r for r in records if r["compatible"]]
        if not items:
            raise ValueError("没有与当前安装及环境兼容的冻结版本；请先完整校准并审核冻结。历史记录数："+str(len(records)))
        names=[r["identity"]["version"]+" · "+r["freeze_id"][:12]+(" · "+str(r["physical_scale"]["um_per_px"])+" µm/px" if r["physical_scale"] else " · 像素单位") for r in items]
        label,ok=QInputDialog.getItem(self,"匹配专项冻结算法","仅按安装版本和实验类型匹配，不按准确率排序。",names,0,False)
        if not ok:return None
        record=items[names.index(label)]
        if QMessageBox.question(self,"确认适用条件",SPECS[kind]["scope"]+"\n确认图像通道、尺度、染色与校准条件相符？\n"+record["note"])!=QMessageBox.Yes:return None
        return record

    def remove_external_entry(self):
        self.external_frozen=None
        idx=self.combo.findData(EXTERNAL_KIND)
        if idx>=0:
            self.combo.blockSignals(True);self.combo.removeItem(idx);self.combo.blockSignals(False)
    def enter_external_project(self,folder,keep_images=False):
        from external_workspace import project_record
        record=project_record(self.registry,folder)
        if keep_images:self.clear_results()
        else:self.reset()
        self.remove_external_entry();self.local_frozen=None;self.seed_lock=None;self.project=Path(folder);self.external_frozen=record
        self.combo.blockSignals(True)
        self.combo.addItem(record["manifest"]["name"]+" · 自定义冻结",EXTERNAL_KIND)
        self.combo.setCurrentIndex(self.combo.findData(EXTERNAL_KIND));self.combo.blockSignals(False)
        self.combo.setEnabled(False);self.info()
        self.project_status.setText("自定义已锁定 · "+self.project.name+" · "+record["freeze_id"][:12])
        self.start.setText("批量分析 · 隔离冻结版本")
    def reanalyse_external(self):
        try:
            from external_history import history,fork_previous
            old=self.external_frozen
            records=[r for r in history(self.registry,old["manifest"]["algorithm_id"]) if r["freeze_id"]!=old["freeze_id"]]
            if not records:
                QMessageBox.information(self,"没有其他冻结版本","先完成新候选的独立审核与冻结。");return
            labels=[r["manifest"]["version"]+" · "+r["created"]+" · "+r["freeze_id"] for r in records]
            label,ok=QInputDialog.getItem(self,"历史版本重新分析","选定同一算法的另一个冻结版本",labels,0,False)
            if not ok:return
            target=records[labels.index(label)]
            if QMessageBox.question(self,"独立重分析",target["manifest"]["scope"]+"\n参数："+json.dumps(target["params"],ensure_ascii=False)+"\n原项目和结果不变，新目录须为空；需要对应本地镜像。")!=QMessageBox.Yes:return
            folder=QFileDialog.getExistingDirectory(self,"选择独立空目录")
            if not folder:return
            path=fork_previous(self.registry,self.project,folder,target["freeze_id"])
            self.enter_external_project(path,True)
        except Exception as e:QMessageBox.warning(self,"历史版本",str(e))
    def choose_external(self):
        if self.project:
            if self.external_frozen:self.reanalyse_external();return
            QMessageBox.information(self,"项目已锁定","请先退出当前项目，再选择自定义冻结算法。");return
        try:
            from external_freeze import list_frozen,lock_external
            records=list_frozen(self.registry)
            if not records:
                QMessageBox.information(self,"暂无自定义冻结算法","先通过自定义需求或外部源码审核入口导入候选、试运行并审核冻结。");return
            labels=[r["manifest"]["name"]+" · "+r["manifest"]["version"]+" · "+r["freeze_id"] for r in records]
            label,ok=QInputDialog.getItem(self,"自定义冻结算法","选择已审核版本（需要本地Docker）",labels,0,False)
            if not ok:return
            record=records[labels.index(label)]
            if QMessageBox.question(self,"确认实验条件",record["manifest"]["scope"]+"\n固定参数："+json.dumps(record["params"],ensure_ascii=False)+"\n确认适用且同意隔离运行？")!=QMessageBox.Yes:return
            folder=QFileDialog.getExistingDirectory(self,"选择独立实验目录")
            if not folder:return
            lock_external(self.registry,record["freeze_id"],folder)
            self.enter_external_project(folder,True)
        except Exception as e:QMessageBox.warning(self,"自定义算法",str(e))
    def enter_local_project(self,folder,lock,keep_images=False):
        from specialist_freeze import get_local
        record=get_local(self.registry,lock["freeze_id"])
        if keep_images:self.clear_results()
        else:self.reset()
        self.remove_external_entry();self.seed_lock=None;self.project=Path(folder);self.local_frozen=record
        self.combo.setCurrentIndex(self.combo.findData(lock["kind"]))
        self.combo.setEnabled(False);self.info()
        self.project_status.setText("专项已锁定 · "+self.project.name+" · "+lock["freeze_id"][:12])
        self.start.setText("批量分析 · 锁定版本")

    def match_project(self):
        if self.project:
            QMessageBox.information(self,"已锁定","当前项目已锁定，不能自动替换算法。");return
        if not self.paths:
            QMessageBox.information(self,"匹配算法","请先导入图片。");return
        kind=self.combo.currentData()
        if kind in SPECS:
            try:
                record=self.select_local_frozen(kind)
                if not record:return
                folder=QFileDialog.getExistingDirectory(self,"选择独立专项实验目录")
                if not folder:return
                from specialist_freeze import lock_local
                lock=lock_local(self.registry,record["freeze_id"],folder)
                self.enter_local_project(folder,lock,True)
            except Exception as e:QMessageBox.warning(self,"匹配专项",str(e))
            return
        from matching import match_frozen,PROTOCOLS
        if QMessageBox.question(self,"确认适用条件",PROTOCOLS[kind]+"\n确认以上实验及成像条件一致？软件不能自动判断生物学通道含义。")!=QMessageBox.Yes:return
        try:
            result=match_frozen(self.registry,kind,self.paths,True)
            items=result["candidates"]
            if not items:
                QMessageBox.information(self,"没有兼容的冻结版本","可先预分析候选算法，验证后冻结。环境不一致版本数："+str(len(result["rejected"])));return
            names=[x["version"]+" · "+x["id"][:12]+(" · 默认" if x["active"] else "") for x in items]
            label,ok=QInputDialog.getItem(self,"选择兼容冻结版本","仅按适用条件匹配，不代表准确率排序。",names,0,False)
            if not ok:return
            selected=items[names.index(label)]
            folder=QFileDialog.getExistingDirectory(self,"选择独立实验目录")
            if not folder:return
            if QMessageBox.question(self,"锁定项目",selected["scope"]+"\n"+selected["warning"]+"\n确认锁定此版本？")!=QMessageBox.Yes:return
            folder=Path(folder);lock=self.registry.lock_project(folder,kind,selected["id"])
            self.clear_results();self.project=folder;self.seed_lock=dict(lock);self.combo.setEnabled(False);self.info()
            self.project_status.setText("已锁定 · "+folder.name+" · "+lock["package_id"][:12])
            self.start.setText("批量分析 · 锁定版本")
        except Exception as e:QMessageBox.warning(self,"匹配算法",str(e))

    def choose_project(self):
        folder=QFileDialog.getExistingDirectory(self,"选择独立实验目录（已有锁定记录将自动读取）")
        if not folder:return
        try:
            folder=Path(folder)
            if sum((folder/name).exists() for name in ("algorithm-lock.json","specialist-lock.json","external-lock.json"))>1:raise ValueError("项目包含互斥的锁定记录，拒绝打开；请核对原项目，勿直接修改锁文件")
            if (folder/"external-lock.json").exists():
                self.enter_external_project(folder);return
            if (folder/"specialist-lock.json").exists():
                from specialist_freeze import local_lock
                self.enter_local_project(folder,local_lock(self.registry,folder));return
            if (folder/"algorithm-lock.json").exists():
                lock=self.registry.project_lock(folder)
            else:
                kind=self.combo.currentData()
                if kind==EXTERNAL_KIND:raise ValueError("请退出当前项目，再使用已冻结自定义算法建立新项目")
                if kind in SPECS:
                    record=self.select_local_frozen(kind)
                    if not record:return
                    from specialist_freeze import lock_local
                    self.enter_local_project(folder,lock_local(self.registry,record["freeze_id"],folder));return
                pid=self.registry.active(kind)
                m=json.loads(self.registry.get(pid)["manifest"])
                if QMessageBox.question(self,"锁定实验项目","将此目录永久锁定为 "+m["name"]+" · "+m["version"]+"？\n换版本请建立新的重分析目录。")!=QMessageBox.Yes:return
                lock=self.registry.lock_project(folder,kind,pid)
            self.reset();self.remove_external_entry(); self.project=folder; self.local_frozen=None;self.seed_lock=dict(lock)
            self.combo.setCurrentIndex(self.combo.findData(lock["kind"])); self.combo.setEnabled(False); self.info()
            self.project_status.setText("已锁定 · "+folder.name+" · "+lock["package_id"][:12])
            self.start.setText("批量分析 · 锁定版本")
        except Exception as e: QMessageBox.warning(self,"实验项目",str(e))
    def leave_project(self):
        self.reset();self.remove_external_entry(); self.project=None; self.local_frozen=None;self.seed_lock=None; self.combo.setEnabled(True); self.info()
        self.project_status.setText("候选预览 · 未锁定项目"); self.start.setText("批量分析")
    def filter_algorithms(self,*args):
        if self.project:return
        group=self.category.currentData()
        allowed=set(ALGORITHM_LABELS) if group=="all" else set(ALGORITHM_GROUPS[group])
        if self.combo.currentData() not in allowed:
            first=next(i for i in range(self.combo.count()) if self.combo.itemData(i) in allowed)
            self.combo.setCurrentIndex(first)
        for i in range(self.combo.count()):self.combo.view().setRowHidden(i,self.combo.itemData(i) not in allowed)
    def sync_category(self,kind):
        group=self.category.currentData()
        if group!="all" and kind not in ALGORITHM_GROUPS[group]:
            name=next(n for n,ids in ALGORITHM_GROUPS.items() if kind in ids)
            self.category.blockSignals(True);self.category.setCurrentIndex(self.category.findData(name));self.category.blockSignals(False)
        group=self.category.currentData();allowed=set(ALGORITHM_LABELS) if group=="all" else set(ALGORITHM_GROUPS[group])
        for i in range(self.combo.count()):self.combo.view().setRowHidden(i,self.combo.itemData(i) not in allowed)
    def info(self):
        kind=self.combo.currentData()
        if kind==EXTERNAL_KIND:
            r=self.external_frozen;m=r['manifest']
            self.category.blockSignals(True);self.category.setCurrentIndex(0);self.category.blockSignals(False)
            for i in range(self.combo.count()):self.combo.view().setRowHidden(i,False)
            self.scope.setText(m['scope']+'\n冻结版本 '+m['version']+' · Docker隔离 · 必须人工复核')
            self.scope.setToolTip(json.dumps(r['params'],ensure_ascii=False))
            self.category.setEnabled(False);self.unlock.setEnabled(True);self.external_button.setText("历史版本 / 独立重分析");self.external_button.setEnabled(True)
            self.param_button.setVisible(False);self.scale_button.setVisible(False);self.match_button.setEnabled(False)
            self.channel.setEnabled(True);self.one.setEnabled(True);self.start.setEnabled(True)
            if self.result_kind and self.result_kind!=kind:self.clear_results()
            return
        self.sync_category(kind)
        self.external_button.setText("使用已冻结自定义算法");self.external_button.setEnabled(not self.project)
        self.category.setEnabled(not self.project)
        self.unlock.setEnabled(bool(self.project))
        if kind in SPECS:
            self.start.setEnabled(True);self.one.setEnabled(True)
            scope_cn={
                "ihc_nuclear":"H-DAB核阳性候选；公开开发集核分割仍存在偏差，必须人工审核。",
                "ihc_dab_area":"H-DAB阳性面积及光密度代理；组织区域需复核。",
                "bodipy_droplets":"指定通道脂滴；面积占比以视野为分母。",
                "fluorescence_mfi":"指定通道全视野及阳性区域MFI。",
                "filipin":"指定通道胆固醇相关信号；不可与同通道DAPI分离。",
                "tissue_dual":"双标区域关联；不等于细胞双阳性率。",
                "tandem_lc3":"红斑锚定双标分类；不直接证明自噬通量。",
                "mitochondria_network":"二维骨架及连通区域；非真实线粒体计数。",
                "microglia_morphology":"完整单细胞裁图；骨架包含胞体。",
                "tissue_cell_dual":"DAPI核种子候选ROI；独立细胞标注待验证。"}
            scale=self.local_frozen["physical_scale"] if self.local_frozen else self.specialist_scales.get(kind)
            state="版本与参数已锁定" if self.local_frozen else ("本次会话参数已设置 · 未冻结" if kind in self.specialist_params else "首次使用须校准参数")
            self.scope.setText(scope_cn[kind]+"\n"+state+" · "+(str(scale["um_per_px"])+" µm/px" if scale else "像素单位"))
            self.scope.setToolTip(SPECS[kind]["scope"])
            self.match_button.setEnabled(not self.project)
            self.project_button.setEnabled(True)
            self.param_button.setVisible(True);self.param_button.setEnabled(not self.project)
            self.scale_button.setVisible(True);self.scale_button.setEnabled(not self.project)
            self.channel.setEnabled(True)
            if self.result_kind and self.result_kind!=kind:self.clear_results()
            return
        self.param_button.setVisible(False);self.scale_button.setVisible(False)
        self.scope.setToolTip("")
        self.match_button.setEnabled(not self.project)
        self.project_button.setEnabled(True)
        x=CATALOG[kind]
        if self.project:
            try: x=json.loads(self.registry.get(self.registry.project_lock(self.project)["package_id"])["manifest"])
            except Exception as e:
                self.scope.setText("冻结版本无法读取；禁止使用其他版本代替。");self.scope.setToolTip(str(e));self.start.setEnabled(False);self.one.setEnabled(False);return
        self.start.setEnabled(True);self.one.setEnabled(True)
        self.scope.setText(x["scope"]+"\n"+x["warning"])
        if hasattr(self,"channel"):
            self.channel.setEnabled(self.combo.currentData()=="nc")
            if self.combo.currentData()!="nc": self.channel.setCurrentIndex(0)
            if self.result_kind and self.result_kind!=self.combo.currentData(): self.clear_results()
    def reset(self):
        self.paths=[]; self.list.clear(); self.file_count.setText("尚未导入图片"); self.clear_results(); self.cached_index=-1; self.cached_original=None;self.cached_signature=None;self.display_key=None;self.display_base=None;self.display_qimage=None
        for v in self.views: v.set_image(None,"请选择图片")
        self.fit_views()
        self.status.setText("准备就绪")

    def import_bioslide(self,path=None):
        from bioslide_receive import load_handoff
        from PySide6.QtWidgets import QMessageBox
        if self.worker and self.worker.isRunning():return
        path=path or QFileDialog.getOpenFileName(self,"选择BioSlide交接清单","","JSON (*.json)")[0]
        if not path:return
        try:
            data=load_handoff(path,"adaptive-lab")
            if data["mode"]=="native-yx":
                from native_dialog import NativeDialog
                dialog=NativeDialog(self)
                if dialog.import_bioslide(data):dialog.exec()
            else:
                if self.project or self.paths:
                    raise ValueError("RGB交接请先退出锁定项目并清空现有列表；不覆盖旧任务")
                if QMessageBox.question(self,"RGB视野交接","将载入未调色RGB8图像。请自行选择实验、确认通道和算法版本；不会自动计算。")==QMessageBox.Yes:
                    self.add_paths([f["channels"][0]["path"] for f in data["fields"]])
                    self.status.setText("BioSlide视野已载入 · 未分析")
        except Exception as e:QMessageBox.warning(self,"BioSlide导入失败",str(e))

    def choose(self):
        files,_=QFileDialog.getOpenFileNames(self,"导入图像","","Images (*.png *.jpg *.jpeg *.tif *.tiff *.webp *.bmp)")
        if not files:return
        self.add_paths(files)
    def add_paths(self,files):
        known={p.resolve() for p in self.paths};new=[]
        for f in files:
            p=Path(f).resolve()
            if p not in known:new.append(p);known.add(p)
        if not new:
            self.status.setText("未添加新图片：所选路径已在列表中");return
        first=len(self.paths)
        self.clear_results()
        self.paths.extend(new);self.list.addItems([p.name for p in new])
        for idx,p in enumerate(self.paths):self.list.item(idx).setToolTip(str(p))
        self.file_count.setText(f"已导入 {len(self.paths)} 张图片")
        self.list.setCurrentRow(first)
        if self.cached_original is not None:self.status.setText(f"已添加 {len(new)} 张图片 · 原有磁盘结果保留，请重新分析当前列表")
    def open_layers(self):
        if self.result_kind!=EXTERNAL_KIND or not self.external_frozen or not self.root:return
        try:
            from specialist_preview import SpecialistPreview
            layers=self.external_frozen['manifest'].get('layers',{})
            if layers:SpecialistPreview(self.root,self.rows,[self.paths[i] for i in self.result_indices],self,layers=layers).exec()
        except Exception as e:QMessageBox.warning(self,'分层预览',str(e))
    def open_results(self):
        if not self.root:return
        try:
            sources={r["folder"]:self.paths[i] for r,i in zip(self.rows,self.result_indices)}
            if self.result_kind==EXTERNAL_KIND:
                from external_selection_dialog import ExternalSelectionDialog
                d=ExternalSelectionDialog(self.registry,self.project,self.root,sources,self)
                if d.exec() and d.saved_path:self.status.setText("已导出："+str(d.saved_path))
                return
            from result_dialog import ResultSelectionDialog
            d=ResultSelectionDialog(self.root,sources,self,specialist=self.result_kind in SPECS)
            if d.exec() and d.saved_path:self.status.setText("视野汇总已保存："+str(d.saved_path))
        except Exception as e:QMessageBox.warning(self,"结果导出",str(e))

    def open_review(self):
        i=self.list.currentRow()
        if not self.root or i not in self.result_indices or self.cached_result is None:return
        row=self.rows[self.result_indices.index(i)]
        folder=row["folder"]
        try:
            if self.result_kind==EXTERNAL_KIND:
                from external_workspace import export_review as export_external_review
                question,ok=QInputDialog.getMultiLineText(self,"AI复核问题","描述误检漏检及待核查指标，不含敏感信息")
                if not ok:return
                if QMessageBox.question(self,"确认本地导出","复核包包含原图RGB像素和算法源码；请确认可用于第三方AI。不会自动上传。")!=QMessageBox.Yes:return
                path,_=QFileDialog.getSaveFileName(self,"保存复核包","external-review.zip","ZIP (*.zip)")
                if path:
                    sources={r["folder"]:self.paths[j] for r,j in zip(self.rows,self.result_indices)}
                    out=export_external_review(self.registry,self.project,self.root,sources,folder,path,question)
                    self.status.setText("已导出："+str(out))
                return
            from review_bundle import export_review,list_revisions
            versions=list_revisions(self.root,folder)
            revision=None
            if versions:
                options=["仅自动分析结果"]+[v["created"]+" · "+v["id"][-8:] for v in versions]
                label,ok=QInputDialog.getItem(self,"选择复核版本","选择自动结果或某个独立人工修正版",options,0,False)
                if not ok:return
                if label!=options[0]:revision=versions[options.index(label)-1]["id"]
            question,ok=QInputDialog.getMultiLineText(self,"AI复核问题","描述要重点核查的区域、误检或漏检问题（请勿填写敏感信息）")
            if not ok:return
            if QMessageBox.question(self,"确认本地导出","复核包包含原始图片字节、Mask、源码、数据及可选人工审核记录。原图可能包含显微镜元数据。软件不会自动上传；请在发送给第三方前检查隐私。是否继续？")!=QMessageBox.Yes:return
            path,_=QFileDialog.getSaveFileName(self,"保存ChatGPT复核包","BioImage-review.zip","ZIP (*.zip)")
            if not path:return
            if self.result_kind in SPECS:
                from specialist_selection import export_review_selected
                out=export_review_selected(self.paths[i],self.root,folder,path,question,revision)
            else:out=export_review(self.paths[i],self.root,folder,path,question,revision,registry=self.registry)
            self.status.setText("复核包已保存："+str(out)+" · 请自行上传到ChatGPT")
        except Exception as e:QMessageBox.warning(self,"复核包导出",str(e))

    def can_correct(self):
        i=self.list.currentRow()
        if not self.root or i not in self.result_indices or self.cached_result is None:return False
        if self.result_kind in ("migration","invasion") or self.result_kind in SPECIALIST_CORRECTIONS:return True
        row=self.rows[self.result_indices.index(i)]
        if self.result_kind==EXTERNAL_KIND:return bool(self.external_frozen and self.external_frozen["manifest"].get("schema")==2 and len(self.rows)==len(self.job_indices) and all(r["status"]=="OK" for r in self.rows))
        if self.result_kind=="ihc":return True
        if self.result_kind=="tissue_cell_dual":return bool(row.get("instances_sha256")) and (self.root/row["folder"]/"instances.npy").is_file()
        if self.result_kind in CHANNEL_CORRECTIONS:return bool(row.get("channels_sha256")) and (self.root/row["folder"]/"channels.npy").is_file()
        if self.result_kind in INSTANCE_CORRECTIONS:return bool(row.get("instances_sha256")) and (self.root/row["folder"]/"instances.npy").is_file()
        return self.result_kind=="nc" and (self.root/row["folder"]/"instances.npz").is_file()

    def open_correction(self):
        i=self.list.currentRow()
        if not self.can_correct():return
        try:
            kind=self.result_kind
            if kind==EXTERNAL_KIND:
                from external_protocol import parse_json
                from external_correction_dialog import ExternalCorrectionDialog
                p,_=QFileDialog.getOpenFileName(self,'选择与冻结身份绑定的重算规则','','JSON (*.json)')
                if not p:return
                if Path(p).stat().st_size>128*1024:raise ValueError('规则文件超限')
                rules=parse_json(Path(p).read_text(encoding='utf-8-sig'))
                sources={r['folder']:self.paths[j] for r,j in zip(self.rows,self.result_indices)}
                d=ExternalCorrectionDialog(self.registry,self.project,self.root,sources,self.rows[self.result_indices.index(i)]['folder'],rules,self)
                if d.exec() and d.saved_path:self.status.setText('独立人工汇总已保存：'+str(d.saved_path)+'；主工作台仍显示自动结果')
                return
            if kind=='ihc':
                from cell_class_dialog import HScoreDialog as cls
            elif kind=='tissue_cell_dual':
                from cell_class_dialog import CellClassDialog as cls
            elif kind in CHANNEL_CORRECTIONS:
                from specialist_channel_dialog import ChannelCorrectionDialog as cls
            elif kind in INSTANCE_CORRECTIONS:
                from specialist_instance_dialog import InstanceCorrectionDialog as cls
            elif kind in SPECIALIST_CORRECTIONS:
                from specialist_correction_dialog import SpecialistCorrectionDialog as cls
            elif kind=='nc':
                from nc_correction_dialog import NCCorrectionDialog as cls
            else:
                from correction_dialog import CorrectionDialog as cls
            d=cls(self.paths[i],self.root,self.rows[self.result_indices.index(i)],self)
            if d.exec() and d.saved_path:self.status.setText("人工修正版已另存："+str(d.saved_path)+"；自动结果未覆盖")
        except Exception as e:QMessageBox.warning(self,"人工精修",str(e))

    def clear_results(self):
        if hasattr(self,'layers_button'):self.layers_button.setVisible(False);self.layers_button.setEnabled(False)
        if hasattr(self,"correct"):self.correct.setEnabled(False)
        if hasattr(self,"review"):self.review.setEnabled(False)
        if hasattr(self,"export_results"):self.export_results.setEnabled(False)
        if hasattr(self,"freeze_button"):self.freeze_button.setEnabled(False)
        if hasattr(self,"validation_button"):self.validation_button.setEnabled(False)
        self.rows=[]; self.root=None; self.result_indices=[]; self.result_kind=None; self.cached_result=None
        self.table.clear(); self.table.setRowCount(0); self.table.setColumnCount(0)
        self.bar.setValue(0)
        self.status.setText("待分析" if self.paths else "准备就绪")
        if hasattr(self,"views"): self.render_views()

    def sync_camera(self,z,x,y):
        for pane in self.views: pane.set_camera(z,x,y)
        actual=self.views[0].zoom
        self.zoom_label.setText(f"{actual:.1f}×" if actual>1 else "适应窗口")

    def fit_views(self):
        if hasattr(self,"views"): self.sync_camera(1,.5,.5)

    def zoom_by(self,factor):
        p=self.views[0]; self.sync_camera(p.zoom*factor,p.cx,p.cy)

    def select_result(self,row,column):
        if 0<=row<len(self.result_indices):
            index=self.result_indices[row]
            if self.list.currentRow()==index:self.preview(index)
            else:self.list.setCurrentRow(index)

    def preview(self,i):
        if i<0 or i>=len(self.paths):return
        try:signature=file_signature(self.paths[i])
        except OSError:signature=None
        if self.cached_index!=i or signature!=self.cached_signature or self.cached_original is None:
            changed=self.cached_index!=i
            self.cached_index=i; self.cached_original=None; self.cached_result=None
            self.cached_signature=None;self.display_key=None;self.display_base=None;self.display_qimage=None
            if changed:self.fit_views()
            try:
                self.cached_original=rgb8(self.paths[i])
                if file_signature(self.paths[i])!=signature:raise ValueError("图像读取期间发生变化")
                self.cached_signature=signature
            except Exception as e:
                self.cached_original=None
                self.status.setText("图像不能用于当前RGB8分析："+str(e))
        self.cached_result=None
        if self.cached_original is not None and not (self.worker and self.worker.isRunning()):
            if self.root:
                self.status.setText(f"{'单图预分析（不等于整批结果）' if self.single_preview else '批量分析'} · {sum(r['status']=='OK' for r in self.rows)}/{len(self.job_indices)} 成功 · {self.root}")
            else:self.status.setText(f"已选择视野 {i+1}/{len(self.paths)} · {self.paths[i].name}")
        if self.root and i in self.result_indices:
            j=self.result_indices.index(i); row=self.rows[j]; folder=self.root/row["folder"]
            try:
                if self.cached_original is None:raise ValueError("原图不可用")
                if row.get("status")!="OK":raise ValueError(row.get("error","分析未完成"))
                if row.get("input_sha256")!=sha(self.paths[i]):raise ValueError("原图已变更，请重新分析")
                if self.result_kind in SPECS or self.result_kind==EXTERNAL_KIND:
                    if sha(folder/"overlay.png")!=row["overlay_sha256"] or sha(folder/"mask.png")!=row["mask_sha256"]:raise ValueError("专项结果文件已变更")
                overlay,mask=rgb8(folder/"overlay.png"),read_mask(folder/"mask.png")
                if overlay.shape!=self.cached_original.shape or mask.shape[:2]!=self.cached_original.shape[:2]:raise ValueError("结果尺寸与原图不符")
                self.cached_result=(overlay,mask)
            except Exception as e:self.status.setText("无法显示分析结果："+str(e))
        layer_available=bool(self.result_kind==EXTERNAL_KIND and self.external_frozen and self.external_frozen["manifest"].get("layers") and self.root)
        self.layers_button.setVisible(layer_available);self.layers_button.setEnabled(layer_available and not (self.worker and self.worker.isRunning()))
        self.correct.setEnabled(self.can_correct() and not (self.worker and self.worker.isRunning()))
        self.review.setEnabled(self.cached_result is not None and not (self.worker and self.worker.isRunning()) and (self.result_kind!=EXTERNAL_KIND or (len(self.rows)==len(self.job_indices) and all(r["status"]=="OK" for r in self.rows))))
        self.render_views()

    def render_views(self,*args):
        if not hasattr(self,"views") or len(self.views)!=2:return
        a=self.cached_original
        if a is None:
            for pane in self.views:pane.set_image(None,"请选择兼容的 RGB8 图片")
            return
        channel=self.channel.currentData();key=(id(a),channel)
        if self.display_key!=key:
            self.display_base=a if channel=="RGB" else channel_view(a,channel)
            self.display_qimage=qimage(self.display_base);self.display_key=key
        base=self.display_base
        self.views[0].set_qimage(self.display_qimage)
        mode=self.mode.currentData()
        self.opacity.setEnabled(mode=="mask")
        if mode=="original": self.views[1].set_qimage(self.display_qimage); return
        if self.cached_result is None:
            self.views[1].set_image(None,"尚未分析当前图片"); return
        overlay,mask=self.cached_result
        try:
            if mode=="outline":
                # Stored outline uses original composite; do not channel-filter colored markings.
                out=overlay
            elif mode=="mask":
                out=compose_mask(base,mask,self.result_kind,self.opacity.value()/100)
            else:
                out=compose_mask(np.zeros_like(base),mask,self.result_kind,1.)
            self.views[1].set_image(out)
        except Exception as e:self.views[1].set_image(None,str(e))

    def launch_one(self):
        self.launch(single=True)

    def open_native(self):
        if self.worker and self.worker.isRunning():return
        from native_dialog import NativeDialog
        NativeDialog(self).exec()
    def busy(self,yes):
        for x in (self.add,self.clear,self.native_button,self.combo,self.category,self.custom_request_button,self.external_button,self.start,self.one,self.lib,self.adaptive,self.ai_service_button,self.ai_vision_button,self.codex_button,self.runtime_button,self.external_compare_button,self.project_button,self.match_button,self.unlock,self.param_button,self.scale_button):x.setEnabled(not yes)
        if self.project:self.combo.setEnabled(False);self.category.setEnabled(False)
        self.unlock.setEnabled(not yes and bool(self.project))
        self.external_button.setEnabled(not yes and (not self.project or bool(self.external_frozen)))
        if self.project:
            self.match_button.setEnabled(False);self.param_button.setEnabled(False);self.scale_button.setEnabled(False)
        self.validation_button.setEnabled(not yes and bool(self.root) and (self.result_kind in SPECS or (self.result_kind==EXTERNAL_KIND and bool(self.external_frozen and self.external_frozen["manifest"].get("layers")) and len(self.rows)==len(self.job_indices))) and not self.single_preview and bool(self.rows) and all(r["status"]=="OK" for r in self.rows))
        self.freeze_button.setEnabled(not yes and bool(self.root) and self.result_kind in SPECS and not self.project and not self.single_preview and bool(self.rows) and all(r["status"]=="OK" for r in self.rows))
        if hasattr(self,"layers_button"):self.layers_button.setEnabled(not yes and bool(self.root) and self.result_kind==EXTERNAL_KIND and bool(self.external_frozen and self.external_frozen["manifest"].get("layers")))
        if hasattr(self,"correct"):self.correct.setEnabled(not yes and self.can_correct())
        if hasattr(self,"review"):self.review.setEnabled(not yes and self.cached_result is not None and (self.result_kind!=EXTERNAL_KIND or (len(self.rows)==len(self.job_indices) and all(r["status"]=="OK" for r in self.rows))))
        if hasattr(self,"export_results"):self.export_results.setEnabled(not yes and bool(self.root) and (self.result_kind!=EXTERNAL_KIND or (len(self.rows)==len(self.job_indices) and all(r["status"]=="OK" for r in self.rows))))
        if not yes:
            self.info()
            try:self.check_project_identity()
            except Exception as e:
                self.start.setEnabled(False);self.one.setEnabled(False);self.scope.setToolTip(str(e))

    def check_project_identity(self):
        if not self.project:return
        if sum((self.project/name).exists() for name in ("algorithm-lock.json","specialist-lock.json","external-lock.json"))!=1:
            raise ValueError("项目锁缺失或冲突")
        kind=self.combo.currentData()
        if kind==EXTERNAL_KIND:
            from external_workspace import project_record
            if project_record(self.registry,self.project)!=self.external_frozen:raise ValueError("外部项目锁已变化")
        elif kind in SPECS:
            from specialist_freeze import local_lock
            lock=local_lock(self.registry,self.project)
            if not self.local_frozen or lock["kind"]!=kind or lock["freeze_id"]!=self.local_frozen["freeze_id"]:raise ValueError("专项项目锁已变化")
        else:
            lock=self.registry.project_lock(self.project)
            if lock["kind"]!=kind or lock!=self.seed_lock:raise ValueError("项目锁或冻结包已变化")
    def launch(self,single=False):
        if self.worker and self.worker.isRunning():return
        try:self.check_project_identity()
        except Exception as e:
            self.start.setEnabled(False);self.one.setEnabled(False)
            QMessageBox.warning(self,"项目不可运行",str(e));return
        if not self.paths: QMessageBox.information(self,"提示","请先导入图片。");return
        kind=self.combo.currentData()
        if kind in SPECS and not self.project and kind not in self.specialist_params:
            if not self.calibrate_specialist():return
        dest=self.project or QFileDialog.getExistingDirectory(self,"选择候选预览结果保存目录")
        if not dest:return
        i=self.list.currentRow()
        if single and not 0<=i<len(self.paths):return
        self.job_indices=[i] if single else list(range(len(self.paths)))
        self.job_kind=self.combo.currentData(); self.single_preview=single
        self.clear_results(); self.preview(i)
        self.busy(True); self.bar.setValue(0); self.status.setText("正在执行统一算法…")
        self.worker=Worker(self.job_kind,[self.paths[j] for j in self.job_indices],dest,self.project,self.registry,dict(self.specialist_params[self.job_kind]) if self.job_kind in SPECS and not self.project else None,self.specialist_scales.get(self.job_kind))
        self.worker.progress.connect(lambda i,n,r:(self.bar.setValue(int(i/n*100)),self.status.setText(f"{i}/{n}  {r['status']}")))
        self.worker.done.connect(self.complete); self.worker.failed.connect(self.fail)
        self.worker.finished.connect(lambda:self.busy(False)); self.worker.start()
    def complete(self,root,rows):
        self.root=root; self.rows=rows; self.result_indices=self.job_indices[:len(rows)]; self.result_kind=self.job_kind
        purpose="single_preview" if self.single_preview else "batch"
        try:(root/"run-purpose.json").write_text(json.dumps({"purpose":purpose}),encoding="utf-8")
        except OSError as e:self.status.setText(str(e))
        keys=list(dict.fromkeys(k for row in rows for k in row if k not in ("input_sha256","folder") and not k.endswith("_sha256")))
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setColumnCount(len(keys)); self.table.setHorizontalHeaderLabels(keys); self.table.setRowCount(len(rows))
            for i,row in enumerate(rows):
                for j,k in enumerate(keys):
                    v=row.get(k); self.table.setItem(i,j,QTableWidgetItem(f"{v:.4f}" if isinstance(v,float) else str(v) if v is not None else "—"))
        finally:self.table.setUpdatesEnabled(True)
        self.status.setText(f"{'单图预分析（不等于整批结果）' if self.single_preview else '批量分析'} · {sum(r['status']=='OK' for r in rows)}/{len(self.job_indices)} 成功 · {root}")
        self.cached_index=-1; self.preview(self.list.currentRow())
    def fail(self,msg):
        self.status.setText(msg); QMessageBox.warning(self,"运行失败",msg)
    def closeEvent(self,e):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self,"正在分析","请等待当前本地任务完成后关闭。");e.ignore()
        else: e.accept()
if __name__=="__main__":
    import argparse
    from PySide6.QtCore import QTimer
    parser=argparse.ArgumentParser();parser.add_argument("--bioslide-handoff");args=parser.parse_args()
    app=QApplication([sys.argv[0]]); app.setStyleSheet(STYLE); w=Window(); w.show()
    if args.bioslide_handoff:QTimer.singleShot(200,lambda:w.import_bioslide(args.bioslide_handoff))
    sys.exit(app.exec())
