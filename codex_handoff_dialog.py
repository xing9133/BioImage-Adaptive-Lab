"""Manual official Codex handoff with optional status check. No autonomous CLI invocation."""
from PySide6.QtCore import QThread,Signal
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QPlainTextEdit,
    QMessageBox,QFileDialog,QApplication)
from codex_handoff import discover,login_status,COMMANDS

class StatusWorker(QThread):
    done=Signal(str)
    def __init__(self,path,parent=None):super().__init__(parent);self.path=path
    def run(self):
        try:self.done.emit(login_status(self.path))
        except Exception:self.done.emit("unavailable")

class CodexHandoffDialog(QDialog):
    def __init__(self,parent=None,prompt="",expected_metrics=None):
        super().__init__(parent);self.worker=None;self.expected_metrics=dict(expected_metrics or {})
        self.resize(850,690);self.setWindowTitle("Codex · 官方授权协作")
        l=QVBoxLayout(self)
        hint=QLabel("使用官方CLI自己登录。BioImage不读取、保存或刷新登录令牌。检测仅运行codex login status；不启动代理、不读科研目录、不自动传图。请在独立空工作目录手动使用Codex，并审核其权限。")
        hint.setWordWrap(True);l.addWidget(hint)
        row=QHBoxLayout();l.addLayout(row)
        self.check=QPushButton("检查CLI登录状态");self.check.clicked.connect(self.probe);row.addWidget(self.check)
        b=QPushButton("复制官方登录命令");b.clicked.connect(lambda:QApplication.clipboard().setText(COMMANDS));row.addWidget(b)
        self.status=QLabel("尚未检查。未安装原生CLI或使用Windows npm命令包装器时，请在自己的终端运行登录命令。")
        self.status.setWordWrap(True);l.addWidget(self.status)
        l.addWidget(QLabel("手动提交给Codex的文本（先检查敏感信息）"))
        self.prompt=QPlainTextEdit(prompt);l.addWidget(self.prompt,2)
        b=QPushButton("复制当前需求");b.clicked.connect(lambda:QApplication.clipboard().setText(self.prompt.toPlainText()));l.addWidget(b)
        l.addWidget(QLabel("粘贴Codex返回的完整候选JSON（仅确认指标后可打包）"))
        self.response=QPlainTextEdit();l.addWidget(self.response,2)
        b=QPushButton("生成待审核候选ZIP");b.setEnabled(bool(self.expected_metrics));b.clicked.connect(self.package);l.addWidget(b)
        b=QPushButton("关闭");b.clicked.connect(self.reject);l.addWidget(b)
    def probe(self):
        if self.worker and self.worker.isRunning():return
        path=discover()
        if path is None:self.status.setText("未找到可直接运行的CLI。请安装官方Codex，或在终端手动检查。");return
        if QMessageBox.question(self,"检查本地CLI","将运行以下本地程序的 login status，不提交研究数据：\n"+str(path)+"\n请确认是你安装的可信官方CLI。")!=QMessageBox.Yes:return
        self.check.setEnabled(False);self.status.setText("正在检查…");self.worker=StatusWorker(path,self)
        self.worker.done.connect(self.checked);self.worker.finished.connect(lambda:self.check.setEnabled(True));self.worker.start()
    def checked(self,status):
        self.status.setText({"authenticated":"CLI报告已登录，可按其官方权限和额度使用；未核验具体订阅或模型权限。",
                             "not_confirmed":"CLI未确认登录，请在终端使用codex login及codex login status检查。",
                             "unavailable":"CLI状态检查失败或超时，请手动核查。"}.get(status,"状态未知"))
    def package(self):
        try:
            from ai_candidate import build_candidate,save_candidate
            text=self.response.toPlainText();_,report=build_candidate(text,self.expected_metrics)
            if QMessageBox.question(self,"候选源码","静态风险提示 "+str(len(report["flags"]))+" 项。仅生成待审核包，不执行、不安装，继续？")!=QMessageBox.Yes:return
            p,_=QFileDialog.getSaveFileName(self,"保存候选","codex-candidate.zip","ZIP (*.zip)")
            if p:save_candidate(text,self.expected_metrics,p);self.status.setText("已保存待审核候选包。请导入外部算法审核窗口。")
        except Exception as e:QMessageBox.warning(self,"候选包",str(e))
    def reject(self):
        if self.worker and self.worker.isRunning():return
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():event.ignore()
        else:super().closeEvent(event)
