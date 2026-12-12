"""New analysis request wizard; no network and no automatic execution."""
from pathlib import Path
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QPlainTextEdit,
    QCheckBox,QFileDialog,QMessageBox,QListWidget,QAbstractItemView)
from custom_request import validate_need,candidates,export_request,MAX_SAMPLES

class CustomRequestDialog(QDialog):
    def __init__(self,registry,paths,parent=None):
        super().__init__(parent);self.registry=registry;self.paths=list(paths)
        self.setWindowTitle("没有合适算法？自定义分析需求");self.resize(930,780)
        layout=QVBoxLayout(self)
        hint=QLabel("先说明需要测量什么，再检查本地库；找不到完全合适的算法时，导出开发协作包并自行交给ChatGPT。不会自动联网或执行新代码。")
        hint.setWordWrap(True);layout.addWidget(hint)
        def field(label,placeholder,height):
            layout.addWidget(QLabel(label));e=QPlainTextEdit();e.setPlaceholderText(placeholder);e.setMaximumHeight(height);layout.addWidget(e);return e
        self.experiment=field("实验类型与目标","例如：组织IBA1阳性细胞内BODIPY脂滴定量",65)
        self.channels=field("原始图像及通道含义","例如：R=IBA1，G=BODIPY，B=DAPI；不能猜测通道",65)
        self.conditions=field("采集与统计条件","倍率/像素尺寸、组织或细胞、ROI、阈值规则、独立重复单位及排除标准",70)
        self.advanced_metrics=QCheckBox("使用精确指标ID及单位（可选高级模式）");layout.addWidget(self.advanced_metrics)
        self.metrics=field("需要检测的指标","例如：每个IBA1阳性细胞的脂滴数量、脂滴总面积及平均面积",100)
        self.advanced_metrics.toggled.connect(lambda checked:self.metrics.setPlaceholderText("droplets_per_cell | count/cell | 每个有效IBA1阳性细胞的脂滴数" if checked else "例如：每个IBA1阳性细胞的脂滴数量、脂滴总面积及平均面积"))
        line=QHBoxLayout();layout.addLayout(line)
        search=QPushButton("检查本地指标覆盖");search.clicked.connect(self.search);line.addWidget(search)
        api=QPushButton("AI文本协作");api.clicked.connect(lambda:self.api(False));line.addWidget(api)
        vision=QPushButton("AI图像协作");vision.clicked.connect(lambda:self.api(True));line.addWidget(vision)
        codex=QPushButton("Codex协作");codex.clicked.connect(self.codex);line.addWidget(codex)
        line.addStretch()
        self.results=QPlainTextEdit();self.results.setReadOnly(True);self.results.setMaximumHeight(120);layout.addWidget(self.results)
        layout.addWidget(QLabel("可选代表图（最多3张；默认不包含任何图片）"))
        self.samples=QListWidget();self.samples.setSelectionMode(QAbstractItemView.MultiSelection)
        for i,p in enumerate(self.paths):self.samples.addItem(f"{i+1:03d} · {Path(p).name}")
        self.samples.setMaximumHeight(85);layout.addWidget(self.samples)
        self.consent=QCheckBox("我已确认所选样例可用于外部AI协作；去除文件名和元数据不等于匿名化，像素内仍可能含敏感信息。")
        layout.addWidget(self.consent)
        bottom=QHBoxLayout();layout.addLayout(bottom)
        export=QPushButton("导出ChatGPT开发协作ZIP");export.clicked.connect(self.export);bottom.addWidget(export)
        existing=QPushButton("打开外部算法审核 / 冻结复用");existing.clicked.connect(self.open_external);bottom.addWidget(existing)
        close=QPushButton("关闭");close.clicked.connect(self.reject);bottom.addWidget(close)
    def need(self):
        text=self.metrics.toPlainText()
        return validate_need(self.experiment.toPlainText(),self.channels.toPlainText(),self.conditions.toPlainText(),text,metric_intent=None if self.advanced_metrics.isChecked() else text)
    def codex(self):
        try:
            from codex_handoff_dialog import CodexHandoffDialog
            from ai_candidate import text_prompt
            from custom_request import PROMPT
            need=self.need()
            expected={k:v["unit"] for k,v in need["metrics"].items()} if need["metric_contract_confirmed"] else None
            CodexHandoffDialog(self,prompt=text_prompt(need,PROMPT),expected_metrics=expected).exec()
        except Exception as e:QMessageBox.warning(self,"Codex协作",str(e))
    def api(self,vision=False):
        try:
            from ai_service import SessionBudget
            from ai_service_dialog import AIServiceDialog
            from ai_candidate import text_prompt
            from custom_request import PROMPT
            need=self.need();owner=self.parent() or self
            if not hasattr(owner,"ai_budget"):owner.ai_budget=SessionBudget()
            expected={k:v["unit"] for k,v in need["metrics"].items()} if need["metric_contract_confirmed"] else None
            images=()
            prompt=text_prompt(need,PROMPT)
            if vision:
                from ai_vision import prepare
                if not self.consent.isChecked():raise ValueError("请先明确选定可用于AI的代表图并确认")
                images=prepare([self.paths[i.row()] for i in self.samples.selectedIndexes()])
                prompt=prompt.replace("以下仅有文本需求，没有提供任何图像。","以下需求附有明确选择的代表性RGB8图像，仅供开发判读。").replace("以下只有文本，没有图像；不得声称已检查原图或验证准确性。","以下为需求及代表性RGB8图像；只能描述所见及算法建议，不得声称已验证准确性。").replace("不要生成候选源码或声称看过原图。","不要生成候选源码或声称完成定量。")
            AIServiceDialog(self.registry,owner.ai_budget,self,prompt=prompt,expected_metrics=expected,images=images).exec()
        except Exception as e:QMessageBox.warning(self,"AI协作",str(e))
    def search(self):
        try:
            need=self.need()
            if not need["metric_contract_confirmed"]:
                self.results.setPlainText("中文需求尚无确认的指标ID及单位，无法做精确覆盖检索。可直接导出协作包让ChatGPT整理指标；或切换高级模式输入确认后的指标ID。")
                return
            rows=candidates(self.registry,need)
            intro="仅按英文指标ID和单位精确匹配，不代表实验协议相同；原有四种历史算法仍需在主界面人工核对。"
            lines=[intro]
            for r in rows:
                lines.append(f"{r['name']} | {r['version']} | {r['source']} | {'全部指标匹配' if r['complete'] else '部分匹配'}\n缺失: {', '.join(r['missing']) or '无'}\n适用条件: {r['scope']}\nID: {r['identity'] or '未冻结'}")
            if not rows:lines.append("没有精确指标匹配。可调整指标ID或导出新需求；未匹配不等于没有语义相近的算法。")
            self.results.setPlainText("\n\n".join(lines))
        except Exception as e:QMessageBox.warning(self,"需求检查",str(e))
    def export(self):
        try:
            need=self.need()
            paths=[self.paths[i.row()] for i in self.samples.selectedIndexes()]
            if len(paths)>MAX_SAMPLES:raise ValueError("最多选择3张代表图")
            if paths and not self.consent.isChecked():raise ValueError("请先确认样例可用于AI协作")
            dest,_=QFileDialog.getSaveFileName(self,"保存开发协作包","custom-analysis-request.zip","ZIP (*.zip)")
            if not dest:return
            export_request(need,paths,dest)
            QMessageBox.information(self,"已导出","请自行打开ChatGPT网页，上传此ZIP，要求按CHATGPT_REQUEST.txt整理并确认指标后创建候选算法ZIP。再返回外部算法审核入口导入。无自动上传。")
        except Exception as e:QMessageBox.warning(self,"导出失败",str(e))
    def open_external(self):
        from extension_dialog import ExtensionDialog
        ExtensionDialog(self.registry,self).exec()
