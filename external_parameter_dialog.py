"""Form for declarative, source-bound numeric parameter schemas."""
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QLabel,QLineEdit,QScrollArea,QWidget,QDialogButtonBox,QMessageBox)
from external_parameter_schema import values

class ExternalParameters(QDialog):
    def __init__(self,fields,parent=None):
        super().__init__(parent);self.fields=fields;self.inputs={};self.result_params=None
        self.setWindowTitle("自定义算法 · 数值校准");self.resize(580,480)
        layout=QVBoxLayout(self)
        hint=QLabel("参数说明由候选开发者提供，不代表已验证。空白必须校准；确认后同批使用同一参数。数值表仅限制类型及范围，算法仍需隔离检查。")
        hint.setWordWrap(True);layout.addWidget(hint)
        scroll=QScrollArea();scroll.setWidgetResizable(True);content=QWidget();form=QFormLayout(content);scroll.setWidget(content);layout.addWidget(scroll)
        for k,f in fields.items():
            label=QLabel(f["label"]+" ("+k+")"+(" · "+f["unit"] if f["unit"] else ""));label.setWordWrap(True)
            w=QLineEdit("" if f["default"] is None else str(f["default"]))
            w.setPlaceholderText(f'{f["min"]} – {f["max"]}');w.setToolTip(f["description"])
            self.inputs[k]=w;form.addRow(label,w)
            note=QLabel(f["description"]+f'；范围 {f["min"]}–{f["max"]}');note.setWordWrap(True);form.addRow(note)
        b=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);b.accepted.connect(self.confirm);b.rejected.connect(self.reject);layout.addWidget(b)
    def confirm(self):
        try:self.result_params=values(self.fields,{k:w.text() for k,w in self.inputs.items()});self.accept()
        except (ValueError,OverflowError) as e:QMessageBox.warning(self,"参数校准",str(e))
