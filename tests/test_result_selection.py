import tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from engine import run_batch,sha
from nc_corrections import NCCorrection
from result_selection import export_summary
from review_bundle import read_rows

class SelectionTests(unittest.TestCase):
    def test_explicit_choice_and_parent_unchanged(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"image.png"
            a=np.zeros((850,850,3),np.uint8);y,x=np.ogrid[:850,:850];d=(x-400)**2+(y-400)**2
            a[d<75**2,1]=100;a[d<28**2,2]=150;a[d<75**2,0]=20;a[d<28**2,0]=80
            Image.fromarray(a).save(p)
            run,rows=run_batch("nc",[p,p],root/"out")
            orig=sha(run/"summary.csv")
            s=NCCorrection(p,run,rows[0]);s.remove(s.ids()[0]);rev=s.save("Synthetic selection test")
            sources={"001":p,"002":p}
            with self.assertRaises(ValueError):export_summary(run,sources,{"001":rev.name},root/"bad.csv")
            out=export_summary(run,sources,{"001":rev.name,"002":None},root/"selection.csv")
            r=read_rows(out)
            self.assertEqual(r[0]["result_source"],"MANUAL_CORRECTION")
            self.assertEqual(r[0]["n_nuclei"],"0")
            self.assertEqual(r[0]["automatic_n_nuclei"],"1")
            self.assertEqual(r[1]["result_source"],"AUTOMATIC")
            self.assertEqual(r[1]["n_nuclei"],"1")
            self.assertEqual(sha(run/"summary.csv"),orig)
            with self.assertRaises(FileExistsError):export_summary(run,sources,{"001":None,"002":None},out)
