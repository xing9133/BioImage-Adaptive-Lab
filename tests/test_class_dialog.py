import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import unittest,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication
from engine import run_batch,sha
from hscore_correction import HScoreCorrection
from result_selection import export_summary
from review_bundle import export_review,read_rows
from cell_class_dialog import HScoreDialog,CellClassDialog
from specialist_local import run_local

class ClassTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_hscore_classification_export(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"field.png";a=np.full((80,80,3),255,np.uint8)
            a[15:25,15:25]=[75,35,95];a[50:60,50:60]=[75,35,95];Image.fromarray(a).save(p)
            out,rows=run_batch("ihc",[p],root);self.assertEqual(rows[0]["status"],"OK",rows)
            c=HScoreCorrection(p,out,rows[0]);self.assertEqual(len(c.original),2)
            before=sha(out/"001/mask.png");ident=c.original[0]["cell_id"]
            c.change(ident,3);c.change(c.original[1]["cell_id"],0)
            s,objects=c.remeasure();self.assertEqual(s["H_score"],150)
            self.assertEqual(objects[0]["mean_DAB_OD"],c.original[0]["mean_DAB_OD"])
            rev=c.save("Synthetic review")
            self.assertEqual(sha(rev/"mask.png"),before)
            export_summary(out,{"001":p},{"001":rev.name},root/"summary.csv")
            self.assertEqual(float(read_rows(root/"summary.csv")[0]["H_score"]),150)
            export_review(p,out,"001",root/"review.zip",revision=rev.name)
            with zipfile.ZipFile(root/"review.zip") as z:self.assertIn("manual/audit.json",z.namelist())
            (rev/"objects.csv").write_bytes(b"bad")
            with self.assertRaises(ValueError):export_summary(out,{"001":p},{"001":rev.name},root/"bad.csv")
            d=HScoreDialog(p,out,rows[0]);d.select_row(0,0);d.change(value=3);self.assertTrue(d.save_button.isEnabled())
            d.undo();self.assertFalse(d.save_button.isEnabled());d.close()
    def test_tissue_class_ui(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"field.png";a=np.zeros((80,80,3),np.uint8)
            a[18:23,18:23,2]=150;a[14:27,14:27,1]=100;Image.fromarray(a).save(p)
            params=dict(nuclear_channel=2,channel_a=1,channel_b=0,nuclear_threshold=50,threshold_a=50,threshold_b=50,min_nucleus_area=10,max_nucleus_area=200,peak_distance=4,roi_radius=5,marker_fraction=.25,target_region=0)
            out,rows=run_local("tissue_cell_dual",[p],root,params);d=CellClassDialog(p,out,rows[0])
            d.select_row(0,0);d.change(marker="b",value=1)
            self.assertEqual(d.session.remeasure()[0]["b_positive_percent_in_a"],100)
            d.undo();self.assertFalse(d.save_button.isEnabled());d.close()
