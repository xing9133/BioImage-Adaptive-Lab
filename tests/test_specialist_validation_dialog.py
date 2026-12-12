import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import tempfile,unittest,json
from pathlib import Path
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication
from specialist_local import run_local
from specialist_validation_dialog import SpecialistValidationDialog
from specialist_validation import score

class DesktopReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_prepare_seal_score(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"field.png";a=np.zeros((16,16,3),np.uint8);a[2:6,2:6,1]=100
            Image.fromarray(a).save(p)
            out,rows=run_local("fluorescence_mfi",[p],root,dict(channel=1,threshold=50,background=0))
            d=SpecialistValidationDialog(out,{"001":p})
            annotations=d.prepare_at(root)
            self.assertFalse(any(annotations.rglob("overlay.png")))
            self.assertFalse(any(annotations.rglob("*.png")))
            with self.assertRaises(ValueError):d.metadata()
            d.reviewer.setText("Synthetic independent fixture");d.protocol.setPlainText("Analytic region")
            d.independent.setChecked(True);d.holdout.setChecked(True)
            mask=np.zeros((16,16),np.uint8);mask[2:6,2:5]=255
            Image.fromarray(mask).save(annotations/"001/positive.png")
            ref=d.seal_at(annotations)
            result=score(out,{"001":p},ref,root)
            d.complete(result)
            self.assertTrue(d.report_path.is_file());self.assertGreater(d.table.rowCount(),0)
            self.assertAlmostEqual(result[1]["means"]["positive_dice"]["mean"],24/28)
            d.close()
