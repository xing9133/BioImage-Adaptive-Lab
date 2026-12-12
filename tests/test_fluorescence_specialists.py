import unittest
import numpy as np
from specialists import fluorescence_mfi,filipin,tissue_dual

class FluorescenceTests(unittest.TestCase):
    def test_intensity_denominators_and_signed_background(self):
        a=np.zeros((4,4,3),np.uint8)
        a[:2,:2,1]=100;a[2:,2:,1]=20
        s=fluorescence_mfi.analyze(a,{"channel":1,"threshold":50,"background":10})["summary"]
        self.assertEqual(s["field_mfi"],30)
        self.assertEqual(s["field_corrected_mfi"],20)
        self.assertEqual(s["field_corrected_integrated"],320)
        self.assertEqual(s["positive_mfi"],100)
        self.assertEqual(s["positive_corrected_mfi"],90)
        self.assertEqual(s["positive_area_percent"],25)
        self.assertEqual(s["positive_corrected_integrated"],360)
        with self.assertRaises(ValueError):fluorescence_mfi.analyze(a,{"channel":1,"threshold":10,"background":20})
    def test_filipin_channel_and_empty(self):
        a=np.zeros((4,4,3),np.uint8);a[:2,:,2]=80;a[:,:,1]=255
        p={"channel":2,"threshold":50,"background":5}
        r=filipin.analyze(a,p)
        self.assertEqual(r["summary"]["field_mfi"],40)
        self.assertEqual(r["summary"]["positive_area_px2"],8)
        self.assertEqual(r["summary"]["saturation_percent"],0)
        r=filipin.analyze(a,dict(p,threshold=90))
        self.assertIsNone(r["summary"]["positive_mfi"])
        self.assertEqual(r["summary"]["positive_corrected_integrated"],0)
    def test_directional_overlap_not_cell_count(self):
        a=np.zeros((8,8,3),np.uint8);a[1:5,1:5,1]=100;a[3:5,3:7,0]=80
        p=dict(channel_a=1,channel_b=0,threshold_a=50,threshold_b=50,min_area_a=1,min_area_b=1,background_a=0,background_b=10)
        r=tissue_dual.analyze(a,p);s=r["summary"]
        self.assertEqual(s["a_area_px2"],16);self.assertEqual(s["b_area_px2"],8)
        self.assertEqual(s["overlap_area_px2"],4)
        self.assertEqual(s["overlap_percent_a"],25);self.assertEqual(s["overlap_percent_b"],50)
        self.assertEqual(s["b_mfi_in_a"],20);self.assertEqual(s["b_corrected_mfi_in_a"],10)
        self.assertEqual(int((r["mask"]>0).sum()),4)
        with self.assertRaises(ValueError):tissue_dual.analyze(a,dict(p,channel_b=1))
