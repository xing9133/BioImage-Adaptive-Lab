"""Explicit text request review; settings contain no secrets."""
import os,json
from PySide6.QtCore import QThread,Signal,Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QLineEdit,QComboBox,QSpinBox,
    QPlainTextEdit,QPushButton,QMessageBox,QCheckBox,QFileDialog)
from ai_service import DEFAULT,PRESETS,load_config,save_config,validate_config

class AIWorker(QThread):
    done=Signal(object);failed=Signal(str)
    def __init__(self,budget,config,key,text,parent=None,images=()):
        super().__init__(parent);self.budget=budget;self.config=config;self.key=key;self.text=text;self.images=tuple(images)
    def run(self):
        try:self.done.emit(self.budget.send(self.config,self.key,self.text,images=self.images))
        except Exception as e:self.failed.emit(str(e).replace(self.key,"[redacted]") if self.key else str(e))
        finally:self.key="";self.text="";self.images=()

class AIServiceDialog(QDialog):
    def __init__(self,registry,budget,parent=None,prompt="",expected_metrics=None,images=(),parent_manifest=None):
        super().__init__(parent);self.registry=registry;self.budget=budget;self.worker=None;self.expected_metrics=dict(expected_metrics or {});self.complete_text=None;self.images=tuple(images);self.parent_manifest=parent_manifest;self.request_is_test=False
        self.setWindowTitle("AI服务 · 图像协作" if self.images else "AI服务 · 文本协作");self.resize(850,780)
        layout=QVBoxLayout(self)
        hint=QLabel(("仅在确认后发送下方预览的无损RGB图像及文本，像素仍可能含敏感信息。" if self.images else "仅主动发送下方可见文本，不上传图片或文件。")+"不执行返回代码。兼容中转需自行核实隐私与计费；ChatGPT订阅不是API密钥。")
        hint.setWordWrap(True);layout.addWidget(hint)
        form=QFormLayout();layout.addLayout(form)
        self.provider=QComboBox()
        for label,key in (("OpenAI官方API","openai"),("DeepSeek官方API","deepseek"),("OpenAI兼容中转","compatible")):self.provider.addItem(label,key)
        form.addRow("服务",self.provider)
        self.url=QLineEdit();form.addRow("基础地址",self.url)
        self.model=QLineEdit();self.model.setPlaceholderText("填写服务端支持的模型ID");form.addRow("模型",self.model)
        self.field=QComboBox()
        for k in ("max_completion_tokens","max_tokens"):self.field.addItem(k,k)
        form.addRow("输出限制参数",self.field)
        self.env=QLineEdit();form.addRow("密钥环境变量",self.env)
        self.key=QLineEdit();self.key.setEchoMode(QLineEdit.Password);self.key.setPlaceholderText("可选：仅本次窗口使用；不保存");form.addRow("临时密钥",self.key)
        from ai_credentials import available
        self.credential_row=QHBoxLayout()
        self.remember_button=QPushButton("保存到Windows凭据");self.remember_button.clicked.connect(self.remember_key);self.credential_row.addWidget(self.remember_button)
        self.retrieve_button=QPushButton("读取已保存密钥");self.retrieve_button.clicked.connect(self.retrieve_key);self.credential_row.addWidget(self.retrieve_button)
        self.forget_button=QPushButton("删除已保存密钥");self.forget_button.clicked.connect(self.forget_key);self.credential_row.addWidget(self.forget_button)
        self.credential_buttons=(self.remember_button,self.retrieve_button,self.forget_button)
        if available():form.addRow("系统凭据",self.credential_row)
        else:
            for b in self.credential_buttons:b.hide()
        self.url.textChanged.connect(self.key.clear);self.env.textChanged.connect(self.key.clear)
        self.tokens=QSpinBox();self.tokens.setRange(1,65536);form.addRow("单次最大输出token",self.tokens)
        self.requests=QSpinBox();self.requests.setRange(1,1000);form.addRow("本次软件会话最大请求次数",self.requests)
        self.timeout=QSpinBox();self.timeout.setRange(10,600);form.addRow("网络超时（秒）",self.timeout)
        self.provider.currentIndexChanged.connect(self.preset)
        try:c=load_config(registry.root)
        except Exception as e:c=dict(DEFAULT);QMessageBox.warning(self,"配置未加载",str(e))
        self.provider.setCurrentIndex(self.provider.findData(c["provider"]));self.preset()
        self.url.setText(c["base_url"]);self.model.setText(c["model"]);self.field.setCurrentIndex(self.field.findData(c["token_field"]));self.env.setText(c["key_env"])
        self.tokens.setValue(c["max_output_tokens"]);self.requests.setValue(c["max_requests"]);self.timeout.setValue(c["timeout_s"])
        layout.addWidget(QLabel("准备发送的文本（请先检查，不含未授权研究数据）"))
        self.prompt=QPlainTextEdit(prompt);layout.addWidget(self.prompt,1)
        self.image_consent=QCheckBox("我确认全部所选图像允许发送至当前服务商（非匿名化保证）。");self.image_consent.setVisible(bool(self.images))
        if self.images:
            self.image_combo=QComboBox()
            for i,im in enumerate(self.images):self.image_combo.addItem(f"{im.label} · {im.width}×{im.height} · {im.sha256[:12]}",i)
            layout.addWidget(self.image_combo);self.image_preview=QLabel();self.image_preview.setAlignment(Qt.AlignCenter);self.image_preview.setMinimumHeight(100);layout.addWidget(self.image_preview)
            self.image_combo.currentIndexChanged.connect(self.show_image);self.show_image()
        layout.addWidget(self.image_consent)
        self.consent=QCheckBox("我已检查当前文本与服务地址，授权本次发送并承担API费用。");layout.addWidget(self.consent)
        row=QHBoxLayout();layout.addLayout(row)
        self.save_button=QPushButton("保存非密钥设置");self.save_button.clicked.connect(self.save);row.addWidget(self.save_button)
        self.send_button=QPushButton("发送所选图像与文本" if self.images else "发送当前文本");self.send_button.clicked.connect(self.send);row.addWidget(self.send_button)
        self.test_button=QPushButton("连接测试（计费请求）");self.test_button.clicked.connect(lambda:self.send(True));row.addWidget(self.test_button)
        self.status=QLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
        self.output=QPlainTextEdit();self.output.setReadOnly(True);layout.addWidget(self.output,2)
        self.package_button=QPushButton("生成待审核候选ZIP");self.package_button.setVisible(bool(self.expected_metrics));self.package_button.setEnabled(False);self.package_button.clicked.connect(self.package);layout.addWidget(self.package_button)
        close=QPushButton("关闭");close.clicked.connect(self.reject);layout.addWidget(close)
        # Consent belongs to the displayed payload and destination, not a prior edit.
        for signal in (self.provider.currentIndexChanged,self.url.textChanged,self.model.textChanged,
                       self.field.currentIndexChanged,self.env.textChanged,self.key.textChanged,self.prompt.textChanged,
                       self.tokens.valueChanged,self.requests.valueChanged,self.timeout.valueChanged):
            signal.connect(self.invalidate_consent)
        self.update_status()
    def invalidate_consent(self,*args):
        self.consent.setChecked(False);self.image_consent.setChecked(False)
    def show_image(self,*args):
        im=self.images[self.image_combo.currentData()];p=QPixmap();p.loadFromData(im.png,"PNG")
        self.image_preview.setPixmap(p.scaled(480,160,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    def preset(self,*args):
        p=self.provider.currentData();url,field=PRESETS[p]
        self.url.setText(url);self.field.setCurrentIndex(self.field.findData(field))
        self.url.setReadOnly(p!="compatible");self.field.setEnabled(p=="compatible")
        self.env.setText("OPENAI_API_KEY" if p=="openai" else "DEEPSEEK_API_KEY" if p=="deepseek" else "BIOIMAGE_COMPATIBLE_API_KEY")
        self.key.clear();self.model.clear()
    def config(self):
        return validate_config(dict(schema=1,provider=self.provider.currentData(),base_url=self.url.text().strip(),
            model=self.model.text().strip(),token_field=self.field.currentData(),max_output_tokens=self.tokens.value(),
            max_requests=self.requests.value(),timeout_s=self.timeout.value(),key_env=self.env.text().strip()))
    def remember_key(self):
        try:
            from ai_credentials import remember
            c=self.config();key=self.key.text()
            if not key:raise ValueError("请在临时密钥框输入待保存密钥")
            if QMessageBox.question(self,"保存系统凭据","仅当前Windows用户及本机持久化保存；绑定 "+c["base_url"]+"，不会写入项目。当前用户下其他程序也可能读取，请勿在共享账号保存。继续？")!=QMessageBox.Yes:return
            remember(c,key);self.update_status("已保存到Windows凭据管理器；请另存非密钥配置。")
        except Exception as e:QMessageBox.warning(self,"系统凭据",str(e))
    def retrieve_key(self):
        try:
            from ai_credentials import retrieve
            key=retrieve(self.config())
            if key is None:raise ValueError("当前服务地址未保存密钥")
            self.key.setText(key);self.update_status("已读取系统凭据，仅用于当前窗口。")
        except Exception as e:QMessageBox.warning(self,"系统凭据",str(e))
    def forget_key(self):
        try:
            from ai_credentials import forget
            c=self.config()
            if QMessageBox.question(self,"删除系统凭据","删除当前服务地址保存的密钥？不会撤销服务商API Key。")!=QMessageBox.Yes:return
            removed=forget(c);self.key.clear();self.update_status("已删除系统凭据。" if removed else "未找到已保存凭据。")
        except Exception as e:QMessageBox.warning(self,"系统凭据",str(e))
    def save(self):
        try:save_config(self.registry.root,self.config());self.update_status("非密钥配置已保存；不会写入密钥。")
        except Exception as e:QMessageBox.warning(self,"AI配置",str(e))
    def send(self,test=False):
        if self.worker and self.worker.isRunning():return
        try:
            c=self.config();key=self.key.text() or os.environ.get(c["key_env"],"")
            text="Reply with the single word OK." if test else self.prompt.toPlainText()
            images=() if test else self.images
            if images and (c["provider"]=="deepseek" or not self.image_consent.isChecked()):raise ValueError("请选择支持视觉输入的OpenAI/兼容模型并确认图像发送")
            if not key:raise ValueError("请设置密钥环境变量或临时密钥")
            if not self.consent.isChecked():raise ValueError("请确认本次文本发送及计费")
            if QMessageBox.question(self,"确认API请求",c["base_url"]+"\n模型："+c["model"]+"\n"+("仅发送连接测试文本。" if test else f"将发送当前编辑区完整文本及 {len(images)} 张图像。")+"\n可能产生费用，失败不自动重试。")!=QMessageBox.Yes:return
            self.consent.setChecked(False);self.image_consent.setChecked(False)
            self.request_is_test=bool(test)
            self.worker=AIWorker(self.budget,c,key,text,self,images=images)
            self.worker.done.connect(self.complete);self.worker.failed.connect(self.fail);self.worker.finished.connect(self.worker_finished)
            self.set_request_busy(True)
            self.complete_text=None;self.package_button.setEnabled(False);self.output.clear();self.update_status("正在请求…");self.worker.start()
        except Exception as e:QMessageBox.warning(self,"AI请求",str(e))
    def update_status(self,prefix=""):
        self.status.setText(prefix+" 会话请求尝试 "+str(self.budget.attempts)+"；服务返回累计token "+str(self.budget.usage.get("total_tokens",0))+"；用量未知 "+str(self.budget.unknown_usage)+" 次。不是金额硬上限。")
    def complete(self,r):
        self.complete_text=r["text"] if r["finish_reason"]=="stop" and not self.request_is_test else None
        self.package_button.setEnabled(bool(self.complete_text and self.expected_metrics))
        self.output.setPlainText(r["text"]);self.update_status("已返回文本"+("（可能截断）" if r["finish_reason"]=="length" else "")+"。未执行代码。")
    def package(self):
        if not self.complete_text or not self.expected_metrics:return
        try:
            from ai_candidate import build_candidate,save_candidate
            _,report=build_candidate(self.complete_text,self.expected_metrics,self.parent_manifest)
            if QMessageBox.question(self,"候选审核包","静态风险提示 "+str(len(report["flags"]))+" 项；仅保存候选ZIP，不安装、不执行。请在外部算法审核中检查完整源码。继续？")!=QMessageBox.Yes:return
            path,_=QFileDialog.getSaveFileName(self,"保存候选包","ai-candidate.zip","ZIP (*.zip)")
            if path:
                save_candidate(self.complete_text,self.expected_metrics,path,self.parent_manifest);self.update_status("候选包已保存；尚未审核、试运行或冻结。")
        except Exception as e:QMessageBox.warning(self,"候选包",str(e))
    def fail(self,msg):
        self.complete_text=None;self.package_button.setEnabled(False)
        self.output.setPlainText(msg);self.update_status("请求失败。")
    def set_request_busy(self,busy):
        for b in (self.send_button,self.test_button,self.save_button,*self.credential_buttons,
                  self.provider,self.model,self.env,self.key,self.tokens,self.requests,self.timeout,
                  self.prompt,self.consent,self.image_consent):b.setEnabled(not busy)
        self.url.setEnabled(not busy)
        self.field.setEnabled(not busy and self.provider.currentData()=="compatible")
        if hasattr(self,"image_combo"):self.image_combo.setEnabled(not busy)
    def worker_finished(self):
        worker=self.worker;self.worker=None
        self.set_request_busy(False)
        if worker:worker.deleteLater()
    def reject(self):
        if self.worker and self.worker.isRunning():return
        self.key.clear();super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():event.ignore()
        else:self.key.clear();super().closeEvent(event)
