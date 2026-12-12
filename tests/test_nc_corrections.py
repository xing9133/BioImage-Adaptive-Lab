import tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from engine import run_batch,sha
from nc_corrections import NCCorrection

class NCCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.src=self.root/"test.png"
        a=np.zeros((850,850,3),np.uint8);y,x=np.ogrid[:850,:850]
        for cx in (300,500):
            d=(x-cx)**2+(y-400)**2
            a[d<75**2,1]=100;a[d<28**2,2]=150
            a[d<75**2,0]=20;a[d<28**2,0]=80
        Image.fromarray(a).save(self.src)
        self.run,rows=run_batch("nc",[self.src],self.root/"results")
        self.s=NCCorrection(self.src,self.run,rows[0])
    def test_exclude_undo_and_immutability(self):
        s=self.s;ids=s.ids();self.assertEqual(len(ids),2)
        old=sha(self.run/"summary.csv")
        self.assertTrue(s.remove(ids[0]));self.assertEqual(s.measure()[0]["n_nuclei"],1)
        self.assertTrue(s.undo());self.assertEqual(s.measure()[0]["n_nuclei"],2)
        s.remove(ids[1]);out=s.save("Synthetic test")
        self.assertTrue((out/"instances.npz").is_file());self.assertEqual(sha(self.run/"summary.csv"),old)
    def test_paired_edits_and_protected_labels(self):
        s=self.s;label=s.new_id()
        original=s.n.copy()
        self.assertFalse(s.paint(label,"nucleus",300,400,2,True))
        self.assertTrue(np.array_equal(s.n,original))
        self.assertTrue(s.paint(label,"nucleus",700,700,4,True))
        self.assertEqual(s.pending(),[label])
        with self.assertRaises(ValueError):s.save("Incomplete test")
        self.assertTrue(s.paint(label,"cytoplasm",720,700,4,True))
        self.assertEqual(s.pending(),[])
        summary,_=s.measure()
        self.assertEqual(summary["n_nuclei"],3);self.assertEqual(summary["n_valid_ratios"],2)
        self.assertTrue(s.undo());self.assertEqual(s.pending(),[label])
    def test_original_change_blocks_save(self):
        s=self.s;s.remove(s.ids()[0])
        Image.fromarray(np.zeros((850,850,3),np.uint8)).save(self.src)
        with self.assertRaises(ValueError):s.save("test")

    def test_bounded_undo_keeps_old_edits(self):
        s=self.s;label=s.ids()[0];before=s.n.copy()
        for i in range(55):self.assertTrue(s.paint(label,"nucleus",700,700,2,i%2==0))
        self.assertEqual(len(s.undo_stack),50);self.assertEqual(len(s.actions),55)
        for _ in range(50):self.assertTrue(s.undo())
        self.assertFalse(s.undo());self.assertEqual(len(s.actions),5)
        yy,xx=np.ogrid[:850,:850];before[(xx-700)**2+(yy-700)**2<=4]=label
        self.assertTrue(np.array_equal(s.n,before))
