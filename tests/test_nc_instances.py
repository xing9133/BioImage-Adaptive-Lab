import unittest
import tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from algorithms.seed import nc
from engine import run_batch
from nc_instances import measure_instances,validate_labels

class InstanceTests(unittest.TestCase):
    def image(self):
        a=np.zeros((850,850,3),np.uint8)
        y,x=np.ogrid[:850,:850]
        d=(x-400)**2+(y-420)**2
        a[d<80**2,1]=100;a[d<28**2,2]=150
        a[d<80**2,0]=20;a[d<28**2,0]=80
        return a
    def test_optional_labels_do_not_change_measurements(self):
        a=self.image();out={}
        old=nc(a);new=nc(a,out)
        self.assertEqual(old[0],new[0]);self.assertEqual(old[1],new[1])
        self.assertTrue(np.array_equal(old[2],new[2]))
        self.assertTrue(np.array_equal(old[3],new[3]))
        n,c=out["nuclear_labels"],out["cytoplasmic_labels"]
        self.assertGreater(new[0]["n_nuclei"],0)
        s,rows=measure_instances(a,n,c)
        self.assertEqual(rows,new[1])
        for k,v in new[0].items():
            if v is None:self.assertIsNone(s[k])
            else:self.assertAlmostEqual(s[k],v,places=12)
        self.assertTrue(np.array_equal(n>0,new[2][:,:,0]>0))
        self.assertTrue(np.array_equal(c>0,new[2][:,:,1]>0))
    def test_engine_saves_instance_labels(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"image.png";Image.fromarray(self.image()).save(p)
            root,rows=run_batch("nc",[p],Path(t)/"out")
            self.assertEqual(rows[0]["status"],"OK")
            with np.load(root/"001"/"instances.npz",allow_pickle=False) as z:
                self.assertGreater(len(validate_labels(self.image(),z["nuclear_labels"],z["cytoplasmic_labels"])),0)
    def test_overlap_and_missing_pairs_rejected(self):
        a=np.zeros((5,5,3),np.uint8);n=np.zeros((5,5),np.int32);c=n.copy()
        n[1,1]=1
        with self.assertRaises(ValueError):validate_labels(a,n,c)
        c[1,1]=1
        with self.assertRaises(ValueError):validate_labels(a,n,c)
    def test_zero_denominator_is_missing(self):
        a=np.zeros((5,5,3),np.uint8);n=np.zeros((5,5),np.int32);c=n.copy()
        n[1,1]=1;c[2,2]=1;a[1,1,0]=30
        s,rows=measure_instances(a,n,c)
        self.assertIsNone(rows[0]["NC"]);self.assertIsNone(s["mean_cell_NC"])
        self.assertEqual(s["invalid_ratio_ids"],[1])
