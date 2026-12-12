"""External source review and opt-in container trial; never host execution."""
import json
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QPlainTextEdit,
                               QFileDialog,QInputDialog,QMessageBox,QSplitter,QWidget)
from PySide6.QtCore import Qt,QThread,Signal
from pathlib import Path
from external_runner import run_external
from external_freeze import freeze_external,list_frozen,lock_external,run_frozen_external
from external_protocol import parse_json
from specialist_packages import SPECS,ROOT,build
from registry import digest
from specialist_parameters import StarterParameters
from specialist_preview import SpecialistPreview
from extension_review import import_external,list_external,get_external,export_audit

class ExternalWorker(QThread):
    done=Signal(object);failed=Signal(str);progress=Signal(int,int)
    def __init__(self,fn,args,parent=None):
        super().__init__(parent);self.fn=fn;self.args=args
    def run(self):
        try:self.done.emit(self.fn(*self.args,progress=lambda i,n,r:self.progress.emit(i,n)))
        except Exception as e:self.failed.emit(str(e))

class ExtensionDialog(QDialog):
    def __init__(self,registry,parent=None):
        super().__init__(parent);self.registry=registry;self.worker=None;self.last_result=None;self.trial_paths=[];self.parameter_forms={}
        self.setWindowTitle("外部算法 · 源码隔离审核");self.resize(1000,700)
        layout=QVBoxLayout(self);layout.setContentsMargins(18,18,18,18)
        title=QLabel("外部专项算法包");title.setObjectName("heading");layout.addWidget(title)
        hint=QLabel("可接收全新实验类型的Python源码。默认隔离；可选本地Docker试运行。静态检查无警告不等于安全，试运行不授予冻结权限。")
        hint.setWordWrap(True);layout.addWidget(hint)
        line=QHBoxLayout();layout.addLayout(line)
        self.combo=QComboBox();line.addWidget(self.combo,1);self.combo.currentIndexChanged.connect(self.show_source)
        b=QPushButton("导入专项源码ZIP");b.clicked.connect(self.load);line.addWidget(b);self.load_button=b
        b=QPushButton("导出审核报告");b.clicked.connect(self.audit);line.addWidget(b);self.audit_button=b
        self.trial_button=QPushButton("隔离试运行");self.trial_button.clicked.connect(self.trial);line.addWidget(self.trial_button)
        actions=QHBoxLayout();layout.addLayout(actions)
        self.parameter_button=QPushButton("导入参数表JSON");self.parameter_button.clicked.connect(self.load_parameters);actions.addWidget(self.parameter_button)
        self.starter_button=QPushButton("生成专项候选包");self.starter_button.clicked.connect(self.starter);actions.addWidget(self.starter_button)
        self.freeze_button=QPushButton("审核后冻结");self.freeze_button.clicked.connect(self.freeze);actions.addWidget(self.freeze_button)
        self.reuse_button=QPushButton("冻结版本 · 项目复用");self.reuse_button.clicked.connect(self.reuse);actions.addWidget(self.reuse_button)
        self.preview_button=QPushButton("查看分析结果");self.preview_button.setEnabled(False);self.preview_button.clicked.connect(self.preview);actions.addWidget(self.preview_button);actions.addStretch()
        split=QSplitter(Qt.Horizontal);layout.addWidget(split,1)
        for caption,key in (("源码（只读）","source"),("清单及静态审核提示","report")):
            w=QWidget();l=QVBoxLayout(w);l.addWidget(QLabel(caption));edit=QPlainTextEdit();edit.setReadOnly(True);l.addWidget(edit,1);split.addWidget(w);setattr(self,key,edit)
        self.status=QLabel("需事先安装本地Docker并构建可信运行镜像。");self.status.setWordWrap(True);layout.addWidget(self.status)
        b=QPushButton("关闭");b.clicked.connect(self.reject);layout.addWidget(b)
        self.refresh()
    def refresh(self):
        self.combo.blockSignals(True);self.combo.clear()
        for r in list_external(self.registry):
            m=r["manifest"];self.combo.addItem(m["name"]+" · "+m["version"]+" · "+r["id"][:10],r["id"])
        self.combo.blockSignals(False);self.show_source()
    def show_source(self,*args):
        pid=self.combo.currentData()
        if not pid:self.source.clear();self.report.setPlainText("暂无隔离包");return
        try:
            report,source=get_external(self.registry,pid)
            self.source.setPlainText(source);self.report.setPlainText(json.dumps(report,ensure_ascii=False,indent=2))
        except Exception as e:self.report.setPlainText(str(e))
    def load(self):
        p,_=QFileDialog.getOpenFileName(self,"导入外部专项算法包","","ZIP (*.zip)")
        if p:
            try:
                report=import_external(self.registry,p);self.refresh();self.combo.setCurrentIndex(self.combo.findData(report["id"]))
            except Exception as e:QMessageBox.warning(self,"导入失败",str(e))
    def load_parameters(self):
        pid=self.combo.currentData()
        if not pid:return
        path,_=QFileDialog.getOpenFileName(self,"选择源码对应的独立参数表","","JSON (*.json)")
        if not path:return
        try:
            from external_parameter_schema import load_schema
            report,_=get_external(self.registry,pid)
            self.parameter_forms[pid]=load_schema(path,report["manifest"])
            self.status.setText("当前会话已登记源码绑定参数表；试运行时生成数值表单。冻结后实际数值永久保留。")
        except Exception as e:QMessageBox.warning(self,"参数表",str(e))
    def audit(self):
        pid=self.combo.currentData()
        if not pid:return
        note,ok=QInputDialog.getMultiLineText(self,"源码审核意见","记录风险、算法局限和待验证事项。审核不授予执行权限。")
        if not ok:return
        path,_=QFileDialog.getSaveFileName(self,"保存审核报告","external-audit.json","JSON (*.json)")
        if path:
            try:export_audit(self.registry,pid,path,note)
            except Exception as e:QMessageBox.warning(self,"审核报告",str(e))

    def starter(self):
        labels=[s["name"] for s in SPECS.values()]
        selected,ok=QInputDialog.getItem(self,"生成专项候选包","选择候选实验类型（需要独立校准及验证）",labels,0,False)
        if not ok:return
        kind=list(SPECS)[labels.index(selected)]
        path,_=QFileDialog.getSaveFileName(self,"保存并登记候选源码包",kind+".zip","ZIP (*.zip)")
        if not path:return
        try:
            build(kind,path);report=import_external(self.registry,path);self.refresh()
            self.combo.setCurrentIndex(self.combo.findData(report["id"]))
            self.status.setText("候选包已生成并登记；必须校准阈值后才可隔离试运行。")
        except Exception as e:QMessageBox.warning(self,"生成候选包",str(e))

    def trial(self):
        pid=self.combo.currentData()
        if not pid or (self.worker and self.worker.isRunning()):return
        try:
            report,_=get_external(self.registry,pid)
            if report["flags"]:raise ValueError("源码存在风险提示，禁止试运行")
            if QMessageBox.question(self,"隔离试运行","仅通过已安装的本地Docker Linux容器运行；不提供宿主执行回退。容器隔离不是绝对安全保障。请先使用非敏感校准图。继续？")!=QMessageBox.Yes:return
            note,ok=QInputDialog.getMultiLineText(self,"审核意见","填写源码审核意见及适用条件")
            if not ok or not note.strip():return
            m=report["manifest"];kind=m["algorithm_id"]
            if kind in SPECS and m["source_sha256"]==digest((ROOT/(kind+".py")).read_bytes()):
                d=StarterParameters(kind,self)
                if not d.exec():return
                params=d.result_params
            elif pid in self.parameter_forms:
                from external_parameter_dialog import ExternalParameters
                d=ExternalParameters(self.parameter_forms[pid],self)
                if not d.exec():return
                params=d.result_params
            else:
                raw,ok=QInputDialog.getMultiLineText(self,"算法参数","输入校准后的有限数值JSON字典；无参数填{}", "{}")
                if not ok:return
                params=parse_json(raw)
            paths,_=QFileDialog.getOpenFileNames(self,"选择校准图像","","Images (*.png *.jpg *.jpeg *.tif *.tiff *.webp *.bmp)")
            if not paths:return
            dest=QFileDialog.getExistingDirectory(self,"选择独立试运行结果目录")
            if not dest:return
            self.trial_paths=paths.copy()
            self.start_worker(run_external,(self.registry,pid,paths,dest,params,note))
        except Exception as e:QMessageBox.warning(self,"试运行",str(e))
    def controls(self):
        return (self.combo,self.load_button,self.audit_button,self.trial_button,self.freeze_button,self.reuse_button,self.starter_button,self.parameter_button)
    def start_worker(self,fn,args):
        if self.worker and self.worker.isRunning():return
        self.last_result=None;self.preview_button.setEnabled(False)
        self.worker=ExternalWorker(fn,args,self)
        self.worker.progress.connect(lambda i,n:self.status.setText(f"隔离分析：{i}/{n}"))
        self.worker.done.connect(self.complete);self.worker.failed.connect(self.failed)
        self.worker.finished.connect(self.finished)
        for x in self.controls():x.setEnabled(False)
        self.status.setText("正在执行容器分析…");self.worker.start()
    def freeze(self):
        pid=self.combo.currentData()
        if not pid or (self.worker and self.worker.isRunning()):return
        trial,_=QFileDialog.getOpenFileName(self,"选择完整校准试运行的trial.json","","JSON (*.json)")
        if not trial:return
        note,ok=QInputDialog.getMultiLineText(self,"人工审核后冻结","记录人工参考标注、审核范围、适用条件及局限。冻结不等于生物学准确性认证。")
        if not ok:return
        try:
            fid=freeze_external(self.registry,pid,trial,note)
            self.status.setText("已冻结："+fid[:12]+"；可用于新实验项目，仍需本地Docker。")
        except Exception as e:QMessageBox.warning(self,"冻结失败",str(e))
    def reuse(self):
        pid=self.combo.currentData()
        if not pid or (self.worker and self.worker.isRunning()):return
        try:
            versions=list_frozen(self.registry,pid)
            if not versions:
                QMessageBox.information(self,"暂无冻结版本","请先完成校准试运行与人工审核。");return
            labels=[r["manifest"]["version"]+" · "+r["freeze_id"][:12] for r in versions]
            label,ok=QInputDialog.getItem(self,"冻结版本","选择原冻结版本；不会自动更新镜像或参数。",labels,0,False)
            if not ok:return
            record=versions[labels.index(label)]
            if QMessageBox.question(self,"确认适用条件",record["manifest"]["scope"]+"\n确认图像类型、采集条件及参数适用？仍通过本地Docker运行。")!=QMessageBox.Yes:return
            paths,_=QFileDialog.getOpenFileNames(self,"选择同一实验的原始图片","","Images (*.png *.jpg *.jpeg *.tif *.tiff *.webp *.bmp)")
            if not paths:return
            folder=QFileDialog.getExistingDirectory(self,"选择独立实验目录")
            if not folder:return
            lock_external(self.registry,record["freeze_id"],folder)
            self.trial_paths=paths.copy()
            self.start_worker(run_frozen_external,(self.registry,folder,paths))
        except Exception as e:QMessageBox.warning(self,"项目复用",str(e))
    def complete(self,result):
        root,rows=result
        self.last_result=result;self.preview_button.setEnabled(True)
        meta=json.loads((root/"trial.json").read_text(encoding="utf-8"))
        self.status.setText(f"结果已另存：{root}；成功 {sum(x['status']=='OK' for x in rows)}/{meta['expected_fields']}；{meta['status']}")
        self.report.setPlainText(json.dumps(rows,ensure_ascii=False,indent=2))
    def preview(self):
        if not self.last_result:return
        root,rows=self.last_result
        meta=json.loads((root/'trial.json').read_text(encoding='utf-8'))
        SpecialistPreview(root,rows,self.trial_paths,self,layers=meta['manifest'].get('layers',{})).exec()
    def failed(self,msg):
        self.status.setText("试运行失败："+msg);QMessageBox.warning(self,"试运行失败",msg)
    def finished(self):
        for x in self.controls():x.setEnabled(True)
    def reject(self):
        if self.worker and self.worker.isRunning():return
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():event.ignore()
        else:super().closeEvent(event)
