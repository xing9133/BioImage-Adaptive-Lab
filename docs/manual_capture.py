"""Real Qt captures for the manual, with synthetic fixture pixels only."""
import os,sys,tempfile
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication
from app import Window,STYLE,LibraryDialog
from registry import Registry
from specialist_local import run_local
from specialist_parameters import StarterParameters
from result_dialog import ResultSelectionDialog
from specialist_correction_dialog import SpecialistCorrectionDialog
from specialist_validation_dialog import SpecialistValidationDialog
from custom_request_dialog import CustomRequestDialog
from extension_dialog import ExtensionDialog
from ai_service import SessionBudget
from ai_service_dialog import AIServiceDialog
from runtime_dialog import RuntimeDialog
from codex_handoff_dialog import CodexHandoffDialog

def capture_all(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    app=QApplication.instance() or QApplication([])
    app.setStyleSheet(STYLE.replace("'Microsoft YaHei UI','Segoe UI'","'WenQuanYi Zen Hei','DejaVu Sans'"))
    def shot(widget,name,hide=True):
        widget.show();app.processEvents()
        if not widget.grab().save(str(out/(name+".png"))):raise RuntimeError("Capture failed: "+name)
        if hide:widget.hide()
    with tempfile.TemporaryDirectory(prefix="bioimage-manual-") as t:
        root=Path(t);reg=Registry(root/"library")
        with patch("app.Registry",return_value=reg):w=Window()
        w.resize(1280,800)
        shot(w,"workspace_empty",False)
        # Synthetic images, not actual microscopy. Fixed seed and artificial round structures.
        rng=np.random.default_rng(137);yy,xx=np.ogrid[:384,:384];paths=[]
        for idx in range(3):
            im=rng.integers(0,12,size=(384,384,3),dtype=np.uint8)
            for cx,cy,r in [(55,70,15),(105,115,8),(210,58,11),(280,145,13),(65,235,10),(185,218,18),(312,270,9),(175,320,12)]:
                m=(xx-cx-idx*3)**2+(yy-cy)**2<=r*r
                im[m,1]=120+idx*15;im[m,2]=30
            p=root/f"DEMO_field_{idx+1:02d}.png";Image.fromarray(im).save(p);paths.append(p)
        w.paths=paths;w.list.addItems([p.name for p in paths]);w.file_count.setText("已导入 3 张图片");w.list.setCurrentRow(0)
        w.category.setCurrentIndex(w.category.findData("免疫荧光与定位"));w.combo.setCurrentIndex(w.combo.findData("fluorescence_mfi"))
        params=dict(channel=1,threshold=50,background=5);w.specialist_params["fluorescence_mfi"]=params;w.info()
        run,rows=run_local("fluorescence_mfi",paths,root/"outputs",params)
        w.job_indices=[0,1,2];w.job_kind="fluorescence_mfi";w.single_preview=False;w.complete(run,rows);w.busy(False)
        # Avoid showing ephemeral filesystem paths, but preserve real widgets/results.
        w.status.setText("教学合成图 · 批量分析 3/3 成功（非实验数据）")
        shot(w,"workspace_results",False)
        w.advanced_toggle.setChecked(True);shot(w,"workspace_advanced",False);w.advanced_toggle.setChecked(False)
        d=StarterParameters("fluorescence_mfi",w);shot(d,"parameters")
        d=SpecialistCorrectionDialog(paths[0],run,rows[0],w);shot(d,"correction")
        sources={r["folder"]:p for r,p in zip(rows,paths)}
        d=ResultSelectionDialog(run,sources,w,specialist=True);shot(d,"results")
        d=SpecialistValidationDialog(run,sources,w);shot(d,"validation")
        d=LibraryDialog(reg,w);shot(d,"library")
        d=CustomRequestDialog(reg,paths,w)
        d.experiment.setPlainText("教学示例：组织内细胞脂滴")
        d.channels.setPlainText("R=IBA1, G=BODIPY, B=DAPI")
        d.conditions.setPlainText("二维RGB8；需确认细胞ROI归属")
        d.metrics.setPlainText("每个有效细胞的脂滴数量、总面积")
        shot(d,"custom_request")
        d=ExtensionDialog(reg,w);shot(d,"external")
        d=AIServiceDialog(reg,SessionBudget(),w,prompt="教学示例：说明指标定义；未填写密钥，不发送。");shot(d,"ai")
        d=RuntimeDialog(reg,w);shot(d,"runtime")
        d=CodexHandoffDialog(w,prompt="教学示例：先确认指标定义。");shot(d,"codex")
        w.close()
    print("Captured",len(list(out.glob("*.png"))),"real Qt screenshots")
if __name__=="__main__":capture_all(sys.argv[1])
