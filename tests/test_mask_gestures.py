import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest
from specialist_local import run_local
from specialist_correction_dialog import SpecialistCorrectionDialog
from specialist_corrections import SpecialistCorrection
from specialist_selection import export_selected

class GestureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def fixture(self,root):
        p=root/"field.png";a=np.zeros((64,64,3),np.uint8);Image.fromarray(a).save(p)
        out,rows=run_local("fluorescence_mfi",[p],root,dict(channel=1,threshold=50,background=0))
        return p,out,rows[0]
    def test_atomic_stroke_polygon_and_undo(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p,out,row=self.fixture(root);c=SpecialistCorrection(p,out,row)
            self.assertTrue(c.paint_path([(5,10),(40,10)],2,True))
            self.assertTrue(np.all(c.mask[10,5:41]==255))
            self.assertEqual(len(c.actions),1);self.assertTrue(c.undo());self.assertFalse(c.mask.any())
            self.assertTrue(c.paint_path([(10,10),(19,10),(19,19),(10,19)],1,True,True))
            self.assertEqual(c.remeasure()[0]["positive_area_px2"],100)
            rev=c.save("Synthetic polygon");export_selected(out,{"001":p},{"001":rev.name},root/"summary.csv")
            self.assertTrue((rev/"mask_edit_source.py").is_file())
            self.assertTrue(c.undo());self.assertFalse(c.mask.any())
    def test_mouse_drag_and_polygon_preview(self):
        with tempfile.TemporaryDirectory() as t:
            p,out,row=self.fixture(Path(t));d=SpecialistCorrectionDialog(p,out,row)
            d.show();self.app.processEvents();pane=d.corrected
            def pos(x,y):
                rect=pane.target();return QPoint(round(rect.left()+(x+.5)*pane.scale()),round(rect.top()+(y+.5)*pane.scale()))
            d.mode.setCurrentIndex(d.mode.findData("paint"));d.radius.setValue(2)
            QTest.mousePress(pane,Qt.LeftButton,pos=pos(8,12))
            QTest.mouseMove(pane,pos(40,12));self.assertFalse(d.session.mask.any())
            QTest.mouseRelease(pane,Qt.LeftButton,pos=pos(40,12))
            self.assertEqual(len(d.session.actions),1);self.assertTrue(d.session.mask[12,25])
            d.undo_action();self.assertFalse(d.session.mask.any())
            d.mode.setCurrentIndex(d.mode.findData("poly_add"))
            for pt in [(10,10),(20,10),(20,20),(10,20)]:QTest.mouseClick(pane,Qt.LeftButton,pos=pos(*pt))
            self.assertFalse(d.session.mask.any());self.assertTrue(pane.finish_gesture())
            self.assertEqual(len(d.session.actions),1);self.assertGreater(d.session.mask.sum(),0)
            d.undo_action();d.close()
