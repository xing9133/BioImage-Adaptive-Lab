"""Read-only runtime readiness and manual setup instructions."""
import json
from PySide6.QtCore import QThread,Signal
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QPlainTextEdit,QApplication,QFileDialog,QInputDialog,QMessageBox
from runtime_readiness import inspect_environment,BUILD_COMMANDS

class ReadinessWorker(QThread):
    done=Signal(object)
    def __init__(self,registry,parent=None):super().__init__(parent);self.registry=registry
    def run(self):
        try:self.done.emit(inspect_environment(self.registry))
        except Exception:self.done.emit({"error":"诊断未完成，请手动检查Docker服务。"})
class BackupWorker(QThread):
    done=Signal(object);failed=Signal(str)
    def __init__(self,fn,args,parent=None):super().__init__(parent);self.fn=fn;self.args=args
    def run(self):
        try:self.done.emit(self.fn(*self.args))
        except Exception as e:self.failed.emit(str(e))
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
        self.backup_button=QPushButton("备份冻结镜像");self.backup_button.clicked.connect(self.backup);row.addWidget(self.backup_button)
        self.restore_button=QPushButton("恢复本机冻结镜像");self.restore_button.clicked.connect(self.restore);row.addWidget(self.restore_button)
        b=QPushButton("关闭");b.clicked.connect(self.reject);row.addWidget(b)
    def set_busy(self,busy):
        for b in (self.check,self.backup_button,self.restore_button):b.setEnabled(not busy)
    def backup(self):
        from external_freeze import list_frozen
        from runtime_backup import backup
        records=list_frozen(self.registry)
        if not records:QMessageBox.information(self,"备份","暂无外部冻结算法");return
        labels=[r["manifest"]["name"]+" · "+r["manifest"]["version"]+" · "+r["freeze_id"] for r in records]
        name,ok=QInputDialog.getItem(self,"备份冻结版本","选择镜像及冻结记录",labels,0,False)
        if not ok:return
        dest=QFileDialog.getExistingDirectory(self,"选择本地备份父目录")
        if dest:self.start_job(backup,(self.registry,records[labels.index(name)]["freeze_id"],dest))
    def restore(self):
        from runtime_backup import restore
        dest=QFileDialog.getExistingDirectory(self,"选择本软件创建的可信本地备份目录")
        if not dest:return
        if QMessageBox.question(self,"恢复历史镜像","仅选择自己创建的可信备份。恢复占用磁盘空间，需要本机仍有对应冻结记录；不会自动执行镜像。继续？")!=QMessageBox.Yes:return
        self.start_job(restore,(self.registry,dest))
    def start_job(self,fn,args):
        if self.worker and self.worker.isRunning():return
        self.set_busy(True);self.status.setText("正在处理本地镜像档案…")
        self.worker=BackupWorker(fn,args,self)
        self.worker.done.connect(lambda r:self.output.setPlainText(str(r)))
        self.worker.done.connect(lambda _:self.status.setText("操作完成；未执行镜像"))
        self.worker.failed.connect(lambda msg:self.output.setPlainText("操作失败："+msg))
        self.worker.failed.connect(lambda _:self.status.setText("操作失败"))
        self.worker.finished.connect(lambda:self.set_busy(False));self.worker.start()
    def probe(self):
        if self.worker and self.worker.isRunning():return
        self.set_busy(True);self.status.setText("正在查询本地Docker状态…")
        self.worker=ReadinessWorker(self.registry,self)
        self.worker.done.connect(self.complete);self.worker.finished.connect(lambda:self.set_busy(False));self.worker.start()
    def complete(self,r):
        self.status.setText("本地Linux服务可用；镜像存在不代表安全或准确性认证" if r.get("local_linux") else r.get("error","环境不可用"))
        self.output.setPlainText(json.dumps(r,ensure_ascii=False,indent=2))
    def reject(self):
        if self.worker and self.worker.isRunning():return
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():event.ignore()
        else:super().closeEvent(event)
