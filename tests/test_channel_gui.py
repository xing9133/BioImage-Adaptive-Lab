import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import unittest,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication
from specialist_local import run_local
from specialist_channel_dialog import ChannelCorrectionDialog

class ChannelGUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_lc3_selection_classification_undo(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"a.png";a=np.zeros((32,32,3),np.uint8);a[4:7,4:7,0]=100
            Image.fromarray(a).save(p)
            out,rows=run_local("tandem_lc3",[p],root,dict(red_channel=0,green_channel=1,red_threshold=50,green_threshold=50,min_area=3,max_area=100,overlap_fraction=.5))
            d=ChannelCorrectionDialog(p,out,rows[0]);d.mode.setCurrentIndex(d.mode.findData("select"));d.edit(5,5)
            d.classify(1);self.assertEqual(d.session.remeasure()[0]["dual_positive_puncta"],1)
            self.assertTrue(d.save_button.isEnabled());d.undo();self.assertFalse(d.save_button.isEnabled());d.close()
    def test_tissue_edit_one_channel(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"a.png";a=np.zeros((16,16,3),np.uint8);a[2:6,2:6,:2]=100
            Image.fromarray(a).save(p)
            out,rows=run_local("tissue_dual",[p],root,dict(channel_a=1,channel_b=0,threshold_a=50,threshold_b=50,min_area_a=1,min_area_b=1,background_a=0,background_b=0))
            d=ChannelCorrectionDialog(p,out,rows[0]);d.mode.setCurrentIndex(d.mode.findData("erase"));d.radius.setValue(1);d.edit(3,3)
            self.assertEqual(d.session.remeasure()[0]["overlap_area_px2"],11)
            self.assertEqual(d.session.remeasure()[0]["b_area_px2"],16);d.undo();d.close()
