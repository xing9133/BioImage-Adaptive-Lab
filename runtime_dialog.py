"""Read-only runtime readiness and manual setup instructions."""
import json
from PySide6.QtCore import QThread,Signal
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QPlainTextEdit,QApplication
from runtime_readiness import inspect_environment,BUILD_COMMANDS

class ReadinessWorker(QThread):
    done=Signal(object)
    def __init__(self,registry,parent=None):super().__init__(parent);self.registry=registry
    def run(self):
        try:self.done.emit(inspect_environment(self.registry))
        except Exception:self.done.emit({"error":"诊断未完成，请手动检查Docker服务。"})
class RuntimeDialog(QDialog):
    def __init__(self,registry,parent=None):
        super().__init__(parent);self.registry=registry;self.worker=None
        self.setWindowTitle("自定义算法运行环境");self.resize(850,650)
        l=QVBoxLayout(self)
        hint=QLabel("内置14种算法无需Docker。仅外部自定义算法需要本地Linux容器。诊断只查询，不安装、不联网拉取镜像、不执行容器、不删除历史版本。")
        hint.setWordWrap(True);l.addWidget(hint)
        self.status=QLabel("尚未诊断");l.addWidget(self.status)
        self.output=QPlainTextEdit();self.output.setReadOnly(True);l.addWidget(self.output,1)
        self.commands=QPlainTextEdit(BUILD_COMMANDS);self.commands.setReadOnly(True);self.commands.setMaximumHeight(90);l.addWidget(self.commands)
        help=QLabel("安装或启动官方Docker Desktop，使用Linux容器模式。在可信软件源码根目录手动执行缺失版本的构建命令。构建可能联网、占用磁盘；新构建不保证复现历史镜像ID。历史项目要求原镜像ID，建议在升级前手动备份。")
        help.setWordWrap(True);l.addWidget(help)
        row=QHBoxLayout();l.addLayout(row)
        self.check=QPushButton("检查本机环境");self.check.clicked.connect(self.probe);row.addWidget(self.check)
        b=QPushButton("复制构建命令");b.clicked.connect(lambda:QApplication.clipboard().setText(BUILD_COMMANDS));row.addWidget(b)
        b=QPushButton("关闭");b.clicked.connect(self.reject);row.addWidget(b)
    def probe(self):
        if self.worker and self.worker.isRunning():return
        self.check.setEnabled(False);self.status.setText("正在查询本地Docker状态…")
        self.worker=ReadinessWorker(self.registry,self)
        self.worker.done.connect(self.complete);self.worker.finished.connect(lambda:self.check.setEnabled(True));self.worker.start()
    def complete(self,r):
        self.status.setText("本地Linux服务可用；镜像存在不代表安全或准确性认证" if r.get("local_linux") else r.get("error","环境不可用"))
        self.output.setPlainText(json.dumps(r,ensure_ascii=False,indent=2))
    def reject(self):
        if self.worker and self.worker.isRunning():return
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():event.ignore()
        else:super().closeEvent(event)
