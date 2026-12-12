import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication
from specialist_local import run_local
from specialist_correction_dialog import SpecialistCorrectionDialog

class CorrectionGUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_edit_remeasure_and_undo(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"field.png";a=np.zeros((16,16,3),np.uint8);a[2:6,2:6,1]=100
            Image.fromarray(a).save(p)
            out,rows=run_local("fluorescence_mfi",[p],root,dict(channel=1,threshold=50,background=0))
            d=SpecialistCorrectionDialog(p,out,rows[0])
            d.mode.setCurrentIndex(d.mode.findData("erase"));d.radius.setValue(1);d.edit(3,3)
            self.assertFalse(d.save_button.isEnabled());d.recalculate();self.assertTrue(d.save_button.isEnabled())
            self.assertEqual(d.session.remeasure()[0]["positive_area_px2"],11)
            d.undo_action();d.recalculate();self.assertFalse(d.save_button.isEnabled());d.close()
