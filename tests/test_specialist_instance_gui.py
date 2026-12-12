import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import unittest,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication
from specialist_local import run_local
from specialist_instance_dialog import InstanceCorrectionDialog

class InstanceGUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_select_split_undo(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"a.png";a=np.zeros((32,32,3),np.uint8);a[10:15,10:20,1]=100
            Image.fromarray(a).save(p)
            out,rows=run_local("bodipy_droplets",[p],root,dict(threshold=50,channel=1,min_area=1,max_area=5000,smooth_sigma=0,split=0,peak_distance=3))
            d=InstanceCorrectionDialog(p,out,rows[0])
            d.mode.setCurrentIndex(d.mode.findData("select"));d.edit(11,12)
            d.mode.setCurrentIndex(d.mode.findData("split"));d.edit(11,12);d.edit(18,12)
            self.assertEqual(d.table.rowCount(),2);self.assertTrue(d.save_button.isEnabled())
            d.undo();self.assertEqual(d.table.rowCount(),1);self.assertFalse(d.save_button.isEnabled())
            d.close()
