import unittest
import numpy as np
from specialists import tissue_cell_dual

class TissueCellTests(unittest.TestCase):
    def test_two_marker_cells_one_target_positive(self):
        a=np.zeros((80,80,3),np.uint8)
        for y,x,b in ((20,20,100),(55,55,10)):
            a[y-6:y+7,x-6:x+7,1]=100
            a[y-2:y+3,x-2:x+3,2]=150
            a[y-2:y+3,x-2:x+3,0]=b
        p=dict(nuclear_channel=2,channel_a=1,channel_b=0,nuclear_threshold=50,threshold_a=50,threshold_b=50,
               min_nucleus_area=10,max_nucleus_area=200,peak_distance=4,roi_radius=5,marker_fraction=.25,target_region=0)
        r=tissue_cell_dual.analyze(a,p);s=r["summary"]
        self.assertEqual(s["valid_nuclei"],2)
        self.assertEqual(s["a_positive_cells"],2)
        self.assertEqual(s["a_b_positive_cells"],1)
        self.assertEqual(s["b_positive_percent_in_a"],50)
        self.assertEqual(s["mean_b_mfi_in_a"],55)
        self.assertEqual(int((r["mask"]>0).sum()),25)
        a[0:3,0:4,2]=150
        self.assertEqual(tissue_cell_dual.analyze(a,p)["summary"]["excluded_nuclei"],1)
        with self.assertRaises(ValueError):tissue_cell_dual.analyze(a,dict(p,nuclear_channel=1))
    def test_no_nuclei(self):
        a=np.zeros((20,20,3),np.uint8)
        p=dict(nuclear_channel=2,channel_a=1,channel_b=0,nuclear_threshold=50,threshold_a=50,threshold_b=50,
               min_nucleus_area=10,max_nucleus_area=200,peak_distance=4,roi_radius=5,marker_fraction=.25,target_region=0)
        r=tissue_cell_dual.analyze(a,p)
        self.assertEqual(r["summary"]["a_positive_cells"],0)
        self.assertIsNone(r["summary"]["b_positive_percent_in_a"])
