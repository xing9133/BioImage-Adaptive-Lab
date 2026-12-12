import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import unittest,tempfile
from pathlib import Path
from PySide6.QtWidgets import QApplication
from specialist_parameters import StarterParameters
from specialist_preview import SpecialistPreview
from PIL import Image
import numpy as np
from engine import sha
class SpecialistGUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_calibration_fields(self):
        d=StarterParameters("fluorescence_mfi")
        with self.assertRaises(ValueError):d.values()
        d.fields["threshold"].setText("50");d.fields["background"].setText("10")
        self.assertEqual(d.values(),{"channel":1,"threshold":50.0,"background":10.0})
        d.fields["background"].setText("60")
        with self.assertRaises(ValueError):d.values()
        d.close()
    def test_preview_integrity(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"source.png";folder=root/"001";folder.mkdir()
            a=np.zeros((16,16,3),np.uint8);Image.fromarray(a).save(p);Image.fromarray(a).save(folder/"overlay.png")
            row=dict(field=1,image=p.name,status="OK",input_sha256=sha(p),overlay_sha256=sha(folder/"overlay.png"),metric_area=0)
            d=SpecialistPreview(root,[row],[p])
            self.assertIsNotNone(d.views[0].image)
            Image.fromarray(a+1).save(p);d.show_field()
            self.assertIsNone(d.views[0].image)
            self.assertIn("已变更",d.info.toPlainText())
            d.close()
