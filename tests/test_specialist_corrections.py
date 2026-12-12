import tempfile,unittest,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from specialist_local import run_local
from specialist_corrections import SpecialistCorrection
from specialist_selection import export_selected,export_review_selected
from specialist_measure import measure_mask
from engine import sha
from review_bundle import read_rows

class SpecialistCorrectionTests(unittest.TestCase):
    def test_remeasure_save_export_and_integrity(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"field.png"
            a=np.zeros((16,16,3),np.uint8);a[2:6,2:6,1]=100;Image.fromarray(a).save(p)
            out,rows=run_local("fluorescence_mfi",[p],root,dict(channel=1,threshold=50,background=10),scale=dict(um_per_px=.5,evidence="synthetic"))
            before=sha(out/"summary.csv")
            c=SpecialistCorrection(p,out,rows[0])
            c.paint(3,3,1,False);self.assertEqual(c.remeasure()[0]["positive_area_px2"],11)
            self.assertTrue(c.undo());self.assertEqual(c.remeasure()[0]["positive_area_px2"],16)
            c.paint(3,3,1,False);rev=c.save("Synthetic correction")
            self.assertEqual(sha(out/"summary.csv"),before)
            export_selected(out,{"001":p},{"001":rev.name},root/"selected.csv")
            row=read_rows(root/"selected.csv")[0]
            self.assertEqual(float(row["positive_area_um2"]),2.75)
            self.assertEqual(int(row["automatic_positive_area_px2"]),16)
            self.assertEqual(row["result_source"],"MANUAL_CORRECTION")
            export_review_selected(p,out,"001",root/"review.zip",revision=rev.name)
            with zipfile.ZipFile(root/"review.zip") as z:self.assertIn("manual/audit.json",z.namelist())
            (rev/"mask.png").write_bytes(b"bad")
            with self.assertRaises(ValueError):export_selected(out,{"001":p},{"001":rev.name},root/"bad.csv")
    def test_skeleton_recomputed_and_ihc_denominator_guard(self):
        a=np.zeros((20,20,3),np.uint8);m=np.zeros((20,20),np.uint8);m[5,3:9]=255
        s,_=measure_mask("mitochondria_network",a,m,dict(channel=0),None)
        self.assertEqual(s["skeleton_length_px"],5)
        m[5,5]=0;s,_=measure_mask("mitochondria_network",a,m,dict(channel=0),None)
        self.assertEqual(s["network_components"],2);self.assertEqual(s["skeleton_length_px"],3)
        with self.assertRaises(ValueError):measure_mask("microglia_morphology",a,m,dict(channel=1))
        with self.assertRaises(ValueError):measure_mask("ihc_dab_area",np.full_like(a,255),m,dict(tissue_threshold=.1))
