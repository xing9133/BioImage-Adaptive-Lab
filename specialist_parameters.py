"""Friendly parameter form for exact repository-owned starter sources."""
import math
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QLabel,QLineEdit,QComboBox,
                               QDialogButtonBox,QMessageBox)
from specialist_packages import SPECS

LABELS={"nuclear_channel":"DAPI 核通道","nuclear_threshold":"DAPI 核阈值","min_nucleus_area":"最小核面积 (px²)","max_nucleus_area":"最大核面积 (px²)","roi_radius":"核周候选半径 (px)","marker_fraction":"A 阳性面积比例 (0–1)","target_region":"B 测量区域","red_channel":"mCherry 通道","green_channel":"GFP 通道","red_threshold":"mCherry 阳性阈值","green_threshold":"GFP 阳性阈值","overlap_fraction":"双阳性最小重叠比例 (0–1)","channel":"目标荧光通道","channel_a":"标记 A 通道","channel_b":"标记 B 通道",
        "threshold":"阳性强度阈值 (0–254)","threshold_a":"A 阳性阈值 (0–254)",
        "threshold_b":"B 阳性阈值 (0–254)","background":"背景强度 (0–254)",
        "background_a":"A 背景强度","background_b":"B 背景强度",
        "dab_threshold":"DAB 阳性阈值 (HED)","tissue_threshold":"组织灰度阈值 (0–1)",
        "min_area":"最小对象面积 (px²)","max_area":"最大对象面积 (px²)",
        "min_area_a":"A 最小阳性区域 (px²)","min_area_b":"B 最小阳性区域 (px²)",
        "min_distance":"核种子间距 (px)","max_eccentricity":"最大偏心率 (0–1)",
        "smooth_sigma":"平滑 Sigma (px)","split":"分离粘连颗粒","peak_distance":"颗粒种子间距 (px)"}
class StarterParameters(QDialog):
    def __init__(self,kind,parent=None):
        super().__init__(parent);self.kind=kind;self.result_params=None;self.fields={}
        spec=SPECS[kind]
        self.setWindowTitle(spec["name"]+" · 校准参数")
        layout=QVBoxLayout(self)
        hint=QLabel("空白为必填校准值，请根据盲法校准图像确定；确认后同批全部使用相同参数。默认值仅为候选，不代表最佳值。")
        hint.setWordWrap(True);layout.addWidget(hint)
        form=QFormLayout();layout.addLayout(form)
        for k,v in spec["params"].items():
            if k in ("channel","channel_a","channel_b","red_channel","green_channel","nuclear_channel","target_region","split"):
                w=QComboBox()
                options=[("细胞核",0),("核周候选区域",1)] if k=="target_region" else [("不分离",0),("Watershed 分离",1)] if k=="split" else [("红色 R",0),("绿色 G",1),("蓝色 B",2)]
                for label,i in options:w.addItem(label,i)
                w.setCurrentIndex(w.findData(v))
            else:
                w=QLineEdit("" if v is None else str(v))
                if v is None:w.setPlaceholderText("必填：已校准数值")
            self.fields[k]=w;form.addRow(LABELS.get(k,k),w)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.confirm);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
    def values(self):
        out={}
        for k,w in self.fields.items():
            if isinstance(w,QComboBox):out[k]=w.currentData();continue
            s=w.text().strip()
            if not s:raise ValueError("缺少："+LABELS.get(k,k))
            default=SPECS[self.kind]["params"][k]
            v=int(s) if type(default) is int else float(s)
            if not math.isfinite(v):raise ValueError("必须输入有限数值")
            out[k]=v
        # Validate common relations without executing source on host.
        for suffix in ("","_a","_b"):
            th="threshold"+suffix;bg="background"+suffix
            if th in out and not 0<=out[th]<=254:raise ValueError("荧光阈值须在0–254")
            if bg in out and not 0<=out[bg]<=out[th]:raise ValueError("背景须不高于阳性阈值")
        if "channel_a" in out and out["channel_a"]==out["channel_b"]:raise ValueError("双标须使用不同通道")
        if "dab_threshold" in out and not 0<=out["dab_threshold"]<=2:raise ValueError("DAB阈值须在0–2")
        if "tissue_threshold" in out and not 0<=out["tissue_threshold"]<=1:raise ValueError("组织阈值须在0–1")
        if "min_area" in out and not 1<=out["min_area"]<=out.get("max_area",100000):raise ValueError("面积范围无效")
        for k in ("red_threshold","green_threshold"):
            if k in out and not 0<=out[k]<=254:raise ValueError("荧光阈值须在0–254")
        if "red_channel" in out and out["red_channel"]==out["green_channel"]:raise ValueError("报告蛋白必须使用不同通道")
        if "overlap_fraction" in out and not 0<out["overlap_fraction"]<=1:raise ValueError("重叠比例须大于0且不超过1")
        if "nuclear_channel" in out:
            if len({out["nuclear_channel"],out["channel_a"],out["channel_b"]})!=3:raise ValueError("DAPI、A、B必须为三个独立通道")
            if not 0<=out["nuclear_threshold"]<=254 or not 0<out["marker_fraction"]<=1:raise ValueError("核阈值或标记比例无效")
            if not 1<=out["min_nucleus_area"]<=out["max_nucleus_area"]<=100000 or not 1<=out["roi_radius"]<=100:raise ValueError("核面积或半径无效")
        return out
    def confirm(self):
        try:self.result_params=self.values();self.accept()
        except (ValueError,OverflowError) as e:QMessageBox.warning(self,"参数校准",str(e))
