import unittest,tempfile,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from specialist_local import run_local
from specialist_cell_correction import CellCorrection
from specialist_selection import export_selected,export_review_selected

class CellCorrectionTests(unittest.TestCase):
    def test_include_exclude_and_classify(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"field.png";a=np.zeros((80,80,3),np.uint8)
            for y,x,b in ((20,20,100),(55,55,10)):
                a[y-2:y+3,x-2:x+3,2]=150;a[y-2:y+3,x-2:x+3,0]=b
            a[14:27,14:27,1]=100
            Image.fromarray(a).save(p)
            params=dict(nuclear_channel=2,channel_a=1,channel_b=0,nuclear_threshold=50,threshold_a=50,threshold_b=50,min_nucleus_area=10,max_nucleus_area=200,peak_distance=4,roi_radius=5,marker_fraction=.25,target_region=0)
            out,rows=run_local("tissue_cell_dual",[p],root,params);self.assertEqual(rows[0]["status"],"OK",rows)
            c=CellCorrection(p,out,rows[0]);s,_,_,all_rows=c.remeasure()
            self.assertEqual(s["a_positive_cells"],1);self.assertEqual(len(all_rows),2)
            ident=c.pixel(55,55);c.change(ident,"a",1)
            self.assertEqual(c.remeasure()[0]["a_positive_cells"],2);self.assertEqual(c.remeasure()[0]["b_positive_percent_in_a"],50)
            c.change(ident,"b",1);self.assertEqual(c.remeasure()[0]["b_positive_percent_in_a"],100)
            self.assertEqual(c.remeasure()[0]["mean_b_mfi_in_a"],55)
            c.change(ident,exclude=True);self.assertEqual(c.remeasure()[0]["valid_nuclei"],1)
            c.undo();rev=c.save("synthetic classification")
            export_selected(out,{"001":p},{"001":rev.name},root/"selected.csv")
            export_review_selected(p,out,"001",root/"review.zip",revision=rev.name)
            with zipfile.ZipFile(root/"review.zip") as z:self.assertIn("manual/all_candidates.csv",z.namelist())
